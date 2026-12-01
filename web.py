"""Public web routes for landing page and account auth.

This module is the orchestrator — it wires shared helpers to route modules.
Route handlers live in web_routes_system.py, web_routes_auth.py, web_routes_account.py.
HTML rendering lives in web_html.py.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from secrets import token_urlsafe
import time
from urllib.parse import parse_qs, urlsplit
from functools import wraps

from fastmcp import FastMCP
from sqlalchemy import func, select, text
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

from observability_logging import RUNTIME_LOGGER
from oauth_service import live_oauth_grant_ids_for_account, is_broad_oauth_full_access_scope
from request_context import attach_request_context_headers, get_request_context
from secret_manager import get_storage_encryption_key
from service_metrics import record_http_request
from agent_feedback_service import list_owned_feedback
from storage import get_session_factory
from storage_models import (
    ACCOUNT_STATUS_ACTIVE,
    CONNECTION_STATUS_ACTIVE,
    Account,
    ServiceBearerToken,
    TokenUsageStat,
    VetmanagerConnection,
    OAuthClient,
    OAuthGrant,
)
from token_cleanup import scan_token_expiry_warnings, sync_expired_tokens
from tool_access_registry import PRESET_REPORT_AI, infer_token_preset
from vetmanager_auth import VETMANAGER_AUTH_MODE_DOMAIN_API_KEY
from vetmanager_connection_service import (
    INTEGRATION_HEALTH_UNKNOWN,
    evaluate_connection_health,
)
from web_auth import SESSION_COOKIE_NAME, read_account_session_token, clear_account_session_cookie
from web_html import display_access_label, render_account_page
from web_routes_account import register_account_routes
from web_routes_auth import register_auth_routes
from web_routes_export import register_export_routes
from web_routes_oauth import register_oauth_routes
from web_routes_system import register_system_routes
from web_security import (
    CSRF_COOKIE_NAME,
    create_csrf_token,
    ensure_csrf_cookie,
    read_csrf_token,
)


# ── Shared helpers ───────────────────────────────────────────────────────────


def _generate_csp_nonce() -> str:
    return token_urlsafe(16)


def _resolve_csrf_token(request: Request) -> str:
    return read_csrf_token(request.cookies.get(CSRF_COOKIE_NAME)) or create_csrf_token()


def _extract_oauth_redirect_origin(redirect_uri: str) -> str | None:
    """Return the one CSP-safe origin allowed for a validated OAuth callback."""
    if not redirect_uri or not redirect_uri.isascii() or any(char.isspace() for char in redirect_uri):
        return None
    if ";" in redirect_uri or "\\" in redirect_uri:
        return None
    try:
        parsed = urlsplit(redirect_uri)
        port = parsed.port
    except ValueError:
        return None
    scheme = parsed.scheme.lower()
    hostname = parsed.hostname
    if (
        scheme not in {"https", "http"}
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or not all(char.isalnum() or char in ".-:" for char in hostname)
        or (scheme == "http" and hostname.lower() not in {"localhost", "127.0.0.1", "::1"})
    ):
        return None
    host = hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    return f"{scheme}://{host}{f':{port}' if port is not None else ''}"


def _apply_security_headers(
    response: HTMLResponse | RedirectResponse,
    *,
    script_nonce: str | None = None,
    form_action_origins: tuple[str, ...] = (),
) -> None:
    script_src = "script-src 'self'"
    if script_nonce:
        script_src += f" 'nonce-{script_nonce}'"
    form_action = "form-action 'self'"
    if form_action_origins:
        form_action += " " + " ".join(form_action_origins)
    csp = (
        "default-src 'self'; "
        f"{script_src}; "
        # Note: 'unsafe-inline' required for inline style="" attributes in
        # landing_page.py/web.py (~41 occurrences). Tracked as TD-55-02.
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "base-uri 'self'; "
        f"{form_action}; "
        "frame-ancestors 'none'"
    )
    if os.environ.get("WEB_ENABLE_HSTS", "").strip().lower() in {"1", "true", "yes", "on"}:
        csp += "; upgrade-insecure-requests"
    response.headers["Content-Security-Policy"] = csp
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if os.environ.get("WEB_ENABLE_HSTS", "").strip().lower() in {"1", "true", "yes", "on"}:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"


def _apply_no_store_headers(response: HTMLResponse) -> None:
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"


def _html_response(
    request: Request,
    content: str,
    *,
    status_code: int = 200,
    with_csrf_cookie: bool = False,
    csrf_token: str | None = None,
    script_nonce: str | None = None,
    no_store: bool = False,
    form_action_origins: tuple[str, ...] = (),
) -> HTMLResponse:
    response = HTMLResponse(content, status_code=status_code)
    _apply_security_headers(
        response,
        script_nonce=script_nonce,
        form_action_origins=form_action_origins,
    )
    if no_store:
        _apply_no_store_headers(response)
    attach_request_context_headers(response, request)
    if with_csrf_cookie:
        ensure_csrf_cookie(
            response,
            existing_token=csrf_token or request.cookies.get(CSRF_COOKIE_NAME),
        )
    return response


def _redirect_response(
    request: Request,
    *,
    url: str,
    status_code: int = 303,
    with_csrf_cookie: bool = False,
    form_action_origins: tuple[str, ...] = (),
) -> RedirectResponse:
    response = RedirectResponse(url=url, status_code=status_code)
    _apply_security_headers(
        response,
        form_action_origins=form_action_origins,
    )
    attach_request_context_headers(response, request)
    if with_csrf_cookie:
        ensure_csrf_cookie(response, existing_token=request.cookies.get(CSRF_COOKIE_NAME))
    return response


def _json_response(
    request: Request,
    payload: dict,
    *,
    status_code: int = 200,
) -> JSONResponse:
    response = JSONResponse(payload, status_code=status_code)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = "default-src 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    attach_request_context_headers(response, request)
    return response


def _plain_text_response(
    request: Request,
    content: str,
    *,
    status_code: int = 200,
    media_type: str = "text/plain",
) -> PlainTextResponse:
    response = PlainTextResponse(content, status_code=status_code, media_type=media_type)
    response.headers["Cache-Control"] = "no-store"
    attach_request_context_headers(response, request)
    return response


MAX_FORM_PAYLOAD_BYTES = 100 * 1024  # 100 KB

_OAUTH_BROWSER_ROUTES = frozenset({"/oauth/authorize", "/oauth/authorize/consent"})


def _is_protected_browser_route(path: str) -> bool:
    return path == "/account" or path.startswith("/account/") or path in _OAUTH_BROWSER_ROUTES


def _inactive_account_response(request: Request, *, path: str):
    message = "Аккаунт отключён. Обратитесь к администратору."
    if path.startswith("/account/telemetry/") or path == "/account/activation-status":
        response = _json_response(
            request, {"error": "account_inactive", "message": message}, status_code=403
        )
    else:
        response = _html_response(
            request,
            f"<!doctype html><html lang='ru'><meta charset='utf-8'><title>Доступ закрыт</title>"
            f"<main><h1>Доступ закрыт</h1><p>{message}</p></main></html>",
            status_code=403,
            no_store=True,
        )
    clear_account_session_cookie(response)
    return response


class FormPayloadTooLarge(Exception):
    """Raised when form body exceeds MAX_FORM_PAYLOAD_BYTES."""


async def _read_form(request: Request) -> dict[str, str]:
    body = await request.body()
    if len(body) > MAX_FORM_PAYLOAD_BYTES:
        raise FormPayloadTooLarge("Form payload too large.")
    parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True)
    return {key: values[-1] for key, values in parsed.items()}


def _observed_custom_route(
    mcp: FastMCP,
    path: str,
    *,
    methods: list[str],
    include_in_schema: bool = False,
):
    """Register route with automatic HTTP metrics for latency and status totals."""

    def _decorator(func):
        @wraps(func)
        async def _wrapped(request: Request, *args, **kwargs):
            started_at = time.perf_counter()
            status_code = 500
            try:
                if _is_protected_browser_route(path):
                    account_id = read_account_session_token(request.cookies.get(SESSION_COOKIE_NAME))
                    if account_id is not None:
                        async with get_session_factory()() as session:
                            account = await session.get(Account, account_id)
                        if account is None or account.status != ACCOUNT_STATUS_ACTIVE:
                            response = _inactive_account_response(request, path=path)
                            status_code = response.status_code
                            return response
                        request.state.active_account_id = account_id
                response = await func(request, *args, **kwargs)
                status_code = getattr(response, "status_code", 500)
                return response
            except FormPayloadTooLarge:
                status_code = 413
                return _plain_text_response(
                    request,
                    "Payload too large.",
                    status_code=413,
                )
            except HTTPException as exc:
                status_code = exc.status_code
                raise
            except Exception:
                status_code = 500
                RUNTIME_LOGGER.error(
                    "Custom route error.",
                    extra={
                        "event_name": "custom_route_error",
                        "route": path,
                        "method": request.method,
                        "status_code": status_code,
                        **get_request_context(request),
                    },
                    exc_info=True,
                )
                raise
            finally:
                record_http_request(
                    route=path,
                    method=request.method,
                    status_code=status_code,
                    duration_seconds=time.perf_counter() - started_at,
                )

        return mcp.custom_route(path, methods=methods, include_in_schema=include_in_schema)(_wrapped)

    return _decorator


async def _check_storage_readiness() -> tuple[bool, str]:
    try:
        async with get_session_factory()() as session:
            await session.execute(text("SELECT 1"))
    except Exception as exc:
        RUNTIME_LOGGER.warning(
            "Readiness probe detected unavailable storage.",
            extra={
                "event_name": "storage_readiness_failed",
                "error": str(exc),
            },
        )
        return False, "storage_unavailable"
    return True, "ok"


def _get_account_id_from_request(request: Request) -> int | None:
    verified_id = getattr(request.state, "active_account_id", None)
    if verified_id is not None:
        return verified_id
    return read_account_session_token(request.cookies.get(SESSION_COOKIE_NAME))


def _format_dt(value) -> str:
    if value is None:
        return "Не использовался"
    if getattr(value, "tzinfo", None) is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _iso_dt(value) -> str | None:
    """Machine-readable timestamp for `<time datetime>`; the client localises it."""
    if value is None:
        return None
    if getattr(value, "tzinfo", None) is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _load_oauth_grant_scopes(raw_value: str) -> tuple[str, ...]:
    try:
        values = json.loads(raw_value)
    except json.JSONDecodeError:
        return ()
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        return ()
    return tuple(values)


def _summarize_scopes(scopes: tuple[str, ...]) -> str:
    if not scopes:
        return "нет"
    if len(scopes) <= 3:
        return ", ".join(scopes)
    return f"{', '.join(scopes[:3])} +{len(scopes) - 3}"


async def _load_account_dashboard(
    account_id: int,
    *,
    health_override: tuple[str, str] | None = None,
) -> tuple[
    Account | None,
    int,
    int,
    VetmanagerConnection | None,
    str,
    str,
    list[dict[str, str | int]],
    list[dict[str, str | int]],
]:
    async with get_session_factory()() as session:
        # sync_expired_tokens commits internally when it has work; on return the
        # session has no pending state, so the subsequent scan_token_expiry_warnings
        # commit only persists rows it added itself (no phantom-commit coupling).
        await sync_expired_tokens(session, account_id=account_id)
        # Stage 154: best-effort pre-expiry warnings emitted on each dashboard
        # open (token_usage_logs row + per-threshold business event counter).
        # Failures must not block dashboard render.
        try:
            await scan_token_expiry_warnings(session, account_id=account_id)
        except Exception:
            RUNTIME_LOGGER.warning(
                "scan_token_expiry_warnings failed",
                extra={"event_name": "token_expiry_scan_failed", "account_id": account_id},
                exc_info=True,
            )
        account = await session.get(Account, account_id)
        if account is None:
            return None, 0, 0, None, "unknown", "Integration is not configured yet.", [], []

        active_connection_count = await session.scalar(
            select(func.count())
            .select_from(VetmanagerConnection)
            .where(
                VetmanagerConnection.account_id == account.id,
                VetmanagerConnection.status == CONNECTION_STATUS_ACTIVE,
            )
        )
        bearer_token_count = await session.scalar(
            select(func.count())
            .select_from(ServiceBearerToken)
            .where(ServiceBearerToken.account_id == account.id)
        )
        active_connection = await session.scalar(
            select(VetmanagerConnection)
            .where(
                VetmanagerConnection.account_id == account.id,
                VetmanagerConnection.status == CONNECTION_STATUS_ACTIVE,
            )
            .order_by(VetmanagerConnection.id.desc())
        )
        tokens = (
            await session.execute(
                select(ServiceBearerToken)
                .where(ServiceBearerToken.account_id == account.id)
                .order_by(ServiceBearerToken.created_at.desc())
            )
        ).scalars().all()
        usage_by_token_id: dict[int, TokenUsageStat] = {}
        if tokens:
            token_ids = [token.id for token in tokens]
            usage_rows = (
                await session.execute(
                    select(TokenUsageStat).where(TokenUsageStat.bearer_token_id.in_(token_ids))
                )
            ).scalars().all()
            usage_by_token_id = {row.bearer_token_id: row for row in usage_rows}
        token_view = []
        for token in tokens:
            usage = usage_by_token_id.get(token.id)
            inferred_preset = infer_token_preset(token.get_scopes())
            access_label = display_access_label(inferred_preset)
            token_view.append(
                {
                    "id": token.id,
                    "name": token.name,
                    "token_prefix": token.token_prefix,
                    "status": token.status,
                    "expires_at_raw": _iso_dt(token.expires_at),
                    "expires_at": _format_dt(token.expires_at) if token.expires_at else "Без срока",
                    "last_used_at_raw": _iso_dt(
                        token.last_used_at or (usage.last_used_at if usage else None)
                    ),
                    "last_used_at": _format_dt(token.last_used_at or (usage.last_used_at if usage else None)),
                    "request_count": int(usage.request_count if usage else 0),
                    "ip_mask": token.allowed_ip_mask,
                    "access_preset": inferred_preset or "legacy",
                    "access_label": access_label,
                    "privacy_label": (
                        "Очистка включена; остаточные данные возможны" if token.is_depersonalized else "Обычные данные"
                    ),
                }
            )
        grants = (
            await session.execute(
                select(OAuthGrant)
                .where(OAuthGrant.account_id == account.id)
                .order_by(OAuthGrant.created_at.desc())
            )
        ).scalars().all()
        clients_by_id: dict[str, OAuthClient] = {}
        if grants:
            client_ids = sorted({grant.client_id for grant in grants})
            clients = (
                await session.execute(select(OAuthClient).where(OAuthClient.client_id.in_(client_ids)))
            ).scalars().all()
            clients_by_id = {client.client_id: client for client in clients}
        # Stage 260: the rendered state must agree with polling and with the
        # runtime — an active grant whose tokens have all died is not access.
        live_oauth_grant_ids = await live_oauth_grant_ids_for_account(
            session, account_id=account.id, now=datetime.now(timezone.utc)
        )
        oauth_grant_view = []
        for grant in grants:
            client = clients_by_id.get(grant.client_id)
            scopes = _load_oauth_grant_scopes(grant.scopes_json)
            inferred_preset = infer_token_preset(scopes)
            access_label = display_access_label(inferred_preset)
            oauth_grant_view.append(
                {
                    "id": grant.id,
                    "client_name": (client.client_name if client else None) or "ChatGPT",
                    "client_id": grant.client_id,
                    "access_label": access_label,
                    "scope_summary": _summarize_scopes(scopes),
                    "legacy_full_access": grant.access_preset is None and is_broad_oauth_full_access_scope(list(scopes)),
                    "privacy_label": (
                        "Разрешены"
                        if grant.is_depersonalized is False
                        else "Очистка включена; остаточные данные возможны"
                    ),
                    "legacy_privacy": grant.is_depersonalized is None,
                    "status": grant.status,
                    "created_at": _format_dt(grant.created_at),
                    "created_at_raw": _iso_dt(grant.created_at),
                    "last_used_at": _format_dt(grant.last_used_at),
                    "last_used_at_raw": _iso_dt(grant.last_used_at),
                    "has_live_access": grant.id in live_oauth_grant_ids,
                    "connection_id": grant.vetmanager_connection_id,
                    "is_last_used": False,
                }
            )
        # Stage 210 (K-4): nine near-identical ChatGPT rows made "Disconnect" a
        # guess. Mark the one that actually served the most recent request.
        used_views = [
            (grant.last_used_at, view)
            for grant, view in zip(grants, oauth_grant_view)
            if view["status"] == "active" and grant.last_used_at is not None
        ]
        if used_views:
            max(used_views, key=lambda pair: pair[0])[1]["is_last_used"] = True
        integration_health_status = INTEGRATION_HEALTH_UNKNOWN
        integration_health_reason = "Integration is not configured yet."
        if active_connection is not None and health_override is not None:
            integration_health_status, integration_health_reason = health_override
        elif active_connection is not None:
            integration_health_status, integration_health_reason = await evaluate_connection_health(
                active_connection,
                encryption_key=get_storage_encryption_key(),
            )
        return (
            account,
            int(active_connection_count or 0),
            int(bearer_token_count or 0),
            active_connection,
            integration_health_status,
            integration_health_reason,
            token_view,
            oauth_grant_view,
        )


async def _render_account_dashboard_response(
    request: Request,
    account_id: int,
    *,
    status_code: int = 200,
    integration_error: str | None = None,
    integration_success: str | None = None,
    health_override: tuple[str, str] | None = None,
    reauth_retry_allowed: bool = False,
    form_auth_mode: str = VETMANAGER_AUTH_MODE_DOMAIN_API_KEY,
    form_domain: str = "",
    form_vm_login: str = "",
    token_error: str | None = None,
    token_success: str | None = None,
    issued_raw_token: str | None = None,
    token_name: str = "",
    token_expiry_days: str = "30",
    ip_mask: str | None = None,
    token_access_preset: str = PRESET_REPORT_AI,
    token_is_depersonalized: bool = False,
    issued_token_access_label: str | None = None,
    issued_token_privacy_label: str | None = None,
    selected_agent: str = "",
    feedback_error: str | None = None,
    feedback_success: str | None = None,
) -> HTMLResponse | RedirectResponse:
    csrf_token = _resolve_csrf_token(request)
    script_nonce = _generate_csp_nonce()
    (
        account,
        active_connection_count,
        bearer_token_count,
        active_connection,
        integration_health_status,
        integration_health_reason,
        bearer_tokens,
        oauth_grants,
    ) = await _load_account_dashboard(account_id, health_override=health_override)
    if account is None:
        response = _redirect_response(request, url="/login", status_code=303)
        clear_account_session_cookie(response)
        return response
    # Stage 258: an empty manual field means the explicit wildcard default.
    # Do not prefill the browser address: it looks like a chosen restriction
    # and can turn a normal server-to-server token into a dead token.
    default_ip_mask = ip_mask if ip_mask is not None else ""
    raw_cursor = request.query_params.get("before_feedback_id", "")
    before_feedback_id = (int(raw_cursor) if raw_cursor.isascii()
                          and raw_cursor.isdecimal() and len(raw_cursor) <= 18 else None)
    feedback_items, feedback_next_id = await list_owned_feedback(account_id, before_feedback_id)
    return _html_response(
        request,
        render_account_page(
            account,
            csrf_token=csrf_token,
            script_nonce=script_nonce,
            active_connection_count=active_connection_count,
            bearer_token_count=bearer_token_count,
            active_connection=active_connection,
            integration_health_status=integration_health_status,
            integration_health_reason=integration_health_reason,
            bearer_tokens=bearer_tokens,
            oauth_grants=oauth_grants,
            integration_error=integration_error,
            integration_success=integration_success,
            reauth_retry_allowed=reauth_retry_allowed,
            form_auth_mode=form_auth_mode,
            form_domain=form_domain,
            form_vm_login=form_vm_login,
            token_error=token_error,
            token_success=token_success,
            issued_raw_token=issued_raw_token,
            token_name=token_name,
            token_expiry_days=token_expiry_days,
            ip_mask=default_ip_mask,
            token_access_preset=token_access_preset,
            token_is_depersonalized=token_is_depersonalized,
            issued_token_access_label=issued_token_access_label,
            issued_token_privacy_label=issued_token_privacy_label,
            selected_agent=selected_agent,
            feedback_error=feedback_error,
            feedback_success=feedback_success,
            feedback_items=feedback_items,
            feedback_next_id=feedback_next_id,
        ),
        status_code=status_code,
        with_csrf_cookie=True,
        csrf_token=csrf_token,
        script_nonce=script_nonce,
        no_store=True,
    )


# ── Route registration orchestrator ─────────────────────────────────────────


def register_web_routes(mcp: FastMCP) -> None:
    """Register public web routes on top of the MCP HTTP app."""

    register_system_routes(
        mcp,
        observed_route=_observed_custom_route,
        html_response=_html_response,
        json_response=_json_response,
        plain_text_response=_plain_text_response,
        check_storage_readiness=_check_storage_readiness,
    )

    register_auth_routes(
        mcp,
        observed_route=_observed_custom_route,
        html_response=_html_response,
        redirect_response=_redirect_response,
        read_form=_read_form,
        resolve_csrf_token=_resolve_csrf_token,
    )

    register_oauth_routes(
        mcp,
        observed_route=_observed_custom_route,
        html_response=_html_response,
        json_response=_json_response,
        redirect_response=_redirect_response,
        read_form=_read_form,
        form_payload_too_large=FormPayloadTooLarge,
        get_account_id_from_request=_get_account_id_from_request,
        resolve_csrf_token=_resolve_csrf_token,
        extract_redirect_origin=_extract_oauth_redirect_origin,
        generate_csp_nonce=_generate_csp_nonce,
    )

    register_export_routes(
        mcp,
        observed_route=_observed_custom_route,
        plain_text_response=_plain_text_response,
    )

    register_account_routes(
        mcp,
        observed_route=_observed_custom_route,
        redirect_response=_redirect_response,
        read_form=_read_form,
        get_account_id_from_request=_get_account_id_from_request,
        render_account_dashboard_response=_render_account_dashboard_response,
        load_account_dashboard=_load_account_dashboard,
        json_response=_json_response,
    )
