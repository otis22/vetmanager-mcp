"""Shared setup for isolated account HTTP tests."""

from base64 import urlsafe_b64encode
from pathlib import Path
import re
from secrets import token_urlsafe

import httpx
import pytest
import respx

import storage
from server import mcp
from storage import Base, create_database_engine
from storage_models import VetmanagerConnection
from web_auth import register_account
from web_security import reset_web_security_state


TEST_ACCOUNT_PASSWORD = f"Fixture-{token_urlsafe(16)}-42"
TEST_ENCRYPTION_KEY = urlsafe_b64encode(bytes(range(32))).decode("ascii")
CSRF_RE = re.compile(r'name="csrf_token" value="([^"]+)"')


async def _prepare_web_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    database_path = tmp_path / "web-auth.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_path}")
    monkeypatch.setenv("WEB_SESSION_SECRET", "test-web-session-secret")
    monkeypatch.setenv("WEB_SESSION_SECURE", "0")
    storage.reset_storage_state()
    reset_web_security_state()

    engine = create_database_engine(f"sqlite:///{database_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine


async def _register_account_with_active_connection(
    *,
    email: str,
    domain: str = "clinic",
) -> None:
    async with storage.get_session_factory()() as session:
        account = await register_account(
            session,
            email=email,
            password=TEST_ACCOUNT_PASSWORD,
        )
        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
            domain=domain,
        )
        connection.set_credentials(
            {"domain": domain, "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        session.add(connection)
        await session.commit()


def _mock_active_connection_health(domain: str) -> None:
    respx.get(f"https://billing-api.vetmanager.cloud/host/{domain}").mock(
        return_value=httpx.Response(
            200,
            json={"data": {"url": f"https://{domain}.vetmanager.cloud"}},
        )
    )
    respx.get(f"https://{domain}.vetmanager.cloud/rest/api/client").mock(
        return_value=httpx.Response(200, json={"data": []})
    )


def _extract_csrf_token(html: str) -> str:
    match = CSRF_RE.search(html)
    assert match is not None
    return match.group(1)


async def _post_with_csrf(
    client: httpx.AsyncClient,
    path: str,
    data: dict[str, str],
    *,
    page_path: str | None = None,
    follow_redirects: bool | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    csrf_page = await client.get(page_path or path, headers=headers)
    token = _extract_csrf_token(csrf_page.text)
    request_data = dict(data)
    request_data["csrf_token"] = token
    if follow_redirects is None:
        return await client.post(path, data=request_data, headers=headers)
    return await client.post(
        path,
        data=request_data,
        follow_redirects=follow_redirects,
        headers=headers,
    )


async def _login_client(client: httpx.AsyncClient, email: str) -> None:
    await _post_with_csrf(
        client,
        "/login",
        data={"email": email, "password": TEST_ACCOUNT_PASSWORD},
    )


def _app_client() -> httpx.AsyncClient:
    app = mcp.http_app(path="/mcp", transport="streamable-http")
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(
        transport=transport, base_url="http://testserver", follow_redirects=True
    )
