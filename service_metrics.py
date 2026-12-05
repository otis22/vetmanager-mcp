"""Process-local service metrics registry for observability stages."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from dataclasses import asdict, dataclass
import re
from threading import Lock
from typing import DefaultDict
import math

from observability_logging import RUNTIME_LOGGER
from tool_access_registry import SCOPE_DENIED_ERROR_CODE
from request_cache import REQUEST_CACHE
import shared_metric_counters

PROMETHEUS_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"


@dataclass(slots=True)
class LatencyAggregate:
    """Aggregate latency statistics for one labeled operation."""

    count: int = 0
    sum_seconds: float = 0.0
    max_seconds: float = 0.0

    def observe(self, duration_seconds: float) -> None:
        self.count += 1
        self.sum_seconds += duration_seconds
        self.max_seconds = max(self.max_seconds, duration_seconds)


@dataclass(slots=True)
class HistogramAggregate:
    count: int = 0
    sum_seconds: float = 0.0
    buckets: dict[str, int] | None = None

    def observe(self, duration_seconds: float) -> None:
        if not math.isfinite(duration_seconds):
            return
        duration = max(0.0, duration_seconds)
        if self.buckets is None:
            self.buckets = {name: 0 for name, _ in shared_metric_counters.HISTOGRAM_BUCKETS}
        self.count += 1
        self.sum_seconds += duration
        for name, boundary in shared_metric_counters.HISTOGRAM_BUCKETS:
            if duration <= boundary:
                self.buckets[name] += 1


_LOCK = Lock()
_HTTP_REQUESTS_TOTAL: DefaultDict[tuple[str, str, int], int] = defaultdict(int)
_HTTP_REQUEST_LATENCY_SECONDS: DefaultDict[tuple[str, str], LatencyAggregate] = defaultdict(
    LatencyAggregate
)
_AUTH_FAILURES_TOTAL: DefaultDict[tuple[str, str], int] = defaultdict(int)
_OAUTH_TOKEN_ERRORS_TOTAL: DefaultDict[tuple[str, str], int] = defaultdict(int)
_OAUTH_STALE_GRANT_REFRESH_TOTAL = 0
_UPSTREAM_FAILURES_TOTAL: DefaultDict[tuple[str, str], int] = defaultdict(int)
_SENTRY_DELIVERY_LOST_TOTAL: DefaultDict[str, int] = defaultdict(int)
_SENTRY_DELIVERY_ACCEPTED_TOTAL = 0


def _record_shared_counter(family: str, label_key: str, count: int = 1) -> None:
    """Metric delivery cannot change a completed upstream operation's result."""
    try:
        backend = shared_metric_counters.get_backend()
        if backend is not None:
            def deliver() -> None:
                try:
                    backend.increment(family, label_key, count)
                except Exception as exc:
                    RUNTIME_LOGGER.warning(
                        "Shared metric event lost",
                        extra={"event_name": "shared_metric_event_lost",
                               "metric_family": family, "error_class": type(exc).__name__},
                    )

            return shared_metric_counters.dispatch(
                deliver, on_full=lambda: shared_metric_counters.coalesce_counter(
                    backend, family, label_key, count))
    except Exception as exc:
        RUNTIME_LOGGER.warning(
            "Shared metric event lost",
            extra={"event_name": "shared_metric_event_lost",
                   "metric_family": family, "error_class": type(exc).__name__},
        )


def _record_shared_latency(family: str, label_key: str, duration_seconds: float) -> None:
    try:
        backend = shared_metric_counters.get_backend()
        if backend is not None:
            def deliver() -> None:
                try:
                    backend.observe(family, label_key, duration_seconds)
                except Exception as exc:
                    RUNTIME_LOGGER.warning(
                        "Shared metric event lost",
                        extra={"event_name": "shared_metric_event_lost",
                               "metric_family": family, "error_class": type(exc).__name__},
                    )

            return shared_metric_counters.dispatch(
                deliver, on_full=lambda: shared_metric_counters.coalesce_latency(
                    backend, family, label_key, duration_seconds))
    except Exception as exc:
        RUNTIME_LOGGER.warning(
            "Shared metric event lost",
            extra={"event_name": "shared_metric_event_lost",
                   "metric_family": family, "error_class": type(exc).__name__},
        )


def _record_histogram(family: str, label_key: str, duration_seconds: float) -> None:
    if not math.isfinite(duration_seconds):
        return
    with _LOCK:
        _HISTOGRAMS[family][label_key].observe(duration_seconds)
    try:
        backend = shared_metric_counters.get_backend()
        if backend is not None:
            def deliver() -> None:
                try:
                    backend.observe_histogram(family, label_key, duration_seconds)
                except Exception as exc:
                    RUNTIME_LOGGER.warning(
                        "Shared histogram event lost",
                        extra={"event_name": "shared_metric_event_lost",
                               "metric_family": family, "error_class": type(exc).__name__},
                    )
            shared_metric_counters.dispatch(
                deliver, on_full=lambda: shared_metric_counters.coalesce_histogram(
                    backend, family, label_key, duration_seconds))
    except Exception as exc:
        RUNTIME_LOGGER.warning(
            "Shared histogram event lost",
            extra={"event_name": "shared_metric_event_lost",
                   "metric_family": family, "error_class": type(exc).__name__},
        )


def record_sentry_delivery_lost(reason: str, count: int = 1) -> None:
    """Count failed error-item deliveries using a bounded transport reason."""
    if reason not in {"dns", "route", "timeout", "tls", "network_other", "sdk_error", "http_error", "rate_limited", "queue_overflow", "backoff"}:
        reason = "network_other"
    with _LOCK:
        _SENTRY_DELIVERY_LOST_TOTAL[reason] += count
    _record_shared_counter("sentry_delivery_lost_total", reason, count)


def record_sentry_delivery_accepted(count: int) -> None:
    """Count error items in HTTP 2xx ingestion responses."""
    global _SENTRY_DELIVERY_ACCEPTED_TOTAL
    with _LOCK:
        _SENTRY_DELIVERY_ACCEPTED_TOTAL += count
    _record_shared_counter("sentry_delivery_accepted_total", "", count)
# Этап 283.1. Знаменатель для «инжекция сработала 0 раз». Без него ноль не
# читается: это либо «отказов не было», либо «было N и не совпало ни разу».
# В Sentry такие отказы не летят — они обработаны, — поэтому счёт ведётся здесь.
_KNOWN_ISSUE_LOOKUPS_TOTAL: DefaultDict[tuple[str, str, str], int] = defaultdict(int)
_UPSTREAM_REQUESTS_TOTAL: DefaultDict[tuple[str, str], int] = defaultdict(int)
_UPSTREAM_LATENCY_SECONDS: DefaultDict[tuple[str, str], LatencyAggregate] = defaultdict(
    LatencyAggregate
)
_TOOL_CALLS_TOTAL: DefaultDict[tuple[str, str, str], int] = defaultdict(int)
_PROMPT_REQUESTS_TOTAL: DefaultDict[tuple[str, str], int] = defaultdict(int)
_TOKEN_EXPIRY_NOTICE_ISSUED_TOTAL: DefaultDict[str, int] = defaultdict(int)
_TOKEN_EXPIRY_NOTICE_SKIPPED_TOTAL: DefaultDict[str, int] = defaultdict(int)
NOTICE_SKIP_OUTCOMES = frozenset({"claim_recent", "deadline", "no_subject", "ineligible", "unavailable"})
_TOOL_CALL_LATENCY_SECONDS: DefaultDict[tuple[str, str], LatencyAggregate] = defaultdict(
    LatencyAggregate
)
_HISTOGRAMS: dict[str, DefaultDict[str, HistogramAggregate]] = {
    family: defaultdict(HistogramAggregate)
    for family in shared_metric_counters.HISTOGRAM_FAMILIES
}
_TRACKED_TOOL_LABELS = frozenset({"get_medical_cards_by_date", "invoice.list",
                                  "invoiceDocument.list", "MedicalCards.get_by_id"})
_BILLING_STATUSES = frozenset({"http_200", "http_4xx", "http_5xx",
                               "malformed_response", "invalid_origin", "connect_timeout",
                               "read_timeout", "timeout", "tls_verification_failed",
                               "connect_error", "network_error"})
