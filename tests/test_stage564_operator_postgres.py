"""A real PostgreSQL backend settles a hard exit before any local retry."""

import asyncio
import json
import os
import subprocess
import sys
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

import sale_setting_attempts
import storage
from runtime_auth import use_runtime_credentials
from sale_setting_receipts import completion_sql
from sale_setting_recovery import attempt_fields
from scripts.sale_setting_operator_runtime import SQL_CLIENT
from tests.runtime_factories import make_runtime_credentials
from tests.test_stage564_sale_price_range import ROW

pytestmark = pytest.mark.postgres

CLAIM = r'''
import asyncio,json,os,sys
from pathlib import Path
import sale_setting_attempts
from runtime_auth import use_runtime_credentials
from tests.runtime_factories import make_runtime_credentials
async def run():
    snapshot=json.loads(sys.argv[1])
    with use_runtime_credentials(make_runtime_credentials(sys.argv[2],'synthetic')):
        attempt=await sale_setting_attempts.claim(snapshot,{'markup':'30'},'markup')
        await sale_setting_attempts.mark_dispatched(attempt)
        attempt.terminal_status=201
        attempt.terminal_receipt=json.dumps({'status':201,'success':True,'sale_param_id':38,'response_sha256':'a'*64})
        await sale_setting_attempts.record_outcome(attempt,uncertain=True,acknowledged=True)
    os._exit(79)
asyncio.run(run())
'''


@pytest.mark.asyncio
@pytest.mark.parametrize("boundary", ["before-commit", "after-commit"])
async def test_real_postgres_hard_exit_settles_without_repeating_delete(boundary, monkeypatch):
    url = os.environ.get("POSTGRES_TEST_DATABASE_URL", "")
    assert url.startswith("postgresql") and url.endswith("/vetmanager_test")
    engine = storage.create_database_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(storage, "get_session_factory", lambda: factory)
    domain = "operator-pg-" + uuid4().hex
    operation = str(uuid4())
    snapshot = {"row": dict(ROW, price_formation="increase"),
                "good": {"id": 34, "title": "Synthetic", "prime_cost": "100"}}
    environment = dict(os.environ, DATABASE_URL=url, PYTHONDONTWRITEBYTECODE="1",
                       SALE_SETTING_OPERATION_ID=operation)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(storage.Base.metadata.create_all)
        process = subprocess.run([sys.executable, "-c", CLAIM, json.dumps(snapshot), domain],
                                 env=environment, capture_output=True, text=True, timeout=30)
        assert process.returncode == 79, process.stderr
        with use_runtime_credentials(make_runtime_credentials(domain, "synthetic")):
            attempt = await sale_setting_attempts.pending(38)
            assert attempt is not None and attempt.dispatched and attempt.acknowledged
            with pytest.raises(Exception, match="pending"):
                await sale_setting_attempts.claim(snapshot, {"markup": "35"}, "markup")
            verdict = {"status": "verified", "sale_param_id": 38, "attempt": attempt_fields(attempt),
                       "observed_digest": attempt.expected_digest, "cache_refreshed": True}
            query = completion_sql(verdict)
            if boundary == "before-commit":
                program = SQL_CLIENT.replace("rows=await connection.fetch(query)",
                    "rows=await connection.fetch(query)\n            os._exit(79)")
            else:
                program = SQL_CLIENT.replace("    print(json.dumps(", "    os._exit(79)\n    print(json.dumps(")
            child = subprocess.run([sys.executable, "-c", program, query], env=environment,
                                   capture_output=True, text=True, timeout=30)
            assert child.returncode == 79 and not child.stdout, child.stderr
            backend_ended = False
            for _ in range(100):
                async with engine.connect() as connection:
                    active = await connection.scalar(text(
                        "SELECT count(*) FROM pg_stat_activity WHERE application_name=:name"),
                        {"name": "mcp-sale-" + operation})
                if active == 0:
                    backend_ended = True
                    break
                await asyncio.sleep(0.05)
            assert backend_ended, "The original backend must end before checking the attempt"
            current = await sale_setting_attempts.pending(38)
            if boundary == "before-commit":
                assert current is not None and attempt_fields(current) == attempt_fields(attempt)
                await sale_setting_attempts.release(attempt)
            else:
                assert current is None
    finally:
        await engine.dispose()
