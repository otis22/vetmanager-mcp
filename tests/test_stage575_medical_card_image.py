"""Registered medical-card image behavior using a synthetic card."""

import asyncio
from base64 import b64decode
from hashlib import sha256
import struct
import zlib

import httpcore
import httpx
import numpy
import pytest
import simplejpeg

from exceptions import AuthError
from server import mcp
from tests.runtime_factories import patch_runtime_credentials
import token_expiry_notice
from token_scopes import SCOPE_MEDICAL_CARDS_READ
from tool_scope_security import ScopeDeniedToolError
from tools import medical_card_image
from tools.medical_card_image_decode import MAX_IMAGE_BYTES
from vetmanager_client import VetmanagerClient


_IMAGE_TOOL = "open_medical_card_image"
_CARD_ID = 17
_CARD_ENDPOINT = f"/rest/api/MedicalCards/{_CARD_ID}"
_DOMAIN = "image-fixture"
_SOURCE = f"https://files.vetmanager2.ru/vetmanager-public-user-files/{_DOMAIN}/var/downloads"
_FALLBACK = "исходную медкарту"


def _runtime(**options):
    options.setdefault("bearer_token_id", None)
    return patch_runtime_credentials(_DOMAIN, "synthetic", **options)


@pytest.fixture
def synthetic_card(monkeypatch):
    state = {
        "allowed": True,
        "card_id": _CARD_ID,
        "description": f'<img src="{_SOURCE}/first.png"><img src="{_SOURCE}/second.png">',
        "calls": [],
    }

    async def get(_client, path, *, fresh=False):
        assert path == _CARD_ENDPOINT
        state["calls"].append(fresh)
        if not state["allowed"]:
            raise AuthError("Upstream detail excluded from client result", status_code=403)
        return state.get("response", {
            "success": True,
            "data": {"medicalCards": {"id": state["card_id"], "description": state["description"]}},
        })

    monkeypatch.setattr(VetmanagerClient, "get", get)
    return state


@pytest.fixture
def file_transport(monkeypatch):
    state = {"requests": [], "status": 200, "mime": "image/png", "body": _image_bytes("PNG")}

    async def resolve(url, *, allowed_origins):
        assert httpx.URL(url).host == "files.vetmanager2.ru"
        assert allowed_origins == {"https://files.vetmanager2.ru"}
        return url

    async def respond(request):
        state["requests"].append(request)
        assert request.method == "GET"
        assert request.headers["accept-encoding"] == "identity"
        for header in ("authorization", "cookie", "x-rest-api-key", "range"):
            assert header not in request.headers
        if state.get("delay"):
            await asyncio.sleep(state["delay"])
        headers = {"Content-Type": state["mime"], **state.get("headers", {})}
        stream = state["stream"] if "stream" in state else _Body(state["body"])
        return httpx.Response(state["status"], headers=headers, stream=stream)

    monkeypatch.setattr(medical_card_image, "resolve_export_target", resolve)
    monkeypatch.setattr(medical_card_image, "PinnedExportTransport", lambda _target: httpx.MockTransport(respond))
    return state


class _Body(httpx.AsyncByteStream):
    def __init__(self, value):
        self.value = value

    async def __aiter__(self):
        yield self.value


def _png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def _image_bytes(image_format, size=(8, 4)):
    width, height = size
    if image_format == "JPEG":
        pixels = numpy.full((height, width, 3), [24, 61, 84], dtype=numpy.uint8)
        return simplejpeg.encode_jpeg(pixels)
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    rows = (b"\x00" + b"\x18\x3d\x54" * width) * height
    return (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", header)
            + _png_chunk(b"IDAT", zlib.compress(rows)) + _png_chunk(b"IEND", b""))


async def _attachments():
    result = await mcp.call_tool("get_medical_card_by_id", {"card_id": _CARD_ID})
    return result.structured_content["data"]["medicalCards"]["attachments"]


async def _open(image_ref):
    return await mcp.call_tool(_IMAGE_TOOL, {
        "card_id": _CARD_ID, "image_ref": image_ref, "presentation": "image",
    })