_TOKEN_PRESET_ISSUED_TOTAL: DefaultDict[str, int] = defaultdict(int)
# Этап 309. Сколько раз отказ спас запись от плейсхолдера. Метка — только имя
# инструмента: в аргументе может лежать что угодно, включая персональные
# данные, поэтому ни значения, ни пути до него в метрике быть не может.
_PLACEHOLDER_ARGUMENT_REJECTIONS_TOTAL: DefaultDict[str, int] = defaultdict(int)
_RATE_LIMIT_BACKEND_DEGRADED_TOTAL: DefaultDict[str, int] = defaultdict(int)
_SANITIZER_FAILURES_TOTAL = 0
_REST_UNMAPPED_READ_TOTAL = 0
_REPORT_EXPORT_DOWNLOAD_TOTAL: DefaultDict[str, int] = defaultdict(int)
_REPORT_EXPORT_SERVE_TOTAL: DefaultDict[str, int] = defaultdict(int)
_REPORT_AI_LONG_QUEUED_POLLS_TOTAL = 0
_REPORT_AI_STAGE_STALL_POLLS_TOTAL = 0
_REPORT_AI_JOBS_TOTAL: DefaultDict[str, int] = defaultdict(int)
_REPORT_AI_SAVE_ATTEMPTS_TOTAL: DefaultDict[str, int] = defaultdict(int)
_REPORT_AI_RATINGS_TOTAL: DefaultDict[int, int] = defaultdict(int)
_REPORT_AI_RATING_REMINDERS_TOTAL = 0
_REPORT_AI_RATING_PURGES_TOTAL: DefaultDict[str, int] = defaultdict(int)
_REPORT_AI_JOB_TRANSITIONS_TOTAL: DefaultDict[tuple[str, str], int] = defaultdict(int)
_REPORT_AI_JOB_TERMINAL_OUTCOMES_TOTAL: DefaultDict[str, int] = defaultdict(int)
_REPORT_AI_EMPTY_PREVIEW_GUIDANCE_ISSUED_TOTAL = 0
_REPORT_AI_EMPTY_PREVIEW_GUIDANCE_JOBS_TOTAL = 0
_REPORT_AI_EMPTY_PREVIEW_GUIDANCE_OUTCOMES_TOTAL: DefaultDict[str, int] = defaultdict(int)
REPORT_AI_EMPTY_PREVIEW_OUTCOMES = frozenset({
    "recreated", "saved_empty", "abandoned_wait", "preview_changed",
})
_REPORT_AI_JOB_STAGE_DURATION_SECONDS: DefaultDict[str, LatencyAggregate] = defaultdict(
    LatencyAggregate
)
_REPORT_AI_JOB_DURATION_SECONDS: DefaultDict[str, LatencyAggregate] = defaultdict(
    LatencyAggregate
)
_REPORT_AI_EXPORTS_TOTAL: DefaultDict[tuple[str, str], int] = defaultdict(int)
_REPORT_AI_OUTCOMES_BY_CODE_TOTAL: DefaultDict[tuple[str, str], int] = defaultdict(int)
REPORT_AI_OBSERVED_CODES = frozenset({
    "QUEUE_TIMEOUT", "LLM_UNAVAILABLE", "PREVIEW_FAILED",
    "REPORT_NOT_ALLOWED_FOR_REST", "CONSTRUCTOR_BUSY", "RUN_RATE_LIMITED",
    "FILE_BUILD_NOT_STARTED", "FILE_NOT_READY", "FILE_BUILD_FAILED",
    "NOT_FOUND", "INVALID_TRANSITION", "VALIDATION_ERROR", "FORBIDDEN",
    "INTENT_REJECTED", "NEEDS_CLARIFICATION", "SANITIZER_REJECTED", "SAVE_FAILED",
    "REPORT_AI_CREATE_TIMEOUT", "REPORT_AI_CREATE_HTTP_5XX",
    "REPORT_AI_CREATE_NETWORK_UNKNOWN", "REPORT_AI_CREATE_RESPONSE_UNKNOWN",
})
_REPORT_AI_JOB_HTTP_CODES = frozenset({
    "UNAUTHORIZED", "NO_ACCESS", "UNKNOWN_ENDPOINT", "INTERNAL_ERROR",
})
REPORT_AI_OBSERVED_OPERATIONS = frozenset({"status", "reject", "start", "file", "job"})
_REPORT_AI_EXPORT_DURATION_SECONDS: DefaultDict[str, LatencyAggregate] = defaultdict(
    LatencyAggregate
)
_ACCOUNT_LAST_REQUEST_AGE_HOURS: dict[int, float] = {}
_ACTIVATION_FUNNEL_STAGES = (
    "registered",
    "connected",
    "with_active_tokens",
    "ready_for_mcp",
    "with_recent_usage_7d",
    "new_registered",
    "integration_saved",
    "token_issued",
    "token_copied",
    "first_mcp_request",
)
_ACTIVATION_FUNNEL_ACCOUNTS: dict[str, int] = {
    stage: 0
    for stage in _ACTIVATION_FUNNEL_STAGES
}
_ACTIVATION_EVENT_ACCOUNTS: DefaultDict[tuple[str, str, str, str], int] = defaultdict(int)
_FIRST_SESSION_GAUGES: dict[str, int | float | None] = {}
# Stage 110.2: business events counter. Accumulated in-process since last reset;
# reset_service_metrics() zeros it. Persistent counts live in the DB
# (TokenUsageLog + Account); this metric is the hook for Grafana panels without
# touching the call sites again.
_BUSINESS_EVENTS_TOTAL: DefaultDict[str, int] = defaultdict(int)
_DYNAMIC_PATH_SEGMENT_RE = re.compile(
    r"/(?:\d+|[0-9a-fA-F]{8,}(?:-[0-9a-fA-F]{4,})*)(?=/|$)"
)
_TOOL_LABEL_ALLOWED_RE = re.compile(r"[^a-zA-Z0-9_.:-]+")


def reset_service_metrics() -> None:
    """Clear all in-memory metrics. Tests should call this to isolate assertions."""
    with _LOCK:
        global _REPORT_AI_LONG_QUEUED_POLLS_TOTAL, _REPORT_AI_STAGE_STALL_POLLS_TOTAL
        global _REPORT_AI_RATING_REMINDERS_TOTAL
        global _REPORT_AI_EMPTY_PREVIEW_GUIDANCE_ISSUED_TOTAL, _REPORT_AI_EMPTY_PREVIEW_GUIDANCE_JOBS_TOTAL
        global _SANITIZER_FAILURES_TOTAL, _REST_UNMAPPED_READ_TOTAL, _SENTRY_DELIVERY_ACCEPTED_TOTAL
        global _OAUTH_STALE_GRANT_REFRESH_TOTAL
        _HTTP_REQUESTS_TOTAL.clear()
        _HTTP_REQUEST_LATENCY_SECONDS.clear()
        _AUTH_FAILURES_TOTAL.clear()
        _OAUTH_TOKEN_ERRORS_TOTAL.clear()
        _OAUTH_STALE_GRANT_REFRESH_TOTAL = 0
        _UPSTREAM_FAILURES_TOTAL.clear()
        _SENTRY_DELIVERY_LOST_TOTAL.clear()
        _SENTRY_DELIVERY_ACCEPTED_TOTAL = 0
        _KNOWN_ISSUE_LOOKUPS_TOTAL.clear()
        _UPSTREAM_REQUESTS_TOTAL.clear()
        _UPSTREAM_LATENCY_SECONDS.clear()
        _TOOL_CALLS_TOTAL.clear()
        _PROMPT_REQUESTS_TOTAL.clear()
        _TOKEN_EXPIRY_NOTICE_ISSUED_TOTAL.clear()
        _TOKEN_EXPIRY_NOTICE_SKIPPED_TOTAL.clear()
        _TOOL_CALL_LATENCY_SECONDS.clear()
        for histogram in _HISTOGRAMS.values():
            histogram.clear()
        _TOKEN_PRESET_ISSUED_TOTAL.clear()
        _PLACEHOLDER_ARGUMENT_REJECTIONS_TOTAL.clear()
        _RATE_LIMIT_BACKEND_DEGRADED_TOTAL.clear()
        _REPORT_EXPORT_DOWNLOAD_TOTAL.clear()
        _REPORT_EXPORT_SERVE_TOTAL.clear()
        _SANITIZER_FAILURES_TOTAL = 0
        _REST_UNMAPPED_READ_TOTAL = 0
        _REPORT_AI_LONG_QUEUED_POLLS_TOTAL = 0
        _REPORT_AI_STAGE_STALL_POLLS_TOTAL = 0
        _REPORT_AI_JOBS_TOTAL.clear()
        _REPORT_AI_SAVE_ATTEMPTS_TOTAL.clear()
        _REPORT_AI_RATINGS_TOTAL.clear()
        _REPORT_AI_RATING_REMINDERS_TOTAL = 0
        _REPORT_AI_RATING_PURGES_TOTAL.clear()
        _REPORT_AI_JOB_TRANSITIONS_TOTAL.clear()
        _REPORT_AI_JOB_TERMINAL_OUTCOMES_TOTAL.clear()
        _REPORT_AI_EMPTY_PREVIEW_GUIDANCE_ISSUED_TOTAL = 0
        _REPORT_AI_EMPTY_PREVIEW_GUIDANCE_JOBS_TOTAL = 0
        _REPORT_AI_EMPTY_PREVIEW_GUIDANCE_OUTCOMES_TOTAL.clear()
        _REPORT_AI_JOB_STAGE_DURATION_SECONDS.clear()
        _REPORT_AI_JOB_DURATION_SECONDS.clear()
        _REPORT_AI_EXPORTS_TOTAL.clear()
        _REPORT_AI_OUTCOMES_BY_CODE_TOTAL.clear()
        _REPORT_AI_EXPORT_DURATION_SECONDS.clear()
        _BUSINESS_EVENTS_TOTAL.clear()
        _ACCOUNT_LAST_REQUEST_AGE_HOURS.clear()
        _ACTIVATION_FUNNEL_ACCOUNTS.clear()
        _ACTIVATION_FUNNEL_ACCOUNTS.update({
            stage: 0
            for stage in _ACTIVATION_FUNNEL_STAGES
        })
        _ACTIVATION_EVENT_ACCOUNTS.clear()
        _FIRST_SESSION_GAUGES.clear()


_ALLOWED_BUSINESS_EVENTS = frozenset({
    "account_registered",
    "web_login_succeeded",
    "bearer_token_issued",
    "bearer_token_revoked",
    # Stage 197: user copied the issued token / ready-made client config.
    "token_copied",
    "oauth_grant_revoked",
    # Stage 236: fixed-name signal for local stage-235 filter rejections.
    "filter_property_rejected",
    # Stage 154: per-threshold expiry warnings (cardinality 3 — safe).
    "token_expiry_warning_1d",
    "token_expiry_warning_7d",
    "token_expiry_warning_14d",
})


def record_business_event(event_name: str) -> None:
    """Increment the business-event counter (stage 110.2).

    Called from registration, token issuance/revocation, and login success
    handlers. Snapshot is exposed via `snapshot_service_metrics()["business_events_total"]`
    and the Prometheus `/metrics` endpoint for future dashboards.

    Strict allowlist: unexpected `event_name` values are rejected (prevents
    cardinality blow-ups from typos or dynamic strings). Stage 111.4 (F6
    super-review 2026-04-19): rejection now emits an ERROR log so typos
    in new call-sites surface immediately instead of silently flat-lining
    the metric.
    """
    if event_name not in _ALLOWED_BUSINESS_EVENTS:
        RUNTIME_LOGGER.error(
            "record_business_event: unknown event_name dropped",
            extra={
                "event_name": "business_event_unknown",
                "dropped_name": event_name,
            },
        )
        return
    with _LOCK:
        _BUSINESS_EVENTS_TOTAL[event_name] += 1
    _record_shared_counter("business_events_total", event_name)


