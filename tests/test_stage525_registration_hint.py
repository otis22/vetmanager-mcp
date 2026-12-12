"""Registration hint behavior and privacy at the public form boundary."""

import json
import logging
import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import AsyncMock

import httpx
import pytest
import sentry_sdk
from sentry_sdk.integrations.starlette import StarletteIntegration
from sentry_sdk.transport import Transport

import error_tracking
import host_resolver
import rate_limit_backend
import web_routes_auth
import web_routes_oauth
from exceptions import RateLimitError
from server import mcp
from web_auth import SESSION_COOKIE_NAME
from structured_logging import ReportExportPathFilter
from web_security import CSRF_COOKIE_NAME, consume_rate_limit


@pytest.fixture
def hint_config(monkeypatch):
    monkeypatch.setenv("REGISTRATION_HINT_REGION", "ru")
    monkeypatch.setenv("SITE_BASE_URL", "https://ru.example")
    monkeypatch.setenv("REGISTRATION_HINT_RU_ORIGIN", "https://ru.example")
    monkeypatch.setenv("REGISTRATION_HINT_EU_ORIGIN", "https://eu.example")
    monkeypatch.setenv("WEB_SESSION_SECRET", "synthetic-web-session")
    monkeypatch.setenv("WEB_SESSION_SECURE", "0")
    monkeypatch.setenv(
        "REGISTRATION_HINT_CLINICS",
        json.dumps({
            "sample-eu": {
                "region": "eu",
                "canonical_origin": "https://sample-eu.vetmanager.cloud",
                "login_hosts": ["login.sample.example"],
            },
            "sample-ru": {"region": "ru", "canonical_origin": "https://sample-ru.vetmanager2.ru"},
        }),
    )
    monkeypatch.setenv("CUSTOM_CLINIC_HOSTS", "sample-eu=login.sample.example")


@pytest.fixture
def available_billing(monkeypatch):
    billing = AsyncMock(side_effect=lambda key: {
        "sample-ru": "https://sample-ru.vetmanager2.ru",
        "sample-eu": "https://sample-eu.vetmanager.cloud",
    }.get(key))
    monkeypatch.setattr("host_resolver.confirm_registration_billing_origin", billing, raising=False)
    return billing


@pytest.fixture
def available_limits(monkeypatch):
    consume = AsyncMock()
    monkeypatch.setattr(web_routes_auth, "consume_rate_limit", consume)
    return consume


def hint_client():
    app = mcp.http_app(path="/mcp", transport="streamable-http")
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://ru.example"
    )


async def post_hint(client, address, *, csrf=True):
    await client.get("/register?agent=claude")
    return await client.post(
        "/register/clinic-address",
        data={
            "clinic_address": address, "agent": "claude",
            "csrf_token": client.cookies[CSRF_COOKIE_NAME] if csrf else "invalid",
        },
    )


@pytest.mark.asyncio
async def test_register_shows_local_hint_when_configured(hint_config, monkeypatch):
    async with hint_client() as client:
        ru = await client.get("/register?agent=claude")
        monkeypatch.setenv("REGISTRATION_HINT_REGION", "eu")
        monkeypatch.setenv("SITE_BASE_URL", "https://eu.example")
        eu = await client.get("/register")
    assert "По какому веб-адресу вы входите в Ветменеджер?" in ru.text
    assert "moya-klinika.vetmanager2.ru" in ru.text
    assert "moya-klinika.vetmanager.cloud" in eu.text
    assert "moya-klinika.drcloudy.com" not in eu.text
    assert 'name="robots"' in ru.text
    assert 'action="/register"' in ru.text


