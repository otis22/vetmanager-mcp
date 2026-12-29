"""Bounded file reads for medical-card image previews."""

import asyncio
from base64 import b64encode
from pathlib import Path
import sys
from threading import BoundedSemaphore

from fastmcp.tools import ToolResult
import httpcore
import httpx
from mcp.types import ImageContent, TextContent

from report_export import ReportExportError
from report_export_origin import resolve_export_target
from report_export_transport import PinnedExportTransport
from tool_scope_security import MEDICAL_IMAGE_CARD_ROUTE
from tools.medical_card_attachments import PREVIEW_MIME_TYPES, _PROXY_HOST
from tools.medical_card_image_decode import MAX_IMAGE_BYTES, UNSUPPORTED_IMAGE


_FILE_TIMEOUT_SECONDS = 5
_DECODE_TIMEOUT_SECONDS = 2
_PREVIEW_SLOTS = BoundedSemaphore(2)
_DECODER_SCRIPT = Path(__file__).with_name("medical_card_image_decode.py")
_FILE_ORIGINS = frozenset({f"https://{_PROXY_HOST}"})
_DOWNLOAD_FAILURES = (
    httpx.HTTPError, httpx.InvalidURL, httpcore.NetworkError, httpcore.ProtocolError,
    httpcore.TimeoutException, ReportExportError, TimeoutError,
)


class ImagePreviewError(Exception):
    """A safe, user-facing file rejection."""


def image_preview_message(message: str, *, is_error: bool = True) -> ToolResult:
    """Return a text-only route through the original record."""
    return ToolResult(
        content=[TextContent(type="text", text=f"{message} {MEDICAL_IMAGE_CARD_ROUTE}")],
        is_error=is_error,
    )


def _validate_response(response: httpx.Response, mime: str) -> None:
    if response.status_code in (401, 403):
        raise ImagePreviewError("Файловый источник отказал в доступе к снимку.")
    if response.status_code != 200 or "content-range" in response.headers:
        raise ImagePreviewError("Файловый источник не выдал снимок.")
    if response.headers.get("content-type", "").strip().lower() != mime:
        raise ImagePreviewError("Файловый источник вернул неподдерживаемый тип снимка.")
    if response.headers.get("content-encoding", "identity").strip().lower() != "identity":
        raise ImagePreviewError("Файловый источник вернул неподдерживаемое кодирование.")
    length = response.headers.get("content-length")
    if length is not None and (not length.isascii() or not length.isdecimal() or len(length) > 10
                               or int(length) > MAX_IMAGE_BYTES):
        raise ImagePreviewError("Размер снимка превышает предел предпросмотра или неизвестен.")


async def _download_image(url: str, mime: str) -> bytes:
    async with asyncio.timeout(_FILE_TIMEOUT_SECONDS):
        target = await resolve_export_target(url, allowed_origins=_FILE_ORIGINS)
        async with PinnedExportTransport(target) as transport:
            request = httpx.Request("GET", url, headers={"Accept": mime, "Accept-Encoding": "identity"})
            response = await transport.handle_async_request(request)
            try:
                _validate_response(response, mime)
                data = bytearray()
                async for chunk in response.aiter_raw(chunk_size=64 * 1024):
                    if len(data) + len(chunk) > MAX_IMAGE_BYTES:
                        raise ImagePreviewError("Размер снимка превышает предел предпросмотра.")
                    data.extend(chunk)
            finally:
                await response.aclose()
    return bytes(data)


async def _decode_image(data: bytes, mime: str) -> None:
    async with asyncio.timeout(_DECODE_TIMEOUT_SECONDS):
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-I", str(_DECODER_SCRIPT), mime,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await process.communicate(data)
        finally:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await process.wait()
    if process.returncode == UNSUPPORTED_IMAGE:
        raise ImagePreviewError("Размер или форма снимка не подходят для предпросмотра.")
    if process.returncode != 0:
        raise ImagePreviewError("Файл не удалось прочитать как JPEG или PNG.")


async def load_card_image(attachment: dict) -> ToolResult:
    """Open one inventory entry selected from the current authorized card."""
    if not _PREVIEW_SLOTS.acquire(blocking=False):
        return image_preview_message("Предпросмотр снимка временно занят.")
    try:
        mime = PREVIEW_MIME_TYPES[attachment["format"]]
        try:
            data = await _download_image(attachment["url"], mime)
        except _DOWNLOAD_FAILURES:
            return image_preview_message("Файловый источник временно недоступен.")
        try:
            await _decode_image(data, mime)
        except TimeoutError:
            return image_preview_message("Предпросмотр снимка не уложился в отведённое время.")
        except OSError:
            return image_preview_message("Предпросмотр снимка временно недоступен.")
        return ToolResult(content=[
            TextContent(
                type="text",
                text=f"Изображение передано клиенту. {MEDICAL_IMAGE_CARD_ROUTE}",
            ),
            ImageContent(type="image", mimeType=mime, data=b64encode(data).decode("ascii")),
        ])
    except ImagePreviewError as exc:
        return image_preview_message(str(exc))
    finally:
        _PREVIEW_SLOTS.release()