def record_http_request(*, route: str, method: str, status_code: int, duration_seconds: float) -> None:
    """Record one observed HTTP request outcome and latency."""
    normalized_method = method.upper()
    with _LOCK:
        _HTTP_REQUESTS_TOTAL[(route, normalized_method, status_code)] += 1
        _HTTP_REQUEST_LATENCY_SECONDS[(route, normalized_method)].observe(duration_seconds)
    _record_shared_counter("http_requests_total", f"{route}|{normalized_method}|{status_code}")
    _record_shared_latency("http_request_latency_seconds", f"{route}|{normalized_method}",
                           duration_seconds)


def record_mcp_transport_rejection(*, status_code: int, reason: str) -> None:
    """Count a FastMCP transport rejection in Redis, using closed labels only."""
    allowed = {
        400: {"missing_auth", "missing_session", "json_parse", "invalid_envelope",
              "unsupported_protocol_version", "other"},
        404: {"session_not_found", "other"},
        406: {"invalid_accept", "other"},
    }
    if status_code not in allowed:
        return
    bounded_reason = reason if reason in allowed[status_code] else "other"
    _record_shared_counter("mcp_transport_rejections_total",
                           f"{status_code}|{bounded_reason}")


def record_mcp_handshake(*, method: str, auth_source: str,
                         auth_outcome: str, outcome: str) -> None:
    """Count a handshake with closed, account-free labels."""
    if method not in {"initialize", "tools/list", "unknown"}:
        method = "unknown"
    if auth_source not in {"service_bearer", "oauth_access", "none", "other"}:
        auth_source = "other"
    if auth_outcome not in {"matched", "unmatched", "absent", "lookup_failed"}:
        auth_outcome = "lookup_failed"
    if outcome not in {"success", "rpc_error", "http_4xx", "http_5xx", "other"}:
        outcome = "other"
    _record_shared_counter("mcp_handshake_total",
                           f"{method}|{auth_source}|{auth_outcome}|{outcome}")


def record_mcp_session_retry(identity_digest: str) -> None:
    """Best-effort shared repeat count, without a client label or raw identity."""
    try:
        backend = shared_metric_counters.get_backend()
        if backend is not None:
            def deliver() -> None:
                try:
                    backend.record_session_retry(identity_digest)
                except Exception as exc:
                    RUNTIME_LOGGER.warning(
                        "Shared metric event lost",
                        extra={"event_name": "shared_metric_event_lost",
                               "metric_family": "mcp_session_retries_total",
                               "error_class": type(exc).__name__},
                    )
            shared_metric_counters.dispatch(deliver)
    except Exception as exc:
        RUNTIME_LOGGER.warning(
            "Shared metric event lost",
            extra={"event_name": "shared_metric_event_lost",
                   "metric_family": "mcp_session_retries_total",
                   "error_class": type(exc).__name__},
        )


def record_mcp_transport_response(*, route: str, method: str, status_code: int) -> None:
    """Shared-only MCP response-start count, the rejection-rate denominator."""
    if not isinstance(status_code, int) or not 100 <= status_code <= 599:
        return
    normalized_method = method.upper()
    bounded_method = normalized_method if normalized_method in {"GET", "POST", "DELETE"} else "OTHER"
    # The route comes from the validated MCP_PATH config, never from a request.
    bounded_route = route.replace("|", "%7C") if route.startswith("/") and len(route) <= 128 else "/mcp"
    _record_shared_counter("http_requests_total", f"{bounded_route}|{bounded_method}|{status_code}")


def record_auth_failure(*, source: str, reason: str) -> None:
    """Record an auth failure grouped by source and machine-readable reason."""
    with _LOCK:
        _AUTH_FAILURES_TOTAL[(source, reason)] += 1
    _record_shared_counter("auth_failures_total", f"{source}|{reason}")


OAUTH_TOKEN_ERROR_CODES = frozenset({
    "invalid_request", "invalid_grant", "invalid_client",
    "unsupported_grant_type", "temporarily_unavailable",
})
OAUTH_TOKEN_GRANT_TYPES = frozenset({"refresh_token", "authorization_code"})


def record_oauth_token_error(*, error: str, grant_type: str) -> tuple[str, str]:
    """Record a refusal with fixed-cardinality labels and return those labels."""
    bounded_error = error if error in OAUTH_TOKEN_ERROR_CODES else "other"
    bounded_type = grant_type if grant_type in OAUTH_TOKEN_GRANT_TYPES else "other"
    with _LOCK:
        _OAUTH_TOKEN_ERRORS_TOTAL[(bounded_error, bounded_type)] += 1
    _record_shared_counter("oauth_token_errors_total", f"{bounded_error}|{bounded_type}")
    return bounded_error, bounded_type


def record_oauth_stale_grant_refresh() -> None:
    global _OAUTH_STALE_GRANT_REFRESH_TOTAL
    with _LOCK:
        _OAUTH_STALE_GRANT_REFRESH_TOTAL += 1
    _record_shared_counter("oauth_stale_grant_refresh_total", "")


def record_upstream_failure(*, target: str, reason: str) -> None:
    """Record a failed upstream interaction grouped by target and reason."""
    with _LOCK:
        _UPSTREAM_FAILURES_TOTAL[(target, reason)] += 1
    _record_shared_counter("upstream_failures_total", f"{target}|{reason}")


KNOWN_ISSUE_LOOKUP_OUTCOMES = ("matched", "no_match", "lookup_failed")
KNOWN_ISSUE_LOOKUP_KINDS = ("failure", "caller_mistake")


def record_known_issue_lookup(*, tool_name: str, outcome: str, kind: str = "failure") -> None:
    """Одна попытка найти известную проблему по живому отказу инструмента.

    Этап 283.1. `matched` без `no_match` — это не «механизм работает», а
    «мы не знаем»: ноль совпадений одинаково выглядит и когда отказов не было,
    и когда их были тысячи. Метка инструмента чистится тем же правилом, что и
    остальные, — от неё зависит кардинальность.

    Этап 307. `kind` разделяет два разных потока: отказ продукта и ошибка в
    аргументах вызывающего. Складывать их в один счётчик — повторить ошибку
    этапа 283: метрика останется зелёной и начнёт отвечать не на свой вопрос.
    """
    if outcome not in KNOWN_ISSUE_LOOKUP_OUTCOMES:
        RUNTIME_LOGGER.error(
            "record_known_issue_lookup: unknown outcome dropped",
            extra={"event_name": "known_issue_lookup_outcome_unknown", "dropped": outcome},
        )
        return
    if kind not in KNOWN_ISSUE_LOOKUP_KINDS:
        RUNTIME_LOGGER.error(
            "record_known_issue_lookup: unknown kind dropped",
            extra={"event_name": "known_issue_lookup_kind_unknown", "dropped": kind},
        )
        return
    safe_tool = _TOOL_LABEL_ALLOWED_RE.sub("_", tool_name or "") or "unknown"
    with _LOCK:
        _KNOWN_ISSUE_LOOKUPS_TOTAL[(safe_tool, outcome, kind)] += 1
    _record_shared_counter("known_issue_lookups_total", f"{safe_tool}|{outcome}|{kind}")


def record_upstream_request(
    *, target: str, status: str, duration_seconds: float
) -> None:
    """Record one upstream (external API) interaction with its latency.

    Unlike record_upstream_failure (counters for failures by reason),
    this captures BOTH success and failure outcomes with duration so
    SRE can compute p95 / error rate on external calls.
    """
    with _LOCK:
        _UPSTREAM_REQUESTS_TOTAL[(target, status)] += 1
        _UPSTREAM_LATENCY_SECONDS[(target, status)].observe(duration_seconds)
    _record_shared_counter("upstream_requests_total", f"{target}|{status}")
    _record_shared_latency("upstream_request_latency_seconds", f"{target}|{status}",
                           duration_seconds)
    if target == "billing_api":
        safe_status = status if status in _BILLING_STATUSES else "other"
        _record_histogram("billing_api_duration_seconds", safe_status, duration_seconds)


def record_host_resolution(*, duration_seconds: float, outcome: str) -> None:
    safe_outcome = outcome if outcome in {"success", "error", "cancelled"} else "error"
    _record_histogram("host_resolution_duration_seconds", safe_outcome, duration_seconds)


async def instrument_call(
    endpoint: str,
    method: str,
    coro_factory,
    *,
    operation: str = "",
    tool_name: str | None = None,
    on_metric_error=None,
):
    """Wrap a coroutine with latency + outcome metric recording.

    Stage 103.6: moved from tools.crud_helpers so non-CRUD callers (web
    handlers, future gateway layer) can use the same instrumentation
    without importing crud_helpers.

    Stage 107.6 (obs F6 fix): optional `tool_name` label. Without it,
    all `/rest/api/client` calls collide in Prometheus — aggregator
    `get_client_profile` p95 mixes with CRUD `get_clients` list p95.
    Pass `tool_name="get_client_profile"` at the aggregator boundary
    to get a distinct time series.
    """
    started = time.monotonic()
    outcome = "success"
    endpoint_label = f"{endpoint}#{operation}" if operation else endpoint
    try:
        return await coro_factory()
    except BaseException:
        outcome = "error"
        raise
    finally:
        elapsed = time.monotonic() - started
        try:
            record_tool_call(
                endpoint=endpoint_label,
                method=method,
                outcome=outcome,
                duration_seconds=elapsed,
                tool_name=tool_name,
                shared=False,
            )
            try:
                backend = shared_metric_counters.get_backend()
            except Exception as exc:
                RUNTIME_LOGGER.warning("Shared metric event lost", extra={
                    "event_name": "shared_metric_event_lost",
                    "metric_family": "tool_calls_total", "error_class": type(exc).__name__,
                })
                backend = None
            if backend is not None:
                labeled_endpoint, normalized_method = _tool_metric_keys(
                    endpoint_label, method, tool_name)

                async def deliver(operation, family: str, *args) -> None:
                    try:
                        await asyncio.to_thread(operation, *args)
                    except Exception as exc:
                        RUNTIME_LOGGER.warning("Shared metric event lost", extra={
                            "event_name": "shared_metric_event_lost",
                            "metric_family": family, "error_class": type(exc).__name__,
                        })

                await asyncio.gather(
                    deliver(backend.increment, "tool_calls_total", "tool_calls_total",
                            f"{labeled_endpoint}|{normalized_method}|{outcome}"),
                    deliver(backend.observe, "tool_call_latency_seconds",
                            "tool_call_latency_seconds",
                            f"{labeled_endpoint}|{normalized_method}", elapsed),
                )
        except Exception as exc:
            if on_metric_error is None:
                raise
            on_metric_error(exc)