@pytest.mark.asyncio
async def test_register_hint_recommends_only_configured_target(
    hint_config, available_billing, available_limits
):
    async with hint_client() as client:
        result = await post_hint(client, "https://login.sample.example/pets?marker=private-query")
        current = await post_hint(client, "sample-ru.vetmanager2.ru")
        untrusted = await post_hint(client, "https://private.elsewhere.example")
        assert SESSION_COOKIE_NAME not in client.cookies
    assert result.status_code == current.status_code == untrusted.status_code == 200
    assert 'href="https://eu.example/register?agent=claude"' in result.text
    assert 'name="agent" value="claude"' in result.text
    assert "login.sample.example" not in result.text
    assert "private-query" not in result.text
    assert "sample-eu.vetmanager.cloud" not in result.text
    assert "Продолжите регистрацию" in current.text
    assert "Не удалось определить" in untrusted.text
    assert result.headers["referrer-policy"] == "no-referrer"
    assert "no-store" in result.headers["cache-control"]
    assert available_billing.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("address", [
    "https://user@sample-eu.vetmanager.cloud",
    "https://sample-eu.vetmanager.cloud:443",
    "http://sample-eu.vetmanager.cloud",
    "https://sample-eu.vetmanager.cloud.other.example",
    "https://sample-eu.vetmanager2.ru",
    "https://127.0.0.1",
])
async def test_hint_rejects_unconfirmed_address(hint_config, available_billing, available_limits, address):
    async with hint_client() as client:
        response = await post_hint(client, address)
    assert response.status_code == 200
    assert "Не удалось определить" in response.text
    available_billing.assert_not_awaited()


@pytest.mark.asyncio
async def test_hint_stops_before_billing_on_csrf_or_limiter_failure(
    hint_config, available_billing, available_limits
):
    async with hint_client() as client:
        bad_csrf = await post_hint(client, "sample-eu.vetmanager.cloud", csrf=False)
        available_limits.side_effect = RateLimitError("private limiter error", retry_after_seconds=60)
        limited = await post_hint(client, "sample-eu.vetmanager.cloud")
        available_limits.side_effect = RuntimeError("private backend exception")
        unavailable = await post_hint(client, "sample-eu.vetmanager.cloud")
    assert [r.status_code for r in (bad_csrf, limited, unavailable)] == [403, 429, 503]
    for response in (bad_csrf, limited, unavailable):
        assert 'name="agent" value="claude"' in response.text
        assert 'action="/register"' in response.text
        assert "private" not in response.text
        assert response.headers["referrer-policy"] == "no-referrer"
        assert "no-store" in response.headers["cache-control"]
    assert all(call.kwargs["require_redis"] for call in available_limits.await_args_list)
    available_billing.assert_not_awaited()


@pytest.mark.asyncio
async def test_stale_hint_post_after_disabling_feature(
    hint_config, available_billing, available_limits, monkeypatch
):
    async with hint_client() as client:
        monkeypatch.delenv("REGISTRATION_HINT_REGION")
        response = await post_hint(client, "sample-eu.vetmanager.cloud")
    assert response.status_code == 200
    assert 'action="/register"' in response.text
    assert 'action="/register/clinic-address"' not in response.text
    available_billing.assert_not_awaited()
    available_limits.assert_not_awaited()


@pytest.mark.asyncio
async def test_another_region_link_and_example_only_when_configured(
    hint_config, available_billing, available_limits, monkeypatch
):
    monkeypatch.setenv("REGISTRATION_HINT_REGION", "eu")
    monkeypatch.setenv("SITE_BASE_URL", "https://eu.example")
    monkeypatch.setenv("REGISTRATION_HINT_DRCLOUDY_EXAMPLE_CONFIRMED", "1")
    async with hint_client() as client:
        before = await client.get("/register")
        config = json.loads(os.environ["REGISTRATION_HINT_CLINICS"])
        config["sample-eu"]["login_hosts"].append("synthetic.drcloudy.com")
        monkeypatch.setenv("REGISTRATION_HINT_CLINICS", json.dumps(config))
        monkeypatch.setenv("CUSTOM_CLINIC_HOSTS", "sample-eu=synthetic.drcloudy.com")
        after = await client.get("/register")
        result = await post_hint(client, "sample-ru.vetmanager2.ru")
    assert "moya-klinika.drcloudy.com" not in before.text
    assert "moya-klinika.drcloudy.com" in after.text
    assert 'href="https://ru.example/register?agent=claude"' in result.text
    assert "synthetic.drcloudy.com" not in after.text


