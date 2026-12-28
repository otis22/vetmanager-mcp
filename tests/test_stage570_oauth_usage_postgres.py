"""Execute the optional OAuth history read on disposable PostgreSQL."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker

import storage
import web_routes_oauth
from storage_models import Account, VetmanagerConnection
from tests.test_stage570_oauth_connection_rights import USED_AT, _grant
from tool_access_registry import PRESET_FULL_ACCESS, PRESET_REPORT_AI


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_history_on_postgres_returns_only_latest_used_grant(monkeypatch):
    url = os.environ["POSTGRES_TEST_DATABASE_URL"]
    target = make_url(url)
    assert target.get_backend_name() == "postgresql"
    assert target.database == "vetmanager_test"
    engine = storage.create_database_engine(url)
    schema = f"stage570_{uuid4().hex}"
    try:
        async with engine.connect() as conn:
            await conn.execute(text(f"CREATE SCHEMA {schema}"))
            await conn.execute(text(f"SET LOCAL search_path TO {schema}"))
            await conn.run_sync(storage.Base.metadata.create_all)
            factory = async_sessionmaker(conn, expire_on_commit=False, join_transaction_mode="create_savepoint")
            monkeypatch.setattr(web_routes_oauth, "get_session_factory", lambda: factory)
            async with factory() as session:
                account = Account(email="oauth-usage@example.invalid", status="active")
                session.add(account)
                await session.flush()
                connection = VetmanagerConnection(account_id=account.id, auth_mode="domain_api_key", status="active")
                session.add(connection)
                await session.flush()
                session.add_all([
                    _grant(account.id, connection.id, "synthetic-client", preset=PRESET_REPORT_AI, used_at=USED_AT),
                    _grant(account.id, connection.id, "synthetic-client", preset=PRESET_FULL_ACCESS, used_at=None),
                    _grant(account.id, connection.id, "different-client", preset=PRESET_FULL_ACCESS, used_at=USED_AT),
                ])
                await session.commit()
            snapshot = await web_routes_oauth._load_oauth_grant_usage(account.id, "synthetic-client", [connection.id])
            assert snapshot == {
                connection.id: web_routes_oauth.OAuthGrantUsage(PRESET_REPORT_AI, USED_AT, "active")
            }
            await conn.rollback()
    finally:
        await engine.dispose()
