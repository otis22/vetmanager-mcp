"""Unit tests for future bearer-token scope manifests."""

import json

import pytest

from service_token_service import issue_service_bearer_token
from storage_models import ServiceBearerToken
from token_scopes import (
    SCOPE_ADMISSIONS_READ,
    SCOPE_ADMISSIONS_WRITE,
    SCOPE_ANALYTICS_READ,
    SCOPE_CLIENTS_READ,
    SCOPE_CLIENTS_WRITE,
    SCOPE_FINANCE_READ,
    SCOPE_INVENTORY_READ,
    SCOPE_MEDICAL_CARDS_READ,
    SCOPE_MEDICAL_CARDS_WRITE,
    SCOPE_MESSAGING_WRITE,
    SCOPE_PETS_READ,
    SCOPE_PETS_WRITE,
    SCOPE_REFERENCE_READ,
    SCOPE_SCHEDULE_WRITE,
    SCOPE_REPORT_AI_WRITE,
    SCOPE_TASKS_READ,
    SCOPE_TASKS_WRITE,
    SCOPE_USERS_READ,
    FULL_ACCESS_SCOPES,
    TOKEN_ACCESS_POLICY_VERSION,
    REPORT_AI_ANALYTICS_SCOPE_BUNDLE,
    deserialize_token_scopes,
    normalize_token_scopes,
)
from tool_access_registry import (
    PRESET_DOCTOR,
    PRESET_FRONTDESK,
    PRESET_FULL_ACCESS,
    PRESET_READ_ONLY,
    PRESET_REPORT_AI,
    PRESET_TASKS_MANAGE,
    PRESET_TASKS_READ,
    TOKEN_PRESET_SCOPES,
    infer_token_preset,
)


def test_service_bearer_token_scope_helpers_roundtrip():
    token = ServiceBearerToken(account_id=1, name="Scoped token")

    token.set_scopes(["clients.read", "pets.write", "clients.read"])

    assert token.access_policy_version == TOKEN_ACCESS_POLICY_VERSION
    assert token.get_scopes() == ["clients.read", "pets.write"]
    assert json.loads(token.scopes_json or "[]") == ["clients.read", "pets.write"]
    assert bool(token.is_depersonalized) is False


def test_legacy_token_without_scopes_gets_full_access_defaults():
    token = ServiceBearerToken(account_id=1, name="Legacy token")

    assert token.get_scopes() == list(FULL_ACCESS_SCOPES)


def test_deserialize_missing_scopes_preserves_legacy_full_access():
    assert deserialize_token_scopes(None) == list(FULL_ACCESS_SCOPES)


FULL_ACCESS_BEFORE_REPORT_AI_WRITE = [
    "admissions.read",
    "admissions.write",
    "analytics.read",
    "analytics.write",
    "clients.read",
    "clients.write",
    "finance.read",
    "finance.write",
    "inventory.read",
    "inventory.write",
    "medical_cards.read",
    "medical_cards.write",
    "messaging.read",
    "messaging.write",
    "pets.read",
    "pets.write",
    "reference.read",
    "users.read",
    "users.write",
]

FULL_ACCESS_BEFORE_RECORDS_DELETE = sorted(
    FULL_ACCESS_BEFORE_REPORT_AI_WRITE + [SCOPE_REPORT_AI_WRITE]
)


def test_deserialize_old_full_access_snapshot_expands_to_current_full_access():
    restored = deserialize_token_scopes(json.dumps(FULL_ACCESS_BEFORE_REPORT_AI_WRITE))

    assert restored == list(FULL_ACCESS_SCOPES)


def test_deserialize_full_access_issued_before_the_delete_right_expands_too():
    restored = deserialize_token_scopes(json.dumps(FULL_ACCESS_BEFORE_RECORDS_DELETE))

    assert restored == list(FULL_ACCESS_SCOPES)


def test_deserialize_old_report_ai_snapshot_expands_to_analytics_bundle():
    old_report_ai_preset = [SCOPE_ANALYTICS_READ, SCOPE_REPORT_AI_WRITE]

    assert deserialize_token_scopes(json.dumps(old_report_ai_preset)) == [
        SCOPE_ADMISSIONS_READ,
        SCOPE_ANALYTICS_READ,
        SCOPE_CLIENTS_READ,
        SCOPE_FINANCE_READ,
        SCOPE_INVENTORY_READ,
        SCOPE_MEDICAL_CARDS_READ,
        SCOPE_PETS_READ,
        SCOPE_REFERENCE_READ,
        SCOPE_REPORT_AI_WRITE,
        SCOPE_USERS_READ,
    ]


def test_analytics_preset_adds_task_read_only_for_new_issuance():
    expected_analytics_scopes = tuple(
        sorted(set(TOKEN_PRESET_SCOPES[PRESET_READ_ONLY]) | {SCOPE_REPORT_AI_WRITE})
    )

    assert TOKEN_PRESET_SCOPES[PRESET_REPORT_AI] == tuple(
        sorted((*expected_analytics_scopes, SCOPE_TASKS_READ))
    )
    assert tuple(sorted(REPORT_AI_ANALYTICS_SCOPE_BUNDLE)) == expected_analytics_scopes


FRONTDESK_BEFORE_TASK = (
    SCOPE_ADMISSIONS_READ,
    SCOPE_ADMISSIONS_WRITE,
    SCOPE_ANALYTICS_READ,
    SCOPE_CLIENTS_READ,
    SCOPE_CLIENTS_WRITE,
    SCOPE_FINANCE_READ,
    SCOPE_MESSAGING_WRITE,
    SCOPE_PETS_READ,
    SCOPE_PETS_WRITE,
    SCOPE_REFERENCE_READ,
    SCOPE_SCHEDULE_WRITE,
    SCOPE_USERS_READ,
)

