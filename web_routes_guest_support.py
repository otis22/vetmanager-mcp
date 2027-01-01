"""Anonymous help for the RU MCP cabinet and assistant setup."""

from __future__ import annotations

import asyncio
from html import escape
import hmac
from ipaddress import ip_address
import os
import re
from urllib.parse import parse_qsl

from redis.asyncio import Redis
from starlette.requests import ClientDisconnect

from guest_support_protocol import (
    GUEST_ASSISTANTS, GUEST_HELP_PATH, GUEST_READ_PATH, GUEST_SUBMIT_PATH, GUEST_TOPICS,
    get_guest_support_settings,
)
from guest_support_service import (
    GuestPayloadConflict, GuestTextRejected, create_guest_ticket, find_guest_receipt, read_guest_ticket,
)
from rate_limit_backend import RedisRateLimitBackend
from web_html import render_shell
from web_security import CSRF_MAX_AGE_SECONDS, create_csrf_token, get_request_ip, read_csrf_token

_GUEST_COOKIE = "__Secure-mcp-guest-csrf"
_MAX_BODY_BYTES = 8192
_GUEST_SLOT = asyncio.Lock()
_STATUS_TEXT = {"received": "Получено", "reviewing": "На рассмотрении", "reviewed": "Рассмотрено"}
_ERROR_TEXT = {
    400: "Проверьте поля и попробуйте ещё раз.",
    403: "Форма устарела. Откройте помощь заново.",
    404: "Обращение недоступно. Проверьте номер и код.",
    409: "Текст изменился. Для нового обращения откройте новую форму.",
    413: "Описание слишком длинное.",
    429: "Слишком много попыток. Попробуйте позже.",
    503: "Помощь временно недоступна. Если отправляли обращение, повторите отправку той же формы.",
}


class GuestFormError(ValueError):
    """An expected refusal for the guest surface."""

    def __init__(self, status: int) -> None:
        self.status = status