@pytest.mark.asyncio
@pytest.mark.parametrize("aliases", [
    "sample-eu=login.sample.example,sample-eu=unrelated.example",
    "sample-eu=login.sample.example,sample-ru=login.sample.example",
])
async def test_duplicate_custom_alias_fails_closed(
    hint_config, available_billing, available_limits, monkeypatch, aliases
):
    monkeypatch.setenv("CUSTOM_CLINIC_HOSTS", aliases)
    async with hint_client() as client:
        response = await post_hint(client, "login.sample.example")
    assert "Не удалось определить" in response.text
    available_billing.assert_not_awaited()


@pytest.mark.asyncio
async def test_hint_limit_rejects_malformed_or_oversized_request(
    hint_config, available_billing, available_limits
):
    async with hint_client() as client:
        response = await client.post("/register/clinic-address", data={"clinic_address": "x" * 4100})
        malformed = await client.post(
            "/register/clinic-address",
            content="csrf_token=first&csrf_token=second",
            headers={"content-type": "application/x-www-form-urlencoded"},
        )
    for result in (response, malformed):
        assert result.status_code == 400
        assert "no-store" in result.headers["cache-control"]
    available_billing.assert_not_awaited()
    available_limits.assert_not_awaited()


@pytest.mark.asyncio
async def test_lookup_rejects_in_memory_and_redis_outage_but_preserves_ordinary_limiter(monkeypatch):
    memory = rate_limit_backend.InMemoryRateLimitBackend()
    monkeypatch.setattr(rate_limit_backend, "_BACKEND", memory)
    with pytest.raises(RuntimeError, match="Shared rate limit"):
        await consume_rate_limit("register_address_global", "all", limit=1, window_seconds=60, require_redis=True)
    await consume_rate_limit("register", "synthetic", limit=1, window_seconds=60)
    redis = AsyncMock()
    redis.consume_hit.side_effect = RuntimeError("synthetic redis unavailable")
    backend = rate_limit_backend._ResilientRedisBackend(redis)
    monkeypatch.setattr(rate_limit_backend, "_BACKEND", backend)
    with pytest.raises(RuntimeError, match="synthetic redis unavailable"):
        await consume_rate_limit("register_address_global", "all", limit=1, window_seconds=60, require_redis=True)
    await consume_rate_limit("register", "synthetic", limit=1, window_seconds=60)


class _SyntheticStream(httpx.AsyncByteStream):
    def __init__(self, value):
        self.value = value

    async def __aiter__(self):
        yield self.value


