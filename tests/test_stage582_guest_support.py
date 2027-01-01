"""Anonymous support goes through the MCP queue and requires private proof."""

from argparse import Namespace
from hashlib import sha256
import json
import re
from secrets import token_urlsafe
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select, update

import error_tracking
import storage
from feedback_reply_service import FeedbackReplyError
from scripts import feedback_reply_operator as operator
from scripts.guest_feedback_operator import _digest
from server import mcp
from storage_models import AgentFeedbackReport, GuestFeedbackTicket
from tests.test_stage316_account_feedback import _prepare_db


RU = "https://vetmanager-mcp.vromanichev.ru"
RELEASE = "a" * 40


def _enable(monkeypatch, mode="enabled"):
    monkeypatch.setenv("SITE_BASE_URL", RU)
    monkeypatch.setenv("FEEDBACK_GUEST_MODE", mode)
    monkeypatch.setenv("FEEDBACK_GUEST_SECRET", "c" * 64)
    monkeypatch.setenv("FEEDBACK_GUEST_RELEASE_SHA", RELEASE)
    monkeypatch.setenv("ERROR_TRACKING_RELEASE", RELEASE)


def _client(*, host=RU):
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mcp.http_app(path="/mcp", transport="streamable-http")), base_url=host,
    )


def _field(response, name):
    return re.search(rf'name="{name}" value="([^"]+)"', response.text).group(1)


async def _form(client, topic="login"):
    page = await client.get("/help", params={"topic": topic})
    assert page.status_code == 200
    return {"guest_csrf": _field(page, "guest_csrf"), "intent": _field(page, "intent"), "topic": topic}


@pytest.mark.asyncio
async def test_guest_route_gates_ru_on_config_and_does_not_trust_host(tmp_path, monkeypatch):
    await _prepare_db(tmp_path, monkeypatch)
    monkeypatch.delenv("FEEDBACK_GUEST_MODE", raising=False)
    async with _client() as client:
        assert (await client.get("/help")).status_code == 404
        _enable(monkeypatch)
        assert '/help?topic=login' in (await client.get("/login")).text
        assert '/help?topic=connection' in (await client.get("/register?agent=chatgpt")).text
        assert (await client.get("/help")).status_code == 200
        monkeypatch.setenv("SITE_BASE_URL", "https://drcloudy.example.com")
        eu = await client.get("/help", headers={"host": "vetmanager-mcp.vromanichev.ru"})
        assert eu.status_code == 404 and "Помощь с Vetmanager MCP" not in eu.text
        assert '/help?topic=login' not in (await client.get("/login")).text


@pytest.mark.asyncio
@pytest.mark.parametrize(("topic", "path"), [("login", "/login"), ("connection", "/register?agent=chatgpt")])
async def test_guest_intent_deduplicates_before_redaction_and_read_requires_both(tmp_path, monkeypatch, topic, path):
    await _prepare_db(tmp_path, monkeypatch)
    _enable(monkeypatch)

    async def allow(*_args, **_kwargs):
        return True

    async with _client() as client:
        home = await client.get("/")
        assert f'href="{path}"' in home.text
        entry = await client.get(path)
        assert f'href="/help?topic={topic}"' in entry.text
        fields = await _form(client, topic)
        monkeypatch.setattr("web_routes_guest_support.consume_guest_quota", allow)
        payload = fields | {"description": "Не могу войти, подробности alpha@example.com"}
        created = await client.post("/help/tickets", data=payload)
        assert created.status_code == 201
        number = re.search(r'data-testid="guest-ticket-number">([0-9]+)', created.text).group(1)
        code = re.search(r'data-testid="guest-ticket-code">([^<]+)', created.text).group(1)
        retry = await client.post("/help/tickets", data=payload)
        assert retry.status_code == 200 and code in retry.text
        mismatch = await client.post("/help/tickets", data=payload | {
            "description": payload["description"].replace("alpha", "beta"),
        })
        assert mismatch.status_code == 409 and code not in mismatch.text
        assert "no-store" in created.headers["cache-control"]
        assert created.headers["referrer-policy"] == "no-referrer"
        assert "location" not in created.headers
        assert "frame-ancestors 'none'" in created.headers["content-security-policy"]

    await _reply_from_operator(tmp_path, monkeypatch, int(number))

    async with _client() as reader:
        proof = await _form(reader)
        data = {"guest_csrf": proof["guest_csrf"], "number": number, "code": code}
        response = await reader.post("/help/tickets/read", data=data)
        assert response.status_code == 200
        assert "Ответ для автора гостевого обращения" in response.text
        assert code not in response.text
        other = await reader.post("/help/tickets/read", data=data | {"number": "999"})
        wrong_code = code[:-1] + ("A" if code[-1] != "A" else "B")
        wrong = await reader.post("/help/tickets/read", data=data | {"code": wrong_code})
        assert (other.status_code, other.text) == (wrong.status_code, wrong.text)
        assert wrong.status_code == 404
        assert (await reader.get("/account")).status_code == 303
    async with storage.get_session_factory()() as session:
        record = (await session.execute(select(AgentFeedbackReport))).scalar_one()
        assert record.account_id is None and record.reply_origin is None
        assert "alpha" not in record.details and "[REDACTED]" in record.details


