"""OAuth discovery routes for ChatGPT-compatible MCP linking."""

from __future__ import annotations

import asyncio
import re
import time

from fastmcp import FastMCP
from sqlalchemy import select
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse
from urllib.parse import quote

from exceptions import RateLimitError
from oauth_metadata import (
    build_authorization_server_metadata,
    build_protected_resource_metadata,
)
from oauth_service import (
    OAUTH_DCR_MAX_BODY_BYTES,
    OAuthRequestError,
    claim_stale_oauth_refresh,
    build_authorization_redirect_uri,
    create_oauth_authorization_code,
    exchange_oauth_token,
    narrow_oauth_authorize_request_scope,
    read_oauth_authorize_request,
    register_oauth_client,
    default_oauth_consent_access_preset,
    sign_oauth_authorize_request,
    validate_oauth_authorize_request,
)
from storage import get_session_factory
from storage_models import CONNECTION_STATUS_ACTIVE, OAuthGrant, VetmanagerConnection
from observability_logging import RUNTIME_LOGGER
from service_metrics import record_oauth_stale_grant_refresh, record_oauth_token_error
from web_html import OAuthGrantUsage, render_oauth_consent_page
from web_security import (
    CSRF_FIELD_NAME,
    consume_rate_limit,
    get_rate_limit_config,
    get_request_ip,
    validate_csrf_request,
)


async def _load_oauth_grant_usage(
    account_id: int, client_id: str, connection_ids: list[int],
) -> dict[int, OAuthGrantUsage] | None:
    """Read the latest successful bearer authentication per eligible connection."""
    latest_grant_id = (
        select(OAuthGrant.id)
        .where(
            OAuthGrant.account_id == account_id,
            OAuthGrant.client_id == client_id,
            OAuthGrant.vetmanager_connection_id == VetmanagerConnection.id,
            OAuthGrant.last_used_at.is_not(None),
        )
        .order_by(OAuthGrant.last_used_at.desc(), OAuthGrant.id.desc())
        .limit(1)
        .correlate(VetmanagerConnection)
        .scalar_subquery()
    )
    statement = (
        select(VetmanagerConnection.id, OAuthGrant.access_preset, OAuthGrant.last_used_at, OAuthGrant.status)
        .select_from(VetmanagerConnection)
        .join(OAuthGrant, OAuthGrant.id == latest_grant_id)
        .where(
            VetmanagerConnection.id.in_(connection_ids),
            VetmanagerConnection.account_id == account_id,
            VetmanagerConnection.status == CONNECTION_STATUS_ACTIVE,
        )
    )
    try:
        async with asyncio.timeout(0.5):
            async with get_session_factory()() as session:
                rows = (await session.execute(statement)).all()
    except Exception as exc:
        RUNTIME_LOGGER.warning("OAuth consent usage snapshot unavailable", extra={
            "event_name": "oauth_consent_usage_unavailable", "error_class": type(exc).__name__,
        })
        return None
    return {connection_id: OAuthGrantUsage(preset, used_at, status)
            for connection_id, preset, used_at, status in rows}


