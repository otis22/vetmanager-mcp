"""System routes: landing, health, readiness, metrics."""

from __future__ import annotations

import asyncio
import hmac
import os
import time

from redis.exceptions import RedisError

import activation_telemetry
import storage
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse

from secrets import token_urlsafe

from landing_page import render_landing_page
from observability_logging import RUNTIME_LOGGER, SECURITY_LOGGER
from request_context import get_request_context
from service_metrics import (
    PROMETHEUS_CONTENT_TYPE, activation_metric_snapshot, record_auth_failure,
    render_prometheus_metrics,
)
from shared_metric_counters import SharedMetricsUnavailable
import shared_metric_counters
from shutdown_state import in_flight_writes, is_draining
from tools.report_ai import REPORT_AI_QUEUE_OBSERVATION_TTL_SECONDS

READINESS_CHECK_TIMEOUT_SECONDS = 3.0
ACTIVATION_TELEMETRY_SCAN_TIMEOUT_SECONDS = 2.0
check_storage_readiness = None


def register_system_routes(mcp, *, observed_route, html_response, json_response, plain_text_response, check_storage_readiness):
    globals()["check_storage_readiness"] = check_storage_readiness

    async def _scan_activation_telemetry() -> None:
        backend = shared_metric_counters.get_backend()
        owner = token_urlsafe(16)
        if backend is not None and not await asyncio.to_thread(backend.claim_activation_scan, owner):
            return
        try:
            async with storage.get_session_factory()() as session:
                await activation_telemetry.scan_activation_telemetry(session)
            if backend is not None:
                await asyncio.to_thread(backend.publish_activation_snapshot,
                                        activation_metric_snapshot())
        except Exception:
            if backend is not None:
                await asyncio.to_thread(backend.release_activation_scan, owner)
            raise

    @observed_route(mcp, "/", methods=["GET"], include_in_schema=False)
    async def landing_page(request: Request) -> HTMLResponse:
        nonce = token_urlsafe(16)
        return html_response(
            request,
            render_landing_page(script_nonce=nonce),
            script_nonce=nonce,
        )

    @observed_route(mcp, "/healthz", methods=["GET"], include_in_schema=False)
    async def healthcheck(request: Request) -> JSONResponse:
        return json_response(
            request,
            {
                "status": "ok",
                "probe": "liveness",
                "service": "vetmanager-mcp",
            },
        )

    @observed_route(mcp, "/readyz", methods=["GET"], include_in_schema=False)
    async def readiness_check(request: Request) -> JSONResponse:
        if is_draining():
            return json_response(
                request,
                {"status": "degraded", "probe": "readiness", "service": "vetmanager-mcp",
                 "checks": {"storage": {"status": "failed", "reason": "shutting_down"}},
                 "in_flight_writes": in_flight_writes()},
                status_code=503,
            )
        probe = globals()["check_storage_readiness"]
        if probe is None:
            raise RuntimeError("readiness_check called before register_system_routes installed the probe")
        try:
            is_ready, reason = await asyncio.wait_for(
                probe(),
                timeout=READINESS_CHECK_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            is_ready, reason = False, "storage_check_timeout"
        return json_response(
            request,
            {
                "status": "ok" if is_ready else "degraded",
                "probe": "readiness",
                "service": "vetmanager-mcp",
                "checks": {
                    "storage": {
                        "status": "ok" if is_ready else "failed",
                        "reason": reason,
                    }
                },
            },
            status_code=200 if is_ready else 503,
        )

    @observed_route(mcp, "/metrics", methods=["GET"], include_in_schema=False)
    async def metrics_export(request: Request) -> PlainTextResponse:
        expected = (os.environ.get("METRICS_AUTH_TOKEN") or "").strip()
        if expected:
            header = request.headers.get("authorization", "")
            scheme, _, supplied = header.partition(" ")
            if scheme.lower() != "bearer" or not hmac.compare_digest(
                supplied.strip(), expected
            ):
                record_auth_failure(source="metrics", reason="invalid_token")
                SECURITY_LOGGER.warning(
                    "Metrics authentication failed.",
                    extra={
                        "event_name": "metrics_auth_failed",
                        **get_request_context(request),
                    },
                )
                return plain_text_response(request, "forbidden", status_code=403)
            try:
                await asyncio.wait_for(
                    _scan_activation_telemetry(),
                    timeout=ACTIVATION_TELEMETRY_SCAN_TIMEOUT_SECONDS,
                )
            except Exception as exc:
                RUNTIME_LOGGER.warning(
                    "Activation telemetry scan failed.",
                    extra={
                        "event_name": "activation_telemetry_scan_failed",
                        "error_class": exc.__class__.__name__,
                        **get_request_context(request),
                    },
                )
        try:
            backend = shared_metric_counters.get_backend()
            if backend is not None:
                if expected and not await asyncio.to_thread(backend.activation_snapshot):
                    raise SharedMetricsUnavailable("Activation snapshot is pending")
                await asyncio.wait_for(asyncio.to_thread(
                    backend.cleanup_report_ai_lifecycle, time.monotonic(),
                    REPORT_AI_QUEUE_OBSERVATION_TTL_SECONDS), timeout=2)
                await asyncio.wait_for(asyncio.to_thread(
                    backend.cleanup_report_ai_guidance, time.monotonic(),
                    REPORT_AI_QUEUE_OBSERVATION_TTL_SECONDS), timeout=2)
                await asyncio.wait_for(asyncio.to_thread(
                    backend.cleanup_report_ai_exports, time.monotonic(),
                    REPORT_AI_QUEUE_OBSERVATION_TTL_SECONDS), timeout=2)
            if not await shared_metric_counters.wait_pending(timeout_seconds=2):
                raise SharedMetricsUnavailable("Metric delivery is pending")
            rendered = await asyncio.wait_for(asyncio.to_thread(render_prometheus_metrics),
                                              timeout=3)
        except (SharedMetricsUnavailable, RedisError, asyncio.TimeoutError):
            return plain_text_response(request, "metrics unavailable", status_code=503)
        return plain_text_response(request, rendered, media_type=PROMETHEUS_CONTENT_TYPE)