def test_guest_paths_drop_error_and_trace_events():
    event = {"request": {"url": RU + "/help/tickets/read?private=marker", "data": {"code": "marker"}}}
    assert error_tracking._sanitize_event(event, None) is None
    assert error_tracking._sanitize_transaction(event, None) is None


def _private_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    path.chmod(0o600)


async def _reply_from_operator(tmp_path, monkeypatch, number):
    control = tmp_path / "operator"
    witness = tmp_path / "witness"
    for folder in (control, witness, control / "approvals"):
        folder.mkdir(mode=0o700)
    anchor = witness / "head.json"
    epoch = str(uuid4())
    target = SimpleNamespace(region="ru", storage_epoch=epoch, operator="synthetic")
    ledger = {"region": "ru", "format": 1, "ledger_id": str(uuid4()), "sequence": 0, "slots": {}}
    _private_json(control / "guest-slots.json", ledger)
    _private_json(anchor, {
        "region": "ru", "storage_epoch": epoch, "ledger_id": ledger["ledger_id"],
        "sequence": 0, "digest": _digest(ledger),
    })
    monkeypatch.setattr(operator, "_reply_target", lambda _: target)
    monkeypatch.setenv("FEEDBACK_GUEST_LEDGER_ANCHOR", str(anchor))
    monkeypatch.setenv("FEEDBACK_GUEST_LEDGER_ID", ledger["ledger_id"])

    async def verify_synthetic_target(session, _target):
        assert session.get_bind().dialect.name == "sqlite"

    monkeypatch.setattr("scripts.guest_feedback_operator.require_reply_target", verify_synthetic_target)
    async with storage.get_session_factory()() as session:
        report = await session.get(AgentFeedbackReport, number)
        row_key = report.reply_row_key
    answer = "Ответ для автора гостевого обращения"
    reply_file = tmp_path / "reply.txt"
    reply_file.write_text(answer, encoding="utf-8")
    reply_file.chmod(0o600)

    def approved(storage_epoch):
        operation = str(uuid4())
        _private_json(control / "approvals" / f"{operation}.json", {
            "recipient": {"kind": "guest", "row_key": row_key, "feedback_id": number},
            "region": "ru", "storage_epoch": storage_epoch, "operator": target.operator,
            "operation_id": operation, "phase": "triage", "result_version": "final",
            "body_digest": sha256(answer.encode()).hexdigest(),
        })
        return Namespace(command="append-feedback-reply", approval_id=operation, reply_file=str(reply_file))

    args = approved(epoch)
    receipt = await operator._run(args, control)
    assert receipt == {"status": "saved", "feedback_id": number, "operation_id": args.approval_id}
    assert await operator._run(args, control) == receipt
    assert await operator._run(Namespace(command="check-feedback-reply", approval_id=args.approval_id), control) == receipt
    guest_ledger = json.loads((control / "guest-slots.json").read_text())
    assert len(guest_ledger["slots"]) == 1
    assert answer not in str(guest_ledger)

    new_epoch = str(uuid4())
    new_target = SimpleNamespace(region="ru", storage_epoch=new_epoch, operator="synthetic")
    monkeypatch.setattr(operator, "_reply_target", lambda _: new_target)
    trusted = json.loads(anchor.read_text())
    _private_json(anchor, trusted | {"storage_epoch": new_epoch})
    async with storage.get_session_factory()() as session:
        ticket = await session.get(GuestFeedbackTicket, row_key)
        reply_fields = {name: getattr(ticket, name) for name in (
            "reply", "reply_operation", "reply_epoch", "reply_approval",
        )}
        await session.execute(update(GuestFeedbackTicket).where(GuestFeedbackTicket.report_row_key == row_key)
                              .values({name: None for name in reply_fields}))
        await session.commit()
    with pytest.raises(FeedbackReplyError, match="different reservation"):
        await operator._run(approved(new_epoch), control)
    _private_json(control / "guest-slots.json", ledger)
    with pytest.raises(FeedbackReplyError, match="continuity"):
        await operator._run(approved(new_epoch), control)
    replacement = ledger | {"ledger_id": str(uuid4())}
    _private_json(control / "guest-slots.json", replacement)
    _private_json(anchor, trusted | {"storage_epoch": new_epoch, "ledger_id": replacement["ledger_id"],
                                    "sequence": 0, "digest": _digest(replacement)})
    with pytest.raises(FeedbackReplyError, match="continuity"):
        await operator._run(approved(new_epoch), control)
    _private_json(control / "guest-slots.json", guest_ledger)
    _private_json(anchor, trusted | {"storage_epoch": new_epoch})
    async with storage.get_session_factory()() as session:
        ticket = await session.get(GuestFeedbackTicket, row_key)
        assert ticket.reply is None
        await session.execute(update(GuestFeedbackTicket).where(GuestFeedbackTicket.report_row_key == row_key)
                              .values(reply_fields))
        await session.commit()


