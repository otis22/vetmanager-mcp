"""One fixed sale option controls the verified invoice catalogue price range."""

from decimal import Decimal
import json

import httpx
import pytest

import storage
import respx

from server import mcp
from tests.runtime_factories import patch_runtime_credentials
from token_scopes import SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE
from tool_access_registry import TOOL_REQUIRED_SCOPES, TOKEN_PRESET_SCOPES

pytestmark = pytest.mark.usefixtures("sale_setting_storage")

TOOL = "update_good_sale_price_range"
BASE = "https://stage564.vetmanager.cloud"
ARGS = {"sale_param_id": 38, "good_id": 34, "clinic_id": 1,
        "new_min_price": "450", "new_max_price": "600"}
ROW = {
    "id": 38, "good_id": 34, "clinic_id": 1, "unit_sale_id": 4, "status": "active",
    "price_formation": "fixed", "price": "500.0000000000", "markup": "25.5000000000",
    "min_price": "0.0000000000", "max_price": None, "coefficient": 1,
    "is_last": 1, "unitSale": {"title": "шт."},
}


def catalogue_row(row):
    base = Decimal(row["price"])
    lower = base * (1 - Decimal(row["min_price"] or 0) / 100)
    upper = base * (1 + Decimal(row["max_price"] or 0) / 100)
    return {"id": "34_38_0", "editable": 1, "price": str(base), "default_price": str(base),
            "min_price": str(lower), "max_price": str(upper)}


def catalogue_page(request, rows, **metadata):
    return httpx.Response(200, json={"success": True, "data": {
        "good": rows if int(request.url.params.get("offset", "0")) == 0 else [], **metadata,
    }})




def mocks():
    row = dict(ROW)
    respx.get("https://billing-api.vetmanager.cloud/host/stage564").mock(
        return_value=httpx.Response(200, json={"data": {"url": BASE}}))
    respx.get(f"{BASE}/rest/api/goodSaleParam/38").mock(
        side_effect=lambda _: httpx.Response(200, json={"success": True, "data": {"goodSaleParam": row}}))
    respx.get(f"{BASE}/rest/api/good/34").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {
            "good": {"id": 34, "title": "Синтетическая услуга", "prime_cost": "100"}}}))

    def reply(request):
        assert request.url.params["clinic_id"] == "1"
        assert request.url.params["search_query"] == "Синтетическая услуга"
        rows = [catalogue_row(row)] if int(request.url.params.get("offset", "0")) == 0 else []
        return httpx.Response(200, json={"success": True, "data": {"good": rows}})

    catalogue = respx.get(f"{BASE}/rest/api/good/productsDataForInvoice").mock(side_effect=reply)

    def write(request):
        payload = json.loads(request.content)
        assert payload.keys() == {"min_price", "max_price"}
        row.update(payload)
        return httpx.Response(201, json={"success": True, "data": {"goodSaleParam": [row]}})

    put = respx.put(f"{BASE}/rest/api/goodSaleParam/38").mock(side_effect=write)
    return row, catalogue, put


async def call(*, scopes=None, **changes):
    kwargs = {} if scopes is None else {"scopes": scopes}
    headers, runtime = patch_runtime_credentials("stage564", "test-key", **kwargs)
    with headers, runtime:
        response = await mcp.call_tool(TOOL, {**ARGS, **changes})
    return response.structured_content


@pytest.mark.asyncio
@respx.mock
async def test_exact_bounds_preview_and_write_preserve_saved_settings():
    row, catalogue, put = mocks()
    preview = await call()
    assert preview["main_price"] == "500"
    assert preview["current_range"] == {"min": "500", "max": "500"}
    assert preview["proposed_range"] == {"min": "450", "max": "600"}
    assert put.call_count == 0
    with pytest.raises(Exception, match="preview again"):
        await call(confirm=True, confirmation=preview["confirmation"], new_max_price="650")
    assert put.call_count == 0

    preview = await call()
    result = await call(confirm=True, confirmation=preview["confirmation"])
    assert put.call_count == 1
    assert catalogue.call_count == 12
    assert result["applied"] is result["verified"] is True
    assert result["after_range"] == {"min": "450", "max": "600"}
    assert row == dict(ROW, min_price="10", max_price="20")