@pytest.mark.asyncio
async def test_point_card_gives_distinct_current_image_choices(synthetic_card):
    headers, runtime = _runtime(scopes=(SCOPE_MEDICAL_CARDS_READ,))
    with headers, runtime:
        first, second = await _attachments()
        assert "image_ref" in first
        assert "image_ref" in second
        assert first["image_ref"] != second["image_ref"]
        assert first["format"] == second["format"] == "png"
    assert synthetic_card["calls"] == [False]


@pytest.mark.asyncio
async def test_text_presentation_returns_the_route_without_upstream_call(synthetic_card):
    headers, runtime = _runtime(scopes=(SCOPE_MEDICAL_CARDS_READ,))
    with headers, runtime:
        result = await mcp.call_tool(_IMAGE_TOOL, {"card_id": _CARD_ID, "image_ref": "a" * 64})
    assert [block.type for block in result.content] == ["text"]
    assert _FALLBACK in result.content[0].text
    assert not synthetic_card["calls"]


@pytest.mark.asyncio
async def test_depersonalized_scope_has_no_selector_or_image(synthetic_card):
    headers, runtime = _runtime(scopes=(SCOPE_MEDICAL_CARDS_READ,), is_depersonalized=True)
    with headers, runtime:
        assert all("image_ref" not in attachment for attachment in await _attachments())
        synthetic_card["calls"].clear()
        result = await mcp.call_tool(_IMAGE_TOOL, {
            "card_id": _CARD_ID, "image_ref": "a" * 64, "presentation": "image",
        })
    assert [block.type for block in result.content] == ["text"]
    assert _FALLBACK in result.content[0].text
    assert not synthetic_card["calls"]


