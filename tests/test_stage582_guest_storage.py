"""Additive guest schema and SQL guards on the shared feedback store."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from alembic import command
import pytest
from sqlalchemy import DateTime, bindparam, create_engine, inspect, text
from sqlalchemy.exc import DBAPIError

from tests.test_migrations import _make_alembic_config
from tests.test_stage576_feedback_history import history_pg as history_pg


def _insert_guest(connection, row_key, *, nonce="1" * 64):
    connection.execute(text("""
        INSERT INTO guest_feedback_tickets
            (report_row_key, region, topic, intent_nonce, payload_mac, secret_verifier, expires_at)
        VALUES (:key, 'ru', 'login', :nonce, :digest, :digest, :expires)
    """).bindparams(bindparam("expires", type_=DateTime(timezone=True))),
        {"key": row_key, "nonce": nonce, "digest": "2" * 64,
           "expires": datetime.now(timezone.utc) + timedelta(days=1)})


def test_guest_migration_is_additive_and_keeps_old_feedback(tmp_path):
    cfg = _make_alembic_config(tmp_path)
    command.upgrade(cfg, "20261230_000037")
    engine = create_engine(cfg.get_main_option("sqlalchemy.url"))
    try:
        row_key = str(uuid4())
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO agent_feedback_reports
                    (id, reply_row_key, source, category, severity, status, summary, details)
                VALUES (1, :key, 'human', 'other', 'medium', 'new', 'Synthetic', 'Preserve this')
            """), {"key": row_key})
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            assert conn.execute(text("SELECT details FROM agent_feedback_reports WHERE id=1")).scalar_one() == "Preserve this"
            assert conn.execute(text("SELECT COUNT(*) FROM guest_feedback_tickets")).scalar_one() == 0
            assert inspect(conn).get_foreign_keys("guest_feedback_tickets")[0]["options"] == {"ondelete": "CASCADE"}
            _insert_guest(conn, row_key)
        with pytest.raises(RuntimeError, match="Preserve guest tickets"):
            command.downgrade(cfg, "20261230_000037")
    finally:
        engine.dispose()


def _guest_binding(connection, row_key):
    return connection.execute(text("""
        SELECT intent_nonce, secret_verifier, reply, reply_operation, reply_epoch, reply_approval
        FROM guest_feedback_tickets WHERE report_row_key = :key
    """), {"key": row_key}).one()


@pytest.mark.postgres
def test_guest_postgres_binding_and_single_reply_are_guarded(history_pg):
    with history_pg.begin() as conn:
        account_key, guest_key = conn.execute(text(
            "SELECT reply_row_key FROM agent_feedback_reports WHERE id IN (1, 3) ORDER BY id",
        )).scalars()
        _insert_guest(conn, guest_key)
    with pytest.raises(DBAPIError, match="requires an ownerless human report"), history_pg.begin() as conn:
        _insert_guest(conn, account_key, nonce="4" * 64)
    with history_pg.connect() as conn:
        assert conn.execute(text("SELECT report_row_key FROM guest_feedback_tickets")).scalars().all() == [guest_key]
        initial = _guest_binding(conn, guest_key)
        assert tuple(initial) == ("1" * 64, "2" * 64, None, None, None, None)

    values = {"key": guest_key, "operation": str(uuid4()), "epoch": str(uuid4()), "approval": "3" * 64}
    answer = """reply='Synthetic reply', reply_operation=:operation, reply_epoch=:epoch, reply_approval=:approval"""
    with pytest.raises(DBAPIError, match="binding and saved reply are immutable"), history_pg.begin() as conn:
        conn.execute(text(f"""
            UPDATE guest_feedback_tickets SET {answer}, intent_nonce=:replacement WHERE report_row_key=:key
        """), values | {"replacement": "5" * 64})
    with history_pg.begin() as conn:
        assert _guest_binding(conn, guest_key) == initial
        conn.execute(text(f"UPDATE guest_feedback_tickets SET {answer} WHERE report_row_key=:key"), values)
        confirmed = _guest_binding(conn, guest_key)
        assert tuple(confirmed) == (
            "1" * 64, "2" * 64, "Synthetic reply", values["operation"], values["epoch"], values["approval"],
        )
    with pytest.raises(DBAPIError, match="binding and saved reply are immutable"), history_pg.begin() as conn:
        conn.execute(text("UPDATE guest_feedback_tickets SET reply = 'Replacement' WHERE report_row_key=:key"), values)
    with history_pg.connect() as conn:
        assert _guest_binding(conn, guest_key) == confirmed


