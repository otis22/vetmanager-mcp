import asyncio
import hashlib
import json
import os
import signal
from contextlib import asynccontextmanager, suppress

import uvicorn

from fastmcp import FastMCP
from fastmcp.prompts import Prompt
from mcp.types import ListToolsRequest, ListToolsResult

from agent_feedback_service import validate_feedback_runtime_config
from error_tracking import configure_error_tracking
from oauth_metadata import get_mcp_path
from host_resolver import reset_billing_resolver
from observability_logging import RUNTIME_LOGGER
from rate_limit_backend import shutdown_rate_limit_backend
from report_ai_rating_service import purge_expired_jobs
from report_export_origin import validate_allowed_origins_config
from storage import bootstrap_storage_schema, get_database_url, initialize_storage, shutdown_storage
from shutdown_state import begin_draining, in_flight_writes, is_draining, request_drain_from_signal, reset_draining, wait_for_writes
from custom_clinic_hosts import log_custom_clinic_hosts
from structured_logging import configure_logging
from tool_oauth_security import OAuthChallengeMiddleware, apply_tool_oauth_security_metadata
from tool_scope_security import ToolVisibilityMiddleware
from tool_error_tracking import ToolErrorTrackingMiddleware
from tools.feedback import FeedbackValidationMiddleware
from prompt_metrics import PromptMetricsMiddleware
from tool_descriptions import enhance_tool_descriptions, enhance_raw_clause_descriptions
from identifier_aliases import IdentifierAliasMiddleware, public_text
from tools.invoice_failure_diagnostics import InvoiceFailureDiagnosticsMiddleware
from placeholder_resolution_guidance import AGENT_RESOLUTION_GUIDANCE
from vetmanager_client import reset_breakers, reset_shared_http_client
from web import register_web_routes
from request_context import RequestContextHeaderMiddleware
from mcp_transport_observation import MCPTransportObservationMiddleware
from mcp_bearer_transport import MCPBearerTransportMiddleware
from request_cache import REQUEST_CACHE, _slot_identity
import shared_metric_counters
from service_metrics import record_report_ai_rating_purge
from write_admission import ExecutionAdmissionMiddleware, WriteAdmissionMiddleware

SHUTDOWN_STEP_TIMEOUT_SECONDS = 3
STREAMABLE_HTTP_DRAIN_ENABLED_ENV = "STREAMABLE_HTTP_DRAIN_ENABLED"


def _log_startup_aborted(exc: Exception, *, step: str) -> None:
    RUNTIME_LOGGER.critical(
        "Startup aborted during %s: %s",
        step,
        exc,
        extra={"event_name": "startup_aborted", "step": step},
    )


def _run_startup_step(step: str, func):
    try:
        return func()
    except Exception as exc:
        _log_startup_aborted(exc, step=step)
        raise


def _load_runtime_config() -> tuple[str, str, int, str]:
    return (
        os.environ.get("MCP_TRANSPORT", "streamable-http"),
        os.environ.get("MCP_HOST", "0.0.0.0"),
        int(os.environ.get("PORT", "8000")),
        get_mcp_path(),
    )


async def _close_step(name, operation) -> None:
    try:
        await asyncio.wait_for(operation(), timeout=SHUTDOWN_STEP_TIMEOUT_SECONDS)
    except Exception:
        RUNTIME_LOGGER.warning("Graceful shutdown error", extra={"event_name": "shutdown_error", "step": name}, exc_info=True)


async def _graceful_shutdown() -> None:
    await _close_step("shutdown_storage", shutdown_storage)
    await _close_step("reset_shared_http_client", reset_shared_http_client)
    await _close_step("reset_breakers", reset_breakers)
    await _close_step("reset_billing_resolver", reset_billing_resolver)
    await _close_step("shutdown_rate_limit_backend", shutdown_rate_limit_backend)


