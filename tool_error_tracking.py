"""Semantic, privacy-safe Sentry capture at the FastMCP tool boundary."""

from __future__ import annotations

from fastmcp.exceptions import FastMCPError, ValidationError
from fastmcp.server.middleware import Middleware, MiddlewareContext
from fastmcp.tools.tool import ToolResult
from mcp.types import CallToolRequestParams, TextContent
from pydantic import ValidationError as PydanticValidationError

from error_tracking import capture_tool_failure, mark_tool_error_as_handled
from exceptions import ToolInputError
from filters import FilterPropertyValidationError, SortPropertyValidationError
from runtime_auth import get_current_runtime_credentials
from first_session import observe_first_action
from observability_logging import RUNTIME_LOGGER
from service_metrics import record_token_expiry_notice_issued, record_token_expiry_notice_skipped
import token_expiry_notice


async def _add_expiry_notice(
    result: ToolResult, account_id: int, bearer_token_id: int, *, inline_preview: bool = False,
) -> ToolResult:
    prepared_days: int | None = None

    def prepare(days: int) -> ToolResult:
        nonlocal prepared_days
        notice = token_expiry_notice.expiry_notice_text(days)
        if inline_preview and [block.type for block in result.content] == ["text", "image"]:
            text, image = result.content
            content = [text.model_copy(update={"text": f"{text.text}\n\n{notice}"}), image]
        else:
            content = [*result.content, TextContent(type="text", text=notice)]
        candidate = ToolResult(
            content=content,
            structured_content=result.structured_content,
            meta=result.meta,
            is_error=result.is_error,
        )
        candidate.to_mcp_result()
        prepared_days = days
        return candidate

    prepared = await token_expiry_notice.claim_expiry_notice(
        account_id, bearer_token_id, prepare=prepare,
    )
    if prepared is not None:
        if prepared_days is not None:
            try:
                record_token_expiry_notice_issued(prepared_days)
            except Exception:
                pass
        return prepared
    try:
        record_token_expiry_notice_skipped(token_expiry_notice.get_claim_skip() or "ineligible")
    except Exception:
        pass
    return result


def _exception_chain_contains(
    exc: BaseException,
    expected_type: type[BaseException] | tuple[type[BaseException], ...],
) -> bool:
    seen: set[int] = set()
    while id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, expected_type):
            return True
        next_exc = exc.__cause__
        if not isinstance(next_exc, BaseException):
            return False
        exc = next_exc
    return False


class ToolErrorTrackingMiddleware(Middleware):
    """Capture one semantic event after OAuth has placed credentials in context."""

    async def on_call_tool(self, context: MiddlewareContext[CallToolRequestParams], call_next):
        notice_slot = token_expiry_notice.open_notice_subject()
        try:
            result = await call_next(context)
            structured = getattr(result, "structured_content", None)
            failed_payload = isinstance(structured, dict) and structured.get("success") is False
            if (context.message.name not in {"report_problem", "get_report_ai_prompt_helper"}
                    and not getattr(result, "is_error", True) and not failed_payload):
                credentials = get_current_runtime_credentials()
                await observe_first_action(getattr(credentials, "account_id", None), "first_tool_success_at")
            if not getattr(result, "is_error", True) and not failed_payload:
                subject = token_expiry_notice.get_notice_subject()
                if subject is not None:
                    try:
                        if context.message.name == "open_medical_card_image":
                            result = await _add_expiry_notice(result, *subject, inline_preview=True)
                        else:
                            result = await _add_expiry_notice(result, *subject)
                    except Exception as exc:
                        try:
                            record_token_expiry_notice_skipped(
                                "deadline" if isinstance(exc, TimeoutError) else "unavailable"
                            )
                        except Exception:
                            pass
                        try:
                            RUNTIME_LOGGER.warning(
                                "Expiry notice unavailable; returning original tool result.",
                                extra={"event_name": "expiry_notice_failed", "error_class": exc.__class__.__name__},
                            )
                        except Exception:
                            pass
                else:
                    try:
                        record_token_expiry_notice_skipped("no_subject")
                    except Exception:
                        pass
            return result
        except ValidationError as exc:
            if isinstance(exc.__cause__, PydanticValidationError):
                mark_tool_error_as_handled(exc)
            raise
        except FastMCPError as exc:
            mark_tool_error_as_handled(exc)
            if isinstance(exc, ToolInputError):
                raise
            if not _exception_chain_contains(
                exc, (FilterPropertyValidationError, SortPropertyValidationError)
            ):
                try:
                    credentials = get_current_runtime_credentials()
                except Exception:
                    credentials = None
                capture_tool_failure(
                    exc,
                    tool_name=context.message.name,
                    account_id=getattr(credentials, "account_id", None),
                )
            raise
        finally:
            token_expiry_notice.reset_notice_subject(notice_slot)