@pytest.mark.parametrize(
    ("scopes", "preset"),
    [
        (FULL_ACCESS_SCOPES, PRESET_FULL_ACCESS),
        (FRONTDESK_BEFORE_TASK, PRESET_FRONTDESK),
        (REPORT_AI_ANALYTICS_SCOPE_BUNDLE, PRESET_REPORT_AI),
        ((), None),
    ],
)
def test_infer_token_preset_preserves_historical_group_labels(scopes, preset):
    assert infer_token_preset(scopes) == preset


def test_normalize_token_scopes_rejects_unknown_values():
    with pytest.raises(ValueError, match="Unknown token scopes"):
        normalize_token_scopes(["clients.read", "unknown.scope"])


@pytest.mark.asyncio
async def test_issue_service_bearer_token_persists_default_full_access_scopes(tmp_path):
    from pathlib import Path

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from storage import Base, create_database_engine
    from storage_models import Account

    database_path = Path(tmp_path) / "token-scopes.db"
    engine = create_database_engine(f"sqlite:///{database_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            account = Account(email="scopes@example.com", status="active")
            session.add(account)
            await session.commit()

        async with session_factory() as session:
            token, _ = await issue_service_bearer_token(
                session,
                account_id=1,
                name="Default access token",
                expires_in_days=7,
                ip_mask="*.*.*.*",
            )

        assert token.access_policy_version == TOKEN_ACCESS_POLICY_VERSION
        assert deserialize_token_scopes(token.scopes_json) == sorted(
            (*FULL_ACCESS_SCOPES, SCOPE_TASKS_READ, SCOPE_TASKS_WRITE)
        )
        assert token.is_depersonalized is False
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_issue_service_bearer_token_persists_depersonalized_policy_flag(tmp_path):
    from pathlib import Path

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from storage import Base, create_database_engine
    from storage_models import Account

    database_path = Path(tmp_path) / "token-policy.db"
    engine = create_database_engine(f"sqlite:///{database_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            account = Account(email="privacy@example.com", status="active")
            session.add(account)
            await session.commit()

        async with session_factory() as session:
            token, _ = await issue_service_bearer_token(
                session,
                account_id=1,
                name="Depersonalized token",
                expires_in_days=7,
                is_depersonalized=True,
                ip_mask="*.*.*.*",
            )

        assert token.is_depersonalized is True
        assert deserialize_token_scopes(token.scopes_json) == sorted(
            (*FULL_ACCESS_SCOPES, SCOPE_TASKS_READ, SCOPE_TASKS_WRITE)
        )
    finally:
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("preset", "expected_scopes"),
    [
        (PRESET_FRONTDESK, (*FRONTDESK_BEFORE_TASK, SCOPE_TASKS_READ)),
        (
            PRESET_DOCTOR,
            (
                SCOPE_ADMISSIONS_READ,
                SCOPE_ANALYTICS_READ,
                SCOPE_MEDICAL_CARDS_READ,
                SCOPE_MEDICAL_CARDS_WRITE,
                SCOPE_PETS_READ,
                SCOPE_REFERENCE_READ,
                SCOPE_TASKS_READ,
                SCOPE_USERS_READ,
            ),
        ),
        (PRESET_TASKS_READ, (SCOPE_TASKS_READ,)),
        (PRESET_TASKS_MANAGE, (SCOPE_TASKS_READ, SCOPE_TASKS_WRITE)),
    ],
)
async def test_issue_service_bearer_token_uses_selected_access_preset_scopes(
    tmp_path, preset, expected_scopes
):
    from pathlib import Path

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from storage import Base, create_database_engine
    from storage_models import Account

    database_path = Path(tmp_path) / "token-preset.db"
    engine = create_database_engine(f"sqlite:///{database_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            account = Account(email="preset@example.com", status="active")
            session.add(account)
            await session.commit()

        async with session_factory() as session:
            token, _ = await issue_service_bearer_token(
                session,
                account_id=1,
                name="Preset token",
                access_preset=preset,
                ip_mask="*.*.*.*",
            )

        assert deserialize_token_scopes(token.scopes_json) == sorted(expected_scopes)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_issue_service_bearer_token_uses_report_ai_access_preset_scopes(tmp_path):
    from pathlib import Path

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from storage import Base, create_database_engine
    from storage_models import Account

    database_path = Path(tmp_path) / "token-report-ai-preset.db"
    engine = create_database_engine(f"sqlite:///{database_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            account = Account(email="report-ai-preset@example.com", status="active")
            session.add(account)
            await session.commit()

        async with session_factory() as session:
            token, _ = await issue_service_bearer_token(
                session,
                account_id=1,
                name="Report AI token",
                access_preset=PRESET_REPORT_AI,
                ip_mask="*.*.*.*",
            )

        assert deserialize_token_scopes(token.scopes_json) == [
            SCOPE_ADMISSIONS_READ,
            SCOPE_ANALYTICS_READ,
            SCOPE_CLIENTS_READ,
            SCOPE_FINANCE_READ,
            SCOPE_INVENTORY_READ,
            SCOPE_MEDICAL_CARDS_READ,
            SCOPE_PETS_READ,
            SCOPE_REFERENCE_READ,
            SCOPE_REPORT_AI_WRITE,
            SCOPE_TASKS_READ,
            SCOPE_USERS_READ,
        ]
    finally:
        await engine.dispose()