@pytest.mark.postgres
def test_guest_postgres_delete_keeps_binding_until_report_is_deleted(history_pg):
    with history_pg.begin() as conn:
        guest_key = conn.execute(text(
            "SELECT reply_row_key FROM agent_feedback_reports WHERE id=3",
        )).scalar_one()
        _insert_guest(conn, guest_key)
        conn.execute(text("""
            UPDATE guest_feedback_tickets
            SET reply='Synthetic reply', reply_operation=:operation, reply_epoch=:epoch, reply_approval=:approval
            WHERE report_row_key=:key
        """), {"key": guest_key, "operation": str(uuid4()), "epoch": str(uuid4()), "approval": "3" * 64})
        initial = _guest_binding(conn, guest_key)
        assert initial.secret_verifier == "2" * 64 and initial.reply == "Synthetic reply"
    with pytest.raises(DBAPIError, match="Guest feedback binding belongs to an existing report"), history_pg.begin() as conn:
        conn.execute(text("DELETE FROM guest_feedback_tickets WHERE report_row_key=:key"), {"key": guest_key})
    with history_pg.begin() as conn:
        assert _guest_binding(conn, guest_key) == initial
        assert conn.execute(text("SELECT reply FROM agent_feedback_reports WHERE id=3")).scalar_one() is None
        removed = conn.execute(text("DELETE FROM agent_feedback_reports WHERE id=3 RETURNING reply_row_key")).scalar_one()
        assert removed == guest_key
        assert conn.execute(text("SELECT COUNT(*) FROM guest_feedback_tickets")).scalar_one() == 0
        assert conn.execute(text("SELECT id FROM agent_feedback_reports ORDER BY id")).scalars().all() == [1, 2]


