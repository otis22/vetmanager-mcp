"""Auth routes: register, login, logout."""

from __future__ import annotations

from urllib.parse import parse_qsl

from starlette.requests import ClientDisconnect, Request
from starlette.responses import HTMLResponse, RedirectResponse

from exceptions import RateLimitError
from oauth_metadata import is_ru_public_site
from observability_logging import RUNTIME_LOGGER
from privacy_utils import REGISTRATION_ADDRESS_PATH
from registration_hint import (
    REGION_LABELS,
    RegistrationHintConfig,
    get_registration_hint_config,
    recommend_registration_region,
)
from request_context import get_current_request_context
from service_metrics import record_auth_failure, record_business_event
from storage import get_session_factory
from web_auth import (
    authenticate_account,
    clear_account_session_cookie,
    normalize_account_email,
    register_account,
    set_account_session_cookie,
)
from web_html import RegistrationHintView, render_login_page, render_register_page
from web_security import (
    CSRF_FIELD_NAME,
    check_rate_limit,
    clear_rate_limit_key,
    consume_rate_limit,
    get_rate_limit_config,
    get_request_ip,
    validate_csrf_request,
)


def _safe_next_url(raw_value: str | None) -> str:
    value = (raw_value or "").strip()
    if not value or not value.startswith("/") or value.startswith("//"):
        return ""
    if "\r" in value or "\n" in value or "\x00" in value:
        return ""
    return value


def _selected_agent(raw_value: str | None) -> str:
    value = (raw_value or "").strip().lower()
    return value if value in {"chatgpt", "claude", "manus"} else ""


async def _read_registration_hint_form(request: Request) -> dict[str, str] | None:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/x-www-form-urlencoded":
        return None
    body = bytearray()
    try:
        async for part in request.stream():
            if len(body) + len(part) > 4096:
                return None
            body.extend(part)
        pairs = parse_qsl(body.decode("utf-8"), max_num_fields=3, errors="strict")
    except (ValueError, ClientDisconnect):
        return None
    data = dict(pairs)
    return data if len(data) == len(pairs) else None


def _registration_hint_view(
    config: RegistrationHintConfig | None, agent: str, *,
    recommendation: str | None = None, notice: str = "",
) -> RegistrationHintView | None:
    if config is None:
        return None
    example = "moya-klinika.vetmanager2.ru"
    if config.region == "eu":
        example = "moya-klinika.vetmanager.cloud"
        if config.drcloudy_example_confirmed:
            example += " или moya-klinika.drcloudy.com"
    if recommendation is None or recommendation == config.region:
        return RegistrationHintView(example, notice)
    destination = f"{config.origins[recommendation]}/register"
    if agent:
        destination += f"?agent={agent}"
    return RegistrationHintView(example, notice, destination, REGION_LABELS[recommendation])