def register_oauth_routes(
    mcp: FastMCP,
    *,
    observed_route,
    html_response,
    json_response,
    redirect_response,
    read_form,
    form_payload_too_large: type[Exception],
    get_account_id_from_request,
    resolve_csrf_token,
    extract_redirect_origin,
    generate_csp_nonce,
) -> None:
    """Register public OAuth discovery routes."""

    noisy_log_at = {"invalid_content_type": 0.0, "rate_limited": 0.0,
                    "invalid_form": 0.0}

    def record_token_rejection(error: str, grant_type: str = "", client_id: str = "",
                               grant_id: int | None = None, *, noisy: str | None = None) -> None:
        bounded_error, bounded_type = record_oauth_token_error(
            error=error, grant_type=grant_type)
        if noisy is not None:
            now = time.monotonic()
            if now - noisy_log_at[noisy] < 60:
                return
            noisy_log_at[noisy] = now
        safe_client_id = (client_id if re.fullmatch(r"vm_oc_[A-Za-z0-9_-]{1,64}", client_id)
                          else None)
        RUNTIME_LOGGER.info("OAuth token rejected", extra={
            "event_name": "oauth_token_rejected", "error": bounded_error,
            "grant_type": bounded_type, "client_id": safe_client_id,
            "grant_id": grant_id,
        })

    @observed_route(
        mcp,
        "/.well-known/oauth-protected-resource",
        methods=["GET"],
        include_in_schema=False,
    )
    async def oauth_protected_resource(request: Request) -> JSONResponse:
        return json_response(request, build_protected_resource_metadata())

    @observed_route(
        mcp,
        "/.well-known/oauth-protected-resource/mcp",
        methods=["GET"],
        include_in_schema=False,
    )
    async def oauth_protected_resource_mcp(request: Request) -> JSONResponse:
        return json_response(request, build_protected_resource_metadata())

    @observed_route(
        mcp,
        "/.well-known/oauth-authorization-server",
        methods=["GET"],
        include_in_schema=False,
    )
    async def oauth_authorization_server(request: Request) -> JSONResponse:
        return json_response(request, build_authorization_server_metadata())

    @observed_route(
        mcp,
        "/.well-known/openid-configuration",
        methods=["GET"],
        include_in_schema=False,
    )
    async def openid_configuration(request: Request) -> JSONResponse:
        return json_response(request, build_authorization_server_metadata())

    @observed_route(
        mcp,
        "/oauth/register",
        methods=["POST"],
        include_in_schema=False,
    )
    async def oauth_register(request: Request) -> JSONResponse:
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            return json_response(
                request,
                {
                    "error": "invalid_request",
                    "error_description": "Content-Type must be application/json.",
                },
                status_code=415,
            )

        body = await request.body()
        if len(body) > OAUTH_DCR_MAX_BODY_BYTES:
            return json_response(
                request,
                {
                    "error": "invalid_request",
                    "error_description": "JSON body is too large.",
                },
                status_code=413,
            )

        limit, window_seconds = get_rate_limit_config(
            "OAUTH_DCR_RATE_LIMIT",
            default_attempts=30,
            default_window_seconds=60,
        )
        try:
            await consume_rate_limit(
                "oauth_dcr",
                get_request_ip(request),
                limit=limit,
                window_seconds=window_seconds,
            )
        except RateLimitError:
            return json_response(
                request,
                {
                    "error": "temporarily_unavailable",
                    "error_description": "Too many registration attempts.",
                },
                status_code=429,
            )

        try:
            payload = await request.json()
        except Exception:
            return json_response(
                request,
                {
                    "error": "invalid_request",
                    "error_description": "Malformed JSON body.",
                },
                status_code=400,
            )

        try:
            async with get_session_factory()() as session:
                response_payload = await register_oauth_client(session, payload)
        except OAuthRequestError as exc:
            return json_response(
                request,
                {
                    "error": exc.error,
                    "error_description": exc.description,
                },
                status_code=exc.status_code,
            )

        return json_response(request, response_payload, status_code=201)

    @observed_route(
        mcp,
        "/oauth/authorize",
        methods=["GET"],
        include_in_schema=False,
    )
    async def oauth_authorize(request: Request) -> HTMLResponse | RedirectResponse | JSONResponse:
        try:
            async with get_session_factory()() as session:
                request_data = await validate_oauth_authorize_request(session, request.query_params)
        except OAuthRequestError as exc:
            return json_response(
                request,
                {
                    "error": exc.error,
                    "error_description": exc.description,
                },
                status_code=exc.status_code,
            )
        form_action_origin = extract_redirect_origin(request_data["redirect_uri"])

        account_id = get_account_id_from_request(request)
        if account_id is None:
            next_url = request.url.path
            if request.url.query:
                next_url = f"{next_url}?{request.url.query}"
            return redirect_response(request, url=f"/login?next={quote(next_url, safe='')}", status_code=303)

        async with get_session_factory()() as session:
            connections = (
                await session.execute(
                    select(VetmanagerConnection)
                    .where(
                        VetmanagerConnection.account_id == account_id,
                        VetmanagerConnection.status == CONNECTION_STATUS_ACTIVE,
                    )
                    .order_by(VetmanagerConnection.id.asc())
                )
            ).scalars().all()
        if not connections:
            script_nonce = generate_csp_nonce()
            return html_response(
                request,
                render_oauth_consent_page(
                    csrf_token=resolve_csrf_token(request),
                    request_state="",
                    client_name=request_data["client_name"],
                    connections=[],
                    error="No active Vetmanager connection is available for this account.",
                    script_nonce=script_nonce,
                ),
                status_code=400,
                with_csrf_cookie=True,
                csrf_token=resolve_csrf_token(request),
                no_store=True,
                script_nonce=script_nonce,
                form_action_origins=(form_action_origin,) if form_action_origin else (),
            )

        grant_usage = await _load_oauth_grant_usage(
            account_id, request_data["client_id"], [connection.id for connection in connections],
        )
        csrf_token = resolve_csrf_token(request)
        script_nonce = generate_csp_nonce()
        return html_response(
            request,
            render_oauth_consent_page(
                csrf_token=csrf_token,
                request_state=sign_oauth_authorize_request(request_data),
                client_name=request_data["client_name"],
                connections=[
                    {
                        "id": connection.id,
                        "domain": connection.domain or "n/a",
                        "auth_mode": connection.auth_mode,
                    }
                    for connection in connections
                ],
                selected_access_preset=default_oauth_consent_access_preset(),
                script_nonce=script_nonce,
                grant_usage=grant_usage,
            ),
            with_csrf_cookie=True,
            csrf_token=csrf_token,
            no_store=True,
            script_nonce=script_nonce,
            form_action_origins=(form_action_origin,) if form_action_origin else (),
        )

    @observed_route(
        mcp,
        "/oauth/authorize/consent",
        methods=["POST"],
        include_in_schema=False,
    )
    async def oauth_authorize_consent(request: Request) -> HTMLResponse | RedirectResponse:
        form = await read_form(request)
        request_data: dict = {}
        try:
            validate_csrf_request(request, form.get(CSRF_FIELD_NAME))
            request_data = read_oauth_authorize_request(form.get("request_state", ""))
            connection_id = int(form.get("connection_id", ""))
            request_data = narrow_oauth_authorize_request_scope(
                request_data,
                access_preset=form.get("access_preset", ""),
                confirm_full_access=form.get("confirm_full_access") == "1",
                privacy_mode=form.get("privacy_mode", "depersonalized"),
            )
        except (OAuthRequestError, ValueError) as exc:
            csrf_token = resolve_csrf_token(request)
            script_nonce = generate_csp_nonce()
            return html_response(
                request,
                render_oauth_consent_page(
                    csrf_token=csrf_token,
                    request_state=form.get("request_state", ""),
                    client_name=str(request_data.get("client_name") or ""),
                    connections=[],
                    error=str(exc),
                    selected_access_preset=form.get("access_preset") or default_oauth_consent_access_preset(),
                    selected_privacy_mode=form.get("privacy_mode", "depersonalized"),
                    script_nonce=script_nonce,
                ),
                status_code=400,
                with_csrf_cookie=True,
                csrf_token=csrf_token,
                no_store=True,
                script_nonce=script_nonce,
            )

        form_action_origin = extract_redirect_origin(request_data["redirect_uri"])

        account_id = get_account_id_from_request(request)
        if account_id is None:
            return redirect_response(request, url="/login", status_code=303)

        async with get_session_factory()() as session:
            connection = await session.scalar(
                select(VetmanagerConnection).where(
                    VetmanagerConnection.id == connection_id,
                    VetmanagerConnection.account_id == account_id,
                    VetmanagerConnection.status == CONNECTION_STATUS_ACTIVE,
                )
            )
            if connection is None:
                csrf_token = resolve_csrf_token(request)
                script_nonce = generate_csp_nonce()
                return html_response(
                    request,
                    render_oauth_consent_page(
                        csrf_token=csrf_token,
                        request_state=form.get("request_state", ""),
                        client_name=str(request_data.get("client_name") or ""),
                        connections=[],
                        error="Selected Vetmanager connection is not active.",
                        selected_access_preset=str(
                            request_data.get("access_preset") or default_oauth_consent_access_preset()
                        ),
                        selected_privacy_mode=str(request_data.get("privacy_mode") or "depersonalized"),
                        script_nonce=script_nonce,
                    ),
                    status_code=400,
                    with_csrf_cookie=True,
                    csrf_token=csrf_token,
                    no_store=True,
                    script_nonce=script_nonce,
                    form_action_origins=(form_action_origin,) if form_action_origin else (),
                )
            raw_code = await create_oauth_authorization_code(
                session,
                request_data,
                account_id=account_id,
                vetmanager_connection_id=connection.id,
            )

        return redirect_response(
            request,
            url=build_authorization_redirect_uri(
                request_data["redirect_uri"],
                code=raw_code,
                state=str(request_data.get("state") or ""),
            ),
            status_code=303,
            form_action_origins=(form_action_origin,) if form_action_origin else (),
        )

    @observed_route(
        mcp,
        "/oauth/token",
        methods=["POST"],
        include_in_schema=False,
    )
    async def oauth_token(request: Request) -> JSONResponse:
        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/x-www-form-urlencoded":
            record_token_rejection("invalid_request", noisy="invalid_content_type")
            return json_response(
                request,
                {
                    "error": "invalid_request",
                    "error_description": "Content-Type must be application/x-www-form-urlencoded.",
                },
                status_code=415,
            )

        try:
            form = await read_form(request)
        except (form_payload_too_large, UnicodeDecodeError):
            record_token_rejection("invalid_request", noisy="invalid_form")
            raise
        limit, window_seconds = get_rate_limit_config(
            "OAUTH_TOKEN_RATE_LIMIT",
            default_attempts=60,
            default_window_seconds=60,
        )
        try:
            await consume_rate_limit(
                "oauth_token",
                get_request_ip(request),
                limit=limit,
                window_seconds=window_seconds,
            )
        except RateLimitError:
            record_token_rejection("temporarily_unavailable", form.get("grant_type", ""),
                                   form.get("client_id", ""), noisy="rate_limited")
            return json_response(
                request,
                {
                    "error": "temporarily_unavailable",
                    "error_description": "Too many token requests.",
                },
                status_code=429,
            )

        try:
            async with get_session_factory()() as session:
                payload = await exchange_oauth_token(session, form)
        except OAuthRequestError as exc:
            record_token_rejection(exc.error, form.get("grant_type", ""),
                                   form.get("client_id", ""), exc.grant_id)
            if exc.stale_account_id is not None and exc.grant_id is not None:
                try:
                    async with get_session_factory()() as signal_session:
                        claimed = await claim_stale_oauth_refresh(
                            signal_session, account_id=exc.stale_account_id,
                            client_id=form["client_id"], old_grant_id=exc.grant_id)
                    if claimed:
                        RUNTIME_LOGGER.info("Stale OAuth refresh grant", extra={
                            "event_name": "oauth_stale_grant_refresh",
                            "account_id": exc.stale_account_id,
                            "client_id": form["client_id"], "grant_id": exc.grant_id,
                        })
                        record_oauth_stale_grant_refresh()
                except Exception as signal_exc:
                    RUNTIME_LOGGER.warning("Stale OAuth refresh signal failed", extra={
                        "event_name": "oauth_stale_grant_refresh_failed",
                        "error_class": type(signal_exc).__name__,
                    })
            return json_response(
                request,
                {
                    "error": exc.error,
                    "error_description": exc.description,
                },
                status_code=exc.status_code,
            )
        return json_response(request, payload)