def record_prompt_request(*, method: str, prompt: str, allowed_names: frozenset[str]) -> None:
    if method not in {"list", "get"}:
        return
    name = prompt if prompt in allowed_names else "other"
    with _LOCK:
        _PROMPT_REQUESTS_TOTAL[(method, name)] += 1
    _record_shared_counter("prompt_requests_total", f"{method}|{name}")


def record_token_expiry_notice_issued(days: int) -> None:
    threshold = "1d" if days == 1 else "7d" if 2 <= days <= 7 else "14d" if 8 <= days <= 14 else None
    if threshold is None:
        return
    with _LOCK:
        _TOKEN_EXPIRY_NOTICE_ISSUED_TOTAL[threshold] += 1
    _record_shared_counter("token_expiry_notice_issued_total", threshold)


def record_token_expiry_notice_skipped(outcome: str) -> None:
    if outcome not in NOTICE_SKIP_OUTCOMES:
        return
    with _LOCK:
        _TOKEN_EXPIRY_NOTICE_SKIPPED_TOTAL[outcome] += 1
    _record_shared_counter("token_expiry_notice_skipped_total", outcome)


def record_tool_call(
    *,
    endpoint: str,
    method: str,
    outcome: str,
    duration_seconds: float,
    tool_name: str | None = None,
    shared: bool = True,
) -> tuple:
    """Record one MCP tool invocation with its outcome and latency.

    `endpoint` is the VM REST path (e.g. `/rest/api/client`), `method` is
    the HTTP verb, `outcome` is `"success"` or `"error"`.

    Stage 107.6: optional `tool_name` label. If present, appended to the
    endpoint key as `endpoint:tool_name` so aggregator tools get a
    distinct series vs CRUD tools on the same VM endpoint.
    """
    labeled_endpoint, normalized_method = _tool_metric_keys(endpoint, method, tool_name)
    with _LOCK:
        _TOOL_CALLS_TOTAL[(labeled_endpoint, normalized_method, outcome)] += 1
        _TOOL_CALL_LATENCY_SECONDS[(labeled_endpoint, normalized_method)].observe(
            duration_seconds
        )
    tool = _tool_family_label(labeled_endpoint)
    safe_tool = tool if tool in _TRACKED_TOOL_LABELS else "other"
    safe_method = normalized_method if normalized_method in {"GET", "POST", "PUT", "PATCH", "DELETE"} else "other"
    _record_histogram("tool_call_duration_seconds", f"{safe_tool}|{safe_method}",
                      duration_seconds)
    if shared:
        counter = _record_shared_counter("tool_calls_total",
                                         f"{labeled_endpoint}|{normalized_method}|{outcome}")
        latency = _record_shared_latency("tool_call_latency_seconds",
                                         f"{labeled_endpoint}|{normalized_method}",
                                         duration_seconds)
        return counter, latency
    return None, None


def _tool_metric_keys(endpoint: str, method: str,
                      tool_name: str | None) -> tuple[str, str]:
    labeled_endpoint = f"{endpoint}:{tool_name}" if tool_name else endpoint
    return _sanitize_tool_endpoint_label(labeled_endpoint), method.upper()


def _sanitize_tool_endpoint_label(endpoint: str) -> str:
    """Keep tool-call labels low-cardinality even if a caller passes a concrete path."""
    return _DYNAMIC_PATH_SEGMENT_RE.sub("/{id}", endpoint)


def _tool_family_label(endpoint: str) -> str:
    if ":" in endpoint:
        return _TOOL_LABEL_ALLOWED_RE.sub("_", endpoint.rsplit(":", 1)[1]) or "unknown"

    base, sep, operation = endpoint.partition("#")
    parts = [part for part in base.strip("/").split("/") if part and part != "{id}"]
    entity = parts[-1] if parts else "unknown"
    if sep and operation:
        entity = f"{entity}.{operation}"
    return _TOOL_LABEL_ALLOWED_RE.sub("_", entity) or "unknown"


def record_token_preset_issued(preset: str) -> None:
    """Increment token issuance metric for one access preset."""
    with _LOCK:
        _TOKEN_PRESET_ISSUED_TOTAL[preset] += 1
    _record_shared_counter("token_preset_issued_total", preset)


def record_placeholder_argument_rejection(tool_name: str) -> None:
    """Аргумент инструмента содержал адресный плейсхолдер и был отклонён."""
    safe_tool = _TOOL_LABEL_ALLOWED_RE.sub("_", tool_name or "") or "unknown"
    with _LOCK:
        _PLACEHOLDER_ARGUMENT_REJECTIONS_TOTAL[safe_tool] += 1
    _record_shared_counter("placeholder_argument_rejections_total", safe_tool)


def record_rate_limit_backend_degraded(reason: str) -> None:
    """Increment Redis rate-limit backend degradation counter."""
    with _LOCK:
        _RATE_LIMIT_BACKEND_DEGRADED_TOTAL[reason] += 1
    _record_shared_counter("rate_limit_backend_degraded_total", reason)


def record_sanitizer_failure() -> None:
    """Increment fail-closed depersonalization error counter."""
    with _LOCK:
        global _SANITIZER_FAILURES_TOTAL
        _SANITIZER_FAILURES_TOTAL += 1
    _record_shared_counter("sanitizer_failures_total", "")


def record_report_export_download(*, outcome: str) -> None:
    """Count one attempt to turn a Vetmanager export into a served file."""
    with _LOCK:
        _REPORT_EXPORT_DOWNLOAD_TOTAL[outcome] += 1
    _record_shared_counter("report_export_download_total", outcome)


def record_report_export_serve(*, outcome: str) -> None:
    """Count one request to the public export route."""
    with _LOCK:
        _REPORT_EXPORT_SERVE_TOTAL[outcome] += 1
    _record_shared_counter("report_export_serve_total", outcome)


def record_rest_unmapped_read() -> None:
    """Count a read whose path the scope layer does not recognise.

    Stage 274: writing on an unknown path is refused outright; reading is only
    counted, for one release. This number is what the decision to close reading
    rests on — nothing else in the system would notice such a request.
    """
    with _LOCK:
        global _REST_UNMAPPED_READ_TOTAL
        _REST_UNMAPPED_READ_TOTAL += 1
    _record_shared_counter("rest_unmapped_read_total", "")


def record_report_ai_long_queued_poll() -> None:
    """Increment the MCP-observed long-queued Report AI poll counter."""
    with _LOCK:
        global _REPORT_AI_LONG_QUEUED_POLLS_TOTAL
        _REPORT_AI_LONG_QUEUED_POLLS_TOTAL += 1
    _record_shared_counter("report_ai_long_queued_polls_total", "")


def record_report_ai_stage_stall_poll() -> None:
    """Count a poll where a working stage, not the queue, stopped moving.

    Stage 252.3 keeps this apart from the long-queued counter on purpose: that
    counter already feeds dashboards meaning "jobs waiting to start", and
    folding stalled recognizing/building_preview polls into it would change
    what those dashboards say without anyone touching them.
    """
    with _LOCK:
        global _REPORT_AI_STAGE_STALL_POLLS_TOTAL
        _REPORT_AI_STAGE_STALL_POLLS_TOTAL += 1
    _record_shared_counter("report_ai_stage_stall_polls_total", "")


def record_report_ai_job_created(*, outcome: str) -> None:
    """Record one Report AI job creation attempt with a bounded outcome."""
    with _LOCK:
        _REPORT_AI_JOBS_TOTAL[outcome] += 1
    _record_shared_counter("report_ai_jobs_total", outcome)


def record_report_ai_rating(*, score: int) -> None:
    """Count successful local rating writes by the closed 1–10 scale."""
    if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 10:
        raise ValueError("Invalid Report AI rating score.")
    with _LOCK:
        _REPORT_AI_RATINGS_TOTAL[score] += 1
    _record_shared_counter("report_ai_ratings_total", str(score))


def record_report_ai_rating_reminder() -> None:
    """Count an actual reminder added to a prepared tool response."""
    with _LOCK:
        global _REPORT_AI_RATING_REMINDERS_TOTAL
        _REPORT_AI_RATING_REMINDERS_TOTAL += 1
    _record_shared_counter("report_ai_rating_reminders_total", "")


def record_report_ai_rating_purge(*, outcome: str) -> None:
    safe_outcome = outcome if outcome in {"success", "error"} else "error"
    with _LOCK:
        _REPORT_AI_RATING_PURGES_TOTAL[safe_outcome] += 1
    _record_shared_counter("report_ai_rating_purges_total", safe_outcome)


def record_report_ai_save_attempt(*, outcome: str) -> None:
    """Count save calls with a closed label set; never use report or person data."""
    safe_outcome = (
        outcome if isinstance(outcome, str)
        and outcome in {"success", "error", "unknown", "invalid_input"}
        else "unknown"
    )
    with _LOCK:
        _REPORT_AI_SAVE_ATTEMPTS_TOTAL[safe_outcome] += 1
    _record_shared_counter("report_ai_save_attempts_total", safe_outcome)


def record_report_ai_job_transition(*, from_stage: str, to_stage: str) -> None:
    """Record one locally observed Report AI lifecycle transition."""
    with _LOCK:
        _REPORT_AI_JOB_TRANSITIONS_TOTAL[(from_stage, to_stage)] += 1
    _record_shared_counter("report_ai_job_transitions_total", f"{from_stage}|{to_stage}")


def record_report_ai_job_terminal_outcome(*, outcome: str, duration_seconds: float,
                                          shared_recorded: bool = False) -> None:
    """Record one terminal locally observed Report AI lifecycle outcome."""
    with _LOCK:
        _REPORT_AI_JOB_TERMINAL_OUTCOMES_TOTAL[outcome] += 1
        _REPORT_AI_JOB_DURATION_SECONDS[outcome].observe(max(0.0, duration_seconds))
    if not shared_recorded:
        _record_shared_counter("report_ai_job_terminal_outcomes_total", outcome)
        _record_shared_latency("report_ai_job_duration_seconds", outcome,
                               max(0.0, duration_seconds))