def register_auth_routes(
    mcp,
    *,
    observed_route,
    html_response,
    redirect_response,
    read_form,
    resolve_csrf_token,
):
    def _render_registration(
        request: Request, *, agent: str = "", status_code: int = 200,
        hint: RegistrationHintView | None = None, error: str | None = None,
        email: str = "",
    ) -> HTMLResponse:
        csrf_token = resolve_csrf_token(request)
        return html_response(
            request,
            render_register_page(csrf_token=csrf_token, selected_agent=agent, hint=hint,
                                 error=error, email=email),
            with_csrf_cookie=True, csrf_token=csrf_token, status_code=status_code, no_store=True,
        )

    @observed_route(mcp, "/register", methods=["GET"], include_in_schema=False)
    async def register_page(request: Request) -> HTMLResponse:
        agent = _selected_agent(request.query_params.get("agent"))
        return _render_registration(
            request, agent=agent, hint=_registration_hint_view(get_registration_hint_config(), agent),
        )

    @observed_route(mcp, REGISTRATION_ADDRESS_PATH, methods=["POST"], include_in_schema=False)
    async def register_clinic_address(request: Request) -> HTMLResponse:
        config = get_registration_hint_config()
        data = await _read_registration_hint_form(request)
        if data is None:
            return _render_registration(
                request, status_code=400, hint=_registration_hint_view(config, ""),
            )
        agent = _selected_agent(data.get("agent"))

        def respond(status_code: int, notice: str = "", recommendation: str | None = None):
            return _render_registration(
                request, agent=agent, status_code=status_code,
                hint=_registration_hint_view(config, agent, notice=notice, recommendation=recommendation),
            )

        if config is None:
            return respond(200)
        try:
            validate_csrf_request(request, data.get(CSRF_FIELD_NAME))
        except ValueError:
            return respond(403, "Обновите страницу и повторите проверку адреса.")
        try:
            await consume_rate_limit(
                "register_address_ip", get_request_ip(request),
                limit=6, window_seconds=60, require_redis=True,
            )
            await consume_rate_limit(
                "register_address_global", "all",
                limit=30, window_seconds=60, require_redis=True,
            )
        except RateLimitError:
            return respond(429, "Слишком много проверок адреса. Повторите через минуту.")
        except Exception:
            return respond(503, "Проверка адреса временно недоступна.")
        try:
            region = await recommend_registration_region(config, data.get("clinic_address", ""))
        except Exception:
            return respond(503, "Проверка адреса временно недоступна.")
        if region is None:
            return respond(200, "Не удалось определить сервис. Проверьте адрес или обратитесь в поддержку.")
        if region == config.region:
            return respond(200, "Продолжите регистрацию ниже.")
        return respond(200, f"Для вашего кабинета подходит {REGION_LABELS[region]}.", region)

    @observed_route(mcp, "/register", methods=["POST"], include_in_schema=False)
    async def register_submit(request: Request) -> HTMLResponse | RedirectResponse:
        form = await read_form(request)
        selected_agent = _selected_agent(form.get("agent"))
        hint = _registration_hint_view(get_registration_hint_config(), selected_agent)
        try:
            validate_csrf_request(request, form.get(CSRF_FIELD_NAME))
        except ValueError as exc:
            return _render_registration(
                request, status_code=403, agent=selected_agent, hint=hint,
                error=str(exc), email=form.get("email", ""),
            )

        register_limit, register_window = get_rate_limit_config(
            "WEB_REGISTER_RATE_LIMIT",
            default_attempts=10,
            default_window_seconds=60,
        )
        register_key = get_request_ip(request)
        register_email_key = f"email:{normalize_account_email(form.get('email', ''))}"
        try:
            await consume_rate_limit(
                "register",
                register_key,
                limit=register_limit,
                window_seconds=register_window,
            )
            await consume_rate_limit(
                "register_email",
                register_email_key,
                limit=3,
                window_seconds=3600,
            )
        except RateLimitError:
            record_auth_failure(source="web_register", reason="rate_limited")
            return _render_registration(
                request, status_code=429, agent=selected_agent, hint=hint,
                error="Too many registration attempts.", email=form.get("email", ""),
            )

        async with get_session_factory()() as session:
            try:
                account = await register_account(
                    session,
                    email=form.get("email", ""),
                    password=form.get("password", ""),
                )
            except ValueError as exc:
                record_auth_failure(source="web_register", reason="validation_error")
                return _render_registration(
                    request, status_code=400, agent=selected_agent, hint=hint,
                    error=str(exc), email=form.get("email", ""),
                )

        _ctx = get_current_request_context() or {}
        RUNTIME_LOGGER.info(
            "Account registered",
            extra={
                "event_name": "account_registered",
                "account_id": account.id,
                "correlation_id": _ctx.get("correlation_id"),
            },
        )
        record_business_event("account_registered")

        destination = f"/account?agent={selected_agent}" if selected_agent else "/account"
        response = redirect_response(request, url=destination, status_code=303)
        set_account_session_cookie(response, account.id)
        return response

    @observed_route(mcp, "/login", methods=["GET"], include_in_schema=False)
    async def login_page(request: Request) -> HTMLResponse:
        csrf_token = resolve_csrf_token(request)
        agent = _selected_agent(request.query_params.get("agent"))
        return html_response(
            request,
            render_login_page(
                csrf_token=csrf_token,
                next_url=_safe_next_url(request.query_params.get("next")),
                selected_chatgpt=agent == "chatgpt" and is_ru_public_site(),
            ),
            with_csrf_cookie=True,
            csrf_token=csrf_token,
        )

    @observed_route(mcp, "/login", methods=["POST"], include_in_schema=False)
    async def login_submit(request: Request) -> HTMLResponse | RedirectResponse:
        form = await read_form(request)
        selected_chatgpt = _selected_agent(form.get("agent")) == "chatgpt" and is_ru_public_site()
        next_url = _safe_next_url(form.get("next"))
        try:
            validate_csrf_request(request, form.get(CSRF_FIELD_NAME))
        except ValueError as exc:
            csrf_token = resolve_csrf_token(request)
            return html_response(
                request,
                render_login_page(
                    csrf_token=csrf_token,
                    error=str(exc),
                    email=form.get("email", ""),
                    next_url=next_url,
                    selected_chatgpt=selected_chatgpt,
                ),
                status_code=403,
                with_csrf_cookie=True,
                csrf_token=csrf_token,
            )

        login_limit, login_window = get_rate_limit_config(
            "WEB_LOGIN_RATE_LIMIT",
            default_attempts=5,
            default_window_seconds=60,
        )
        login_key = f"{get_request_ip(request)}:{normalize_account_email(form.get('email', ''))}"
        lockout_email_key = f"email:{normalize_account_email(form.get('email', ''))}"
        try:
            await check_rate_limit(
                "login",
                login_key,
                limit=login_limit,
                window_seconds=login_window,
            )
            await check_rate_limit(
                "login_lockout",
                lockout_email_key,
                limit=10,
                window_seconds=900,
            )
        except RateLimitError:
            record_auth_failure(source="web_login", reason="rate_limited")
            csrf_token = resolve_csrf_token(request)
            return html_response(
                request,
                render_login_page(
                    csrf_token=csrf_token,
                    error="Too many login attempts.",
                    email=form.get("email", ""),
                    next_url=next_url,
                    selected_chatgpt=selected_chatgpt,
                ),
                status_code=429,
                with_csrf_cookie=True,
                csrf_token=csrf_token,
            )

        async with get_session_factory()() as session:
            account = await authenticate_account(
                session,
                email=form.get("email", ""),
                password=form.get("password", ""),
            )

        if account is None:
            csrf_token = resolve_csrf_token(request)
            try:
                await consume_rate_limit(
                    "login",
                    login_key,
                    limit=login_limit,
                    window_seconds=login_window,
                )
                await consume_rate_limit(
                    "login_lockout",
                    lockout_email_key,
                    limit=10,
                    window_seconds=900,
                )
            except RateLimitError:
                record_auth_failure(source="web_login", reason="rate_limited")
                return html_response(
                    request,
                    render_login_page(
                        csrf_token=csrf_token,
                        error="Too many login attempts.",
                        email=form.get("email", ""),
                        next_url=next_url,
                        selected_chatgpt=selected_chatgpt,
                    ),
                    status_code=429,
                    with_csrf_cookie=True,
                    csrf_token=csrf_token,
                )
            record_auth_failure(source="web_login", reason="invalid_credentials")
            return html_response(
                request,
                render_login_page(
                    csrf_token=csrf_token,
                    error="Invalid email or password.",
                    email=form.get("email", ""),
                    next_url=next_url,
                    selected_chatgpt=selected_chatgpt,
                ),
                status_code=401,
                with_csrf_cookie=True,
                csrf_token=csrf_token,
            )

        await clear_rate_limit_key("login", login_key)
        await clear_rate_limit_key("login_lockout", lockout_email_key)
        _ctx = get_current_request_context() or {}
        RUNTIME_LOGGER.info(
            "Web login succeeded",
            extra={
                "event_name": "web_login_succeeded",
                "account_id": account.id,
                "correlation_id": _ctx.get("correlation_id"),
            },
        )
        record_business_event("web_login_succeeded")
        destination = next_url or ("/account?agent=chatgpt" if selected_chatgpt else "/account")
        response = redirect_response(
            request,
            url=destination,
            status_code=303,
        )
        set_account_session_cookie(response, account.id)
        return response

    @observed_route(mcp, "/logout", methods=["POST"], include_in_schema=False)
    async def logout_submit(request: Request) -> HTMLResponse | RedirectResponse:
        form = await read_form(request)
        try:
            validate_csrf_request(request, form.get(CSRF_FIELD_NAME))
        except ValueError as exc:
            csrf_token = resolve_csrf_token(request)
            return html_response(
                request,
                render_login_page(
                    csrf_token=csrf_token,
                    error=str(exc),
                ),
                status_code=403,
                with_csrf_cookie=True,
                csrf_token=csrf_token,
            )
        response = redirect_response(request, url="/", status_code=303)
        clear_account_session_cookie(response)
        return response