@pytest.mark.asyncio
async def test_guest_rejections_are_closed_and_do_not_use_common_auth(tmp_path, monkeypatch):
    await _prepare_db(tmp_path, monkeypatch)
    _enable(monkeypatch)

    def unexpected(*_args, **_kwargs):
        pytest.fail("guest route must not use a shared auth wrapper or counters")

    monkeypatch.setattr("web_security.validate_csrf_request", unexpected)
    monkeypatch.setattr("web_security.consume_rate_limit", unexpected)
    monkeypatch.setattr("web_security.record_auth_failure", unexpected)
    monkeypatch.setattr("rate_limit_backend.get_rate_limit_backend", unexpected)

    async def capped(*_args, **_kwargs):
        return False

    async def unavailable(*_args, **_kwargs):
        raise ConnectionError("synthetic transport marker")

    async with _client() as client:
        fields = await _form(client)
        payload = fields | {"description": "Синтетическое описание"}
        assert (await client.post("/help/tickets", data=payload | {"guest_csrf": "wrong"})).status_code == 403
        assert (await client.post("/help/tickets", data=payload | {"description": "x" * 8192})).status_code == 413
        monkeypatch.setattr("web_routes_guest_support.consume_guest_quota", capped)
        assert (await client.post("/help/tickets", data=payload)).status_code == 429
        monkeypatch.setattr("web_routes_guest_support.consume_guest_quota", unavailable)
        response = await client.post("/help/tickets", data=payload)
        assert response.status_code == 503 and "synthetic transport marker" not in response.text
        _enable(monkeypatch, "read-only")
        assert (await client.get("/help")).status_code == 200
        assert (await client.post("/help/tickets", data=payload)).status_code == 503
    async with storage.get_session_factory()() as session:
        assert (await session.execute(select(AgentFeedbackReport))).scalars().all() == []