@asynccontextmanager
async def _runtime_lifespan(_server):
    reset_draining()
    loop_type = type(asyncio.get_running_loop())
    RUNTIME_LOGGER.info(
        "HTTP event loop selected",
        extra={"event_name": "http_event_loop_selected", "loop_module": loop_type.__module__, "loop_class": loop_type.__name__},
    )
    cache_gauge_task = None
    rating_cleanup_task = None
    try:
        validate_allowed_origins_config()
        await shared_metric_counters.verify_shared_metrics_startup()
        await initialize_storage()
        if get_database_url().startswith("sqlite"):
            await bootstrap_storage_schema()
        rating_cleanup_task = asyncio.create_task(_report_ai_rating_cleanup_loop())
        if os.environ.get("REDIS_URL", "").strip():
            await REQUEST_CACHE.refresh_shared_gauge()
            cache_gauge_task = asyncio.create_task(_cache_gauge_heartbeat())
        yield
    finally:
        if rating_cleanup_task is not None:
            rating_cleanup_task.cancel()
            with suppress(asyncio.CancelledError):
                await rating_cleanup_task
        if cache_gauge_task is not None:
            cache_gauge_task.cancel()
            with suppress(asyncio.CancelledError):
                await cache_gauge_task
            if not await shared_metric_counters.wait_pending(timeout_seconds=20):
                cancelled = shared_metric_counters.cancel_pending()
                RUNTIME_LOGGER.warning("Shared metric shutdown drain timed out", extra={
                    "event_name": "shared_metric_shutdown_timeout", "cancelled": cancelled,
                })
            try:
                backend = shared_metric_counters.get_backend()
                if backend is not None:
                    await asyncio.wait_for(asyncio.to_thread(
                        backend.clear_cache_entries, _slot_identity()), timeout=2)
            except Exception:
                RUNTIME_LOGGER.warning("Shared cache gauge cleanup failed", extra={
                    "event_name": "shared_cache_gauge_cleanup_failed",
                })
        await _graceful_shutdown()


async def _cache_gauge_heartbeat() -> None:
    while True:
        await asyncio.sleep(10)
        await REQUEST_CACHE.refresh_shared_gauge()


async def _report_ai_rating_cleanup_loop() -> None:
    """Purge old local prompts daily, including those of idle accounts."""
    while True:
        try:
            deleted = await purge_expired_jobs()
            record_report_ai_rating_purge(outcome="success")
            RUNTIME_LOGGER.info("report_ai_rating_purge", extra={
                "event_name": "report_ai_rating_purge", "deleted": deleted,
            })
        except Exception as exc:
            record_report_ai_rating_purge(outcome="error")
            RUNTIME_LOGGER.warning("report_ai_rating_purge_failed", extra={
                "event_name": "report_ai_rating_purge_failed",
                "error_class": type(exc).__name__,
            })
        await asyncio.sleep(24 * 60 * 60)


def _streamable_http_drain_enabled() -> bool:
    return os.environ.get(STREAMABLE_HTTP_DRAIN_ENABLED_ENV, "true").lower() not in {"0", "false", "no"}


def _get_streamable_session_manager(app, *, path: str, report_missing: bool = False):
    """Return the FastMCP streamable-session manager owned by this HTTP app.

    Direct lookup is diagnostic and intentionally quiet before lifespan starts.
    The shutdown runtime path opts into an ERROR when drain support is missing.
    """
    route = next((route for route in app.routes if getattr(route, "path", None) == path), None)
    endpoints = [getattr(route, "endpoint", None)]
    manager = None
    seen = set()
    for _ in range(12):
        if not endpoints:
            break
        endpoint = endpoints.pop()
        if endpoint is None or id(endpoint) in seen:
            continue
        seen.add(id(endpoint))
        manager = getattr(endpoint, "session_manager", None)
        if manager is not None:
            break
        endpoints.extend(
            value
            for value in vars(endpoint).values() if value is not endpoint
        ) if hasattr(endpoint, "__dict__") else None
        endpoints.extend(getattr(endpoint, attribute, None) for attribute in ("app", "endpoint", "__wrapped__", "func"))
    if manager is None and report_missing:
        RUNTIME_LOGGER.error(
            "Streamable HTTP drain is unavailable",
            extra={"event_name": "streamable_http_drain_unsupported"},
        )
    return manager


def _close_standalone_sse_streams(session_manager) -> int:
    """Close held GET SSE streams without terminating their MCP transports."""
    if session_manager is None or not _streamable_http_drain_enabled():
        return 0
    sessions = getattr(session_manager, "_server_instances", None)
    if not isinstance(sessions, dict):
        RUNTIME_LOGGER.error(
            "Streamable HTTP drain is unavailable",
            extra={"event_name": "streamable_http_drain_unsupported"},
        )
        return 0

    session_count = 0
    for transport in tuple(sessions.values()):
        close_stream = getattr(transport, "close_standalone_sse_stream", None)
        if not callable(close_stream):
            RUNTIME_LOGGER.error(
                "Streamable HTTP drain is unavailable",
                extra={"event_name": "streamable_http_drain_unsupported"},
            )
            continue
        try:
            close_stream()
            session_count += 1
        except Exception:
            RUNTIME_LOGGER.warning(
                "Streamable HTTP session drain error",
                extra={"event_name": "streamable_http_drain_error"},
                exc_info=True,
            )
    RUNTIME_LOGGER.info(
        "Streamable HTTP session drain finished",
        extra={"event_name": "streamable_http_drain_finished", "session_count": session_count},
    )
    return session_count


