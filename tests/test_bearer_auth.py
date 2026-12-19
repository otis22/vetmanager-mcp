"""Unit tests for stage 22.2 bearer token lookup."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import select, text

import auth.bearer as bearer_auth_impl
from bearer_auth import resolve_bearer_auth_context
from bearer_token_manager import generate_bearer_token
from exceptions import AuthError, RateLimitError
from storage_models import Account, ServiceBearerToken, TokenUsageLog, TokenUsageStat, VetmanagerConnection
from storage_models import TOKEN_STATUS_DISABLED
from token_scopes import (
    FULL_ACCESS_SCOPES,
    LEGACY_FULL_ACCESS_SCOPE_SNAPSHOTS,
    SCOPE_TASKS_READ,
    SCOPE_TASKS_WRITE,
)
from vetmanager_auth import VETMANAGER_AUTH_MODE_USER_TOKEN


TEST_ENCRYPTION_KEY = "2M4BZ-HQ_z5oz8OnVwvj4zNQoBL8e50cdjOMoGlWifA="


@pytest_asyncio.fixture
async def session_factory(tmp_path: Path, sqlite_session_factory_builder):
    return await sqlite_session_factory_builder(tmp_path / "bearer-auth.db")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scopes_json", "expected_scopes"),
    [
        pytest.param(None, FULL_ACCESS_SCOPES, id="null"),
        pytest.param(json.dumps(FULL_ACCESS_SCOPES), FULL_ACCESS_SCOPES, id="before-task"),
        pytest.param(json.dumps(LEGACY_FULL_ACCESS_SCOPE_SNAPSHOTS[0]), FULL_ACCESS_SCOPES, id="historical"),
        pytest.param(
            json.dumps([*FULL_ACCESS_SCOPES, SCOPE_TASKS_READ, SCOPE_TASKS_WRITE]),
            tuple(sorted((*FULL_ACCESS_SCOPES, SCOPE_TASKS_READ, SCOPE_TASKS_WRITE))),
            id="new-full",
        ),
    ],
)
async def test_resolve_bearer_auth_context_returns_active_account_and_connection(
    session_factory, scopes_json, expected_scopes
):
    """Lookup should resolve token -> account -> active Vetmanager connection."""
    raw_token = generate_bearer_token()

    async with session_factory() as session:
        account = Account(email="ops@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
            domain="clinic-a",
        )
        connection.set_credentials(
            {"domain": "clinic-a", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(account_id=account.id, name="Cursor token", scopes_json=scopes_json)
        token.set_raw_token(raw_token)
        session.add_all([connection, token])
        await session.commit()

    async with session_factory() as session:
        context = await resolve_bearer_auth_context(
            raw_token,
            session,
            encryption_key=TEST_ENCRYPTION_KEY,
        )

    assert context.account_id == account.id
    assert context.connection_id == connection.id
    assert context.bearer_token_id == token.id
    assert context.auth_mode == "domain_api_key"
    assert context.domain == "clinic-a"
    assert context.api_key == "secret-key"
    assert context.scopes == expected_scopes
    if scopes_json is None:
        assert token.scopes_json is None
    assert context.is_depersonalized is False


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_exposes_depersonalized_policy(session_factory):
    """Resolved bearer context should carry token depersonalization policy."""
    raw_token = generate_bearer_token()

    async with session_factory() as session:
        account = Account(email="ops@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
            domain="clinic-a",
        )
        connection.set_credentials(
            {"domain": "clinic-a", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(
            account_id=account.id,
            name="Depersonalized token",
            is_depersonalized=True,
        )
        token.set_raw_token(raw_token)
        session.add_all([connection, token])
        await session.commit()

    async with session_factory() as session:
        context = await resolve_bearer_auth_context(
            raw_token,
            session,
            encryption_key=TEST_ENCRYPTION_KEY,
        )

    assert context.is_depersonalized is True


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_returns_normalized_credentials_for_user_token_mode(
    session_factory,
):
    """Bearer runtime should expose the same normalized context for user_token mode."""
    raw_token = generate_bearer_token()

    async with session_factory() as session:
        account = Account(email="ops@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode=VETMANAGER_AUTH_MODE_USER_TOKEN,
            status="active",
            domain="clinic-user",
        )
        connection.set_credentials(
            {"domain": "clinic-user", "user_token": "user-token-secret"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(account_id=account.id, name="Cursor token")
        token.set_raw_token(raw_token)
        session.add_all([connection, token])
        await session.commit()

    async with session_factory() as session:
        context = await resolve_bearer_auth_context(
            raw_token,
            session,
            encryption_key=TEST_ENCRYPTION_KEY,
        )

    assert context.account_id == account.id
    assert context.connection_id == connection.id
    assert context.bearer_token_id == token.id
    assert context.auth_mode == VETMANAGER_AUTH_MODE_USER_TOKEN
    assert context.domain == "clinic-user"
    assert context.api_key == "user-token-secret"


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_updates_last_used_at_for_active_token(session_factory):
    """Successful bearer resolution should stamp last_used_at for usage accounting."""
    raw_token = generate_bearer_token()
    used_at = datetime(2026, 3, 21, 12, 0, tzinfo=timezone.utc)

    async with session_factory() as session:
        account = Account(email="ops@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
            domain="clinic-a",
        )
        connection.set_credentials(
            {"domain": "clinic-a", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(account_id=account.id, name="Cursor token")
        token.set_raw_token(raw_token)
        session.add_all([connection, token])
        await session.commit()

    async with session_factory() as session:
        await resolve_bearer_auth_context(
            raw_token,
            session,
            encryption_key=TEST_ENCRYPTION_KEY,
            now=used_at,
        )

    async with session_factory() as session:
        stored = await session.get(ServiceBearerToken, 1)

    assert stored is not None
    assert stored.last_used_at is not None
    assert stored.last_used_at.replace(tzinfo=timezone.utc) == used_at


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_increments_request_count(session_factory):
    """Successful bearer resolution should create/update usage stats request count."""
    raw_token = generate_bearer_token()
    used_at = datetime(2026, 3, 21, 12, 5, tzinfo=timezone.utc)

    async with session_factory() as session:
        account = Account(email="ops@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
            domain="clinic-a",
        )
        connection.set_credentials(
            {"domain": "clinic-a", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(account_id=account.id, name="Cursor token")
        token.set_raw_token(raw_token)
        session.add_all([connection, token])
        await session.commit()

    async with session_factory() as session:
        await resolve_bearer_auth_context(
            raw_token,
            session,
            encryption_key=TEST_ENCRYPTION_KEY,
            now=used_at,
        )
    async with session_factory() as session:
        await resolve_bearer_auth_context(
            raw_token,
            session,
            encryption_key=TEST_ENCRYPTION_KEY,
            now=used_at,
        )

    async with session_factory() as session:
        stats = await session.scalar(
            select(TokenUsageStat).where(TokenUsageStat.bearer_token_id == 1)
        )

    assert stats is not None
    assert stats.request_count == 2
    assert stats.last_used_at is not None
    assert stats.last_used_at.replace(tzinfo=timezone.utc) == used_at


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_does_not_increment_request_count_on_auth_failure(
    session_factory,
):
    """Usage stats are success-only; failed auth must not drive activation readiness."""
    raw_token = generate_bearer_token()

    async with session_factory() as session:
        account = Account(email="no-scopes@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
            domain="clinic-a",
        )
        connection.set_credentials(
            {"domain": "clinic-a", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(account_id=account.id, name="No scopes token")
        token.set_raw_token(raw_token)
        token.scopes_json = "[]"
        session.add_all([connection, token])
        await session.commit()
        token_id = token.id

    async with session_factory() as session:
        with pytest.raises(AuthError, match="no authorized scopes"):
            await resolve_bearer_auth_context(
                raw_token,
                session,
                encryption_key=TEST_ENCRYPTION_KEY,
            )

    async with session_factory() as session:
        stats = await session.scalar(
            select(TokenUsageStat).where(TokenUsageStat.bearer_token_id == token_id)
        )
        stored_token = await session.get(ServiceBearerToken, token_id)

    assert stats is None
    assert stored_token is not None
    assert stored_token.last_used_at is None


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_concurrent_first_successes_keep_usage_stats(
    session_factory,
):
    raw_token = generate_bearer_token()
    used_at = datetime(2026, 3, 21, 12, 10, tzinfo=timezone.utc)

    async with session_factory() as session:
        account = Account(email="ops-concurrent@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
            domain="clinic-concurrent",
        )
        connection.set_credentials(
            {"domain": "clinic-concurrent", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(account_id=account.id, name="Concurrent token")
        token.set_raw_token(raw_token)
        session.add_all([connection, token])
        await session.commit()

    async def _resolve_once():
        async with session_factory() as session:
            return await resolve_bearer_auth_context(
                raw_token,
                session,
                encryption_key=TEST_ENCRYPTION_KEY,
                now=used_at,
            )

    await asyncio.gather(*[_resolve_once() for _ in range(5)])

    async with session_factory() as session:
        rows = (
            await session.execute(
                select(TokenUsageStat).where(TokenUsageStat.bearer_token_id == 1)
            )
        ).scalars().all()

    assert len(rows) == 1
    assert rows[0].request_count == 5


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_keeps_auth_success_when_usage_stats_fail(
    session_factory,
    monkeypatch,
):
    raw_token = generate_bearer_token()
    used_at = datetime(2026, 3, 21, 12, 20, tzinfo=timezone.utc)

    async with session_factory() as session:
        account = Account(email="ops-stats-fail@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
            domain="clinic-stats-fail",
        )
        connection.set_credentials(
            {"domain": "clinic-stats-fail", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(account_id=account.id, name="Stats fail token")
        token.set_raw_token(raw_token)
        session.add_all([connection, token])
        await session.commit()
        token_id = token.id

    def _broken_stats_statement(dialect_name: str, token_id: int):
        return text("INSERT INTO missing_token_usage_stats_table VALUES (1)")

    monkeypatch.setattr(
        bearer_auth_impl,
        "_token_usage_stat_conflict_insert_statement",
        _broken_stats_statement,
    )

    async with session_factory() as session:
        context = await resolve_bearer_auth_context(
            raw_token,
            session,
            encryption_key=TEST_ENCRYPTION_KEY,
            now=used_at,
        )

    async with session_factory() as session:
        audit_rows = (
            await session.execute(
                select(TokenUsageLog).where(TokenUsageLog.bearer_token_id == token_id)
            )
        ).scalars().all()
        persisted_token = await session.get(ServiceBearerToken, token_id)
        stats = await session.scalar(
            select(TokenUsageStat).where(TokenUsageStat.bearer_token_id == token_id)
        )

    assert context.bearer_token_id == token_id
    assert len(audit_rows) == 1
    assert persisted_token is not None
    assert persisted_token.last_used_at is not None
    assert persisted_token.last_used_at.replace(tzinfo=timezone.utc) == used_at
    assert stats is None


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_writes_success_audit_log(session_factory):
    """Successful bearer auth should append a token auth audit event."""
    raw_token = generate_bearer_token()

    async with session_factory() as session:
        account = Account(email="ops@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
            domain="clinic-a",
        )
        connection.set_credentials(
            {"domain": "clinic-a", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(account_id=account.id, name="Cursor token")
        token.set_raw_token(raw_token)
        session.add_all([connection, token])
        await session.commit()

    async with session_factory() as session:
        await resolve_bearer_auth_context(
            raw_token,
            session,
            encryption_key=TEST_ENCRYPTION_KEY,
        )

    async with session_factory() as session:
        logs = (
            await session.execute(
                select(TokenUsageLog)
                .where(TokenUsageLog.bearer_token_id == 1)
                .order_by(TokenUsageLog.id.asc())
            )
        ).scalars().all()

    assert [log.event_type for log in logs] == ["token_auth_succeeded"]
    assert "secret-key" not in (logs[0].details_json or "")
    assert "clinic-a" in (logs[0].details_json or "")


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_rejects_revoked_token(session_factory):
    """Lookup should reject revoked bearer tokens."""
    raw_token = generate_bearer_token()

    async with session_factory() as session:
        account = Account(email="ops@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
        )
        connection.set_credentials(
            {"domain": "clinic-a", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(account_id=account.id, name="Cursor token")
        token.set_raw_token(raw_token)
        token.revoke()
        session.add_all([connection, token])
        await session.commit()

    async with session_factory() as session:
        with pytest.raises(AuthError, match="Invalid authorization"):
            await resolve_bearer_auth_context(
                raw_token,
                session,
                encryption_key=TEST_ENCRYPTION_KEY,
            )

    async with session_factory() as session:
        logs = (
            await session.execute(
                select(TokenUsageLog)
                .where(TokenUsageLog.bearer_token_id == 1)
                .order_by(TokenUsageLog.id.asc())
            )
        ).scalars().all()

    assert [log.event_type for log in logs] == ["token_auth_failed_revoked"]


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_rejects_invalid_token(session_factory):
    """Lookup should fail safely for unknown bearer token."""
    async with session_factory() as session:
        with pytest.raises(AuthError, match="Invalid authorization"):
            await resolve_bearer_auth_context(
                "vm_st_nonexistent_token",
                session,
                encryption_key=TEST_ENCRYPTION_KEY,
            )


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_invalid_token_emits_security_log(
    session_factory,
    caplog,
):
    raw_token = "vm_st_nonexistent_secret_token"
    caplog.set_level(logging.WARNING, logger="vetmanager.security")

    async with session_factory() as session:
        with pytest.raises(AuthError, match="Invalid authorization"):
            await resolve_bearer_auth_context(
                raw_token,
                session,
                encryption_key=TEST_ENCRYPTION_KEY,
            )

    records = [
        record for record in caplog.records
        if record.__dict__.get("event_name") == "bearer_auth_failed"
    ]
    assert len(records) == 1
    assert records[0].__dict__.get("source") == "bearer_runtime"
    assert records[0].__dict__.get("reason") == "invalid_token"
    serialized = "\n".join(str(record.__dict__) for record in records)
    assert raw_token not in serialized
    assert "nonexistent_secret_token" not in serialized


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_disabled_token_writes_audit_log(
    session_factory,
):
    raw_token = generate_bearer_token()

    async with session_factory() as session:
        account = Account(email="ops@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
        )
        connection.set_credentials(
            {"domain": "clinic-a", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(account_id=account.id, name="Disabled token")
        token.set_raw_token(raw_token)
        token.status = TOKEN_STATUS_DISABLED
        session.add_all([connection, token])
        await session.commit()

    async with session_factory() as session:
        with pytest.raises(AuthError) as exc_info:
            await resolve_bearer_auth_context(
                raw_token,
                session,
                encryption_key=TEST_ENCRYPTION_KEY,
            )

    assert exc_info.value.status_code == 401
    assert str(exc_info.value) == "Invalid authorization."

    async with session_factory() as session:
        logs = (
            await session.execute(
                select(TokenUsageLog)
                .where(TokenUsageLog.bearer_token_id == 1)
                .order_by(TokenUsageLog.id.asc())
            )
        ).scalars().all()

    assert [log.event_type for log in logs] == ["token_auth_failed_disabled"]


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_disabled_audit_failure_still_rejects(
    session_factory,
    monkeypatch,
    caplog,
):
    raw_token = generate_bearer_token()

    async with session_factory() as session:
        account = Account(email="ops@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
        )
        connection.set_credentials(
            {"domain": "clinic-a", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(account_id=account.id, name="Disabled token")
        token.set_raw_token(raw_token)
        token.status = TOKEN_STATUS_DISABLED
        session.add_all([connection, token])
        await session.commit()

    async def _broken_commit(*_args, **_kwargs):
        raise RuntimeError("audit storage down")

    monkeypatch.setattr(bearer_auth_impl, "commit_token_usage_log", _broken_commit)
    caplog.set_level(logging.WARNING, logger="vetmanager.security")

    async with session_factory() as session:
        with pytest.raises(AuthError) as exc_info:
            await resolve_bearer_auth_context(
                raw_token,
                session,
                encryption_key=TEST_ENCRYPTION_KEY,
            )

    assert exc_info.value.status_code == 401
    assert str(exc_info.value) == "Invalid authorization."
    assert any(
        record.__dict__.get("event_name") == "token_audit_log_failed"
        and record.__dict__.get("token_event_type") == "token_auth_failed_disabled"
        for record in caplog.records
    )


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_rejects_expired_token(session_factory):
    """Lookup should reject expired bearer tokens."""
    from datetime import datetime, timedelta, timezone

    raw_token = generate_bearer_token()

    async with session_factory() as session:
        account = Account(email="ops@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="active",
        )
        connection.set_credentials(
            {"domain": "clinic-a", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(
            account_id=account.id,
            name="Cursor token",
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        )
        token.set_raw_token(raw_token)
        session.add_all([connection, token])
        await session.commit()

    async with session_factory() as session:
        with pytest.raises(AuthError, match="Invalid authorization"):
            await resolve_bearer_auth_context(
                raw_token,
                session,
                encryption_key=TEST_ENCRYPTION_KEY,
            )

    async with session_factory() as session:
        logs = (
            await session.execute(
                select(TokenUsageLog)
                .where(TokenUsageLog.bearer_token_id == 1)
                .order_by(TokenUsageLog.id.asc())
            )
        ).scalars().all()

    assert [log.event_type for log in logs] == ["token_auth_failed_expired"]


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_requires_active_connection(session_factory):
    """Lookup should fail when account has no active Vetmanager connection."""
    raw_token = generate_bearer_token()

    async with session_factory() as session:
        account = Account(email="ops@example.com", status="active")
        session.add(account)
        await session.flush()

        connection = VetmanagerConnection(
            account_id=account.id,
            auth_mode="domain_api_key",
            status="disabled",
        )
        connection.set_credentials(
            {"domain": "clinic-a", "api_key": "secret-key"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(account_id=account.id, name="Cursor token")
        token.set_raw_token(raw_token)
        session.add_all([connection, token])
        await session.commit()

    async with session_factory() as session:
        with pytest.raises(AuthError, match="Invalid authorization"):
            await resolve_bearer_auth_context(
                raw_token,
                session,
                encryption_key=TEST_ENCRYPTION_KEY,
            )

    async with session_factory() as session:
        logs = (
            await session.execute(
                select(TokenUsageLog)
                .where(TokenUsageLog.bearer_token_id == 1)
                .order_by(TokenUsageLog.id.asc())
            )
        ).scalars().all()

    assert [log.event_type for log in logs] == ["token_auth_failed_no_connection"]


@pytest.mark.asyncio
async def test_resolve_bearer_auth_context_writes_rate_limit_audit_log(session_factory, monkeypatch):
    """Rate-limited bearer auth should append a dedicated audit event."""
    import bearer_rate_limiter

    raw_token = generate_bearer_token()
    used_at = datetime(2026, 3, 21, 12, 45, tzinfo=timezone.utc)
    monkeypatch.setenv("BEARER_RATE_LIMIT_REQUESTS", "1")
    monkeypatch.setenv("BEARER_RATE_LIMIT_WINDOW_SECONDS", "60")
    bearer_rate_limiter.reset_bearer_rate_limiter()

    try:
        async with session_factory() as session:
            account = Account(email="ops@example.com", status="active")
            session.add(account)
            await session.flush()

            connection = VetmanagerConnection(
                account_id=account.id,
                auth_mode="domain_api_key",
                status="active",
                domain="clinic-a",
            )
            connection.set_credentials(
                {"domain": "clinic-a", "api_key": "secret-key"},
                encryption_key=TEST_ENCRYPTION_KEY,
            )
            token = ServiceBearerToken(account_id=account.id, name="Cursor token")
            token.set_raw_token(raw_token)
            session.add_all([connection, token])
            await session.commit()

        async with session_factory() as session:
            await resolve_bearer_auth_context(
                raw_token,
                session,
                encryption_key=TEST_ENCRYPTION_KEY,
                now=used_at,
            )
        async with session_factory() as session:
            with pytest.raises(RateLimitError, match="rate limit exceeded"):
                await resolve_bearer_auth_context(
                    raw_token,
                    session,
                    encryption_key=TEST_ENCRYPTION_KEY,
                    now=used_at,
                )

        async with session_factory() as session:
            logs = (
                await session.execute(
                    select(TokenUsageLog)
                    .where(TokenUsageLog.bearer_token_id == 1)
                    .order_by(TokenUsageLog.id.asc())
                )
            ).scalars().all()
    finally:
        bearer_rate_limiter.reset_bearer_rate_limiter()

    assert [log.event_type for log in logs] == [
        "token_auth_succeeded",
        "token_auth_rate_limited",
    ]
    assert "retry_after_seconds" in (logs[-1].details_json or "")
