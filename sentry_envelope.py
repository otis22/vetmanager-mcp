"""Allowlisted wire payloads for the MCP Sentry transport."""

from __future__ import annotations

import re
from typing import Any

from sentry_sdk.envelope import Envelope

from tool_access_registry import TOOL_REQUIRED_SCOPES


_EVENT_ID = re.compile(r"[0-9a-f]{32}")
_RELEASE = re.compile(r"vetmanager-mcp@(?:[0-9a-f]{7,40}|[0-9]+(?:\.[0-9]+){1,3}|unknown)")
_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]{8,15}(?:Z|\+00:00)")
_CODE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.<>]{0,191}")
_STATUS = re.compile(r"[1-5][0-9]{2}")
_ENVIRONMENTS = {"production", "drcloudy", "staging", "test", "development", "ru", "eu"}
_LEVELS = {"fatal", "error", "warning", "info", "debug"}
_MECHANISMS = {"generic", "logging", "excepthook", "mcp", "asgi", "starlette", "threading"}
_TRACE_OPS = {"http.server", "http.client", "mcp.tool", "mcp.server"}
_REPORT_SIGNAL = "report_ai_observation_failed"
_REPORT_OPERATIONS = frozenset("""
    confirm_lifecycle create_guidance_issued create_lifecycle create_outcome_code create_queue
    create_recreated_match empty_preview_cleanup empty_preview_issued empty_preview_outcome
    export_abandoned export_abandoned_duration export_complete export_download_error
    export_download_refused export_download_success export_duration export_file_error_code
    export_not_ready export_poll export_poll_mark export_start export_start_barrier export_start_error
    export_start_error_code export_wait_age export_wait_limit funnel_create funnel_delivery
    funnel_preview funnel_save funnel_status get_guidance_issued guidance_recreated job_created_error
    job_created_success lifecycle_outcome_code lifecycle_stage_duration lifecycle_terminal
    lifecycle_terminal_refresh lifecycle_transition rating_reminder_issued reject_lifecycle
    reject_pending_mark reject_pending_read save_attempt save_lifecycle shared_lifecycle
    shared_queue_observe shared_stage_age status_lifecycle status_queue status_queue_diagnostics
    upstream_call_metric upstream_error_callback upstream_error_code
""".split())


def _match(value: Any, pattern: re.Pattern[str]) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [entry for entry in value if isinstance(entry, dict)] if isinstance(value, list) else []


def _frame(frame: dict[str, Any]) -> dict[str, Any]:
    safe = {key: frame[key] for key in ("module", "function")
            if _match(frame.get(key), _CODE_NAME) or frame.get(key) in ("<module>", "<lambda>")}
    if type(frame.get("lineno")) is int:
        safe["lineno"] = frame["lineno"]
    if type(frame.get("in_app")) is bool:
        safe["in_app"] = frame["in_app"]
    return safe


def _exception(entry: dict[str, Any]) -> dict[str, Any]:
    safe = {key: entry[key] for key in ("type", "module") if _match(entry.get(key), _CODE_NAME)}
    safe["value"] = "[Filtered]"
    frames = _dicts(_dict(entry.get("stacktrace")).get("frames"))
    if frames:
        safe["stacktrace"] = {"frames": [_frame(frame) for frame in frames]}
    mechanism = _dict(entry.get("mechanism"))
    kind = mechanism.get("type")
    if isinstance(kind, str) and kind in _MECHANISMS:
        safe["mechanism"] = {"type": kind}
        if type(mechanism.get("handled")) is bool:
            safe["mechanism"]["handled"] = mechanism["handled"]
    return safe


def _error_fields(payload: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    exceptions = _dicts(_dict(payload.get("exception")).get("values"))
    if exceptions:
        result["exception"] = {"values": [_exception(entry) for entry in exceptions]}
    incoming = _dict(payload.get("tags"))
    tags: dict[str, str] = {}
    if incoming.get("handled_connection_failure") == "true":
        tags["handled_connection_failure"] = "true"
    if incoming.get("mcp_tool_failure_capture") == "manual":
        tags["mcp_tool_failure_capture"] = "manual"
        tool = incoming.get("tool")
        if isinstance(tool, str) and tool in TOOL_REQUIRED_SCOPES:
            tags["tool"] = result["transaction"] = tool
        if _match(incoming.get("upstream_status"), _STATUS):
            tags["upstream_status"] = incoming["upstream_status"]
    if incoming.get("report_ai_observation_failure") == "true":
        result["message"] = _REPORT_SIGNAL
        tags["report_ai_observation_failure"] = "true"
        operation = incoming.get("operation")
        if isinstance(operation, str) and operation in _REPORT_OPERATIONS:
            tags["operation"] = operation
        if _match(incoming.get("exc_type"), _CODE_NAME):
            tags["exc_type"] = incoming["exc_type"]
    if tags:
        result["tags"] = tags
    if not exceptions and "message" not in result:
        result["message"] = "MCP runtime error"
    return result


def _transaction_fields(payload: dict[str, Any], event_id: str) -> dict[str, Any]:
    trace = _dict(_dict(payload.get("contexts")).get("trace"))
    op = trace.get("op")
    return {
        "type": "transaction",
        "transaction": "MCP request",
        "start_timestamp": payload["start_timestamp"],
        "contexts": {"trace": {
            "trace_id": event_id,
            "span_id": event_id[:16],
            "op": op if isinstance(op, str) and op in _TRACE_OPS else "mcp",
        }},
    }


def protect_envelope(envelope: Envelope, options: dict[str, Any]) -> Envelope:
    """Build fresh protocol items before the SDK serializes the HTTP body."""
    event_id = envelope.headers.get("event_id")
    sent_at = envelope.headers.get("sent_at")
    headers = {"event_id": event_id} if _match(event_id, _EVENT_ID) else {}
    if _match(sent_at, _TIMESTAMP):
        headers["sent_at"] = sent_at
    outgoing = Envelope(headers=headers)
    environment = options.get("environment")
    release = options.get("release")
    for item in envelope.items:
        kind = item.type
        payload = item.get_event() if kind == "event" else item.get_transaction_event()
        if not isinstance(payload, dict):
            continue
        safe: dict[str, Any] = {"platform": "python"}
        if "event_id" in headers:
            safe["event_id"] = event_id
        if isinstance(environment, str) and environment in _ENVIRONMENTS:
            safe["environment"] = environment
        if _match(release, _RELEASE):
            safe["release"] = release
        if _match(payload.get("timestamp"), _TIMESTAMP):
            safe["timestamp"] = payload["timestamp"]
        level = payload.get("level")
        if isinstance(level, str) and level in _LEVELS:
            safe["level"] = level
        if kind == "event":
            outgoing.add_event(safe | _error_fields(payload))
        elif "event_id" in headers and "timestamp" in safe and _match(payload.get("start_timestamp"), _TIMESTAMP):
            outgoing.add_transaction(safe | _transaction_fields(payload, event_id))
    return outgoing