def record_report_ai_empty_preview_guidance(*, first: bool) -> None:
    """Count prepared guidance responses and locally first-seen jobs."""
    global _REPORT_AI_EMPTY_PREVIEW_GUIDANCE_ISSUED_TOTAL, _REPORT_AI_EMPTY_PREVIEW_GUIDANCE_JOBS_TOTAL
    with _LOCK:
        _REPORT_AI_EMPTY_PREVIEW_GUIDANCE_ISSUED_TOTAL += 1
        if first:
            _REPORT_AI_EMPTY_PREVIEW_GUIDANCE_JOBS_TOTAL += 1
    _record_shared_counter("report_ai_empty_preview_guidance_issued_total", "")
    if first:
        _record_shared_counter("report_ai_empty_preview_guidance_jobs_total", "")


def record_report_ai_empty_preview_outcome(*, outcome: str) -> None:
    if outcome not in REPORT_AI_EMPTY_PREVIEW_OUTCOMES:
        raise ValueError("unsupported empty-preview outcome")
    with _LOCK:
        _REPORT_AI_EMPTY_PREVIEW_GUIDANCE_OUTCOMES_TOTAL[outcome] += 1
    _record_shared_counter("report_ai_empty_preview_guidance_outcomes_total", outcome)


def record_report_ai_job_stage_duration(*, stage: str, duration_seconds: float) -> None:
    """Record one completed locally observed Report AI stage duration."""
    with _LOCK:
        _REPORT_AI_JOB_STAGE_DURATION_SECONDS[stage].observe(max(0.0, duration_seconds))
    _record_shared_latency("report_ai_job_stage_duration_seconds", stage,
                           max(0.0, duration_seconds))


def record_report_ai_export(*, operation: str, outcome: str) -> None:
    """Record one Report AI-related export start or file-poll outcome."""
    with _LOCK:
        _REPORT_AI_EXPORTS_TOTAL[(operation, outcome)] += 1
    _record_shared_counter("report_ai_exports_total", f"{operation}|{outcome}")


def record_report_ai_outcome_code(*, operation: str, code: str | None,
                                  correlation_id: str | None = None,
                                  status_code: int | None = None,
                                  account_id: int | None = None,
                                  job_id: int | None = None,
                                  upstream_code: bool = False) -> None:
    """Bound both labels; upstream codes and messages are untrusted input."""
    safe_operation = operation if isinstance(operation, str) and operation in REPORT_AI_OBSERVED_OPERATIONS else "job"
    if isinstance(code, str) and (
        code in REPORT_AI_OBSERVED_CODES
        or (upstream_code and operation in ("job", "reject") and code in _REPORT_AI_JOB_HTTP_CODES)
    ):
        safe_code = code
    elif not upstream_code and code == SCOPE_DENIED_ERROR_CODE:
        safe_code = "local_scope_denied"
    elif upstream_code and isinstance(code, str) and bool(code):
        safe_code = "unlisted_code_seen"
    elif type(status_code) is int and 500 <= status_code <= 599:
        safe_code = "no_code_http_5xx"
    elif type(status_code) is int and 400 <= status_code <= 499:
        safe_code = "no_code_http_4xx"
    else:
        safe_code = "no_code_no_status"
    with _LOCK:
        _REPORT_AI_OUTCOMES_BY_CODE_TOTAL[(safe_operation, safe_code)] += 1
    _record_shared_counter("report_ai_outcomes_by_code_total", f"{safe_operation}|{safe_code}")
    extra = {"event_name": "report_ai_outcome_code", "operation": safe_operation,
             "code": safe_code, "correlation_id": correlation_id}
    if type(account_id) is int and account_id > 0:
        extra["account_id"] = account_id
    if type(job_id) is int and job_id > 0:
        extra["job_id"] = job_id
    RUNTIME_LOGGER.info(
        "report_ai_outcome_code",
        extra=extra,
    )


def record_report_ai_export_duration(*, outcome: str, duration_seconds: float) -> None:
    """Record duration from a successful export start to its observed outcome."""
    with _LOCK:
        _REPORT_AI_EXPORT_DURATION_SECONDS[outcome].observe(max(0.0, duration_seconds))
    _record_shared_latency("report_ai_export_duration_seconds", outcome,
                           max(0.0, duration_seconds))


def set_account_last_request_age_hours(values: dict[int, float]) -> None:
    """Replace account-level activation gauges with the latest DB snapshot."""
    with _LOCK:
        _ACCOUNT_LAST_REQUEST_AGE_HOURS.clear()
        _ACCOUNT_LAST_REQUEST_AGE_HOURS.update({
            int(account_id): float(age_hours)
            for account_id, age_hours in values.items()
        })


def activation_metric_snapshot() -> dict:
    """Return only bounded, account-free activation values for sharing."""
    with _LOCK:
        ages = sorted(_ACCOUNT_LAST_REQUEST_AGE_HOURS.values())
        if ages:
            position = (len(ages) - 1) * .95
            lower = int(position)
            upper = min(lower + 1, len(ages) - 1)
            p95 = ages[lower] + (ages[upper] - ages[lower]) * (position - lower)
            avg = sum(ages) / len(ages)
        else:
            avg = p95 = None
        return {
            "account_last_request_age_avg_hours": avg,
            "account_last_request_age_p95_hours": p95,
            "activation_funnel_accounts": dict(_ACTIVATION_FUNNEL_ACCOUNTS),
            "activation_event_accounts": {
                f"{event}|{device}|{auth_mode}|{reason}": count
                for (event, device, auth_mode, reason), count in _ACTIVATION_EVENT_ACCOUNTS.items()
            },
            "first_session_gauges": dict(_FIRST_SESSION_GAUGES),
        }


def set_activation_funnel_accounts(values: dict[str, int]) -> None:
    """Replace aggregate activation funnel gauges with the latest DB snapshot."""
    with _LOCK:
        _ACTIVATION_FUNNEL_ACCOUNTS.clear()
        _ACTIVATION_FUNNEL_ACCOUNTS.update({
            stage: int(values.get(stage, 0))
            for stage in _ACTIVATION_FUNNEL_STAGES
        })


def set_activation_event_accounts(values: dict[tuple[str, str, str, str], int]) -> None:
    """Replace aggregate activation event account gauges with latest DB snapshot."""
    with _LOCK:
        _ACTIVATION_EVENT_ACCOUNTS.clear()
        _ACTIVATION_EVENT_ACCOUNTS.update({
            (str(event), str(device), str(auth_mode), str(reason)): int(count)
            for (event, device, auth_mode, reason), count in values.items()
        })


def set_first_session_gauges(values: dict[str, int | float | None]) -> None:
    """Replace the label-free completed-cohort snapshot after a successful scan."""
    with _LOCK:
        _FIRST_SESSION_GAUGES.clear()
        _FIRST_SESSION_GAUGES.update(values)