def _close_sse_for_rollout(session_manager) -> bool:
    """Allow an operator to close SSE only after the write fence is empty."""
    if not is_draining() or in_flight_writes() != 0:
        return False
    _close_standalone_sse_streams(session_manager)
    return True


class _DrainingUvicornServer(uvicorn.Server):
    def __init__(self, config, *, session_manager=None, streamable_http_app=None, path: str | None = None) -> None:
        super().__init__(config)
        self._streamable_session_manager = session_manager
        self._streamable_http_app = streamable_http_app
        self._streamable_http_path = path

    def handle_exit(self, sig, frame) -> None:
        begin_draining()
        RUNTIME_LOGGER.info("Shutdown drain started", extra={"event_name": "shutdown_drain_started", "signal": sig})
        super().handle_exit(sig, frame)

    async def shutdown(self, sockets=None) -> None:
        if not await asyncio.to_thread(wait_for_writes, 20):
            RUNTIME_LOGGER.error(
                "Write drain timed out",
                extra={"event_name": "write_drain_timeout", "in_flight_writes": in_flight_writes()},
            )
        session_manager = self._streamable_session_manager
        if (
            _streamable_http_drain_enabled()
            and self._streamable_http_app is not None
            and self._streamable_http_path is not None
        ):
            try:
                session_manager = _get_streamable_session_manager(
                    self._streamable_http_app,
                    path=self._streamable_http_path,
                    report_missing=True,
                )
            except Exception:
                RUNTIME_LOGGER.error(
                    "Streamable HTTP drain is unavailable",
                    extra={"event_name": "streamable_http_drain_unsupported"},
                    exc_info=True,
                )
        _close_standalone_sse_streams(session_manager)
        await asyncio.sleep(0)
        await super().shutdown(sockets=sockets)


def _run_http_server(*, transport: str, host: str, port: int, path: str,
                     stateless_http: bool | None = None) -> None:
    """Run the FastMCP HTTP app while preserving FastMCP's Uvicorn defaults."""
    app = _create_http_app(transport=transport, path=path, stateless_http=stateless_http)
    streamable = transport in {"http", "streamable-http"}
    # Этап 289.4: ответы /mcp должны нести идентификатор запроса — иначе
    # клиенту (и нашему смоуку) нечем связать свой отказ с нашим журналом.
    served_app = RequestContextHeaderMiddleware(
        MCPTransportObservationMiddleware(
            MCPBearerTransportMiddleware(WriteAdmissionMiddleware(app), path=path),
            path=path))
    if hasattr(signal, "SIGUSR1"):
        signal.signal(signal.SIGUSR1, lambda _sig, _frame: request_drain_from_signal())
    if streamable and hasattr(signal, "SIGUSR2"):
        def _close_sse_signal(_sig, _frame) -> None:
            manager = _get_streamable_session_manager(app, path=path, report_missing=True)
            if not _close_sse_for_rollout(manager):
                RUNTIME_LOGGER.warning(
                    "SSE close refused before write drain",
                    extra={"event_name": "streamable_http_drain_refused",
                           "in_flight_writes": in_flight_writes()},
                )
        signal.signal(signal.SIGUSR2, _close_sse_signal)
    config = uvicorn.Config(
        served_app,
        host=host,
        port=port,
        lifespan="on",
        timeout_graceful_shutdown=20,
        ws="websockets-sansio",
        log_level=os.environ.get("FASTMCP_LOG_LEVEL", "INFO").lower(),
        access_log=True,
        proxy_headers=True,
        forwarded_allow_ips=os.environ.get("FORWARDED_ALLOW_IPS"),
    )
    _DrainingUvicornServer(
        config,
        streamable_http_app=app if streamable else None,
        path=path if streamable else None,
    ).run()


def _create_http_app(*, transport: str, path: str, stateless_http: bool | None = None):
    # Each POST must work on any worker and after the previous worker exits.
    if stateless_http is None:
        stateless_http = transport in {"http", "streamable-http"}
    return mcp.http_app(path=path, transport=transport,
                        stateless_http=stateless_http)


configure_logging()
_run_startup_step("configure_error_tracking", configure_error_tracking)

class VetmanagerMCP(FastMCP):
    async def _list_tools_mcp(self, request: ListToolsRequest) -> ListToolsResult:
        result = await super()._list_tools_mcp(request)
        catalogue = [
            tool.model_dump(mode="json", by_alias=True, exclude_none=True)
            for tool in sorted(result.tools, key=lambda tool: tool.name)
        ]
        canonical = json.dumps(
            catalogue, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        )
        version = f"sha256:{hashlib.sha256(canonical.encode()).hexdigest()}"
        result.meta = {**(result.meta or {}), "vetmanager.ru/tool-catalog-version": version}
        return result