class _BillingTransport(httpx.AsyncBaseTransport):
    def __init__(self, replies):
        self.replies = iter(replies)
        self.requests = []

    async def handle_async_request(self, request):
        self.requests.append(request)
        logging.getLogger("httpcore.http11").debug("Synthetic response Location %s", request.url)
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        status, body = reply
        return httpx.Response(status, stream=_SyntheticStream(body))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("replies", "result", "calls"),
    [
        ([(503, b""), (200, b'{"data":{"url":"sample-eu.vetmanager.cloud"}}')],
         "https://sample-eu.vetmanager.cloud", 2),
        ([httpx.ReadTimeout("private-clinic-key"), (200, b'{"url":"sample-eu.vetmanager.cloud"}')],
         "https://sample-eu.vetmanager.cloud", 2),
        ([(302, b'{"url":"sample-eu.vetmanager.cloud"}')], None, 1),
        ([(200, b'{"success":false,"url":"sample-eu.vetmanager.cloud"}')], None, 1),
        ([(200, b'{"success":"false","url":"sample-eu.vetmanager.cloud"}')], None, 1),
        ([(200, b'{"url":null,"data":{"url":"sample-eu.vetmanager.cloud"}}')], None, 1),
        ([(200, b'{"url":"sample-eu.vetmanager.cloud","data":{"url":"wrong.vetmanager.cloud"}}')], None, 1),
        ([(200, b'{"url":"https://sample-eu.example/path"}')], None, 1),
        ([(200, b'not valid JSON')], None, 1),
        ([(200, b"x" * 8193)], None, 1),
    ],
)
async def test_private_billing_requires_authoritative_response(
    replies, result, calls, monkeypatch, caplog
):
    transport = _BillingTransport(replies)
    monkeypatch.delenv("BILLING_RESOLVER_PRIMARY", raising=False)
    monkeypatch.setattr(host_resolver, "_registration_billing_transport", lambda: transport)
    cache = {"sample-eu": ("https://wrong.vetmanager.cloud", 1.0, "guess")}
    monkeypatch.setattr(host_resolver, "_resolved_host_cache", cache)
    caplog.set_level(logging.DEBUG, logger="httpcore.http11")
    logging.getLogger("httpcore.http11").debug("synthetic-unrelated-transport-canary")

    assert await host_resolver.confirm_registration_billing_origin("sample-eu") == result
    assert "synthetic-unrelated-transport-canary" in caplog.text
    assert len(transport.requests) == calls
    assert [request.url.host for request in transport.requests] == [
        "billing-api.vetmanager.cloud", "billing-api.vetmanager.ru",
    ][:calls]
    assert all(request.url.path == "/host/sample-eu" for request in transport.requests)
    assert cache == {"sample-eu": ("https://wrong.vetmanager.cloud", 1.0, "guess")}
    assert "sample-eu" not in caplog.text
    assert "private-clinic-key" not in caplog.text


def test_private_hint_never_exports_request_data_or_query():
    route = "/register/clinic-address"
    value = "synthetic-private-address"
    event = {
        "request": {"url": f"https://ru.example{route}?address={value}", "data": {"clinic_address": value}},
        "spans": [{"description": f"GET https://billing-api.vetmanager.cloud/host/{value}"}],
    }
    assert error_tracking._sanitize_event(event, None) is None
    assert error_tracking._sanitize_transaction(event, None) is None
    assert error_tracking._sanitize_transaction({"transaction": route}, None) is None
    different = {"transaction": "/register"}
    assert error_tracking._sanitize_transaction(different, None) is different

    record = logging.LogRecord(
        "uvicorn.access", logging.INFO, "unknown", 1, '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1024", "POST", f"{route}?address={value}", "1.1", 200), None,
    )
    assert ReportExportPathFilter().filter(record)
    assert f"POST {route} HTTP" in record.getMessage()
    assert value not in record.getMessage()


@pytest.mark.browser
@pytest.mark.parametrize("viewport", ["desktop", "phone"])
@pytest.mark.parametrize(
    ("region", "address", "target"),
    [
        ("ru", "https://login.sample.example/details", "https://eu.example"),
        ("eu", "sample-ru.vetmanager2.ru", "https://ru.example"),
    ],
)
def test_browser_can_check_address_before_creating_account(
    page, live_server_url, hint_config, available_billing, available_limits, monkeypatch,
    region, address, target, viewport,
):
    monkeypatch.setenv("REGISTRATION_HINT_REGION", region)
    monkeypatch.setenv("SITE_BASE_URL", f"https://{region}.example")
    page.set_viewport_size(
        {"width": 390, "height": 844} if viewport == "phone" else {"width": 1366, "height": 900},
    )
    evidence = os.environ.get("REGISTRATION_HINT_VISUAL_EVIDENCE_DIR")
    page.goto(f"{live_server_url}/register?agent=manus")
    if evidence:
        page.screenshot(path=Path(evidence) / f"{region}-{viewport}-form.png", full_page=True)
        if viewport == "phone":
            page.screenshot(path=Path(evidence) / f"{region}-{viewport}-form-first.png")
    page.get_by_label("Веб-адрес кабинета").fill(address)
    page.get_by_role("button", name="Проверить адрес").click()
    assert urlsplit(page.url).path == "/register/clinic-address"
    assert page.get_by_role("link", name="Перейти к регистрации в", exact=False).get_attribute("href") == (
        f"{target}/register?agent=manus"
    )
    assert page.get_by_test_id("register-submit").is_visible()
    assert page.get_by_test_id("register-form").locator('input[name="agent"]').input_value() == "manus"
    assert address not in page.content()
    assert SESSION_COOKIE_NAME not in {cookie["name"] for cookie in page.context.cookies()}
    if evidence:
        page.screenshot(path=Path(evidence) / f"{region}-{viewport}-result.png", full_page=True)
        if viewport == "phone":
            page.screenshot(path=Path(evidence) / f"{region}-{viewport}-result-first.png")


