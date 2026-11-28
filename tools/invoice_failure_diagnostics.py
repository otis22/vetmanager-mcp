"""Bounded, value-free failure diagnostics for get_invoices only."""

import json
from secrets import token_hex

import httpx
from fastmcp.server.middleware import Middleware
from pydantic import ValidationError

from exceptions import (
    AuthError, HostResolutionError, RateLimitError, ToolInputError, VetmanagerError,
    VetmanagerTimeoutError, VetmanagerTlsError, VetmanagerUpstreamUnavailable,
)
from filters import (
    FILTER_FIELDS_BY_ENTITY, FilterPropertyValidationError,
    SortPropertyValidationError,
)
from observability_logging import RUNTIME_LOGGER
from request_context import get_current_request_context


_WORKER_ID = token_hex(8)
_ARGUMENTS = frozenset({
    "limit", "offset", "client_id", "pet_id", "payment_status", "status",
    "date_from", "date_to", "invoice_date_from", "invoice_date_to",
    "paid_amount_min", "paid_amount_max", "amount_min", "amount_max",
    "sort", "filter", "fields", "compact", "include", "mask_contacts",
})
_ALLOWED_PROPERTIES = FILTER_FIELDS_BY_ENTITY["invoice"]
_TYPES = {str: "string", int: "integer", float: "number", bool: "boolean",
          list: "array", dict: "object", type(None): "null"}


def _argument_shape(arguments: object) -> dict | str:
    if not isinstance(arguments, dict) or set(arguments) - _ARGUMENTS:
        return "unknown"
    result = {}
    for name in sorted(_ARGUMENTS):
        present = name in arguments
        value = arguments.get(name)
        shape = {"present": present, "type": _TYPES.get(type(value), "unknown") if present else "absent"}
        if present and name in {"sort", "filter"}:
            if type(value) is list and len(value) <= 20:
                shape["count"] = len(value)
                shape["properties"] = [
                    item["property"] if type(item) is dict
                    and type(item.get("property")) is str
                    and item["property"] in _ALLOWED_PROPERTIES else "unknown"
                    for item in value
                ]
            else:
                shape["count"] = "unknown"
                shape["properties"] = "unknown"
        result[name] = shape
    return result


def _failure(exc: Exception) -> tuple[str, str, int | None]:
    queue = [exc]
    seen = set()
    for _ in range(8):
        if not queue:
            break
        current = queue.pop(0)
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, (ValidationError, ToolInputError,
                                FilterPropertyValidationError, SortPropertyValidationError)):
            return "input", "input_validation", None
        if isinstance(current, (VetmanagerTimeoutError, httpx.TimeoutException)):
            return "transport", "timeout", None
        if isinstance(current, (HostResolutionError, VetmanagerTlsError, httpx.RequestError)):
            return "transport", "connect", None
        if isinstance(current, (AuthError, RateLimitError, VetmanagerUpstreamUnavailable)):
            return "unknown", "unknown", None
        if isinstance(current, VetmanagerError):
            status = current.status_code
            if type(status) is int and 100 <= status <= 599:
                return "upstream", "http_status", status
        if isinstance(current, json.JSONDecodeError):
            return "upstream", "response_shape", None
        for linked in (current.__cause__, current.__context__):
            if isinstance(linked, Exception) and id(linked) not in seen:
                queue.append(linked)
    return "unknown", "unknown", None


def _record(arguments: object, failure: tuple[str, str, int | None]) -> None:
    context = get_current_request_context()
    RUNTIME_LOGGER.warning("get_invoices failure", extra={
        "event_name": "get_invoices_failure", "tool_name": "get_invoices",
        "request_id": context.get("request_id"),
        "correlation_id": context.get("correlation_id"),
        "worker_id": _WORKER_ID,
        "failure_source": failure[0], "error_class": failure[1],
        "status_code": failure[2], "argument_shape": _argument_shape(arguments),
    })


class InvoiceFailureDiagnosticsMiddleware(Middleware):
    async def on_call_tool(self, context, call_next):
        if context.message.name != "get_invoices":
            return await call_next(context)
        arguments = context.message.arguments
        try:
            result = await call_next(context)
        except Exception as exc:
            _record(arguments, _failure(exc))
            raise
        structured = getattr(result, "structured_content", None)
        failed_payload = isinstance(structured, dict) and structured.get("success") is False
        if getattr(result, "is_error", False) or failed_payload:
            _record(arguments, ("unknown", "unknown", None))
        return result
