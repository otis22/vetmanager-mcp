"""Agent feedback tools."""

import logging

from filters import OptionalJsonList
from fastmcp import FastMCP
from fastmcp.exceptions import ValidationError as FastMCPValidationError
from fastmcp.server.middleware import Middleware
from pydantic import ValidationError as PydanticValidationError

from agent_feedback_service import create_feedback_report, read_owned_feedback
from exceptions import ToolInputError
from request_context import get_current_request_context
from runtime_auth import get_current_runtime_credentials
from validators import PositiveReferenceIdParam


_FIELD_EXAMPLES = {
    "category": 'category="bug"',
    "severity": 'severity="medium"',
    "summary": 'summary="Short safe summary"',
    "details": 'details="Safe description without personal data"',
    "http_status": "http_status=422 or omit it",
    "params_shape": 'params_shape=["date_from"] or omit it',
}
_FALLBACK = "Check report_problem inputSchema in tools/list and retry."


_PRIVATE_VALIDATION_TOOLS = {"report_problem", "create_task", "get_tasks", "get_task_by_id"}


class _PrivateValidationLogFilter(logging.Filter):
    """Remove argument values from FastMCP warnings for tools with private inputs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if (record.name == "fastmcp.server.server"
                and record.msg == "Invalid arguments for tool %r: %s"
                and isinstance(record.args, tuple) and record.args
                and record.args[0] in _PRIVATE_VALIDATION_TOOLS):
            record.msg = "Invalid arguments for tool %r (input omitted)"
            record.args = (record.args[0],)
            record.exc_info = None
            record.exc_text = None
        return True


_VALIDATION_LOG_FILTER = _PrivateValidationLogFilter()


def _install_validation_log_filter() -> None:
    logger = logging.getLogger("fastmcp.server.server")
    if _VALIDATION_LOG_FILTER not in logger.filters:
        logger.addFilter(_VALIDATION_LOG_FILTER)


def _validation_guidance(exc: FastMCPValidationError) -> str:
    cause = exc.__cause__
    if not isinstance(cause, PydanticValidationError):
        return _FALLBACK
    try:
        errors = cause.errors(include_url=False, include_input=False)
    except Exception:
        return _FALLBACK
    if not errors:
        return _FALLBACK
    error = errors[0]
    if not isinstance(error, dict):
        return _FALLBACK
    loc = error.get("loc")
    field = loc[0] if isinstance(loc, (tuple, list)) and loc else None
    kind = error.get("type")
    if not isinstance(field, str) or field not in _FIELD_EXAMPLES or not isinstance(kind, str):
        return _FALLBACK
    if kind == "missing_argument" and field not in {"category", "severity", "summary", "details"}:
        return _FALLBACK
    return f"Invalid report_problem argument '{field}'. Retry with {_FIELD_EXAMPLES[field]}."


class FeedbackValidationMiddleware(Middleware):
    def __init__(self) -> None:
        _install_validation_log_filter()

    async def on_call_tool(self, context, call_next):
        name = context.message.name
        if name not in _PRIVATE_VALIDATION_TOOLS:
            return await call_next(context)
        try:
            return await call_next(context)
        except FastMCPValidationError as exc:
            guidance = (_validation_guidance(exc) if name == "report_problem"
                        else f"Check {name} inputSchema in tools/list and retry.")
            raise ToolInputError(guidance) from None


def register(mcp: FastMCP) -> None:
    @mcp.tool
    async def get_my_feedback(feedback_id: PositiveReferenceIdParam, include_history: bool = False) -> dict:
        """Read the status and reply for feedback from this authenticated account.

        Use the feedback_id returned by report_problem. The same account can
        see its submitted reports in the dashboard. No need to retry the
        original request to check for a reply. Pass include_history=true to
        read the reply history in newest-first order.
        Domain synonyms: обратная связь, обращение, ответ поддержки, feedback.
        """
        credentials = get_current_runtime_credentials()
        if credentials is None or credentials.account_id is None:
            return {"found": False}
        result = await read_owned_feedback(credentials.account_id, feedback_id, include_history=include_history)
        if result is None:
            return {"found": False}
        if include_history:
            history = result.pop("reply_history")
            return {"found": True, "feedback": result, "reply_history": history}
        return {"found": True, "feedback": result}

    @mcp.tool
    async def report_problem(
        category: str,
        severity: str,
        summary: str,
        details: str,
        related_tool: str = "",
        related_call_id: str = "",
        http_status: int | None = None,
        error_code: str = "",
        error_excerpt: str = "",
        params_shape: OptionalJsonList[str] = None,
        suggested_fix: str = "",
        reproduce: str = "",
        source: str = "model",
    ) -> dict:
        """Report a suspected Vetmanager MCP problem for developer triage.

        Source values: source="model" for a problem detected by the agent (default);
        source="human" for a complaint from a person.

        Call report_problem when a tool error is unclear or even when the tool call succeeded
        but the result does not let you answer the user well:
        empty result but relevant records were expected; response is missing fields needed to answer;
        tool description/docs promised or implied a capability that the result does not provide;
        missing tool, parameter, filter, sort, pagination, or date semantics blocks a reasonable request;
        workaround was necessary because no direct tool or parameter exists;
        successful response is suspicious, inconsistent, or not enough to answer.
        Do not call report_problem for legitimately empty results, expected
        pagination endings, correct rejections of invalid user input, or normal
        multi-step composition.

        If a person says the answer is wrong, unsuitable, asks to complain, or asks to
        pass feedback to developers, call this tool with source="human" and a short
        safe paraphrase of the complaint. Do not paste raw tool response bodies, raw record IDs, user's verbatim message,
        or full error payloads. Do not include bearer tokens, API keys,
        passwords, raw client or patient data, or raw Vetmanager payloads. Use
        params_shape for safe parameter names only, never parameter values.
        Describe the shape of the problem, not the data: write "client <client> lookup returns 500"
        instead of naming the client by surname. Keep the pet's nickname and a person's first
        name as they are - they identify nobody and are what makes the report reproducible:
        write "pet Rex is not found by alias search". Use placeholders <client>, <owner>,
        <phone>, and <address>.
        """
        credentials = get_current_runtime_credentials()
        if credentials is None:
            raise RuntimeError("Runtime credentials were not initialized.")
        context = get_current_request_context()
        return await create_feedback_report(
            credentials=credentials,
            category=category,
            severity=severity,
            summary=summary,
            details=details,
            related_tool=related_tool or None,
            related_call_id=related_call_id or None,
            request_id=context.get("request_id"),
            http_status=http_status,
            error_code=error_code or None,
            error_excerpt=error_excerpt or None,
            params_shape=params_shape,
            suggested_fix=suggested_fix or None,
            reproduce=reproduce or None,
            source=source,
        )
