"""Compatibility and migration of personal feedback replies."""

import asyncio
import json
import os
from argparse import Namespace
from dataclasses import asdict, replace
from hashlib import sha256
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from feedback_reply_service import FeedbackReplyError, ReplyApproval, ReplyRecipient, ReplyTarget, append_feedback_reply
from scripts import feedback_reply_operator as operator
from storage import normalize_database_url_for_migrations
from tests.test_migrations import _make_alembic_config
from tests.test_stage385_deploy_path import _simulate_cutover


OLD_HEAD = "20261226_000036"


def _insert_legacy(conn):
    conn.execute(text("INSERT INTO accounts (id, email, status) VALUES "
                      "(1, 'a@example.test', 'active'), (2, 'b@example.test', 'active')"))
    conn.execute(text(
        "INSERT INTO agent_feedback_reports "
        "(id, account_id, source, category, severity, status, summary, details, reply) VALUES "
        "(1, 1, 'human', 'other', 'medium', 'linked', 'Synthetic', 'Synthetic', 'Old result'), "
        "(2, 1, 'human', 'other', 'medium', 'linked', 'Synthetic', 'Synthetic', ''), "
        "(3, NULL, 'human', 'other', 'medium', 'new', 'Synthetic', 'Synthetic', NULL)"
    ))


def _assert_quarantine(conn):
    legacy_reader = (
        "SELECT id, status, reply FROM agent_feedback_reports "
        "WHERE account_id = :account_id ORDER BY id"
    )
    assert conn.execute(text(legacy_reader), {"account_id": 1}).all() == [
        (1, "linked", None), (2, "linked", None),
    ]
    assert conn.execute(text(legacy_reader), {"account_id": 2}).all() == []
    assert conn.execute(text(
        "SELECT held_reply FROM agent_feedback_reports ORDER BY id"
    )).scalars().all() == ["Old result", "", None]


def test_legacy_migration_holds_reply_without_changing_owner_projection(tmp_path):
    config = _make_alembic_config(tmp_path)
    command.upgrade(config, OLD_HEAD)
    engine = create_engine(config.get_main_option("sqlalchemy.url"))
    try:
        with engine.begin() as conn:
            _insert_legacy(conn)
        command.upgrade(config, "head")
        with engine.connect() as conn:
            _assert_quarantine(conn)
    finally:
        engine.dispose()


@pytest.fixture
def history_pg(monkeypatch):
    target = make_url(normalize_database_url_for_migrations(os.environ["POSTGRES_TEST_DATABASE_URL"]))
    assert target.get_backend_name() == "postgresql"
    assert target.database == "vetmanager_test"
    schema = f"stage576_{uuid4().hex}"
    control = create_engine(target)
    test_url = target.update_query_dict({"options": f"-csearch_path={schema}"})
    engine = create_engine(test_url)
    monkeypatch.setenv("DATABASE_URL", target.render_as_string(hide_password=False).replace("%", "%%"))
    monkeypatch.setenv("PGOPTIONS", f"-csearch_path={schema}")
    config = Config("alembic.ini")
    try:
        with control.begin() as conn:
            conn.execute(text(f"CREATE SCHEMA {schema}"))
        command.upgrade(config, OLD_HEAD)
        with engine.begin() as conn:
            _insert_legacy(conn)
        command.upgrade(config, "head")
        yield engine
    finally:
        engine.dispose()
        with control.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        control.dispose()


@pytest.mark.postgres
def test_old_postgres_writer_cannot_set_reply_or_reassign_author(history_pg):
    with history_pg.connect() as conn:
        _assert_quarantine(conn)
    for sql in (
        "UPDATE agent_feedback_reports SET reply='Replacement' WHERE id=1 AND account_id IS NOT NULL",
        "UPDATE agent_feedback_reports SET account_id=2 WHERE id=1",
        "INSERT INTO agent_feedback_reports (account_id, source, category, severity, status, summary, details, reply) "
        "VALUES (2, 'human', 'other', 'medium', 'new', 'Synthetic', 'Synthetic', 'Foreign')",
    ):
        with pytest.raises(DBAPIError), history_pg.begin() as conn:
            conn.execute(text(sql))
    with history_pg.connect() as conn:
        _assert_quarantine(conn)


