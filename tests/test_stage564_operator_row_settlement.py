"""The existing row reservation fences a restarted writer until exact settlement."""

import asyncio
import json
import os
import subprocess
import sys
from uuid import uuid4

import httpx
import pytest
import respx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

import sale_setting_attempts as attempts
import storage
from sale_setting_receipts import completion_sql
from sale_setting_recovery import verify_attempt, attempt_fields
from server import mcp
from tests.runtime_factories import patch_runtime_credentials, make_runtime_credentials
from runtime_auth import use_runtime_credentials
from tests.test_stage564_sale_price_range import ROW, catalogue_row
from vetmanager_client import VetmanagerClient

pytestmark = pytest.mark.postgres

SEED = r'''
import asyncio,json,os,sys
import sale_setting_attempts as attempts
from runtime_auth import use_runtime_credentials
from tests.runtime_factories import make_runtime_credentials
async def run():
    domain,snapshot,kind,target,catalogue,uncertain=json.loads(sys.argv[1])
    with use_runtime_credentials(make_runtime_credentials(domain,'synthetic')):
        attempt=await attempts.claim(snapshot,target,kind,catalogue_id=catalogue)
        await attempts.mark_dispatched(attempt)
        attempt.terminal_status=201
        attempt.terminal_receipt=json.dumps({'status':201,'success':True,'sale_param_id':38,'response_sha256':'a'*64})
        await attempts.record_outcome(attempt,uncertain=uncertain,acknowledged=True)
    os._exit(79)
asyncio.run(run())
'''

CASES = [(pipeline, change) for pipeline in ("price", "status", "bulk", "markup", "range")
         for change in ("unchanged", "price-drift")]
CASES += [(pipeline, "mode-drift") for pipeline in ("price", "bulk")]
SCHEDULES = [(pipeline, change, order) for pipeline, change in CASES
             for order in ("cas-first", "new-owner-first")]
SCHEDULES += [(pipeline, "unchanged", "cas-rollback")
              for pipeline in ("price", "status", "bulk", "markup", "range")]


def routes(domain, row, state):
    base = "https://row-settlement.vetmanager.cloud"
    card = {"id": 34, "title": "Synthetic", "prime_cost": "100", "group_id": 72,
            "is_for_sale": 1, "is_active": 1}
    respx.get("https://billing-api.vetmanager.cloud/host/" + domain).mock(
        return_value=httpx.Response(200, json={"data": {"url": base}}))
    def read(_request):
        if state["claimed"]:
            state["fresh_after_claim"] += 1
        return httpx.Response(200, json={"success": True, "data": {"goodSaleParam": row}})
    respx.get(base + "/rest/api/goodSaleParam/38").mock(side_effect=read)
    respx.get(base + "/rest/api/goodSaleParam").mock(side_effect=lambda _: httpx.Response(
        200, json={"success": True, "data": {"goodSaleParam": [row], "totalCount": 1}}))
    respx.get(base + "/rest/api/good/34").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"good": card}}))
    respx.get(base + "/rest/api/good").mock(
        return_value=httpx.Response(200, json={"data": {"good": [card], "totalCount": 1}}))
    respx.get(base + "/rest/api/clinics/1").mock(
        return_value=httpx.Response(200, json={"data": {"clinics": {"id": 1, "title": "Synthetic"}}}))
    respx.get(base + "/rest/api/good/productsDataForInvoice").mock(side_effect=lambda request:
        httpx.Response(200, json={"success": True, "data": {"good":
            [] if int(request.url.params.get("offset", "0")) else [catalogue_row(row)]}}))
    def write(request):
        assert state["settled"] and state["claimed"] and state["fresh_after_claim"]
        row.update(json.loads(request.content))
        return httpx.Response(201, json={"success": True, "data": {"goodSaleParam": [row]}})
    return respx.put(base + "/rest/api/goodSaleParam/38").mock(side_effect=write)


def operation(pipeline):
    if pipeline == "markup":
        return "update_good_sale_markup", dict(sale_param_id=38, good_id=34, clinic_id=1, new_markup_percent="30")
    if pipeline == "range":
        return "update_good_sale_price_range", dict(sale_param_id=38, good_id=34, clinic_id=1,
                                                    new_min_price="400", new_max_price="650")
    if pipeline == "status":
        return "set_good_sale_param_status", dict(sale_param_id=38, clinic_id=1, target_status="disabled")
    return "update_good_sale_price", dict(sale_param_id=38, new_price=530, scope="good" if pipeline == "bulk" else "row")


async def invoke(pipeline, **extra):
    name, arguments = operation(pipeline)
    return (await mcp.call_tool(name, dict(arguments, **extra))).structured_content


