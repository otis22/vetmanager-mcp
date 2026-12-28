"""Regression controls for OAuth consent history and the cabinet."""

from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import datetime, timezone

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

import storage
import web
from server import mcp
from storage_models import OAuthGrant, VetmanagerConnection
from tests.test_stage173_oauth_metadata import (
    CSRF_RE,
    REQUEST_STATE_RE,
    _register_account_with_connection,
    _register_oauth_client,
)
from tests.test_stage173_oauth_metadata import oauth_db as oauth_db
from tool_access_registry import PRESET_FULL_ACCESS, PRESET_REPORT_AI, TOKEN_PRESET_SCOPES
from web_auth import SESSION_COOKIE_NAME, create_account_session_token


REDIRECT = "https://127.0.0.1:9/callback"
SITE = "https://test.example.com"
USED_AT = datetime(2026, 12, 1, 12, 1, 2, tzinfo=timezone.utc)


def authorize_params(client_id: str, *, challenge: str = "synthetic-challenge") -> dict[str, str]:
    return {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": REDIRECT,
        "resource": f"{SITE}/mcp",
        "scope": "clients.read offline_access",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }


def _last_use(response: httpx.Response) -> str:
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    match = re.search(r'<section[^>]*data-testid="oauth-last-use"[^>]*>(.*?)</section>', response.text, re.S)
    assert match, "Consent must have a separate last-used connection block"
    return match.group(1)


def _grant(account_id, connection_id, client_id, *, preset, used_at, status="active") -> OAuthGrant:
    return OAuthGrant(
        account_id=account_id,
        vetmanager_connection_id=connection_id,
        client_id=client_id,
        access_preset=preset,
        last_used_at=used_at,
        status=status,
        scopes_json=json.dumps(TOKEN_PRESET_SCOPES[PRESET_FULL_ACCESS]),
    )


async def _connect_and_seed_history(account_id, other_account, client_id, other_client):
    async with storage.get_session_factory()() as session:
        first = await session.scalar(
            select(VetmanagerConnection).where(VetmanagerConnection.account_id == account_id)
        )
        other = await session.scalar(
            select(VetmanagerConnection).where(VetmanagerConnection.account_id == other_account)
        )
        second = VetmanagerConnection(account_id=account_id, domain="second-synthetic",
                                      auth_mode=first.auth_mode, status="disabled")
        session.add(second)
        await session.flush()
        earlier = USED_AT.replace(minute=0)
        later = USED_AT.replace(minute=2)
        session.add_all([
            _grant(account_id, first.id, client_id, preset=PRESET_REPORT_AI, used_at=earlier),
            _grant(account_id, first.id, client_id, preset=PRESET_REPORT_AI, used_at=USED_AT),
            _grant(account_id, first.id, client_id, preset=PRESET_FULL_ACCESS, used_at=None),
            _grant(account_id, second.id, client_id, preset=None, used_at=later, status="revoked"),
            _grant(account_id, first.id, other_client, preset=PRESET_FULL_ACCESS, used_at=later),
            _grant(other_account, other.id, client_id, preset=PRESET_FULL_ACCESS, used_at=later),
            _grant(other_account, first.id, client_id, preset=PRESET_FULL_ACCESS, used_at=later),
        ])
        await session.commit()
        return first.id, second.id, other.id


def _consent_form(page, connection_id):
    return {
        "csrf_token": CSRF_RE.search(page.text).group(1),
        "request_state": REQUEST_STATE_RE.search(page.text).group(1),
        "connection_id": str(connection_id),
        "access_preset": PRESET_REPORT_AI,
        "privacy_mode": "depersonalized",
    }