@pytest.mark.asyncio
async def test_guest_lost_commit_receipt_is_closed_and_same_intent_is_recoverable(tmp_path, monkeypatch):
    from sqlalchemy.ext.asyncio import AsyncSession

    import guest_support_service

    await _prepare_db(tmp_path, monkeypatch)
    _enable(monkeypatch)
    commit = AsyncSession.commit

    async def lost_receipt(session):
        await commit(session)
        raise OSError("synthetic commit response lost")

    async def store_unavailable(*_):
        raise OSError("synthetic control read unavailable")

    async def allow(*_args, **_kwargs):
        return True

    monkeypatch.setattr("web_routes_guest_support.consume_guest_quota", allow)
    async with _client() as client:
        fields = await _form(client)
        payload = fields | {"description": "Синтетическое описание"}
        with monkeypatch.context() as broken:
            broken.setattr(AsyncSession, "commit", lost_receipt)
            broken.setattr(guest_support_service, "find_guest_receipt", store_unavailable)
            uncertain = await client.post("/help/tickets", data=payload)
        assert uncertain.status_code == 503
        assert "guest-ticket-code" not in uncertain.text
        retry = await client.post("/help/tickets", data=payload)
        assert retry.status_code == 200 and "guest-ticket-code" in retry.text
    async with storage.get_session_factory()() as session:
        assert len((await session.execute(select(AgentFeedbackReport))).scalars().all()) == 1


@pytest.mark.asyncio
async def test_ordinary_registration_and_login_when_guest_is_saturated(tmp_path, monkeypatch):
    import asyncio

    await _prepare_db(tmp_path, monkeypatch)
    _enable(monkeypatch)
    entered, finish = asyncio.Event(), asyncio.Event()

    async def wait_on_quota(*_args, **_kwargs):
        entered.set()
        await finish.wait()
        return False

    monkeypatch.setattr("web_routes_guest_support.consume_guest_quota", wait_on_quota)
    async with _client() as guest, _client() as account:
        fields = (await _form(guest)) | {"description": "Синтетическое описание"}
        pending = asyncio.create_task(guest.post("/help/tickets", data=fields))
        try:
            await asyncio.wait_for(entered.wait(), 2)
            assert (await guest.post("/help/tickets", data=fields)).status_code == 429
            credentials = {"email": "stage582@example.com", "password": f"Aa7{token_urlsafe(24)}"}
            form = await account.get("/register")
            response = await account.post("/register", data=credentials | {"csrf_token": _field(form, "csrf_token")})
            assert response.status_code == 303 and response.headers["location"] == "/account"
            account.cookies.clear()
            form = await account.get("/login")
            response = await account.post("/login", data=credentials | {"csrf_token": _field(form, "csrf_token")})
            assert response.status_code == 303 and response.headers["location"] == "/account"
            assert (await account.get("/account")).status_code == 200
        finally:
            finish.set()
            assert (await pending).status_code == 429


@pytest.mark.parametrize("target", [
    "/help/tickets/read?private=marker'clipped-tail",
    "/help/tickets/read/?private=marker'clipped-tail",
])
def test_guest_access_log_omits_query_and_client_address(target):
    import logging

    from structured_logging import JsonLogFormatter, ReportExportPathFilter, TextLogFormatter
    from uvicorn.logging import AccessFormatter

    record = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
        ("192.0.2.1:42", "POST", target, "1.1", 404), None,
    )
    record.client_ip = "192.0.2.1"
    assert ReportExportPathFilter().filter(record)
    assert record.args == ("[private]", "POST", "/help/tickets/read", "1.1", 404)
    for formatter in (AccessFormatter(), JsonLogFormatter(), TextLogFormatter()):
        line = formatter.format(record)
        assert "/help/tickets/read" in line and "404" in line
        assert all(value not in line for value in ("192.0.2.1", "private=", "marker", "clipped-tail"))


@pytest.mark.asyncio
async def test_guest_redis_consumes_shared_window_without_using_auth_backend(monkeypatch):
    import asyncio

    import fakeredis
    from starlette.requests import Request

    from guest_support_protocol import get_guest_support_settings
    from web_routes_guest_support import consume_guest_quota

    _enable(monkeypatch)
    monkeypatch.setenv("REDIS_URL", "redis://synthetic.invalid/0")
    fake_server = fakeredis.FakeServer()

    def connection(*_args, **_kwargs):
        return fakeredis.FakeAsyncRedis(server=fake_server, decode_responses=True)

    def unexpected(*_args, **_kwargs):
        pytest.fail("guest quotas must not use the auth backend")

    monkeypatch.setattr("web_routes_guest_support.Redis.from_url", connection)
    monkeypatch.setattr("rate_limit_backend.get_rate_limit_backend", unexpected)
    request = Request({"type": "http", "headers": [], "client": ("192.0.2.1", 1)})
    settings = get_guest_support_settings()
    for _ in range(5):
        assert await asyncio.gather(consume_guest_quota(settings, request), consume_guest_quota(settings, request)) == [
            True, True,
        ]
    assert not await consume_guest_quota(settings, request)
    async with connection() as redis:
        keys = [key async for key in redis.scan_iter("*")]
    assert len(keys) == 2 and all("guest-help:" in key and "192.0.2.1" not in key for key in keys)