@pytest.mark.asyncio
async def test_missing_medical_scope_denies_with_route_before_upstream_call(synthetic_card):
    headers, runtime = _runtime(scopes=("clients.read",))
    with headers, runtime, pytest.raises(ScopeDeniedToolError) as denied:
        await mcp.call_tool(_IMAGE_TOOL, {
            "card_id": _CARD_ID, "image_ref": "a" * 64, "presentation": "image",
        })
    assert denied.value.required_scopes == (SCOPE_MEDICAL_CARDS_READ,)
    assert denied.value.error == "insufficient_scope"
    assert _FALLBACK in str(denied.value)
    assert not synthetic_card["calls"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("extension", "image_format", "mime"), [
    ("png", "PNG", "image/png"),
    ("jpeg", "JPEG", "image/jpeg"),
])
async def test_returns_exactly_one_validated_image_and_route(
    synthetic_card, file_transport, caplog, extension, image_format, mime,
):
    synthetic_card["description"] = f'<img src="{_SOURCE}/selected.{extension}">'
    body = _image_bytes(image_format)
    if image_format == "JPEG":
        metadata = b"fixture\xff\xd9"
        body = body[:2] + b"\xff\xef" + struct.pack(">H", len(metadata) + 2) + metadata + body[2:]
    file_transport.update(mime=mime, body=body)
    headers, runtime = _runtime(scopes=(SCOPE_MEDICAL_CARDS_READ,))
    with headers, runtime:
        selected, = await _attachments()
        result = await _open(selected["image_ref"])
    if [block.type for block in result.content] != ["text", "image"]:
        pytest.fail("The registered preview must return a text block and an image block.", pytrace=False)
    if result.structured_content is not None:
        pytest.fail("The registered preview must not place file data in a JSON result.", pytrace=False)
    text, image = result.content
    assert _FALLBACK in text.text
    assert image.mimeType == mime
    assert sha256(b64decode(image.data)).digest() == sha256(file_transport["body"]).digest()
    assert file_transport["requests"][0].url.path.endswith(f"/selected.{extension}")
    assert len(file_transport["requests"]) == 1
    assert synthetic_card["calls"] == [False, True]
    assert selected["url"] not in caplog.text
    assert image.data not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("change", [
    "different-connection", "foreign", "missing", "id", "denied", "unsupported", "array", "missing-card",
])
async def test_checks_current_card_and_origin_before_file_request(synthetic_card, file_transport, change):
    headers, runtime = _runtime(scopes=(SCOPE_MEDICAL_CARDS_READ,))
    with headers, runtime:
        selected, _ = await _attachments()

    if change == "different-connection":
        headers, runtime = _runtime(connection_id=22, scopes=(SCOPE_MEDICAL_CARDS_READ,))
    if change == "foreign":
        synthetic_card["description"] = synthetic_card["description"].replace(f"/{_DOMAIN}/", "/other-fixture/")
    if change == "missing":
        synthetic_card["description"] = synthetic_card["description"].replace("first.png", "new.png")
    if change == "id":
        synthetic_card["card_id"] = _CARD_ID + 1
    if change == "denied":
        synthetic_card["allowed"] = False
    if change == "unsupported":
        synthetic_card["description"] = f'<img src="{_SOURCE}/first.png?token=synthetic">'
    if change == "array":
        synthetic_card["response"] = {"success": True, "data": {"medicalCards": [
            {"id": _CARD_ID, "description": synthetic_card["description"]},
        ]}}
    if change == "missing-card":
        synthetic_card["response"] = {"success": True, "data": {
            "id": _CARD_ID, "description": synthetic_card["description"],
        }}
    with headers, runtime:
        result = await _open(selected["image_ref"])
    assert [block.type for block in result.content] == ["text"]
    assert _FALLBACK in result.content[0].text
    assert "Upstream detail" not in result.content[0].text
    assert file_transport["requests"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [
    "redirect", "forbidden", "mime", "encoding", "bytes", "corrupt", "pixels", "animated", "metadata", "timeout",
])
async def test_rejects_unsuitable_file_without_reflecting_input(
    synthetic_card, file_transport, monkeypatch, caplog, failure,
):
    if failure == "redirect":
        file_transport.update(status=302, headers={"Location": f"{_SOURCE}/other.png"})
    if failure == "forbidden":
        file_transport.update(status=403)
    if failure == "mime":
        file_transport.update(mime="application/pdf")
    if failure == "encoding":
        file_transport.update(headers={"Content-Encoding": "gzip"})
    if failure == "bytes":
        file_transport.update(body=b"x" * (MAX_IMAGE_BYTES + 1))
    if failure == "corrupt":
        file_transport.update(body=b"\x89PNG\r\n\x1a\ninvalid image marker")
    if failure == "pixels":
        file_transport.update(body=_image_bytes("PNG", (2049, 4)))
    if failure in {"animated", "metadata"}:
        body = file_transport["body"]
        extra = _png_chunk(b"acTL", struct.pack(">II", 2, 0)) if failure == "animated" else _png_chunk(
            b"zTXt", b"demo\x00\x00" + zlib.compress(b"synthetic text"),
        )
        file_transport.update(body=body[:33] + extra + body[33:])
    if failure == "timeout":
        monkeypatch.setattr(medical_card_image, "_FILE_TIMEOUT_SECONDS", 0.02)
        file_transport.update(delay=1)
    headers, runtime = _runtime(scopes=(SCOPE_MEDICAL_CARDS_READ,))
    with headers, runtime:
        selected, _ = await _attachments()
        result = await _open(selected["image_ref"])
    assert [block.type for block in result.content] == ["text"]
    assert _FALLBACK in result.content[0].text
    assert selected["url"] not in result.content[0].text
    assert selected["url"] not in caplog.text
    assert "invalid image marker" not in caplog.text
    assert len(file_transport["requests"]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", ["truncated-stream", "slow-body"])
async def test_file_failure_after_headers_keeps_fallback(
    synthetic_card, file_transport, monkeypatch, caplog, fault,
):
    observed = {"started": False, "closed": False}

    class InterruptedBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            observed["started"] = True
            yield file_transport["body"][:16]
            if fault == "truncated-stream":
                raise httpcore.RemoteProtocolError("synthetic transport detail")
            await asyncio.sleep(10)

        async def aclose(self):
            observed["closed"] = True

    file_transport.update(stream=InterruptedBody(), headers={"Content-Length": str(len(file_transport["body"]))})
    monkeypatch.setattr(medical_card_image, "_FILE_TIMEOUT_SECONDS", 0.1)
    headers, runtime = _runtime(scopes=(SCOPE_MEDICAL_CARDS_READ,))
    with headers, runtime:
        selected, _ = await _attachments()
        result = await asyncio.wait_for(_open(selected["image_ref"]), 2)
    assert observed == {"started": True, "closed": True}
    assert result.is_error and [block.type for block in result.content] == ["text"]
    assert _FALLBACK in result.content[0].text
    assert "synthetic transport detail" not in result.content[0].text
    assert "synthetic transport detail" not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", ["second-jpeg", "adler-missing", "adler-invalid", "extra-row"])
async def test_rejects_file_that_decodes_only_partially(synthetic_card, file_transport, fault):
    if fault == "second-jpeg":
        synthetic_card["description"] = f'<img src="{_SOURCE}/selected.jpeg">'
        body = _image_bytes("JPEG")
        file_transport.update(mime="image/jpeg", body=body + body)
    else:
        body = file_transport["body"]
        length, = struct.unpack_from(">I", body, 33)
        compressed = body[41:41 + length]
        if fault == "adler-missing":
            compressed = compressed[:-4]
        elif fault == "adler-invalid":
            compressed = compressed[:-1] + bytes([compressed[-1] ^ 1])
        else:
            rows = zlib.decompress(compressed)
            compressed = zlib.compress(rows + rows[:25])
        file_transport.update(body=body[:33] + _png_chunk(b"IDAT", compressed) + body[-12:])

    headers, runtime = _runtime(scopes=(SCOPE_MEDICAL_CARDS_READ,))
    with headers, runtime:
        selected, *_ = await _attachments()
        result = await _open(selected["image_ref"])
    if not result.is_error or [block.type for block in result.content] != ["text"]:
        pytest.fail("A file that cannot be fully validated was emitted as an image.", pytrace=False)
    assert _FALLBACK in result.content[0].text


@pytest.mark.asyncio
async def test_decoder_deadline_reaps_the_worker(synthetic_card, file_transport, monkeypatch, tmp_path):
    worker = tmp_path / "blocked_decoder.py"
    worker.write_text("import sys\nsys.stdin.buffer.read()\nwhile True:\n    pass\n")
    monkeypatch.setattr(medical_card_image, "_DECODER_SCRIPT", worker, raising=False)
    monkeypatch.setattr(medical_card_image, "_DECODE_TIMEOUT_SECONDS", 0.2)
    processes = []
    spawn = asyncio.create_subprocess_exec

    async def observe_spawn(*args, **kwargs):
        process = await spawn(*args, **kwargs)
        processes.append(process)
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", observe_spawn)
    headers, runtime = _runtime(scopes=(SCOPE_MEDICAL_CARDS_READ,))
    with headers, runtime:
        selected, _ = await _attachments()
        result = await asyncio.wait_for(_open(selected["image_ref"]), 3)
    assert len(processes) == 1 and processes[0].returncode is not None
    if not result.is_error or [block.type for block in result.content] != ["text"]:
        pytest.fail("The timed-out decoder must produce a text-only error.", pytrace=False)
    assert _FALLBACK in result.content[0].text


@pytest.mark.asyncio
async def test_bearer_expiry_notice_keeps_exactly_two_preview_blocks(synthetic_card, file_transport, monkeypatch):
    async def claim(_account_id, _token_id, *, prepare):
        return prepare(1)

    monkeypatch.setattr(token_expiry_notice, "claim_expiry_notice", claim)
    headers, runtime = _runtime(scopes=(SCOPE_MEDICAL_CARDS_READ,))
    with headers, runtime:
        selected, _ = await _attachments()
    headers, runtime = _runtime(scopes=(SCOPE_MEDICAL_CARDS_READ,), bearer_token_id=1)
    with headers, runtime:
        result = await _open(selected["image_ref"])
    if [block.type for block in result.content] != ["text", "image"]:
        pytest.fail("Bearer expiry changed the preview content block sequence.", pytrace=False)
    assert _FALLBACK in result.content[0].text
    assert token_expiry_notice.expiry_notice_text(1) in result.content[0].text