@pytest.mark.asyncio
async def test_guest_intent_conflict_has_no_sql_error_and_only_one_report(tmp_path, monkeypatch):
    from sqlalchemy import event, select

    import storage
    from guest_support_protocol import GuestSupportSettings
    from guest_support_service import GuestPayloadConflict, create_guest_ticket
    from storage_models import AgentFeedbackReport, GuestFeedbackTicket
    from tests.test_stage316_account_feedback import _prepare_db

    await _prepare_db(tmp_path, monkeypatch)
    engine = storage.get_engine()
    failures = []

    def sql_error(context):
        failures.append(type(context.original_exception).__name__)

    event.listen(engine.sync_engine, "handle_error", sql_error)
    try:
        settings = GuestSupportSettings("enabled", b"x" * 32)
        nonce, description = "e" * 64, "Синтетическое затруднение"
        mac = settings.payload_mac(nonce, "login", None, description)
        arguments = (settings, nonce, mac, "login", None, description)
        receipt, created = await create_guest_ticket(*arguments)
        repeat, duplicate = await create_guest_ticket(*arguments)
        assert (repeat, duplicate) == (receipt, False) and created
        different = "Другое синтетическое описание"
        with pytest.raises(GuestPayloadConflict):
            await create_guest_ticket(settings, nonce, settings.payload_mac(nonce, "login", None, different),
                                      "login", None, different)
        assert failures == []
        async with storage.get_session_factory()() as session:
            assert (await session.scalars(select(AgentFeedbackReport.id))).all() == [receipt.number]
            assert len((await session.scalars(select(GuestFeedbackTicket.report_row_key))).all()) == 1
    finally:
        event.remove(engine.sync_engine, "handle_error", sql_error)


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_guest_postgres_real_intent_race_rolls_back_without_sql_error(history_pg, monkeypatch):
    import asyncio
    from contextvars import ContextVar

    from sqlalchemy import event, select
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    import guest_support_service
    from guest_support_protocol import GuestSupportSettings
    from storage_models import AgentFeedbackReport, GuestFeedbackTicket

    with history_pg.begin() as conn:
        conn.execute(text("""
            SELECT setval(pg_get_serial_sequence('agent_feedback_reports', 'id'), MAX(id))
            FROM agent_feedback_reports
        """))
    schema = history_pg.url.query["options"].removeprefix("-csearch_path=")
    engine = create_async_engine(
        history_pg.url.set(drivername="postgresql+asyncpg", query={}),
        connect_args={"server_settings": {"search_path": schema}},
    )
    role = ContextVar("role")
    pending, finish = asyncio.Event(), asyncio.Event()
    pids = {}
    failures = []

    class RaceSession(AsyncSession):
        async def flush(self, *args, **kwargs):
            await super().flush(*args, **kwargs)
            if role.get() not in pids:
                pids[role.get()] = await self.scalar(text("SELECT pg_backend_pid()"))

        async def commit(self):
            if role.get() == "winner":
                await self.flush()
                pending.set()
                await finish.wait()
            await super().commit()

    original_budget = guest_support_service.guest_transaction_budget

    async def budget(session):
        await original_budget(session)
        await session.execute(text("SET LOCAL lock_timeout = '4s'"))
        await session.execute(text("SET LOCAL statement_timeout = '5s'"))

    def sql_error(context):
        failures.append(type(context.original_exception).__name__)

    factory = async_sessionmaker(engine, class_=RaceSession, expire_on_commit=False)
    monkeypatch.setattr(guest_support_service, "get_session_factory", lambda: factory)
    monkeypatch.setattr(guest_support_service, "guest_transaction_budget", budget)
    event.listen(engine.sync_engine, "handle_error", sql_error)
    settings = GuestSupportSettings("enabled", b"x" * 32)
    nonce, description = "e" * 64, "Синтетическое затруднение"
    mac = settings.payload_mac(nonce, "login", None, description)

    async def submit(value):
        role.set(value)
        return await guest_support_service.create_guest_ticket(settings, nonce, mac, "login", None, description)

    try:
        async with engine.connect() as observer:
            winner = asyncio.create_task(submit("winner"))
            loser = None
            try:
                await asyncio.wait_for(pending.wait(), 3)
                loser = asyncio.create_task(submit("loser"))
                async with asyncio.timeout(3):
                    while True:
                        if "loser" in pids and await observer.scalar(
                            text("SELECT CAST(:winner AS integer) = ANY(pg_blocking_pids(CAST(:loser AS integer)))"),
                            pids,
                        ):
                            break
                        await asyncio.sleep(0.01)
            finally:
                finish.set()
                outcomes = await asyncio.gather(*(task for task in (winner, loser) if task is not None),
                                                return_exceptions=True)
            assert len(outcomes) == 2 and not any(isinstance(item, BaseException) for item in outcomes)
            (receipt, created), (repeat, second_created) = outcomes
            assert created and not second_created and repeat == receipt
            assert failures == []
            report_ids = (await observer.scalars(select(AgentFeedbackReport.id).order_by(AgentFeedbackReport.id))).all()
            assert report_ids == [1, 2, 3, receipt.number]
            assert await observer.scalar(select(GuestFeedbackTicket.intent_nonce)) == nonce
    finally:
        event.remove(engine.sync_engine, "handle_error", sql_error)
        await engine.dispose()