@pytest.mark.asyncio
@respx.mock
async def test_null_maximum_and_zero_minimum():
    row, _, put = mocks()
    args = {"new_min_price": "0", "new_max_price": None}
    preview = await call(**args)
    assert preview["proposed_range"] == {"min": "0", "max": "500"}
    result = await call(confirm=True, confirmation=preview["confirmation"], **args)
    assert result["verified"]
    assert row == dict(ROW, min_price="100", max_price=None)
    assert put.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_confirmation_explicit_and_inventory_scope():
    _, _, put = mocks()
    assert TOOL_REQUIRED_SCOPES[TOOL] == (SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE)
    with pytest.raises(Exception, match="inventory.write"):
        await call(scopes=TOKEN_PRESET_SCOPES["read_only"])
    with pytest.raises(Exception, match="inventory.read"):
        await call(scopes=(SCOPE_INVENTORY_WRITE,))
    with pytest.raises(Exception, match="Confirmation"):
        await call(confirm=True)
    with pytest.raises(Exception, match="valid boolean"):
        await call(confirm="true", confirmation="token")
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_defective_targets_cannot_issue_confirmation():
    row, _, put = mocks()
    for changes, message in (
        ({"new_min_price": "-1"}, "pattern"),
        ({"new_min_price": "449.9"}, "pattern"),
        ({"new_min_price": "501"}, "main price"),
        ({"new_max_price": "499"}, "main price"),
    ):
        with pytest.raises(Exception, match=message):
            await call(**changes)
    row["price"] = "499"
    with pytest.raises(Exception, match="represented exactly"):
        await call(new_min_price="498")
    row["price"] = "1"
    with pytest.raises(Exception, match="represented exactly"):
        await call(new_min_price="0", new_max_price="10000000000001")
    row["price"] = "0"
    with pytest.raises(Exception, match="positive main price"):
        await call()
    row["price_formation"] = "increase"
    preview = await call()
    assert preview["applicable"] is False
    assert "confirmation" not in preview
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_duplicate_identity_and_unequal_current_bounds_block_write():
    row, catalogue, put = mocks()
    actual = catalogue_row(row)
    other = dict(actual, id="34_38_1", min_price="499")
    catalogue.mock(side_effect=lambda request: catalogue_page(request, [actual, other]))
    with pytest.raises(Exception, match="unique invoice catalogue"):
        await call()
    catalogue.mock(side_effect=lambda request: catalogue_page(request, [actual], totalCount=2))
    with pytest.raises(Exception, match="complete counter"):
        await call()
    catalogue.mock(side_effect=lambda request: catalogue_page(request, [dict(actual, min_price="499")]))
    with pytest.raises(Exception, match="does not match"):
        await call()
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_acknowledged_write_requires_same_catalogue_row():
    row, catalogue, put = mocks()
    preview = await call()

    def reply(_request):
        actual = catalogue_row(row)
        if put.called:
            actual["id"] = "34_38_1"
        return catalogue_page(_request, [actual])

    catalogue.mock(side_effect=reply)
    result = await call(confirm=True, confirmation=preview["confirmation"])
    assert result["status"] == "verification_unknown"
    assert result["applied"] is result["verified"] is False
    assert result["write_acknowledged"] is True
    assert put.call_count == 1
    with pytest.raises(Exception, match="pending|unconfirmed"):
        await call()
    assert put.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_lost_receipt_verifies_target_but_retains_attempt_without_acknowledgement():
    row, catalogue, put = mocks()

    def lost_response(request):
        row.update(json.loads(request.content))
        raise httpx.ReadTimeout("response lost")

    put.mock(side_effect=lost_response)
    preview = await call()
    result = await call(confirm=True, confirmation=preview["confirmation"])
    assert result["status"] == "target_verified"
    assert result["verified"] is True
    assert result["applied"] is result["write_acknowledged"] is False
    assert put.call_count == 1
    assert catalogue.call_count == 8
    with pytest.raises(Exception, match="pending|unconfirmed"):
        await call()
    assert put.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_unknown_write_cannot_replay_the_same_confirmation():
    _, catalogue, put = mocks()
    put.mock(side_effect=httpx.ReadTimeout("response lost before visible update"))
    preview = await call()
    confirmation = preview["confirmation"]

    result = await call(confirm=True, confirmation=confirmation)
    assert result["status"] == "verification_unknown"
    assert put.call_count == 1
    assert catalogue.call_count == 8

    with pytest.raises(Exception, match="preview again|pending|unconfirmed"):
        await call(confirm=True, confirmation=confirmation)
    assert put.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_two_distinct_previews_cannot_repeat_an_unknown_row_write(monkeypatch):
    row, _, put = mocks()
    first = await call()
    second = await call(new_min_price="460")
    assert first["confirmation"] != second["confirmation"]
    put.mock(side_effect=httpx.ReadTimeout("first write has an unknown outcome"))
    result = await call(confirm=True, confirmation=first["confirmation"])
    assert result["status"] == "verification_unknown"
    monkeypatch.setenv("WEB_SESSION_SECRET", "rotated-synthetic-sale-settings-secret")
    with pytest.raises(Exception, match="pending|unconfirmed"):
        await call(confirm=True, confirmation=second["confirmation"], new_min_price="460")
    with pytest.raises(Exception, match="pending|unconfirmed"):
        await call(new_min_price="460")
    assert put.call_count == 1
    row.update(min_price="10", max_price="20")
    with pytest.raises(Exception, match="pending|unconfirmed"):
        await call(new_min_price="460")
    assert put.call_count == 1


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("phase", ["preview", "confirmation", "readback"])
async def test_partial_catalogue_never_authorizes_or_verifies_a_write(phase):
    row, catalogue, put = mocks()
    if phase != "preview":
        preview = await call()

    def reply(_request):
        status = 200 if phase == "readback" and not put.called else 206
        response = catalogue_page(_request, [catalogue_row(row)])
        return httpx.Response(status, json=response.json())

    catalogue.mock(side_effect=reply)
    if phase == "preview":
        with pytest.raises(Exception, match="complete invoice catalogue"):
            await call()
    elif phase == "confirmation":
        with pytest.raises(Exception, match="complete invoice catalogue"):
            await call(confirm=True, confirmation=preview["confirmation"])
    else:
        result = await call(confirm=True, confirmation=preview["confirmation"])
        assert result["status"] == "verification_unknown"
        assert result["write_acknowledged"] is True
    assert put.call_count == (1 if phase == "readback" else 0)


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("lost_receipt", [False, True])
async def test_a_cached_short_search_refreshes_after_the_range_write(lost_receipt):
    from vetmanager_client import VetmanagerClient

    row, catalogue, put = mocks()
    if lost_receipt:
        def lost_response(request):
            row.update(json.loads(request.content))
            raise httpx.ReadTimeout("range applied with a lost receipt")
        put.mock(side_effect=lost_response)
    catalogue.mock(side_effect=lambda request: catalogue_page(request, [catalogue_row(row)]))
    headers, runtime = patch_runtime_credentials("stage564", "test-key")
    params = {"clinic_id": 1, "search_query": "Синт", "limit": 20, "offset": 0}
    path = "/rest/api/good/productsDataForInvoice"
    with headers, runtime:
        first = await VetmanagerClient().get(path, params=params)
        assert Decimal(first["data"]["good"][0]["min_price"]) == 500
        preview = await call()
        result = await call(confirm=True, confirmation=preview["confirmation"])
        assert result["verified"] is True
        updated = await VetmanagerClient().get(path, params=params)
        assert Decimal(updated["data"]["good"][0]["min_price"]) == 450


def test_attempt_migration_upgrade_and_downgrade(tmp_path):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    config = Config("alembic.ini")
    config.set_main_option("script_location", "alembic")
    config.set_main_option("sqlalchemy.url", f"sqlite:///{tmp_path / 'attempts.db'}")
    command.upgrade(config, "20261226_000036")
    engine = create_engine(config.get_main_option("sqlalchemy.url"))
    try:
        assert {"resource_digest", "attempt_id", "kind", "expected_digest",
                "expected_catalogue_digest", "dispatched", "reserved_until",
                "before_digest", "uncertain", "acknowledged", "terminal_status", "terminal_receipt"} == {
            column["name"] for column in inspect(engine).get_columns("sale_setting_attempts")
        }
        command.downgrade(config, "-1")
        assert "sale_setting_attempts" not in inspect(engine).get_table_names()
        assert "good_combination_attempts" in inspect(engine).get_table_names()
    finally:
        engine.dispose()


async def claim_race():
    import asyncio
    from fastmcp.exceptions import ToolError
    import sale_setting_attempts

    from runtime_auth import use_runtime_credentials
    from tests.runtime_factories import make_runtime_credentials

    runtime = make_runtime_credentials("stage564", "test-key")
    snapshot = {"row": dict(ROW), "good": {"id": 34, "title": "Синтетическая услуга", "prime_cost": "100"}}
    with use_runtime_credentials(runtime):
        results = await asyncio.gather(*(
            sale_setting_attempts.claim(snapshot, {"min_price": "10", "max_price": "20"}, "range")
            for _ in range(2)
        ), return_exceptions=True)
        winners = [result for result in results if not isinstance(result, BaseException)]
        assert len(winners) == 1
        try:
            failures = [result for result in results if isinstance(result, BaseException)]
            assert len(failures) == 1 and isinstance(failures[0], ToolError)
            assert "pending" in str(failures[0])
            pending = await sale_setting_attempts.pending(38)
            assert pending.attempt_id == winners[0].attempt_id
            changed = {**snapshot, "row": {**ROW, "min_price": "10.0000000000", "max_price": "20.0000000000"}}
            assert sale_setting_attempts.state_digest(changed, "range") == pending.expected_digest
        finally:
            await sale_setting_attempts.release(winners[0])
        assert await sale_setting_attempts.pending(38) is None