def snapshot_service_metrics() -> dict[str, dict[str, int | float | dict[str, int | float]]]:
    """Return a stable JSON-serializable snapshot of current service metrics."""
    with _LOCK:
        snapshot = {
            **{
                family: {label: {"count": value.count,
                                 "sum_seconds": value.sum_seconds,
                                 "buckets": dict(value.buckets or {})}
                         for label, value in sorted(series.items())}
                for family, series in _HISTOGRAMS.items()
            },
            "http_requests_total": {
                f"{route}|{method}|{status_code}": count
                for (route, method, status_code), count in sorted(_HTTP_REQUESTS_TOTAL.items())
            },
            "mcp_transport_rejections_total": {},
            "mcp_handshake_total": {},
            "mcp_session_retries_total": 0,
            "http_request_latency_seconds": {
                f"{route}|{method}": asdict(aggregate)
                for (route, method), aggregate in sorted(_HTTP_REQUEST_LATENCY_SECONDS.items())
            },
            "auth_failures_total": {
                f"{source}|{reason}": count
                for (source, reason), count in sorted(_AUTH_FAILURES_TOTAL.items())
            },
            "oauth_token_errors_total": {
                f"{error}|{grant_type}": count
                for (error, grant_type), count in sorted(_OAUTH_TOKEN_ERRORS_TOTAL.items())
            },
            "oauth_stale_grant_refresh_total": _OAUTH_STALE_GRANT_REFRESH_TOTAL,
            "upstream_failures_total": {
                f"{target}|{reason}": count
                for (target, reason), count in sorted(_UPSTREAM_FAILURES_TOTAL.items())
            },
            "sentry_delivery_lost_total": dict(sorted(_SENTRY_DELIVERY_LOST_TOTAL.items())),
            "sentry_delivery_accepted_total": _SENTRY_DELIVERY_ACCEPTED_TOTAL,
            "known_issue_lookups_total": {
                f"{tool}|{outcome}|{kind}": count
                for (tool, outcome, kind), count in sorted(_KNOWN_ISSUE_LOOKUPS_TOTAL.items())
            },
            "upstream_requests_total": {
                f"{target}|{status}": count
                for (target, status), count in sorted(_UPSTREAM_REQUESTS_TOTAL.items())
            },
            "upstream_request_latency_seconds": {
                f"{target}|{status}": asdict(aggregate)
                for (target, status), aggregate in sorted(_UPSTREAM_LATENCY_SECONDS.items())
            },
            "tool_calls_total": {
                f"{endpoint}|{method}|{outcome}": count
                for (endpoint, method, outcome), count in sorted(_TOOL_CALLS_TOTAL.items())
            },
            "prompt_requests_total": {
                f"{method}|{prompt}": count
                for (method, prompt), count in sorted(_PROMPT_REQUESTS_TOTAL.items())
            },
            "token_expiry_notice_issued_total": dict(sorted(_TOKEN_EXPIRY_NOTICE_ISSUED_TOTAL.items())),
            "token_expiry_notice_skipped_total": dict(sorted(_TOKEN_EXPIRY_NOTICE_SKIPPED_TOTAL.items())),
            "tool_call_latency_seconds": {
                f"{endpoint}|{method}": asdict(aggregate)
                for (endpoint, method), aggregate in sorted(_TOOL_CALL_LATENCY_SECONDS.items())
            },
            "token_preset_issued_total": dict(sorted(_TOKEN_PRESET_ISSUED_TOTAL.items())),
            "placeholder_argument_rejections_total": dict(
                sorted(_PLACEHOLDER_ARGUMENT_REJECTIONS_TOTAL.items())
            ),
            "rate_limit_backend_degraded_total": dict(
                sorted(_RATE_LIMIT_BACKEND_DEGRADED_TOTAL.items())
            ),
            "sanitizer_failures_total": _SANITIZER_FAILURES_TOTAL,
            "rest_unmapped_read_total": _REST_UNMAPPED_READ_TOTAL,
            "report_export_download_total": dict(sorted(_REPORT_EXPORT_DOWNLOAD_TOTAL.items())),
            "report_export_serve_total": dict(sorted(_REPORT_EXPORT_SERVE_TOTAL.items())),
            "report_ai_long_queued_polls_total": _REPORT_AI_LONG_QUEUED_POLLS_TOTAL,
            "report_ai_stage_stall_polls_total": _REPORT_AI_STAGE_STALL_POLLS_TOTAL,
            "report_ai_jobs_total": dict(sorted(_REPORT_AI_JOBS_TOTAL.items())),
            "report_ai_ratings_total": dict(sorted(_REPORT_AI_RATINGS_TOTAL.items())),
            "report_ai_rating_reminders_total": _REPORT_AI_RATING_REMINDERS_TOTAL,
            "report_ai_rating_purges_total": dict(sorted(_REPORT_AI_RATING_PURGES_TOTAL.items())),
            "report_ai_save_attempts_total": dict(sorted(_REPORT_AI_SAVE_ATTEMPTS_TOTAL.items())),
            "report_ai_job_transitions_total": {
                f"{from_stage}|{to_stage}": count
                for (from_stage, to_stage), count in sorted(_REPORT_AI_JOB_TRANSITIONS_TOTAL.items())
            },
            "report_ai_job_terminal_outcomes_total": dict(
                sorted(_REPORT_AI_JOB_TERMINAL_OUTCOMES_TOTAL.items())
            ),
            "report_ai_empty_preview_guidance_issued_total": _REPORT_AI_EMPTY_PREVIEW_GUIDANCE_ISSUED_TOTAL,
            "report_ai_empty_preview_guidance_jobs_total": _REPORT_AI_EMPTY_PREVIEW_GUIDANCE_JOBS_TOTAL,
            "report_ai_empty_preview_guidance_outcomes_total": dict(sorted(_REPORT_AI_EMPTY_PREVIEW_GUIDANCE_OUTCOMES_TOTAL.items())),
            "report_ai_job_stage_duration_seconds": {
                stage: asdict(aggregate)
                for stage, aggregate in sorted(_REPORT_AI_JOB_STAGE_DURATION_SECONDS.items())
            },
            "report_ai_job_duration_seconds": {
                outcome: asdict(aggregate)
                for outcome, aggregate in sorted(_REPORT_AI_JOB_DURATION_SECONDS.items())
            },
            "report_ai_exports_total": {
                f"{operation}|{outcome}": count
                for (operation, outcome), count in sorted(_REPORT_AI_EXPORTS_TOTAL.items())
            },
            "report_ai_outcomes_by_code_total": {
                f"{operation}|{code}": count
                for (operation, code), count in sorted(_REPORT_AI_OUTCOMES_BY_CODE_TOTAL.items())
            },
            "report_ai_export_duration_seconds": {
                outcome: asdict(aggregate)
                for outcome, aggregate in sorted(_REPORT_AI_EXPORT_DURATION_SECONDS.items())
            },
            "business_events_total": dict(sorted(_BUSINESS_EVENTS_TOTAL.items())),
            "account_last_request_age_hours": {
                str(account_id): age_hours
                for account_id, age_hours in sorted(_ACCOUNT_LAST_REQUEST_AGE_HOURS.items())
            },
            "activation_funnel_accounts": dict(sorted(_ACTIVATION_FUNNEL_ACCOUNTS.items())),
            "first_session_gauges": dict(_FIRST_SESSION_GAUGES),
            "activation_event_accounts": {
                f"{event}|{device}|{auth_mode}|{reason}": count
                for (event, device, auth_mode, reason), count in sorted(
                    _ACTIVATION_EVENT_ACCOUNTS.items()
                )
            },
        }
    try:
        backend = shared_metric_counters.get_backend()
        if backend is not None:
            snapshot.update(backend.snapshot())
            snapshot.update(backend.activation_snapshot())
        else:
            snapshot.update(activation_metric_snapshot())
    except Exception as exc:
        raise shared_metric_counters.SharedMetricsUnavailable(
            "Shared metrics are unavailable"
        ) from exc
    return snapshot


def _escape_label_value(value: object) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def _labels_text(**labels: object) -> str:
    serialized = ",".join(
        f'{name}="{_escape_label_value(value)}"'
        for name, value in labels.items()
    )
    return f"{{{serialized}}}"