@pytest.mark.asyncio
async def test_real_sentry_sdk_drops_hint_transactions_and_errors(
    hint_config, available_billing, available_limits, monkeypatch, caplog,
):
    payloads = []

    class MemoryTransport(Transport):
        def capture_envelope(self, envelope):
            payloads.append(envelope.serialize())

    previous_client = sentry_sdk.get_global_scope().client
    sentry_sdk.init(
        dsn="https://synthetic@sentry.example/1",
        traces_sample_rate=1.0,
        integrations=[StarletteIntegration()],
        before_send=error_tracking._sanitize_event,
        before_send_transaction=error_tracking._sanitize_transaction,
        transport=MemoryTransport,
    )
    try:
        caplog.set_level(logging.INFO)
        async with hint_client() as client:
            confirmed = await post_hint(client, "https://sample-eu.vetmanager.cloud/private-payload")
            available_billing.side_effect = RuntimeError("private-error-payload")
            unavailable = await post_hint(client, "https://sample-eu.vetmanager.cloud/private-payload")
        assert confirmed.status_code == 200
        assert unavailable.status_code == 503
        with sentry_sdk.new_scope():
            sentry_sdk.capture_event({
                "request": {"url": "https://ru.example/register/clinic-address?query=private-error-payload"},
                "message": "private-error-payload",
            })
        assert payloads
        assert any(b'"/register"' in item for item in payloads)
        joined = b"\n".join(payloads)
        for forbidden in ("sample-eu", "private-payload", "private-error-payload", "/register/clinic-address"):
            assert forbidden.encode() not in joined
            assert forbidden not in caplog.text
    finally:
        sentry_sdk.get_global_scope().set_client(previous_client)


@pytest.mark.asyncio
async def test_lookup_failure_does_not_block_html_registration_or_oauth_dcr(
    hint_config, available_billing, sqlite_session_factory_builder, tmp_path, monkeypatch,
):
    session_factory = await sqlite_session_factory_builder(tmp_path / "registration.db")
    monkeypatch.setattr(web_routes_auth, "get_session_factory", lambda: session_factory)
    monkeypatch.setattr(web_routes_oauth, "get_session_factory", lambda: session_factory)

    async def consume(namespace, key, *, limit, window_seconds, require_redis=False):
        if require_redis:
            raise RuntimeError("synthetic Redis unavailable")

    monkeypatch.setattr(web_routes_auth, "consume_rate_limit", consume)
    async with hint_client() as client:
        unavailable = await post_hint(client, "sample-eu.vetmanager.cloud")
        assert unavailable.status_code == 503
        registration = await client.post("/register", data={
            "csrf_token": client.cookies[CSRF_COOKIE_NAME],
            "email": "registration@example.com",
            "password": f"{secrets.token_urlsafe(24)}Aa7",
            "agent": "claude",
        })
        oauth = await client.post("/oauth/register", json={
            "client_name": "ChatGPT",
            "redirect_uris": ["https://chat.openai.com/aip/callback"],
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "scope": "clients.read pets.read",
        })
    assert registration.status_code == 303
    assert registration.headers["location"] == "/account?agent=claude"
    assert SESSION_COOKIE_NAME in client.cookies
    assert oauth.status_code == 201
    assert oauth.json()["client_id"].startswith("vm_oc_")
    available_billing.assert_not_awaited()