@pytest.mark.asyncio
async def test_history_is_limited_to_validated_client_account_and_active_connection(oauth_db, monkeypatch):
    monkeypatch.setenv("SITE_BASE_URL", SITE)
    account_id = await _register_account_with_connection("first@example.invalid")
    other_account = await _register_account_with_connection("second@example.invalid")
    transport = httpx.ASGITransport(app=mcp.http_app(path="/mcp", transport="streamable-http"))
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        client.cookies.set(SESSION_COOKIE_NAME, create_account_session_token(account_id))
        metadata = {"client_name": "Тестовый помощник", "redirect_uri": REDIRECT}
        client_id = await _register_oauth_client(client, **metadata)
        other_client = await _register_oauth_client(client, **metadata)
        params = authorize_params(client_id)

        initial = await client.get("/oauth/authorize", params=params)
        assert "ещё не обращался" in _last_use(initial)

        first_id, second_id, other_id = await _connect_and_seed_history(
            account_id, other_account, client_id, other_client
        )
        response = await client.get("/oauth/authorize", params=params)
        history = _last_use(response)
        assert "Аналитика" in history and "Полный доступ" not in history
        assert 'datetime="2026-12-01T12:01:02+00:00" data-local-time="seconds"' in history
        assert "2026-12-01T12:02:02" not in history
        assert f'<option value="{PRESET_REPORT_AI}" selected>Аналитика</option>' in response.text

        new_client = await _register_oauth_client(client, **metadata)
        fresh = await client.get("/oauth/authorize", params=authorize_params(new_client))
        assert "ещё не обращался" in _last_use(fresh)

        for connection_id in (second_id, other_id):
            denied = await client.post("/oauth/authorize/consent", data=_consent_form(response, connection_id))
            assert denied.status_code == 400
            assert "Selected Vetmanager connection is not active" in denied.text

        async with storage.get_session_factory()() as session:
            first = await session.get(VetmanagerConnection, first_id)
            first.status = "disabled"
            await session.flush()
            second = await session.get(VetmanagerConnection, second_id)
            second.status = "active"
            await session.commit()

        switched = await client.get("/oauth/authorize", params=params)
        history = _last_use(switched)
        assert "2026-12-01T12:02:02" in history
        assert "Настроен вручную" in history and "Отозван" in history
        assert "Аналитика" not in history and "Полный доступ" not in history
        assert "second-synthetic" in switched.text


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["storage", "timeout"])
async def test_optional_history_failure_leaves_consent_usable(oauth_db, monkeypatch, failure):
    monkeypatch.setenv("SITE_BASE_URL", SITE)
    account_id = await _register_account_with_connection()
    async with storage.get_session_factory()() as session:
        connection_id = await session.scalar(select(VetmanagerConnection.id))

    execute = AsyncSession.execute
    attempted = asyncio.Event()

    async def failing_snapshot(session, statement, *args, **kwargs):
        if "oauth_grants" in str(statement):
            attempted.set()
            if failure == "timeout":
                await asyncio.sleep(10)
            raise SQLAlchemyError("synthetic-history-failure")
        return await execute(session, statement, *args, **kwargs)

    transport = httpx.ASGITransport(app=mcp.http_app(path="/mcp", transport="streamable-http"))
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        client.cookies.set(SESSION_COOKIE_NAME, create_account_session_token(account_id))
        client_id = await _register_oauth_client(client, redirect_uri=REDIRECT)
        with monkeypatch.context() as patches:
            patches.setattr(AsyncSession, "execute", failing_snapshot)
            started = time.monotonic()
            response = await client.get("/oauth/authorize", params=authorize_params(client_id))
            elapsed = time.monotonic() - started
        assert "временно недоступны" in _last_use(response)
        assert "synthetic-history-failure" not in response.text
        assert attempted.is_set() and elapsed < 2.5
        assert f'value="{PRESET_REPORT_AI}" selected' in response.text
        form = _consent_form(response, connection_id)
        assert (await client.post("/oauth/authorize/consent", data={**form, "csrf_token": ""})).status_code == 400
        assert (await client.post("/oauth/authorize/consent", data=form)).status_code == 303
    print(f"local consent history {failure}: GET 200 in {elapsed:.3f}s, invalid CSRF 400, consent POST 303")


@pytest.mark.asyncio
async def test_cabinet_distinguishes_grant_profile_issuance_usage_and_revoke(oauth_db, monkeypatch):
    async def fake_health(*args, **kwargs):
        return "active", "ok"

    monkeypatch.setattr(web, "evaluate_connection_health", fake_health)
    account_id = await _register_account_with_connection()
    transport = httpx.ASGITransport(app=mcp.http_app(path="/mcp", transport="streamable-http"))
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        client.cookies.set(SESSION_COOKIE_NAME, create_account_session_token(account_id))
        client_id = await _register_oauth_client(client, client_name="Тестовый помощник")
        async with storage.get_session_factory()() as session:
            connection = await session.scalar(select(VetmanagerConnection))
            session.add_all([
                _grant(account_id, connection.id, client_id, preset=PRESET_REPORT_AI, used_at=USED_AT),
                _grant(account_id, connection.id, client_id, preset=PRESET_FULL_ACCESS, used_at=None),
                _grant(account_id, connection.id, client_id, preset=None, used_at=None),
            ])
            await session.commit()
        response = await client.get("/account")

    assert response.status_code == 200
    table = response.text.split('data-testid="oauth-grant-list"', 1)[1].split("</table>", 1)[0]
    assert "<th>Профиль доступа</th>" in table and "<th>Выдано</th>" in table
    assert "повторите действие в помощнике" in response.text
    assert "обновите страницу кабинета" in response.text
    rows = re.findall(r"<tr>(<td class=\"grant-name-cell\".*?)</tr>", table, re.S)
    assert len(rows) == 3
    assert any("Аналитика" in row and "2026-12-01T12:01:02" in row for row in rows)
    assert any("Полный доступ" in row and "Ещё не использовалось" in row for row in rows)
    assert any("Настроен вручную" in row and "Ещё не использовалось" in row for row in rows)
    assert all("Другие подключения помощника сохранятся" in row for row in rows)