def _private_json(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")
    path.chmod(0o600)


def test_feedback_operator_requires_explicit_port(tmp_path, monkeypatch):
    _private_json(tmp_path / "target.json", {
        "region": "ru", "storage_epoch": str(uuid4()), "system_identifier": "100",
        "database": "vetmanager_test", "server_address": "192.0.2.1", "schema": "public",
        "operator": "stage576-operator", "connection_address": "192.0.2.1",
        "connection_port": 5432, "server_port": 5432, "server_started_at": "1000.000000",
        "release_sha": "a" * 40,
    })
    monkeypatch.setenv("FEEDBACK_REPLY_RELEASE_SHA", "a" * 40)
    monkeypatch.setenv("PGPORT", "5433")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://postgres@192.0.2.1/vetmanager_test")
    with pytest.raises(ValueError, match="approved regional target"):
        operator._reply_target(tmp_path)
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://postgres@192.0.2.1:5432/vetmanager_test")
    assert operator._reply_target(tmp_path).region == "ru"


@pytest.mark.postgres
def test_ru_first_admission_blocks_reply_while_automatic_rollback_is_possible(history_pg, monkeypatch, tmp_path):
    control = tmp_path / "regional-control"
    control.mkdir(mode=0o700)
    database = make_url(os.environ["DATABASE_URL"])
    if database.host == "pg":
        with history_pg.connect() as conn:
            address = conn.execute(text("SELECT host(inet_server_addr())")).scalar_one()
        database = database.set(host=address)
        monkeypatch.setenv("DATABASE_URL", database.render_as_string(hide_password=False))
    _private_json(control / "target.json", {
        "region": "ru", "storage_epoch": str(uuid4()), "system_identifier": "100",
        "database": database.database, "server_address": "192.0.2.1", "schema": "public",
        "operator": "stage576-operator", "connection_address": database.host,
        "connection_port": database.port, "server_port": 5432, "server_started_at": "1000.000000",
        "release_sha": "a" * 40,
    })
    monkeypatch.setenv("FEEDBACK_REPLY_CONTROL_DIR", str(control))
    monkeypatch.delenv("FEEDBACK_REPLY_RELEASE_SHA", raising=False)
    checks = []

    def at_ingress():
        with pytest.raises(SystemExit, match="not admitted for this release"):
            asyncio.run(operator.run_feedback_reply_command(Namespace(
                command="append-feedback-reply", approval_id=str(uuid4()), reply_file=tmp_path / "absent.txt",
            )))
        with history_pg.connect() as conn:
            _assert_quarantine(conn)
            assert conn.execute(text("SELECT count(*) FROM agent_feedback_replies")).scalar_one() == 0
        checks.append("held")

    events, _, old_image = _simulate_cutover(
        monkeypatch, tmp_path, repeat=True, fail_smoke=True, ingress_check=at_ingress,
    )
    assert checks == ["held"]
    opened = events.index(("nginx", "active"))
    smoke = next(i for i, event in enumerate(events) if event[0] == "nginx_smoke")
    restored = next(i for i, event in enumerate(events)
                    if event[:3] == ("compose", "rollback.yml", old_image) and "up" in event[3])
    assert opened < smoke < restored
    with history_pg.connect() as conn:
        _assert_quarantine(conn)


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_history_operator_preserves_legacy_replies_and_checks_receipts(history_pg, tmp_path, monkeypatch):
    schema = history_pg.url.query["options"].split("=", 1)[1]
    with history_pg.connect() as conn:
        identity = conn.execute(text(
            "SELECT CAST(system_identifier AS text), current_database(), host(inet_server_addr()), "
            "inet_server_port(), CAST(EXTRACT(EPOCH FROM pg_postmaster_start_time()) AS text) "
            "FROM pg_catalog.pg_control_system()"
        )).one()
        recipients = [
            ReplyRecipient(*row) for row in conn.execute(text(
                "SELECT id, reply_row_key, account_id FROM agent_feedback_reports WHERE id IN (1, 2) ORDER BY id"
            ))
        ]
    target = ReplyTarget("ru", str(uuid4()), *identity, schema, "stage576-operator")
    body = "Verified synthetic release"
    approval = ReplyApproval(recipients[0], target.region, target.storage_epoch, str(uuid4()), "release",
                             "stage576-release", sha256(body.encode()).hexdigest(), target.operator)
    control = tmp_path / "regional-control"
    (control / "approvals").mkdir(parents=True, mode=0o700)
    control.chmod(0o700)
    approval_dir = control / "approvals"
    _private_json(control / "journal.json", {"region": target.region, "storage_epoch": target.storage_epoch,
                                           "operations": {}})
    _private_json(approval_dir / f"{approval.operation_id}.json", asdict(approval))
    for recipient in recipients:
        proof = str(uuid4())
        _private_json(approval_dir / f"{proof}.json", {
            "region": target.region, "storage_epoch": target.storage_epoch, "operator": target.operator,
            "recipient": asdict(recipient), "evidence_ref": f"synthetic-author-proof-{recipient.feedback_id}",
        })
    reply_file = tmp_path / "reply.txt"
    reply_file.write_text(body, encoding="utf-8")

    url = make_url(os.environ["POSTGRES_TEST_DATABASE_URL"])
    engine = create_async_engine(url, connect_args={"server_settings": {"search_path": schema}})
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(operator, "get_session_factory", lambda: factory)
    monkeypatch.setattr(operator, "_reply_target", lambda _: target)
    append = Namespace(command="append-feedback-reply", approval_id=approval.operation_id, reply_file=reply_file)
    check = Namespace(command="check-feedback-reply", approval_id=approval.operation_id)
    try:
        with pytest.raises(FeedbackReplyError, match="unconfirmed"):
            await operator._run(append, control)
        for path in approval_dir.glob("*.json"):
            if path.stem != approval.operation_id:
                await operator._run(Namespace(command="confirm-feedback-author", approval_id=path.stem), control)
        assert await operator._run(check, control) == {"status": "unreserved"}
        first = await operator._run(append, control)
        assert first == await operator._run(append, control) == await operator._run(check, control)
        assert first["position"] == 1
        assert "body" not in first

        with history_pg.connect() as conn:
            assert conn.execute(text(
                "SELECT reply, held_reply FROM agent_feedback_reports WHERE id IN (1, 2) ORDER BY id"
            )).all() == [(body, "Old result"), ("", "")]
        reply_file.write_text("Edited after approval", encoding="utf-8")
        with pytest.raises(FeedbackReplyError, match="approved text"):
            await operator._run(append, control)
        reply_file.write_text(body, encoding="utf-8")

        for replacement in (
            {"system_identifier": f"{target.system_identifier}1"},
            {"server_address": "192.0.2.1"},
            {"server_port": target.server_port + 1},
            {"server_started_at": "1000.000000"},
            {"schema": "unapproved_schema"},
        ):
            monkeypatch.setattr(operator, "_reply_target", lambda _, values=replacement: replace(target, **values))
            for args in (check, append):
                with pytest.raises(FeedbackReplyError, match="target could not be verified"):
                    await operator._run(args, control)
        monkeypatch.setattr(operator, "_reply_target", lambda _: target)

        pending = replace(approval, operation_id=str(uuid4()), result_version="synthetic-interrupted")
        _private_json(approval_dir / f"{pending.operation_id}.json", asdict(pending))
        journal = operator.ReplyJournal(control / "journal.json", target)
        assert journal.reserve(pending)
        assert await operator._run(Namespace(command=check.command, approval_id=pending.operation_id),
                                   control) == {"status": "unknown"}
        with pytest.raises(FeedbackReplyError, match="unknown outcome"):
            await operator._run(Namespace(**{**vars(append), "approval_id": pending.operation_id}), control)
        replacement = replace(pending, operation_id=str(uuid4()))
        with pytest.raises(FeedbackReplyError, match="another operation identifier"):
            operator.ReplyJournal(control / "journal.json", target).reserve(replacement)
        recreated = replace(replacement, recipient=replace(replacement.recipient, row_key=str(uuid4())))
        with pytest.raises(FeedbackReplyError, match="another operation identifier"):
            operator.ReplyJournal(control / "journal.json", target).reserve(recreated)
        changed_approvals = (
            replace(pending, phase="triage"),
            replace(pending, result_version="different-version"),
            replace(pending, operator="another-operator"),
            replace(pending, recipient=recipients[1]),
            replace(pending, body_digest="f" * 64),
        )
        for changed in changed_approvals:
            with pytest.raises(FeedbackReplyError, match="another approval"):
                operator.ReplyJournal(control / "journal.json", target).reserve(changed)

        concurrent = replace(approval, operation_id=str(uuid4()), result_version="synthetic-concurrent")

        async def submit():
            async with factory.begin() as session:
                return await append_feedback_reply(session, target, concurrent, body)

        left, right = await asyncio.gather(submit(), submit())
        assert left == right and left["position"] == 2
        transactional = replace(approval, operation_id=str(uuid4()), result_version="synthetic-rolled-back")
        _private_json(approval_dir / f"{transactional.operation_id}.json", asdict(transactional))
        retry = Namespace(**{**vars(append), "approval_id": transactional.operation_id})

        async def rollback_before_commit(session, *args):
            await append_feedback_reply(session, *args)
            raise FeedbackReplyError("Interrupted before commit")

        with monkeypatch.context() as patch:
            patch.setattr(operator, "append_feedback_reply", rollback_before_commit)
            with pytest.raises(FeedbackReplyError, match="Interrupted before commit"):
                await operator._run(retry, control)
        assert await operator._run(Namespace(command=check.command, approval_id=transactional.operation_id),
                                   control) == {"status": "unknown"}
        assert (await operator._run(retry, control))["position"] == 3

        with pytest.raises(DBAPIError), history_pg.begin() as conn:
            conn.execute(text("UPDATE agent_feedback_replies SET body='Replacement' WHERE feedback_id=1"))
        with history_pg.begin() as conn:
            conn.execute(text("DELETE FROM agent_feedback_reports WHERE id=1"))
            assert conn.execute(text("SELECT count(*) FROM agent_feedback_replies")).scalar_one() == 0
        with pytest.raises(FeedbackReplyError, match="recipient is unavailable"):
            await operator._run(check, control)
    finally:
        await engine.dispose()