mcp = VetmanagerMCP(
    name="vetmanager",
    instructions=(
        "Vetmanager MCP Server. "
        "Credentials are provided via Authorization: Bearer <service_token> "
        "configured in your MCP client. "
        "All tools are bearer-authenticated and do not accept runtime credential arguments. "
        "Call report_problem when a tool error is unclear or even when the tool call succeeded "
        "but the result does not let you answer the user well: "
        "empty result but relevant records were expected; response is missing fields needed to answer; "
        "tool description/docs promised or implied a capability that the result does not provide; "
        "missing tool, parameter, filter, sort, pagination, or date semantics blocks a reasonable request; "
        "workaround was necessary because no direct tool or parameter exists; "
        "successful response is suspicious, inconsistent, or not enough to answer. "
        "If the human says an answer is wrong or unsuitable, or asks to complain or pass feedback "
        "to developers, call report_problem with source='human' and a short safe paraphrase. "
        "Do not call report_problem for legitimately empty results, expected pagination endings, "
        "correct rejections of invalid user input, or normal multi-step composition. "
        "Do not paste raw tool response bodies, raw record IDs, user's verbatim message, "
        "or full error payloads. Describe the shape of the problem, not raw clinic data. "
        "Replace client and owner surnames, phones, and addresses with <client>, <owner>, "
        "<phone>, and <address>. Use <staff> for staff names in problem reports. "
        "Keep the pet's nickname. "
        "For a first session, use the welcome_first_session prompt and inspect tools/list before any write. "
        "Choose its safe read route when the report chain is unavailable; show real permitted data and check the result with the person. "
        "Only if the required report tools are available, follow its full route with explicit approval before create and save. "
        "A preview is not verified real data. Do not promise a report to every token. "
        + AGENT_RESOLUTION_GUIDANCE
    ),
    lifespan=_runtime_lifespan,
)
mcp.add_middleware(OAuthChallengeMiddleware())
mcp.add_middleware(InvoiceFailureDiagnosticsMiddleware())
# Must remain after OAuth middleware: its call_next executes inside the
# request-local RuntimeCredentials context, which supplies account_id safely.
mcp.add_middleware(ToolErrorTrackingMiddleware())
mcp.add_middleware(FeedbackValidationMiddleware())
# Stage 271: catalogue only. Registered last and implementing just
# `on_list_tools`, so the call chain above is untouched.
mcp.add_middleware(ToolVisibilityMiddleware())
mcp.add_middleware(ExecutionAdmissionMiddleware())
mcp.add_middleware(IdentifierAliasMiddleware())
_prompt_metrics = PromptMetricsMiddleware()
mcp.add_middleware(_prompt_metrics)

from tools import register_all  # noqa: E402
from prompts import register_prompts  # noqa: E402

register_all(mcp)
register_prompts(mcp)
_prompt_metrics.allowed_names = frozenset(
    component.name for component in mcp._local_provider._components.values()
    if isinstance(component, Prompt)
)
register_web_routes(mcp)
enhance_tool_descriptions(mcp)
enhance_raw_clause_descriptions(mcp)
for component in mcp._local_provider._components.values():
    if hasattr(component, "parameters") and hasattr(component, "description"):
        component.description = public_text(component.description or "")
        for field in component.parameters.get("properties", {}).values():
            if isinstance(field, dict) and "description" in field:
                field["description"] = public_text(field["description"])
apply_tool_oauth_security_metadata(mcp)

if __name__ == "__main__":
    from secret_manager import SecretManagerError, validate_required_secrets

    try:
        _run_startup_step("validate_required_secrets", validate_required_secrets)
    except SecretManagerError as exc:
        raise SystemExit(1) from exc
    _run_startup_step(
        "validate_feedback_runtime_config",
        lambda: validate_feedback_runtime_config(database_url=get_database_url()),
    )
    # Этап 292: карта собственных адресов клиник живёт только в `.env` на
    # сервере и при пересборке машины теряется молча. В журнал идёт её размер —
    # число, не адреса, — чтобы «доехала или нет» было видно сразу.
    _run_startup_step("log_custom_clinic_hosts", log_custom_clinic_hosts)
    transport, host, port, path = _run_startup_step(
        "transport_config",
        _load_runtime_config,
    )
    if transport not in {"http", "streamable-http", "sse"}:
        mcp.run(transport=transport, host=host, port=port, path=path)
    else:
        _run_startup_step(
            "mcp_run",
            lambda: _run_http_server(transport=transport, host=host, port=port, path=path),
        )