@pytest.mark.asyncio
async def test_two_storage_claims_have_one_winner():
    await claim_race()


@pytest.mark.asyncio
@pytest.mark.postgres
async def test_postgres_workers_share_the_same_sale_row_reservation(monkeypatch):
    import os
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from storage import Base, create_database_engine

    url = os.environ.get("POSTGRES_TEST_DATABASE_URL", "")
    assert url.startswith("postgresql") and url.endswith("/vetmanager_test")
    engine = create_database_engine(url)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        monkeypatch.setattr(storage, "get_session_factory", lambda: factory)
        await claim_race()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
@respx.mock
async def test_cancellation_after_dispatch_keeps_the_row_reserved():
    import asyncio

    _, _, put = mocks()
    preview = await call()
    entered = asyncio.Event()
    dispatched = 0

    async def delayed_put(_request):
        nonlocal dispatched
        dispatched += 1
        entered.set()
        await asyncio.Event().wait()

    put.mock(side_effect=delayed_put)
    task = asyncio.create_task(call(confirm=True, confirmation=preview["confirmation"]))
    await asyncio.wait_for(entered.wait(), timeout=5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    with pytest.raises(Exception, match="pending|unconfirmed"):
        await call()
    assert dispatched == 1


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("legacy", ["price", "status"])
async def test_existing_sale_writers_cannot_cross_an_unconfirmed_range(legacy):
    row, _, put = mocks()
    respx.get(f"{BASE}/rest/api/goodSaleParam").mock(
        side_effect=lambda _: httpx.Response(200, json={"data": {"goodSaleParam": [row], "totalCount": 1}}))
    respx.get(f"{BASE}/rest/api/clinics/1").mock(
        return_value=httpx.Response(200, json={"data": {"clinics": {"id": 1, "title": "Филиал"}}}))
    preview = await call()
    put.mock(side_effect=httpx.ReadTimeout("range write remains unresolved"))
    assert (await call(confirm=True, confirmation=preview["confirmation"]))["status"] == "verification_unknown"
    headers, runtime = patch_runtime_credentials("stage564", "test-key")
    with headers, runtime:
        if legacy == "price":
            with pytest.raises(Exception, match="pending|unconfirmed|preview"):
                await mcp.call_tool("update_good_sale_price", {
                    "sale_param_id": 38, "clinic_id": 1, "scope": "row", "new_price": "600",
                    "expected_price": "500", "confirm": True,
                })
        else:
            args = {"sale_param_id": 38, "clinic_id": 1, "target_status": "disabled"}
            status = (await mcp.call_tool("set_good_sale_param_status", args)).structured_content
            with pytest.raises(Exception):
                await mcp.call_tool("set_good_sale_param_status", {
                    **args, "confirm": True, "confirmation": status["confirmation"],
                })
    assert put.call_count == 1
    assert row == ROW


@pytest.mark.asyncio
@respx.mock
async def test_an_expired_predispatch_reservation_cannot_send_later(monkeypatch):
    from types import SimpleNamespace
    import sale_setting_attempts
    from runtime_auth import use_runtime_credentials
    from tests.runtime_factories import make_runtime_credentials

    row, _, put = mocks()
    clock = SimpleNamespace(time=lambda: 0)
    monkeypatch.setattr(sale_setting_attempts, "time", clock, raising=False)
    snapshot = {"row": row, "good": {"id": 34, "title": "Синтетическая услуга", "prime_cost": "100"}}
    with use_runtime_credentials(make_runtime_credentials("stage564", "test-key")):
        attempt = await sale_setting_attempts.claim(snapshot, {"min_price": "10", "max_price": "20"}, "range")
    clock.time = lambda: 601
    assert (await call())["confirmation"]
    with use_runtime_credentials(make_runtime_credentials("stage564", "test-key")):
        with pytest.raises(Exception, match="expired|changed"):
            await sale_setting_attempts.mark_dispatched(attempt)
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_a_live_noop_price_owner_cannot_be_reconciled_by_a_range_preview(monkeypatch):
    import asyncio
    from tools import warehouse

    row, _, put = mocks()
    respx.get(f"{BASE}/rest/api/goodSaleParam").mock(
        side_effect=lambda _: httpx.Response(200, json={"data": {"goodSaleParam": [row], "totalCount": 1}}))
    entered = asyncio.Event()
    resume = asyncio.Event()
    original_update = warehouse.crud_update

    async def delayed_update(*args, **kwargs):
        entered.set()
        await resume.wait()
        return await original_update(*args, **kwargs)

    monkeypatch.setattr(warehouse, "crud_update", delayed_update)
    put.mock(return_value=httpx.Response(201, json={"success": True, "data": {"goodSaleParam": [row]}}))
    headers, runtime = patch_runtime_credentials("stage564", "test-key")
    with headers, runtime:
        first = asyncio.create_task(mcp.call_tool("update_good_sale_price", {
            "sale_param_id": 38, "clinic_id": 1, "scope": "row", "new_price": "500",
            "expected_price": "500", "confirm": True,
        }))
        try:
            await asyncio.wait_for(entered.wait(), timeout=5)
            with pytest.raises(Exception, match="pending|unconfirmed"):
                await call()
        finally:
            resume.set()
            result = await first
        assert result.structured_content["applied"] is True
    assert put.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_an_unverified_status_receipt_keeps_the_range_fenced():
    row, _, put = mocks()
    respx.get(f"{BASE}/rest/api/clinics/1").mock(
        return_value=httpx.Response(200, json={"data": {"clinics": {"id": 1, "title": "Филиал"}}}))
    respx.get(f"{BASE}/rest/api/goodSaleParam").mock(
        return_value=httpx.Response(200, json={"data": {"goodSaleParam": [row], "totalCount": 1}}))
    put.mock(return_value=httpx.Response(200, json={"success": True}))
    headers, runtime = patch_runtime_credentials("stage564", "test-key")
    args = {"sale_param_id": 38, "clinic_id": 1, "target_status": "disabled"}
    with headers, runtime:
        preview = (await mcp.call_tool("set_good_sale_param_status", args)).structured_content
        with pytest.raises(Exception, match="readback differs"):
            await mcp.call_tool("set_good_sale_param_status", {
                **args, "confirm": True, "confirmation": preview["confirmation"],
            })
    with pytest.raises(Exception, match="pending|unconfirmed"):
        await call()
    assert put.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_an_unknown_noop_price_put_keeps_the_range_fenced():
    row, _, put = mocks()
    respx.get(f"{BASE}/rest/api/goodSaleParam").mock(
        side_effect=lambda _: httpx.Response(200, json={"data": {"goodSaleParam": [row], "totalCount": 1}}))
    put.mock(side_effect=httpx.ReadTimeout("noop price write has an unknown outcome"))
    headers, runtime = patch_runtime_credentials("stage564", "test-key")
    with headers, runtime:
        result = await mcp.call_tool("update_good_sale_price", {
            "sale_param_id": 38, "clinic_id": 1, "scope": "row", "new_price": "500",
            "expected_price": "500", "confirm": True,
        })
        assert result.structured_content["applied"] is False
    with pytest.raises(Exception, match="pending|unconfirmed"):
        await call()
    assert put.call_count == 1


@pytest.mark.parametrize("name", ["update_good_sale_price", "set_good_sale_param_status"])
def test_legacy_sale_tools_advertise_their_required_read_scope(name):
    from tool_scope_security import visible_tools_for_scopes

    class Tool:
        meta = {}

    tool = Tool()
    tool.name = name
    assert TOOL_REQUIRED_SCOPES[name] == (SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE)
    assert not visible_tools_for_scopes([tool], (SCOPE_INVENTORY_WRITE,))
    assert visible_tools_for_scopes([tool], TOKEN_PRESET_SCOPES["inventory"])


@pytest.mark.asyncio
@respx.mock
async def test_recovery_reads_the_row_after_the_specific_pending_attempt(monkeypatch):
    import sale_setting_attempts

    row, _, put = mocks()
    original_pending = sale_setting_attempts.pending
    injected = False

    async def intervening_attempt(identity):
        nonlocal injected
        if not injected:
            injected = True
            row['price'] = '600'
            attempt = await sale_setting_attempts.claim({'row': dict(row)}, {'price': '500'}, 'price')
            await sale_setting_attempts.mark_dispatched(attempt)
            await sale_setting_attempts.record_outcome(attempt, uncertain=True, acknowledged=False)
        return await original_pending(identity)

    monkeypatch.setattr(sale_setting_attempts, 'pending', intervening_attempt)
    with pytest.raises(Exception, match='pending|unconfirmed'):
        await call()
    assert row['price'] == '600' and put.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_expiry_never_reconciles_a_live_dispatched_owner(monkeypatch):
    from types import SimpleNamespace
    import sale_setting_attempts
    from runtime_auth import use_runtime_credentials
    from tests.runtime_factories import make_runtime_credentials

    row, _, put = mocks()
    clock = SimpleNamespace(time=lambda: 0)
    monkeypatch.setattr(sale_setting_attempts, 'time', clock)
    with use_runtime_credentials(make_runtime_credentials('stage564', 'test-key')):
        attempt = await sale_setting_attempts.claim({'row': dict(row)}, {'price': '600'}, 'price')
        await sale_setting_attempts.mark_dispatched(attempt)
    clock.time = lambda: 601
    row['price'] = '600'
    with pytest.raises(Exception, match='pending|unconfirmed'):
        await call()
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_status_confirmation_rechecks_all_signed_fields_under_the_claim(monkeypatch):
    import sale_setting_attempts

    row, _, put = mocks()
    respx.get(f'{BASE}/rest/api/clinics/1').mock(
        return_value=httpx.Response(200, json={'data': {'clinics': {'id': 1, 'title': 'Филиал'}}}))
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(
        return_value=httpx.Response(200, json={'data': {'goodSaleParam': [row], 'totalCount': 1}}))
    original_claim = sale_setting_attempts.claim

    async def range_finishes_first(*args, **kwargs):
        row['min_price'] = '10'
        return await original_claim(*args, **kwargs)

    monkeypatch.setattr(sale_setting_attempts, 'claim', range_finishes_first)

    def write(request):
        row.update(json.loads(request.content))
        return httpx.Response(201, json={'success': True, 'data': {'goodSaleParam': [row]}})

    put.mock(side_effect=write)
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    args = {'sale_param_id': 38, 'clinic_id': 1, 'target_status': 'disabled'}
    with headers, runtime:
        preview = (await mcp.call_tool('set_good_sale_param_status', args)).structured_content
        with pytest.raises(Exception):
            await mcp.call_tool('set_good_sale_param_status', {
                **args, 'confirm': True, 'confirmation': preview['confirmation']})
    assert put.call_count == 0 and row['status'] == 'active'


@pytest.mark.asyncio
@respx.mock
async def test_status_recovery_preserves_the_full_rejected_readback():
    row, _, put = mocks()
    row['status'] = 'disabled'
    respx.get(f'{BASE}/rest/api/clinics/1').mock(
        return_value=httpx.Response(200, json={'data': {'clinics': {'id': 1, 'title': 'Филиал'}}}))

    def drifted_write(request):
        row.update(json.loads(request.content))
        row['min_price'] = '10'
        return httpx.Response(201, json={'success': True, 'data': {'goodSaleParam': [row]}})

    put.mock(side_effect=drifted_write)
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    args = {'sale_param_id': 38, 'clinic_id': 1, 'target_status': 'active'}
    with headers, runtime:
        preview = (await mcp.call_tool('set_good_sale_param_status', args)).structured_content
        with pytest.raises(Exception, match='readback differs'):
            await mcp.call_tool('set_good_sale_param_status', {
                **args, 'confirm': True, 'confirmation': preview['confirmation']})
    with pytest.raises(Exception, match='pending|unconfirmed'):
        await call()
    assert put.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_range_rechecks_the_invoice_identity_under_the_claim(monkeypatch):
    import sale_setting_attempts

    row, catalogue, put = mocks()
    changed = False
    original_claim = sale_setting_attempts.claim

    async def catalogue_changes_first(*args, **kwargs):
        nonlocal changed
        changed = True
        return await original_claim(*args, **kwargs)

    def reply(_request):
        entry = catalogue_row(row)
        if changed:
            entry['id'] = '34_38_1'
        return catalogue_page(_request, [entry])

    catalogue.mock(side_effect=reply)
    preview = await call()
    monkeypatch.setattr(sale_setting_attempts, 'claim', catalogue_changes_first)
    with pytest.raises(Exception, match='catalogue|preview again'):
        await call(confirm=True, confirmation=preview['confirmation'])
    assert put.call_count == 0 and row == ROW


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize('kind', ['range', 'markup', 'price', 'status'])
async def test_cancellation_during_readback_leaves_a_reconcilable_owned_attempt(kind):
    import asyncio
    import sale_setting_attempts
    from runtime_auth import use_runtime_credentials
    from tests.runtime_factories import make_runtime_credentials

    row, catalogue, put = mocks()
    if kind == 'markup':
        row['price_formation'] = 'increase'
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(
        side_effect=lambda _: httpx.Response(200, json={'data': {'goodSaleParam': [row], 'totalCount': 1}}))
    respx.get(f'{BASE}/rest/api/clinics/1').mock(
        return_value=httpx.Response(200, json={'data': {'clinics': {'id': 1, 'title': 'Филиал'}}}))
    entered = asyncio.Event()

    async def delayed_row(_request):
        if put.called and kind != 'range':
            entered.set()
            await asyncio.Event().wait()
        return httpx.Response(200, json={'success': True, 'data': {'goodSaleParam': row}})

    async def delayed_catalogue(_request):
        if put.called and kind == 'range':
            entered.set()
            await asyncio.Event().wait()
        return catalogue_page(_request, [catalogue_row(row)])

    respx.get(f'{BASE}/rest/api/goodSaleParam/38').mock(side_effect=delayed_row)
    catalogue.mock(side_effect=delayed_catalogue)

    def write(request):
        row.update(json.loads(request.content))
        return httpx.Response(201, json={'success': True, 'data': {'goodSaleParam': [row]}})

    put.mock(side_effect=write)
    names = {'range': TOOL, 'markup': 'update_good_sale_markup', 'price': 'update_good_sale_price',
             'status': 'set_good_sale_param_status'}
    args = {
        'range': ARGS,
        'markup': {'sale_param_id': 38, 'good_id': 34, 'clinic_id': 1, 'new_markup_percent': '30'},
        'price': {'sale_param_id': 38, 'clinic_id': 1, 'scope': 'row', 'new_price': '600', 'expected_price': '500'},
        'status': {'sale_param_id': 38, 'clinic_id': 1, 'target_status': 'disabled'},
    }[kind]
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    with headers, runtime, use_runtime_credentials(make_runtime_credentials('stage564', 'test-key')):
        preview_args = {key: value for key, value in args.items() if key != 'expected_price'}
        preview = (await mcp.call_tool(names[kind], preview_args)).structured_content
        confirmed = {**args, 'confirm': True}
        if kind != 'price':
            confirmed['confirmation'] = preview['confirmation']
        task = asyncio.create_task(mcp.call_tool(names[kind], confirmed))
        await asyncio.wait_for(entered.wait(), timeout=5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        attempt = await sale_setting_attempts.pending(38)
        assert attempt is not None and attempt.uncertain is True and attempt.acknowledged is True
    assert put.call_count == 1
    respx.get(f'{BASE}/rest/api/goodSaleParam/38').mock(
        side_effect=lambda _: httpx.Response(200, json={'success': True, 'data': {'goodSaleParam': row}}))
    catalogue.mock(side_effect=lambda request: catalogue_page(request, [catalogue_row(row)]))
    if kind == 'range':
        assert (await call())['current_range'] == {'min': '450', 'max': '600'}
        assert put.call_count == 1


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize('kind', ['price', 'status'])
async def test_legacy_recovery_never_accepts_an_unsuccessful_rest_envelope(kind):
    import sale_setting_attempts
    from runtime_auth import use_runtime_credentials
    from tests.runtime_factories import make_runtime_credentials

    row, _, put = mocks()
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(
        side_effect=lambda _: httpx.Response(200, json={'data': {'goodSaleParam': [row], 'totalCount': 1}}))
    respx.get(f'{BASE}/rest/api/clinics/1').mock(
        return_value=httpx.Response(200, json={'data': {'clinics': {'id': 1, 'title': 'Филиал'}}}))
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    with headers, runtime, use_runtime_credentials(make_runtime_credentials('stage564', 'test-key')):
        if kind == 'status':
            args = {'sale_param_id': 38, 'clinic_id': 1, 'target_status': 'disabled'}
            preview = (await mcp.call_tool('set_good_sale_param_status', args)).structured_content
            before = {**row, 'status': 'disabled'}
            target = {'status': 'active'}
            args.update(confirm=True, confirmation=preview['confirmation'])
        else:
            before = dict(row)
            target = {'price': '600'}
            row['price'] = '600'
            args = {'sale_param_id': 38, 'clinic_id': 1, 'scope': 'row', 'new_price': '700',
                    'expected_price': '600', 'confirm': True}
        attempt = await sale_setting_attempts.claim({'row': before}, target, kind)
        await sale_setting_attempts.mark_dispatched(attempt)
        await sale_setting_attempts.record_outcome(attempt, uncertain=True, acknowledged=False)
        respx.get(f'{BASE}/rest/api/goodSaleParam/38').mock(
            side_effect=lambda _: httpx.Response(200, json={'success': False, 'data': {'goodSaleParam': row}}))

        def write(request):
            row.update(json.loads(request.content))
            return httpx.Response(201, json={'success': True, 'data': {'goodSaleParam': [row]}})

        put.mock(side_effect=write)
        try:
            await mcp.call_tool('update_good_sale_price' if kind == 'price' else 'set_good_sale_param_status', args)
        except Exception:
            pass
        assert put.call_count == 0
        assert (await sale_setting_attempts.pending(38)).attempt_id == attempt.attempt_id


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize('scope', ['good', 'group'])
async def test_unknown_percentage_replay_requires_a_new_row_preview(scope, monkeypatch):
    from vetmanager_client import VetmanagerClient
    original_get = VetmanagerClient.get

    async def uncached(self, *args, **kwargs):
        kwargs['fresh'] = True
        return await original_get(self, *args, **kwargs)

    monkeypatch.setattr(VetmanagerClient, 'get', uncached)
    row, _, put = mocks()
    row['price'] = '100'
    good = {'id': 34, 'title': 'Синтетическая услуга', 'prime_cost': '100', 'group_id': 72}
    respx.get(f'{BASE}/rest/api/good/34').mock(return_value=httpx.Response(200, json={'success': True, 'data': {'good': good}}))
    respx.get(f'{BASE}/rest/api/good').mock(return_value=httpx.Response(200, json={'success': True, 'data': {'good': [good], 'totalCount': 1}}))
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(side_effect=lambda _: httpx.Response(200, json={'success': True, 'data': {'goodSaleParam': [row], 'totalCount': 1}}))
    writes = []

    def write(request):
        payload = json.loads(request.content)
        writes.append(payload)
        row.update(payload)
        if len(writes) == 1:
            raise httpx.ReadTimeout('percentage applied, receipt lost')
        return httpx.Response(201, json={'success': True, 'data': {'goodSaleParam': [row]}})

    put.mock(side_effect=write)
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    args = {'sale_param_id': 38, 'clinic_id': 1, 'scope': scope, 'change_percent': 10, 'confirm': True}
    with headers, runtime:
        first = (await mcp.call_tool('update_good_sale_price', args)).structured_content
        assert first['applied'] is False
        for _ in range(2):
            try:
                result = await mcp.call_tool('update_good_sale_price', args)
                assert result.structured_content['applied'] is False
            except Exception as exc:
                assert 'pending' in str(exc) or 'preview' in str(exc)
            assert put.call_count == 1 and Decimal(row['price']) == 110
        preview = (await mcp.call_tool('update_good_sale_price', {
            'sale_param_id': 38, 'clinic_id': 1, 'scope': 'row', 'change_percent': 10,
        })).structured_content
        assert Decimal(preview['current_price']) == 110 and put.call_count == 1
        result = await mcp.call_tool('update_good_sale_price', {
            'sale_param_id': 38, 'clinic_id': 1, 'scope': 'row', 'change_percent': 10,
            'expected_price': '110', 'confirm': True,
        })
        assert result.structured_content['applied'] is True
    assert put.call_count == 2 and Decimal(row['price']) == 121


@pytest.mark.asyncio
@respx.mock
async def test_pending_percentage_row_blocks_the_whole_repeat_before_any_put():
    row, _, put = mocks()
    row['price'] = '100'
    sibling = {**row, 'id': 39, 'price': '200'}
    rows = {38: row, 39: sibling}
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(side_effect=lambda _: httpx.Response(200, json={'success': True, 'data': {'goodSaleParam': list(rows.values()), 'totalCount': 2}}))
    respx.get(f'{BASE}/rest/api/goodSaleParam/39').mock(side_effect=lambda _: httpx.Response(200, json={'success': True, 'data': {'goodSaleParam': sibling}}))
    writes = []

    def write(request):
        identity = int(request.url.path.rsplit('/', 1)[-1])
        writes.append(identity)
        rows[identity].update(json.loads(request.content))
        if identity == 39:
            raise httpx.ReadTimeout('second row applied, receipt lost')
        return httpx.Response(201, json={'success': True, 'data': {'goodSaleParam': [rows[identity]]}})

    put.mock(side_effect=write)
    respx.put(f'{BASE}/rest/api/goodSaleParam/39').mock(side_effect=write)
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    args = {'sale_param_id': 38, 'clinic_id': 1, 'scope': 'good', 'change_percent': 10, 'confirm': True}
    with headers, runtime:
        result = (await mcp.call_tool('update_good_sale_price', args)).structured_content
        assert result['complete'] is False and result['updated_rows'] == 1
        try:
            await mcp.call_tool('update_good_sale_price', args)
        except Exception as exc:
            assert 'pending' in str(exc) or 'preview' in str(exc)
    assert writes == [38, 39]
    assert Decimal(row['price']) == 110 and Decimal(sibling['price']) == 220


@pytest.mark.asyncio
@respx.mock
async def test_legacy_price_verification_requires_a_fresh_matching_row(monkeypatch):
    from tools import warehouse

    row, _, put = mocks()
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(side_effect=lambda _: httpx.Response(200, json={'success': True, 'data': {'goodSaleParam': [row], 'totalCount': 1}}))
    respx.get(f'{BASE}/rest/api/goodSaleParam/38').mock(side_effect=lambda _: httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': {**row, 'id': 39, 'price': '600'} if put.called else row}}))
    put.mock(return_value=httpx.Response(201, json={'success': True, 'data': {'goodSaleParam': [{**row, 'price': '600'}]}}))
    original = warehouse.crud_get_by_id
    verification = []

    async def read(endpoint, identity, **kwargs):
        if endpoint == '/rest/api/goodSaleParam' and put.called:
            verification.append((identity, kwargs.get('fresh', False)))
        return await original(endpoint, identity, **kwargs)

    monkeypatch.setattr(warehouse, 'crud_get_by_id', read)
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    with headers, runtime:
        result = (await mcp.call_tool('update_good_sale_price', {
            'sale_param_id': 38, 'clinic_id': 1, 'scope': 'row', 'new_price': '600',
            'expected_price': '500', 'confirm': True,
        })).structured_content
    assert result['applied'] is False and result['complete'] is False
    assert verification == [(38, True)] and put.call_count == 1


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize('kind', ['price', 'status'])
async def test_legacy_false_put_receipt_never_counts_as_acknowledged(kind):
    import sale_setting_attempts
    from runtime_auth import use_runtime_credentials
    from tests.runtime_factories import make_runtime_credentials

    row, _, put = mocks()
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(side_effect=lambda _: httpx.Response(200, json={'success': True, 'data': {'goodSaleParam': [row], 'totalCount': 1}}))
    respx.get(f'{BASE}/rest/api/clinics/1').mock(return_value=httpx.Response(200, json={'data': {'clinics': {'id': 1, 'title': 'Филиал'}}}))
    put.mock(return_value=httpx.Response(200, json={'success': False, 'data': {'goodSaleParam': row}}))
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    with headers, runtime, use_runtime_credentials(make_runtime_credentials('stage564', 'test-key')):
        if kind == 'price':
            result = (await mcp.call_tool('update_good_sale_price', {
                'sale_param_id': 38, 'clinic_id': 1, 'scope': 'row', 'new_price': '500',
                'expected_price': '500', 'confirm': True,
            })).structured_content
            assert result['applied'] is False and result['complete'] is False
            assert result['acknowledged_writes'] == 0
            assert result['failed']['write_state'] == 'not_written'
        else:
            args = {'sale_param_id': 38, 'clinic_id': 1, 'target_status': 'disabled'}
            preview = (await mcp.call_tool('set_good_sale_param_status', args)).structured_content
            with pytest.raises(Exception, match='rejected'):
                await mcp.call_tool('set_good_sale_param_status', {**args, 'confirm': True, 'confirmation': preview['confirmation']})
        assert await sale_setting_attempts.pending(38) is None
    assert put.call_count == 1 and row == ROW


@pytest.mark.asyncio
@respx.mock
async def test_legacy_recovery_rejects_a_boolean_identity():
    import sale_setting_attempts
    from runtime_auth import use_runtime_credentials
    from tests.runtime_factories import make_runtime_credentials

    row, _, put = mocks()
    before = {**row, 'id': 1}
    response_row = {**before, 'id': True, 'price': '600'}
    respx.get(f'{BASE}/rest/api/goodSaleParam/1').mock(return_value=httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': response_row}}))
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(return_value=httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': [{**before, 'price': '600'}], 'totalCount': 1}}))
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    with headers, runtime, use_runtime_credentials(make_runtime_credentials('stage564', 'test-key')):
        attempt = await sale_setting_attempts.claim({'row': before}, {'price': '600'}, 'price')
        await sale_setting_attempts.mark_dispatched(attempt)
        await sale_setting_attempts.record_outcome(attempt, uncertain=True, acknowledged=False)
        with pytest.raises(Exception, match='record id|different'):
            await mcp.call_tool('update_good_sale_price', {
                'sale_param_id': 1, 'clinic_id': 1, 'new_price': '700', 'scope': 'row'})
        assert (await sale_setting_attempts.pending(1)).attempt_id == attempt.attempt_id
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize('reported_id', [39, True])
async def test_initial_legacy_price_read_cannot_select_another_row(reported_id):
    row, _, put = mocks()
    other_id = int(reported_id)
    other = {**row, 'id': other_id}
    respx.get(f'{BASE}/rest/api/goodSaleParam/38').mock(return_value=httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': {**row, 'id': reported_id}}}))
    respx.get(f'{BASE}/rest/api/goodSaleParam/{other_id}').mock(side_effect=lambda _: httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': other}}))
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(return_value=httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': [other], 'totalCount': 1}}))
    writes = []

    def write(request):
        writes.append(request.url.path)
        other.update(json.loads(request.content))
        return httpx.Response(201, json={'success': True, 'data': {'goodSaleParam': [other]}})

    wrong_put = respx.put(f'{BASE}/rest/api/goodSaleParam/{other_id}').mock(side_effect=write)
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    with headers, runtime:
        with pytest.raises(Exception, match='different|record id'):
            await mcp.call_tool('update_good_sale_price', {
                'sale_param_id': 38, 'clinic_id': 1, 'scope': 'row', 'new_price': '600',
                'expected_price': '500', 'confirm': True,
            })
    assert not writes and put.call_count == wrong_put.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_legacy_recovery_refreshes_a_warm_invoice_catalogue():
    row, catalogue, put = mocks()
    row['price'] = '100'
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(side_effect=lambda _: httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': [row], 'totalCount': 1}}))
    respx.get(f'{BASE}/rest/api/good').respond(200, json={
        'success': True, 'data': {'good': [{'id': 34, 'for_combination': 0}], 'totalCount': 1},
    })

    def lost_receipt(request):
        row.update(json.loads(request.content))
        raise httpx.ReadTimeout('price applied, receipt lost')

    put.mock(side_effect=lost_receipt)
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    query = {'query': 'Синтетическая услуга', 'clinic_id': 1, 'limit': 1}
    with headers, runtime:
        warm = (await mcp.call_tool('search_invoice_goods', query)).structured_content
        assert Decimal(warm['data']['items'][0]['price']) == 100
        result = (await mcp.call_tool('update_good_sale_price', {
            'sale_param_id': 38, 'clinic_id': 1, 'scope': 'row', 'new_price': '110',
            'expected_price': '100', 'confirm': True,
        })).structured_content
        assert result['applied'] is False and Decimal(row['price']) == 110
        preview = (await mcp.call_tool('update_good_sale_price', {
            'sale_param_id': 38, 'clinic_id': 1, 'scope': 'row', 'new_price': '120',
        })).structured_content
        assert Decimal(preview['current_price']) == 110
        fresh = (await mcp.call_tool('search_invoice_goods', query)).structured_content
        assert Decimal(fresh['data']['items'][0]['price']) == 110
    assert put.call_count == 1 and catalogue.call_count == 2


@pytest.mark.asyncio
@respx.mock
async def test_status_readback_rejects_a_boolean_identity():
    import sale_setting_attempts
    from runtime_auth import use_runtime_credentials
    from tests.runtime_factories import make_runtime_credentials

    row, _, _ = mocks()
    row['id'] = 1
    put = respx.put(f'{BASE}/rest/api/goodSaleParam/1')

    def write(request):
        row.update(json.loads(request.content))
        return httpx.Response(201, json={'success': True, 'data': {'goodSaleParam': [row]}})

    put.mock(side_effect=write)
    respx.get(f'{BASE}/rest/api/goodSaleParam/1').mock(side_effect=lambda _: httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': {**row, 'id': True} if put.called else row}}))
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(side_effect=lambda _: httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': [row], 'totalCount': 1}}))
    respx.get(f'{BASE}/rest/api/clinics/1').mock(return_value=httpx.Response(200, json={
        'data': {'clinics': {'id': 1, 'title': 'Филиал'}}}))
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    with headers, runtime, use_runtime_credentials(make_runtime_credentials('stage564', 'test-key')):
        args = {'sale_param_id': 1, 'clinic_id': 1, 'target_status': 'disabled'}
        preview = (await mcp.call_tool('set_good_sale_param_status', args)).structured_content
        with pytest.raises(Exception, match='verification failed|different|record id'):
            await mcp.call_tool('set_good_sale_param_status', {
                **args, 'confirm': True, 'confirmation': preview['confirmation']})
        attempt = await sale_setting_attempts.pending(1)
        assert attempt is not None and attempt.uncertain is True and attempt.acknowledged is True
    assert put.call_count == 1 and row['status'] == 'disabled'


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize('phase', ['under_claim', 'readback'])
@pytest.mark.parametrize(('field', 'value'), [('clinic_id', True), ('clinic_id', 1.0), ('coefficient', True)])
async def test_status_signed_snapshot_keeps_json_types(phase, field, value, monkeypatch):
    import sale_setting_attempts
    from runtime_auth import use_runtime_credentials
    from tests.runtime_factories import make_runtime_credentials

    row, _, put = mocks()
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(side_effect=lambda _: httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': [row], 'totalCount': 1}}))
    respx.get(f'{BASE}/rest/api/clinics/1').mock(return_value=httpx.Response(200, json={
        'data': {'clinics': {'id': 1, 'title': 'Филиал'}}}))
    original_claim = sale_setting_attempts.claim

    async def claim(*args, **kwargs):
        attempt = await original_claim(*args, **kwargs)
        if phase == 'under_claim':
            row[field] = value
        return attempt

    monkeypatch.setattr(sale_setting_attempts, 'claim', claim)

    def write(request):
        row.update(json.loads(request.content))
        if phase == 'readback':
            row[field] = value
        return httpx.Response(201, json={'success': True, 'data': {'goodSaleParam': [row]}})

    put.mock(side_effect=write)
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    with headers, runtime, use_runtime_credentials(make_runtime_credentials('stage564', 'test-key')):
        args = {'sale_param_id': 38, 'clinic_id': 1, 'target_status': 'disabled'}
        preview = (await mcp.call_tool('set_good_sale_param_status', args)).structured_content
        with pytest.raises(Exception):
            await mcp.call_tool('set_good_sale_param_status', {
                **args, 'confirm': True, 'confirmation': preview['confirmation']})
        attempt = await sale_setting_attempts.pending(38)
        if phase == 'under_claim':
            assert put.call_count == 0 and attempt is None
        else:
            assert put.call_count == 1 and attempt is not None
            assert attempt.uncertain is True and attempt.acknowledged is True


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize('receipt', [None, [], {}, {'success': 'true'},
    {'success': True, 'data': {'goodSaleParam': {'id': 39}}},
    {'data': {'goodSaleParam': {'id': True}}}])
async def test_unusable_legacy_noop_receipt_never_proves_completion(receipt):
    import sale_setting_attempts
    from runtime_auth import use_runtime_credentials
    from tests.runtime_factories import make_runtime_credentials

    row, _, put = mocks()
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(side_effect=lambda _: httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': [row], 'totalCount': 1}}))
    put.mock(return_value=httpx.Response(200, content=json.dumps(receipt), headers={'content-type': 'application/json'}))
    respx.get(f'{BASE}/rest/api/goodSaleParam/38').mock(side_effect=lambda _: (
        httpx.Response(503) if put.called else httpx.Response(200, json={
            'success': True, 'data': {'goodSaleParam': row}})))
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    with headers, runtime, use_runtime_credentials(make_runtime_credentials('stage564', 'test-key')):
        result = (await mcp.call_tool('update_good_sale_price', {
            'sale_param_id': 38, 'clinic_id': 1, 'new_price': '500', 'scope': 'row',
            'expected_price': '500', 'confirm': True})).structured_content
        assert result['applied'] is False and result['acknowledged_writes'] == 0
        assert result['failed']['write_acknowledged'] is False
        attempt = await sale_setting_attempts.pending(38)
        assert attempt is not None and attempt.uncertain is True and attempt.acknowledged is False
        respx.get(f'{BASE}/rest/api/goodSaleParam/38').mock(return_value=httpx.Response(200, json={
            'success': True, 'data': {'goodSaleParam': row}}))
        with pytest.raises(Exception, match='pending|unconfirmed'):
            await mcp.call_tool('update_good_sale_price', {
                'sale_param_id': 38, 'clinic_id': 1, 'new_price': '600', 'scope': 'row'})
        assert (await sale_setting_attempts.pending(38)).attempt_id == attempt.attempt_id
    assert put.call_count == 1 and row == ROW


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize('scope', ['good', 'group'])
async def test_pending_row_changed_to_increase_still_fences_the_entire_selection(scope, monkeypatch):
    from vetmanager_client import VetmanagerClient

    original_get = VetmanagerClient.get

    async def uncached(self, *args, **kwargs):
        kwargs['fresh'] = True
        return await original_get(self, *args, **kwargs)

    monkeypatch.setattr(VetmanagerClient, 'get', uncached)
    row, _, put = mocks()
    row['price'] = '100'
    sibling = {**row, 'id': 39, 'price': '200'}
    rows = {38: row, 39: sibling}
    good = {'id': 34, 'title': 'Синтетическая услуга', 'prime_cost': '100', 'group_id': 72}
    respx.get(f'{BASE}/rest/api/good/34').mock(return_value=httpx.Response(200, json={
        'success': True, 'data': {'good': good}}))
    respx.get(f'{BASE}/rest/api/good').mock(return_value=httpx.Response(200, json={
        'success': True, 'data': {'good': [good], 'totalCount': 1}}))
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(side_effect=lambda _: httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': list(rows.values()), 'totalCount': 2}}))
    respx.get(f'{BASE}/rest/api/goodSaleParam/39').mock(side_effect=lambda _: httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': sibling}}))
    writes = []

    def write(request):
        identity = int(request.url.path.rsplit('/', 1)[-1])
        writes.append(identity)
        rows[identity].update(json.loads(request.content))
        if identity == 39:
            raise httpx.ReadTimeout('second row applied, receipt lost')
        return httpx.Response(201, json={'success': True, 'data': {'goodSaleParam': [rows[identity]]}})

    put.mock(side_effect=write)
    respx.put(f'{BASE}/rest/api/goodSaleParam/39').mock(side_effect=write)
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    args = {'sale_param_id': 38, 'clinic_id': 1, 'scope': scope, 'change_percent': 10, 'confirm': True}
    with headers, runtime:
        result = (await mcp.call_tool('update_good_sale_price', args)).structured_content
        assert result['complete'] is False and result['updated_rows'] == 1
        sibling['price_formation'] = 'increase'
        with pytest.raises(Exception, match='pending|unconfirmed'):
            await mcp.call_tool('update_good_sale_price', args)
    assert writes == [38, 39]
    assert Decimal(row['price']) == 110 and Decimal(sibling['price']) == 220


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize('initial_id', [38, '38'])
async def test_status_recovery_keeps_the_rejected_signed_id_type(initial_id):
    import sale_setting_attempts
    from runtime_auth import use_runtime_credentials
    from tests.runtime_factories import make_runtime_credentials

    row, _, put = mocks()
    row['id'] = initial_id
    changed_id = '38' if isinstance(initial_id, int) else 38
    respx.get(f'{BASE}/rest/api/goodSaleParam/38').mock(side_effect=lambda _: httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': {**row, 'id': changed_id} if put.called else row}}))
    respx.get(f'{BASE}/rest/api/goodSaleParam').mock(side_effect=lambda _: httpx.Response(200, json={
        'success': True, 'data': {'goodSaleParam': [{**row, 'id': int(row['id'])}], 'totalCount': 1}}))
    respx.get(f'{BASE}/rest/api/clinics/1').mock(return_value=httpx.Response(200, json={
        'data': {'clinics': {'id': 1, 'title': 'Филиал'}}}))

    def write(request):
        row.update(json.loads(request.content))
        return httpx.Response(201, json={'success': True, 'data': {'goodSaleParam': [row]}})

    put.mock(side_effect=write)
    headers, runtime = patch_runtime_credentials('stage564', 'test-key')
    with headers, runtime, use_runtime_credentials(make_runtime_credentials('stage564', 'test-key')):
        args = {'sale_param_id': 38, 'clinic_id': 1, 'target_status': 'disabled'}
        preview = (await mcp.call_tool('set_good_sale_param_status', args)).structured_content
        with pytest.raises(Exception, match='readback differs'):
            await mcp.call_tool('set_good_sale_param_status', {
                **args, 'confirm': True, 'confirmation': preview['confirmation']})
        attempt = await sale_setting_attempts.pending(38)
        assert attempt is not None and attempt.uncertain and attempt.acknowledged
        with pytest.raises(Exception, match='pending|unconfirmed'):
            await mcp.call_tool('update_good_sale_price', {
                'sale_param_id': 38, 'clinic_id': 1, 'new_price': '600', 'scope': 'row'})
        assert (await sale_setting_attempts.pending(38)).attempt_id == attempt.attempt_id
    assert put.call_count == 1 and row['status'] == 'disabled'