async def _parse_guest_form(request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/x-www-form-urlencoded":
        raise GuestFormError(400)
    body = bytearray()
    try:
        async with asyncio.timeout(2):
            async for chunk in request.stream():
                if len(body) + len(chunk) > _MAX_BODY_BYTES:
                    raise GuestFormError(413)
                body.extend(chunk)
        if re.search(rb"%(?![0-9a-fA-F]{2})", body):
            raise GuestFormError(400)
        fields = parse_qsl(body.decode("utf-8"), max_num_fields=5, keep_blank_values=True, errors="strict")
    except GuestFormError:
        raise
    except (ValueError, ClientDisconnect):
        raise GuestFormError(400) from None
    data = dict(fields)
    if len(data) != len(fields):
        raise GuestFormError(400)
    return data


def _guest_csrf(request, value: str, secret: str) -> str:
    cookie = request.cookies.get(_GUEST_COOKIE, "")
    if (len(cookie) > 160 or len(value) > 160 or not value.isascii() or not cookie.isascii()
            or read_csrf_token(cookie, secret=secret) is None
            or not hmac.compare_digest(cookie, value)):
        raise GuestFormError(403)
    return cookie


async def consume_guest_quota(settings, request, *, new: bool = False) -> bool:
    url = os.environ.get("REDIS_URL")
    if not url:
        raise GuestFormError(503)
    try:
        ip_key = str(ip_address(get_request_ip(request)))
    except ValueError:
        ip_key = "unknown"
    ip_key = settings.proof("quota-ip", ip_key)
    windows = (("new-ip", ip_key, 3, 3600), ("new-hour", "ru", 12, 3600), ("new-day", "ru", 40, 86400)) if new else (
        ("try-ip", ip_key, 10, 60), ("try-site", "ru", 60, 60),
    )
    async with asyncio.timeout(0.8), Redis.from_url(url, socket_timeout=0.3, socket_connect_timeout=0.3) as client:
        backend = RedisRateLimitBackend(client)
        for namespace, key, limit, seconds in windows:
            _, allowed = await backend.consume_hit(f"guest-help:{namespace}", key, limit=limit, window_seconds=seconds)
            if not allowed:
                return False
    return True


def _help_content(settings, topic: str, csrf: str) -> str:
    options = "".join(
        f'<option value="{code}"{" selected" if code == topic else ""}>{name}</option>'
        for code, name in GUEST_TOPICS.items()
    )
    assistants = "".join(f'<option>{name}</option>' for name in GUEST_ASSISTANTS)
    form = ""
    if settings.mode == "enabled":
        form = f"""
        <form method="post" action="{GUEST_SUBMIT_PATH}" autocomplete="off">
          <input type="hidden" name="guest_csrf" value="{csrf}">
          <input type="hidden" name="intent" value="{settings.create_intent(csrf)}">
          <label>Тема<select name="topic">{options}</select></label>
          <label>Помощник<select name="assistant"><option value="">Не выбран</option>{assistants}</select></label>
          <label>На каком шаге возникла проблема?
            <textarea name="description" rows="4" maxlength="1000" style="width:100%;font:inherit" required></textarea>
          </label>
          <p>Укажите шаг и текст ошибки без личных данных. Не отправляйте пароли,
          ключи и данные клиники или пациентов.</p>
          <button type="submit" class="primary">Отправить обращение</button>
        </form>"""
    else:
        form = "<p>Приём новых обращений временно приостановлен. Можно проверить ранее отправленное обращение.</p>"
    return f"""
    <h1>Помощь с Vetmanager MCP</h1>{form}
    <h2>Проверить обращение</h2>
    <form method="post" action="{GUEST_READ_PATH}" autocomplete="off">
      <input type="hidden" name="guest_csrf" value="{csrf}">
      <label>Номер<input name="number" inputmode="numeric" maxlength="10" required></label>
      <label>Код доступа<input name="code" type="password" maxlength="52" required></label>
      <button type="submit" class="secondary">Проверить обращение</button>
    </form>
    <div class="actions"><a href="/">На главную</a><a href="/login">Войти в кабинет</a></div>
    """


def register_guest_support_routes(mcp, *, observed_route, html_response) -> None:
    def page(request, content, status=200):
        return html_response(request, render_shell("Помощь с Vetmanager MCP", content, noindex=True),
                             status_code=status, no_store=True)

    def refusal(request, status):
        response = page(request, f'<h1>Помощь с Vetmanager MCP</h1><p>{_ERROR_TEXT[status]}</p>'
                        f'<a href="{GUEST_HELP_PATH}">Вернуться к помощи</a>', status)
        if status == 429:
            response.headers["Retry-After"] = "60"
        return response

    def disabled(request):
        return html_response(request, render_shell("Страница недоступна", "<h1>Страница недоступна</h1>", noindex=True),
                             status_code=404, no_store=True)

    @observed_route(mcp, GUEST_HELP_PATH, methods=["GET"])
    async def guest_help(request):
        settings = get_guest_support_settings()
        if settings is None:
            return disabled(request)
        secret = settings.proof("csrf-key", "")
        cookie = request.cookies.get(_GUEST_COOKIE, "")
        csrf = read_csrf_token(cookie, secret=secret) if len(cookie) <= 160 else None
        csrf = csrf or create_csrf_token(secret=secret)
        topic = request.query_params.get("topic", "login")
        response = page(request, _help_content(settings, topic if topic in GUEST_TOPICS else "login", csrf))
        response.set_cookie(_GUEST_COOKIE, csrf, max_age=CSRF_MAX_AGE_SECONDS, path=GUEST_HELP_PATH,
                            secure=True, httponly=True, samesite="lax")
        return response

    async def guarded_post(request, *, submit):
        settings = get_guest_support_settings()
        if settings is None:
            return disabled(request)
        if submit and settings.mode != "enabled":
            return refusal(request, 503)
        if _GUEST_SLOT.locked():
            return refusal(request, 429)
        async with _GUEST_SLOT:
            try:
                fields = await _parse_guest_form(request)
                csrf = _guest_csrf(request, fields.pop("guest_csrf", ""), settings.proof("csrf-key", ""))
                if not await consume_guest_quota(settings, request):
                    raise GuestFormError(429)
                if submit:
                    return await submit_ticket(request, settings, fields, csrf)
                return await read_ticket(request, fields)
            except GuestFormError as exc:
                return refusal(request, exc.status)
            except GuestTextRejected:
                return refusal(request, 400)
            except GuestPayloadConflict:
                return refusal(request, 409)
            except Exception:
                return refusal(request, 503)

    async def submit_ticket(request, settings, fields, csrf):
        if not {"intent", "topic", "description"} <= fields.keys() <= {"intent", "topic", "description", "assistant"}:
            raise GuestFormError(400)
        nonce = settings.read_intent(fields["intent"], csrf)
        if nonce is None:
            raise GuestFormError(403)
        topic, description = fields["topic"], fields["description"]
        assistant = fields.get("assistant") or None
        if (topic not in GUEST_TOPICS or (assistant is not None and assistant not in GUEST_ASSISTANTS)
                or not description.strip() or len(description) > 1000 or "\x00" in description):
            raise GuestFormError(400)
        mac = settings.payload_mac(nonce, topic, assistant, description)
        async with asyncio.timeout(2):
            receipt = await find_guest_receipt(settings, nonce, mac)
            fresh = False
            if receipt is None:
                if not await consume_guest_quota(settings, request, new=True):
                    raise GuestFormError(429)
                receipt, fresh = await create_guest_ticket(settings, nonce, mac, topic, assistant, description)
        return page(request, f"""
          <h1>Обращение принято</h1>
          <p>Номер <strong data-testid="guest-ticket-number">{receipt.number}</strong></p>
          <p>Код доступа <code style="overflow-wrap:anywhere" data-testid="guest-ticket-code">{escape(receipt.code)}</code></p>
          <p>Сохраните номер и код. С ними можно проверить статус и прочитать ответ.</p>
          <a href="{GUEST_HELP_PATH}">Вернуться к помощи</a>
        """, 201 if fresh else 200)

    async def read_ticket(request, fields):
        if "number" not in fields or fields.keys() - {"number", "code"}:
            raise GuestFormError(400)
        number = fields["number"]
        if re.fullmatch(r"[1-9][0-9]{0,9}", number) is None or int(number) > 2147483647:
            raise GuestFormError(404)
        async with asyncio.timeout(2):
            ticket = await read_guest_ticket(int(number), fields.get("code", ""))
        if ticket is None:
            raise GuestFormError(404)
        reply = escape(ticket["reply"] or "Ответа пока нет.")
        return page(request, f"""
          <h1>Обращение № {ticket["number"]}</h1>
          <p>{escape(ticket["topic"])}</p><p><time>{escape(ticket["created"])}</time></p>
          <p>{_STATUS_TEXT[ticket["status"]]}</p>
          <h2>Ответ</h2><p data-testid="guest-ticket-reply">{reply}</p>
          <a href="{GUEST_HELP_PATH}">Вернуться к помощи</a>
        """)

    @observed_route(mcp, GUEST_SUBMIT_PATH, methods=["POST"])
    async def guest_submit(request):
        return await guarded_post(request, submit=True)

    @observed_route(mcp, GUEST_READ_PATH, methods=["POST"])
    async def guest_read(request):
        return await guarded_post(request, submit=False)