async def wait_for_insert_lock(engine):
    for _ in range(100):
        async with engine.connect() as connection:
            count = await connection.scalar(text("SELECT count(*) FROM pg_stat_activity WHERE "
                "datname=current_database() AND wait_event_type='Lock' AND query LIKE 'INSERT INTO sale_setting_attempts%'"))
        if count:
            return
        await asyncio.sleep(0.02)
    raise AssertionError("The writer must actually wait on the PostgreSQL reservation")


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("pipeline,change,order", SCHEDULES)
async def test_exact_row_settlement_fences_all_five_pipelines(monkeypatch, order, pipeline, change):
    url = os.environ.get("POSTGRES_TEST_DATABASE_URL", "")
    assert url.startswith("postgresql") and url.endswith("/vetmanager_test")
    engine = storage.create_database_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(storage, "get_session_factory", lambda: factory)
    original_claim = attempts.claim
    state = dict(claimed=False, settled=False, fresh_after_claim=0)
    entered, allow_claim, claimed, allow_dispatch = (asyncio.Event() for _ in range(4))
    async def paused_claim(*args, **kwargs):
        entered.set()
        await allow_claim.wait()
        result = await original_claim(*args, **kwargs)
        state["claimed"] = True
        claimed.set()
        await allow_dispatch.wait()
        return result
    monkeypatch.setattr(attempts, "claim", paused_claim)
    async def invalidate(*_args, **_kwargs):
        return True
    monkeypatch.setattr(VetmanagerClient, "invalidate_cached_reads", invalidate)
    domain = "row-" + uuid4().hex
    row = dict(ROW, min_price="10", max_price="20", price_formation="increase" if pipeline == "markup" else "fixed")
    put = routes(domain, row, state)
    headers, runtime = patch_runtime_credentials(domain, "synthetic")
    task = None
    try:
        async with engine.begin() as connection:
            await connection.run_sync(storage.Base.metadata.create_all)
        with headers, runtime, use_runtime_credentials(make_runtime_credentials(
                domain, "synthetic", bearer_token_id=11, connection_id=21)):
            preview = await invoke(pipeline)
            extra = dict(confirm=True)
            if "confirmation" in preview:
                extra["confirmation"] = preview["confirmation"]
            task = asyncio.create_task(invoke(pipeline, **extra))
            await asyncio.wait_for(entered.wait(), 10)
            old_kind = "markup" if pipeline == "markup" else "range"
            before = dict(row, **({"markup": "20"} if old_kind == "markup" else {"min_price": "0", "max_price": None}))
            target = {key: row[key] for key in (("markup",) if old_kind == "markup" else ("min_price", "max_price"))}
            seed = [domain, {"row": before, "good": {"id": 34, "title": "Synthetic", "prime_cost": "100"}},
                    old_kind, target, "34_38_0" if old_kind == "range" else None, order == "new-owner-first"]
            child = subprocess.run([sys.executable, "-c", SEED, json.dumps(seed)],
                env=dict(os.environ, DATABASE_URL=url), capture_output=True, text=True, timeout=30)
            assert child.returncode == 79, child.stderr
            old = await attempts.pending(38)
            verdict = await verify_attempt(38, 34, 1, old.attempt_id, refresh_cache=True)
            query = completion_sql(verdict)
            if order in {"cas-first", "cas-rollback"}:
                async with engine.connect() as connection:
                    transaction = await connection.begin()
                    result = await connection.execute(text(query))
                    assert result.scalar_one() == old.attempt_id
                    allow_claim.set()
                    await wait_for_insert_lock(engine)
                    assert not claimed.is_set() and put.call_count == 0
                    if order == "cas-rollback":
                        await transaction.rollback()
                        state["settled"] = True
                        allow_dispatch.set()
                        try:
                            outcome = await asyncio.wait_for(task, 10)
                        except Exception as exc:
                            assert ("pending" in str(exc).lower()
                                    or pipeline == "status" and "status write outcome is unknown" in str(exc).lower())
                        else:
                            assert outcome.get("applied") is False
                        assert not claimed.is_set() and put.call_count == 0
                        assert attempt_fields(await attempts.pending(38)) == attempt_fields(old)
                        await attempts.release(old)
                        return
                    await transaction.commit()
            else:
                await invoke(old_kind)
                assert await attempts.pending(38) is None
                allow_claim.set()
                await asyncio.wait_for(claimed.wait(), 10)
                replacement = await attempts.pending(38)
                assert replacement.attempt_id != old.attempt_id
                async with engine.begin() as connection:
                    result = await connection.execute(text(query))
                    assert result.all() == []
                assert (await attempts.pending(38)).attempt_id == replacement.attempt_id
                assert put.call_count == 0
            state["settled"] = True
            await asyncio.wait_for(claimed.wait(), 10)
            if change == "price-drift":
                row["price"] = "501"
            elif change == "mode-drift":
                row["price_formation"] = "increase"
            allow_dispatch.set()
            try:
                result = await asyncio.wait_for(task, 10)
            except Exception as exc:
                assert change != "unchanged"
                assert ("changed" in str(exc).lower() or "preview again" in str(exc).lower()
                        or pipeline == "status" and "status write outcome is unknown" in str(exc).lower())
            else:
                if change == "unchanged":
                    assert result.get("applied") is True or result.get("updated_rows") == 1
            assert state["fresh_after_claim"] > 0
            assert put.call_count == (1 if change == "unchanged" else 0)
            assert await attempts.pending(38) is None
    finally:
        allow_claim.set()
        allow_dispatch.set()
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await engine.dispose()