def render_prometheus_metrics() -> str:
    """Render current registry snapshot in Prometheus text exposition format."""
    snapshot = snapshot_service_metrics()
    lines = [
        "# HELP vetmanager_prompt_requests_total Successful MCP prompt catalogue appearances (list) and prepared responses (get); neither proves delivery or reading.",
        "# TYPE vetmanager_prompt_requests_total counter",
        "# HELP vetmanager_token_expiry_notice_issued_total Expiry notices appended to prepared tool responses; delivery and reading are not observed.",
        "# TYPE vetmanager_token_expiry_notice_issued_total counter",
        "# HELP vetmanager_token_expiry_notice_skipped_total Successful tool responses without an expiry notice, by bounded reason; ineligible includes absent, inactive, timeless, or out-of-window tokens; claim_recent also includes a concurrent token change indistinguishable without another query.",
        "# TYPE vetmanager_token_expiry_notice_skipped_total counter",
        "# HELP vetmanager_http_requests_total Total observed HTTP requests by route, method, and status code.",
        "# TYPE vetmanager_http_requests_total counter",
        "# HELP vetmanager_mcp_transport_rejections_total Completed MCP transport rejections by HTTP status and bounded reason; session_not_found may also hide a credential mismatch.",
        "# TYPE vetmanager_mcp_transport_rejections_total counter",
        "# HELP vetmanager_mcp_handshake_total MCP handshake attempts by bounded method, auth source, attribution and outcome; no account label.",
        "# TYPE vetmanager_mcp_handshake_total counter",
        "# HELP vetmanager_mcp_session_retries_total Repeated session_not_found rejections for the same presented bearer within 24 hours; aggregate only.",
        "# TYPE vetmanager_mcp_session_retries_total counter",
    ]
    for key, count in snapshot["prompt_requests_total"].items():
        method, prompt = key.split("|", 1)
        lines.append(f"vetmanager_prompt_requests_total{_labels_text(method=method, prompt=prompt)} {count}")
    for threshold, count in snapshot["token_expiry_notice_issued_total"].items():
        lines.append(f"vetmanager_token_expiry_notice_issued_total{_labels_text(threshold=threshold, outcome='appended')} {count}")
    for outcome, count in snapshot["token_expiry_notice_skipped_total"].items():
        lines.append(f"vetmanager_token_expiry_notice_skipped_total{_labels_text(outcome=outcome)} {count}")
    for key, value in snapshot["http_requests_total"].items():
        route, method, status_code = key.split("|", 2)
        lines.append(
            f"vetmanager_http_requests_total"
            f"{_labels_text(route=route, method=method, status_code=status_code)} {value}"
        )
    for key, value in snapshot["mcp_transport_rejections_total"].items():
        status_code, reason = key.split("|", 1)
        lines.append(
            f"vetmanager_mcp_transport_rejections_total"
            f"{_labels_text(status_code=status_code, reason=reason)} {value}"
        )
    for key, value in snapshot["mcp_handshake_total"].items():
        method, source, attribution, outcome = key.split("|", 3)
        lines.append(
            "vetmanager_mcp_handshake_total"
            f"{_labels_text(method=method, auth_source=source, auth_outcome=attribution, outcome=outcome)} {value}"
        )
    lines.append(f"vetmanager_mcp_session_retries_total {snapshot['mcp_session_retries_total']}")

    lines.extend(
        [
            "# HELP vetmanager_http_request_latency_seconds Request latency aggregates for observed HTTP routes.",
            "# TYPE vetmanager_http_request_latency_seconds summary",
            "# HELP vetmanager_http_request_latency_seconds_max Maximum observed HTTP request latency by route and method.",
            "# TYPE vetmanager_http_request_latency_seconds_max gauge",
        ]
    )
    for key, value in snapshot["http_request_latency_seconds"].items():
        route, method = key.split("|", 1)
        labels = _labels_text(route=route, method=method)
        lines.append(f"vetmanager_http_request_latency_seconds_count{labels} {value['count']}")
        lines.append(f"vetmanager_http_request_latency_seconds_sum{labels} {value['sum_seconds']}")
        lines.append(f"vetmanager_http_request_latency_seconds_max{labels} {value['max_seconds']}")

    lines.extend(
        [
            "# HELP vetmanager_auth_failures_total Total auth failures by source and reason.",
            "# TYPE vetmanager_auth_failures_total counter",
        ]
    )
    for key, value in snapshot["auth_failures_total"].items():
        source, reason = key.split("|", 1)
        lines.append(
            f"vetmanager_auth_failures_total"
            f"{_labels_text(source=source, reason=reason)} {value}"
        )

    lines.extend([
        "# HELP vetmanager_oauth_token_errors_total OAuth token refusals by bounded error and grant type.",
        "# TYPE vetmanager_oauth_token_errors_total counter",
    ])
    for key, value in snapshot["oauth_token_errors_total"].items():
        error, grant_type = key.split("|", 1)
        lines.append(f"vetmanager_oauth_token_errors_total{_labels_text(error=error, grant_type=grant_type)} {value}")
    lines.extend([
        "# HELP vetmanager_oauth_stale_grant_refresh_total Daily account signals for revoked grant refresh with active sibling.",
        "# TYPE vetmanager_oauth_stale_grant_refresh_total counter",
    ])
    lines.append(f"vetmanager_oauth_stale_grant_refresh_total {snapshot['oauth_stale_grant_refresh_total']}")

    lines.extend(
        [
            "# HELP vetmanager_upstream_failures_total Total upstream failures by target and reason.",
            "# TYPE vetmanager_upstream_failures_total counter",
        ]
    )
    for key, value in snapshot["upstream_failures_total"].items():
        target, reason = key.split("|", 1)
        lines.append(
            f"vetmanager_upstream_failures_total"
            f"{_labels_text(target=target, reason=reason)} {value}"
        )

    lines.extend([
        "# HELP vetmanager_sentry_delivery_lost_total Sentry error items lost before acceptance by reason.",
        "# TYPE vetmanager_sentry_delivery_lost_total counter",
    ])
    for reason, value in snapshot["sentry_delivery_lost_total"].items():
        lines.append(f"vetmanager_sentry_delivery_lost_total{_labels_text(reason=reason)} {value}")
    lines.extend([
        "# HELP vetmanager_sentry_delivery_accepted_total Sentry error items in HTTP 2xx ingestion responses.",
        "# TYPE vetmanager_sentry_delivery_accepted_total counter",
        f"vetmanager_sentry_delivery_accepted_total {snapshot['sentry_delivery_accepted_total']}",
    ])

    lines.extend(
        [
            "# HELP vetmanager_known_issue_lookups_total Known-issue lookups by tool, outcome and error kind.",
            "# TYPE vetmanager_known_issue_lookups_total counter",
        ]
    )
    for key, value in snapshot["known_issue_lookups_total"].items():
        tool, outcome, kind = key.split("|", 2)
        lines.append(
            f"vetmanager_known_issue_lookups_total"
            f"{_labels_text(tool=tool, outcome=outcome, kind=kind)} {value}"
        )

    lines.extend(
        [
            "# HELP vetmanager_upstream_requests_total Total upstream requests by target and status.",
            "# TYPE vetmanager_upstream_requests_total counter",
        ]
    )
    for key, value in snapshot["upstream_requests_total"].items():
        target, status = key.split("|", 1)
        lines.append(
            f"vetmanager_upstream_requests_total"
            f"{_labels_text(target=target, status=status)} {value}"
        )

    lines.extend(
        [
            "# HELP vetmanager_upstream_request_latency_seconds Upstream request latency by target and status.",
            "# TYPE vetmanager_upstream_request_latency_seconds summary",
            "# HELP vetmanager_upstream_request_latency_seconds_max Maximum observed upstream request latency by target and status.",
            "# TYPE vetmanager_upstream_request_latency_seconds_max gauge",
        ]
    )
    for key, value in snapshot["upstream_request_latency_seconds"].items():
        target, status = key.split("|", 1)
        labels = _labels_text(target=target, status=status)
        lines.append(f"vetmanager_upstream_request_latency_seconds_count{labels} {value['count']}")
        lines.append(f"vetmanager_upstream_request_latency_seconds_sum{labels} {value['sum_seconds']}")
        lines.append(f"vetmanager_upstream_request_latency_seconds_max{labels} {value['max_seconds']}")

    lines.extend(
        [
            "# HELP vetmanager_tool_calls_total Total MCP tool invocations by endpoint, method, outcome.",
            "# TYPE vetmanager_tool_calls_total counter",
        ]
    )
    for key, value in snapshot["tool_calls_total"].items():
        endpoint, method, outcome = key.split("|", 2)
        labels = _labels_text(
            endpoint=endpoint,
            tool=_tool_family_label(endpoint),
            method=method,
            outcome=outcome,
        )
        lines.append(
            f"vetmanager_tool_calls_total"
            f"{labels} {value}"
        )

    lines.extend(
        [
            "# HELP vetmanager_tool_call_latency_seconds MCP tool latency by endpoint and method.",
            "# TYPE vetmanager_tool_call_latency_seconds summary",
            "# HELP vetmanager_tool_call_latency_seconds_max Maximum observed MCP tool latency by endpoint and method.",
            "# TYPE vetmanager_tool_call_latency_seconds_max gauge",
        ]
    )
    for key, value in snapshot["tool_call_latency_seconds"].items():
        endpoint, method = key.split("|", 1)
        labels = _labels_text(
            endpoint=endpoint,
            tool=_tool_family_label(endpoint),
            method=method,
        )
        lines.append(f"vetmanager_tool_call_latency_seconds_count{labels} {value['count']}")
        lines.append(f"vetmanager_tool_call_latency_seconds_sum{labels} {value['sum_seconds']}")
        lines.append(f"vetmanager_tool_call_latency_seconds_max{labels} {value['max_seconds']}")

    lines.extend(
        [
            "# HELP vetmanager_token_preset_issued_total Total issued bearer tokens by access preset.",
            "# TYPE vetmanager_token_preset_issued_total counter",
        ]
    )
    for preset, count in snapshot.get("token_preset_issued_total", {}).items():
        lines.append(
            f"vetmanager_token_preset_issued_total{_labels_text(preset=preset)} {count}"
        )

    lines.extend(
        [
            "# HELP vetmanager_placeholder_argument_rejections_total Tool calls rejected because an argument carried an addressed placeholder.",
            "# TYPE vetmanager_placeholder_argument_rejections_total counter",
        ]
    )
    for tool, count in snapshot.get("placeholder_argument_rejections_total", {}).items():
        lines.append(
            f"vetmanager_placeholder_argument_rejections_total{_labels_text(tool=tool)} {count}"
        )

    lines.extend(
        [
            "# HELP vetmanager_rate_limit_backend_degraded_total Redis rate-limit backend failures that caused fallback or strict-mode rejection.",
            "# TYPE vetmanager_rate_limit_backend_degraded_total counter",
        ]
    )
    for reason, count in snapshot.get("rate_limit_backend_degraded_total", {}).items():
        lines.append(
            f"vetmanager_rate_limit_backend_degraded_total{_labels_text(reason=reason)} {count}"
        )

    lines.extend(
        [
            "# HELP vetmanager_sanitizer_failures_total Total fail-closed depersonalization sanitizer errors.",
            "# TYPE vetmanager_sanitizer_failures_total counter",
            f"vetmanager_sanitizer_failures_total {snapshot.get('sanitizer_failures_total', 0)}",
            "# HELP vetmanager_rest_unmapped_read_total Total reads whose REST path has no required scope mapping.",
            "# TYPE vetmanager_rest_unmapped_read_total counter",
            f"vetmanager_rest_unmapped_read_total {snapshot.get('rest_unmapped_read_total', 0)}",
            "# HELP vetmanager_report_export_download_total Report exports downloaded, cleaned and stored by MCP.",
            "# TYPE vetmanager_report_export_download_total counter",
        ]
    )
    for outcome, count in snapshot.get("report_export_download_total", {}).items():
        lines.append(
            f"vetmanager_report_export_download_total{_labels_text(outcome=outcome)} {count}"
        )
    lines.extend(
        [
            "# HELP vetmanager_report_export_serve_total Requests to the public report export route.",
            "# TYPE vetmanager_report_export_serve_total counter",
        ]
    )
    for outcome, count in snapshot.get("report_export_serve_total", {}).items():
        lines.append(
            f"vetmanager_report_export_serve_total{_labels_text(outcome=outcome)} {count}"
        )

    lines.extend(
        [
            "# HELP vetmanager_report_ai_long_queued_polls_total Total MCP-observed Report AI polls that remained queued for at least the long-queue threshold.",
            "# TYPE vetmanager_report_ai_long_queued_polls_total counter",
            f"vetmanager_report_ai_long_queued_polls_total {snapshot.get('report_ai_long_queued_polls_total', 0)}",
            "# HELP vetmanager_report_ai_stage_stall_polls_total Total MCP-observed Report AI polls where a working stage stopped moving for at least the long-queue threshold.",
            "# TYPE vetmanager_report_ai_stage_stall_polls_total counter",
            f"vetmanager_report_ai_stage_stall_polls_total {snapshot.get('report_ai_stage_stall_polls_total', 0)}",
        ]
    )

    lines.extend([
        "# HELP vetmanager_report_ai_jobs_total Total Report AI job creation attempts by outcome.",
        "# TYPE vetmanager_report_ai_jobs_total counter",
    ])
    for outcome, count in snapshot.get("report_ai_jobs_total", {}).items():
        lines.append(f"vetmanager_report_ai_jobs_total{_labels_text(outcome=outcome)} {count}")

    lines.extend([
        "# HELP vetmanager_report_ai_ratings_total Successful local Report AI ratings by score; repeat ratings count again.",
        "# TYPE vetmanager_report_ai_ratings_total counter",
    ])
    for score, count in snapshot.get("report_ai_ratings_total", {}).items():
        lines.append(f"vetmanager_report_ai_ratings_total{_labels_text(score=score)} {count}")

    lines.extend([
        "# HELP vetmanager_report_ai_rating_reminders_total Rating reminders added to Report AI read responses.",
        "# TYPE vetmanager_report_ai_rating_reminders_total counter",
        f"vetmanager_report_ai_rating_reminders_total {snapshot.get('report_ai_rating_reminders_total', 0)}",
    ])

    lines.extend([
        "# HELP vetmanager_report_ai_rating_purges_total Daily Report AI prompt cleanup runs by outcome.",
        "# TYPE vetmanager_report_ai_rating_purges_total counter",
    ])
    for outcome, count in snapshot.get("report_ai_rating_purges_total", {}).items():
        lines.append(f"vetmanager_report_ai_rating_purges_total{_labels_text(outcome=outcome)} {count}")

    lines.extend([
        "# HELP vetmanager_report_ai_save_attempts_total Report AI save tool attempts by bounded outcome.",
        "# TYPE vetmanager_report_ai_save_attempts_total counter",
    ])
    for outcome, count in snapshot.get("report_ai_save_attempts_total", {}).items():
        lines.append(f"vetmanager_report_ai_save_attempts_total{_labels_text(outcome=outcome)} {count}")

    lines.extend([
        "# HELP vetmanager_report_ai_job_transitions_total MCP-observed Report AI job stage transitions; one job may be observed on more than one slot.",
        "# TYPE vetmanager_report_ai_job_transitions_total counter",
    ])
    for key, count in snapshot.get("report_ai_job_transitions_total", {}).items():
        from_stage, to_stage = key.split("|", 1)
        lines.append(
            f"vetmanager_report_ai_job_transitions_total"
            f"{_labels_text(from_stage=from_stage, to_stage=to_stage)} {count}"
        )

    lines.extend([
        "# HELP vetmanager_report_ai_job_terminal_outcomes_total MCP-observed Report AI terminal outcomes; one job may be observed on more than one slot.",
        "# TYPE vetmanager_report_ai_job_terminal_outcomes_total counter",
    ])
    for outcome, count in snapshot.get("report_ai_job_terminal_outcomes_total", {}).items():
        lines.append(
            f"vetmanager_report_ai_job_terminal_outcomes_total"
            f"{_labels_text(outcome=outcome)} {count}"
        )

    lines.extend([
        "# HELP vetmanager_report_ai_empty_preview_guidance_issued_total Prepared MCP responses with empty-preview guidance; delivery or reading is unverified.",
        "# TYPE vetmanager_report_ai_empty_preview_guidance_issued_total counter",
        f"vetmanager_report_ai_empty_preview_guidance_issued_total {snapshot.get('report_ai_empty_preview_guidance_issued_total', 0)}",
        "# HELP vetmanager_report_ai_empty_preview_guidance_jobs_total Report AI jobs first seen with prepared empty-preview guidance by each slot; cross-slot duplicates remain possible.",
        "# TYPE vetmanager_report_ai_empty_preview_guidance_jobs_total counter",
        f"vetmanager_report_ai_empty_preview_guidance_jobs_total {snapshot.get('report_ai_empty_preview_guidance_jobs_total', 0)}",
        "# HELP vetmanager_report_ai_empty_preview_guidance_outcomes_total MCP-observed outcomes within one hour of first guidance; cross-slot duplicates remain possible, recreated is a same-account heuristic, and abandoned_wait means no observed continuation in the window, not an upstream abandoned job.",
        "# TYPE vetmanager_report_ai_empty_preview_guidance_outcomes_total counter",
    ])
    for outcome in sorted(REPORT_AI_EMPTY_PREVIEW_OUTCOMES):
        lines.append(f"vetmanager_report_ai_empty_preview_guidance_outcomes_total{_labels_text(outcome=outcome)} {snapshot.get('report_ai_empty_preview_guidance_outcomes_total', {}).get(outcome, 0)}")

    for metric_name, snapshot_name, label_name, help_text in (
        (
            "vetmanager_report_ai_job_stage_duration_seconds",
            "report_ai_job_stage_duration_seconds",
            "stage",
            "Completed MCP-observed Report AI stage durations; cross-slot observations may duplicate until job-level deduplication.",
        ),
        (
            "vetmanager_report_ai_job_duration_seconds",
            "report_ai_job_duration_seconds",
            "outcome",
            "Completed MCP-observed Report AI job durations; cross-slot observations may duplicate until job-level deduplication.",
        ),
        (
            "vetmanager_report_ai_export_duration_seconds",
            "report_ai_export_duration_seconds",
            "outcome",
            "Observed Report AI-related export durations.",
        ),
    ):
        lines.extend([
            f"# HELP {metric_name} {help_text}",
            f"# TYPE {metric_name} summary",
            f"# HELP {metric_name}_max Maximum observed duration in seconds for this series.",
            f"# TYPE {metric_name}_max gauge",
        ])
        for label, value in snapshot.get(snapshot_name, {}).items():
            labels = _labels_text(**{label_name: label})
            lines.append(f"{metric_name}_count{labels} {value['count']}")
            lines.append(f"{metric_name}_sum{labels} {value['sum_seconds']}")
            lines.append(f"{metric_name}_max{labels} {value['max_seconds']}")

    lines.extend([
        "# HELP vetmanager_report_ai_exports_total Total Report AI-related export attempts by operation and outcome.",
        "# TYPE vetmanager_report_ai_exports_total counter",
    ])
    for key, count in snapshot.get("report_ai_exports_total", {}).items():
        operation, outcome = key.split("|", 1)
        lines.append(
            f"vetmanager_report_ai_exports_total"
            f"{_labels_text(operation=operation, outcome=outcome)} {count}"
        )

    lines.extend([
        "# HELP vetmanager_report_ai_outcomes_by_code_total Report AI failures by bounded upstream code.",
        "# TYPE vetmanager_report_ai_outcomes_by_code_total counter",
    ])
    for key, count in snapshot.get("report_ai_outcomes_by_code_total", {}).items():
        operation, code = key.split("|", 1)
        lines.append(
            "vetmanager_report_ai_outcomes_by_code_total"
            f"{_labels_text(operation=operation, code=code)} {count}"
        )

    # Stage 110.2: business events counter for product dashboard.
    # `_labels_text` escapes backslash + double-quote per Prometheus text
    # format — safe even if a future caller passes an event_name with
    # unusual characters. Newline injection is not possible because we
    # do not include newlines in event_name values ourselves.
    lines.extend(
        [
            "# HELP vetmanager_business_events_total Business lifecycle events.",
            "# TYPE vetmanager_business_events_total counter",
        ]
    )
    for event_name, count in snapshot.get("business_events_total", {}).items():
        lines.append(
            f"vetmanager_business_events_total{_labels_text(event=event_name)} {count}"
        )

    lines.extend(
        [
            "# HELP vetmanager_account_last_request_age_avg_hours Mean hours since last request for active accounts.",
            "# TYPE vetmanager_account_last_request_age_avg_hours gauge",
            "# HELP vetmanager_account_last_request_age_p95_hours 95th percentile hours since last request for active accounts.",
            "# TYPE vetmanager_account_last_request_age_p95_hours gauge",
        ]
    )
    for suffix in ("avg", "p95"):
        value = snapshot.get(f"account_last_request_age_{suffix}_hours")
        if value is not None:
            lines.append(f"vetmanager_account_last_request_age_{suffix}_hours {value}")

    lines.extend(
        [
            "# HELP vetmanager_activation_funnel_accounts Current aggregate activation funnel account counts by stage.",
            "# TYPE vetmanager_activation_funnel_accounts gauge",
        ]
    )
    for stage, count in snapshot.get("activation_funnel_accounts", {}).items():
        lines.append(
            f"vetmanager_activation_funnel_accounts"
            f"{_labels_text(stage=stage)} {count}"
        )

    lines.extend(
        [
            "# HELP vetmanager_activation_event_accounts New-account activation event account counts by bounded event/device/auth/reason labels.",
            "# TYPE vetmanager_activation_event_accounts gauge",
        ]
    )
    for key, count in snapshot.get("activation_event_accounts", {}).items():
        event, device, auth_mode, reason = str(key).split("|", 3)
        lines.append(
            f"vetmanager_activation_event_accounts"
            f"{_labels_text(event=event, device=device, auth_mode=auth_mode, reason=reason)} {count}"
        )

    first_session_help = {
        "eligible_accounts": "Active accounts in completed 30-day cohort [now-30d, now-7d), measured only after rollout.",
        "report_saved_7d_accounts": "Accounts in completed 30-day cohort with first observed successful Report AI save call within 7 days of first token; read-only accounts normally have no save event but remain in the eligible denominator; measured only after rollout.",
        "tool_success_7d_accounts": "Accounts in completed 30-day cohort with first successful data tool within 7 days of first token; measured only after rollout.",
        "tool_time_median_seconds": "Median seconds to first successful data tool within 7 days for completed 30-day cohort; measured only after rollout.",
    }
    for suffix, help_text in first_session_help.items():
        name = f"vetmanager_first_session_{suffix}"
        lines.extend([f"# HELP {name} {help_text}", f"# TYPE {name} gauge"])
        value = snapshot.get("first_session_gauges", {}).get(suffix)
        if value is not None:
            lines.append(f"{name} {value}")

    # Cache metrics (from request_cache singleton).
    m = REQUEST_CACHE.metrics
    cache_hits = snapshot.get("cache_hits_total", m.hits)
    cache_misses = snapshot.get("cache_misses_total", m.misses)
    cache_invalidations = snapshot.get("cache_invalidations_total", m.invalidations)
    cache_evictions = snapshot.get("cache_evictions_total", m.evictions)
    cache_entries = snapshot.get("cache_entries", REQUEST_CACHE.size)
    lines.extend([
        "# HELP vetmanager_cache_hits_total Total cache hits.",
        "# TYPE vetmanager_cache_hits_total counter",
        f"vetmanager_cache_hits_total {cache_hits}",
        "# HELP vetmanager_cache_misses_total Total cache misses.",
        "# TYPE vetmanager_cache_misses_total counter",
        f"vetmanager_cache_misses_total {cache_misses}",
        "# HELP vetmanager_cache_invalidations_total Total cache tag invalidations.",
        "# TYPE vetmanager_cache_invalidations_total counter",
        f"vetmanager_cache_invalidations_total {cache_invalidations}",
        "# HELP vetmanager_cache_evictions_total Total LRU cache evictions.",
        "# TYPE vetmanager_cache_evictions_total counter",
        f"vetmanager_cache_evictions_total {cache_evictions}",
        "# HELP vetmanager_cache_entries Current number of cached entries.",
        "# TYPE vetmanager_cache_entries gauge",
        f"vetmanager_cache_entries {cache_entries}",
    ])

    histogram_labels = {
        "tool_call_duration_seconds": ("tool", "method"),
        "billing_api_duration_seconds": ("status",),
        "host_resolution_duration_seconds": ("outcome",),
    }
    for family, label_names in histogram_labels.items():
        name = f"vetmanager_{family}"
        lines.extend((f"# HELP {name} Observed duration in seconds.",
                      f"# TYPE {name} histogram"))
        for label_key, aggregate in snapshot[family].items():
            values = label_key.split("|")
            labels = dict(zip(label_names, values))
            for bound, _ in shared_metric_counters.HISTOGRAM_BUCKETS:
                lines.append(f"{name}_bucket{_labels_text(**labels, le=bound)} "
                             f"{aggregate['buckets'][bound]}")
            lines.append(f"{name}_bucket{_labels_text(**labels, le='+Inf')} "
                         f"{aggregate['count']}")
            lines.append(f"{name}_count{_labels_text(**labels)} {aggregate['count']}")
            lines.append(f"{name}_sum{_labels_text(**labels)} {aggregate['sum_seconds']}")

    return "\n".join(lines) + "\n"