@pytest.mark.asyncio
async def test_guest_noncanonical_paths_fail_privately_without_redirect(monkeypatch):
    _enable(monkeypatch)
    requests = [("GET", "/help/"), ("POST", "/help/tickets/"), ("POST", "/help/tickets/read/")]
    async with _client() as client:
        for method, path in requests:
            target = f"{path}?private=marker'clipped-tail"
            event = {"request": {"url": RU + target, "data": {"code": "marker"}}}
            response = await client.request(method, target, follow_redirects=False)
            assert response.status_code == 404
            assert "location" not in response.headers
            assert "no-store" in response.headers["cache-control"]
            assert response.headers["referrer-policy"] == "no-referrer"
            assert "marker" not in repr(response.headers) + response.text
            assert error_tracking._sanitize_event(event, None) is None
            assert error_tracking._sanitize_transaction(event, None) is None
            assert error_tracking._sanitize_transaction({"transaction": f"{method} {target}"}, None) is None
        assert (await client.get("/login/", follow_redirects=False)).status_code == 307


@pytest.mark.asyncio
async def test_guest_landing_help_copy_switches_only_in_enabled_ru(monkeypatch):
    monkeypatch.setenv("WEB_SESSION_SECRET", "synthetic-stage582-signed-web-session")
    async with _client() as client:
        monkeypatch.delenv("FEEDBACK_GUEST_MODE", raising=False)
        off = (await client.get("/")).text
        _enable(monkeypatch)
        enabled = (await client.get("/")).text
        mobile_entry = (await client.get("/register?agent=chatgpt")).text
        monkeypatch.setenv("SITE_BASE_URL", "https://drcloudy.example.com")
        eu = (await client.get("/")).text
        eu_entry = (await client.get("/register?agent=chatgpt")).text
    marker = "Нужна помощь?"

    def section(page):
        return page.split(marker, 1)[1].split("</p>", 1)[0]

    assert 'href="/help"' in section(enabled)
    assert "напишите в issues на GitHub" not in enabled
    assert "напишите в issues на GitHub" in section(off)
    assert "напишите в issues на GitHub" in section(eu)
    assert 'href="/help?topic=connection"' in mobile_entry
    assert 'href="/help?topic=connection"' not in eu_entry


@pytest.mark.asyncio
async def test_guest_read_unavailable_is_uniform_for_valid_transport(tmp_path, monkeypatch):
    await _prepare_db(tmp_path, monkeypatch)
    _enable(monkeypatch)

    async def allow(*_args, **_kwargs):
        return True

    monkeypatch.setattr("web_routes_guest_support.consume_guest_quota", allow)
    async with _client() as client:
        fields = await _form(client)
        posted = await client.post("/help/tickets", data=fields | {"description": "Синтетическое затруднение"})
        assert posted.status_code == 201
        number = re.search(r'data-testid="guest-ticket-number">([0-9]+)', posted.text).group(1)
        code = re.search(r'data-testid="guest-ticket-code">([^<]+)', posted.text).group(1)
        proof = {"guest_csrf": fields["guest_csrf"], "number": number}
        responses = [
            await client.post("/help/tickets/read", data=data)
            for data in (proof, proof | {"code": ""}, proof | {"code": "invalid"},
                         proof | {"code": "mcp-help-" + "0" * 43},
                         proof | {"number": "999", "code": code})
        ]
        assert all(response.status_code == 404 and response.text == responses[0].text for response in responses)
        assert all(code not in response.text and "guest-ticket-reply" not in response.text for response in responses)
        assert (await client.post("/help/tickets/read", data=proof | {"unexpected": "field"})).status_code == 400
        assert (await client.post("/help/tickets/read", json=proof)).status_code == 400
