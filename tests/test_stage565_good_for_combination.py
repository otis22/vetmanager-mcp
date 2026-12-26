"""A confirmed combination-only change updates exactly one existing catalog card."""

import asyncio
from contextvars import ContextVar
import json
import os
from types import SimpleNamespace

import httpx
import pytest
import respx
from fastmcp.exceptions import ToolError
from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker

import sale_setting_attempts as attempts
import storage
from runtime_auth import use_runtime_credentials
from server import mcp
from tests.runtime_factories import make_runtime_credentials, patch_runtime_credentials
from token_scopes import SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE, required_scope_for_request
from tool_access_registry import TOOL_REQUIRED_SCOPES
from tool_scope_security import visible_tools_for_scopes

DOMAIN = "stage565"
HOST = "https://stage565.vetmanager.cloud"
PATH = "/rest/api/good/34"
TOOL = "set_good_for_combination"
ARGS = {"good_id": 34, "for_combination": True}
SCOPES = (SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE)
CARD = {
    "id": 34, "title": "Синтетическая услуга", "group_id": 3, "unit_storage_id": 4,
    "is_active": 1, "is_for_sale": 1, "for_combination": 0, "prime_cost": "50",
    "goodSaleParams": [{"id": 34, "price": "500"}], "group": {"id": 3, "title": "Услуги"},
}


def envelope(card, status=200):
    return httpx.Response(status, json={"success": True, "data": {"good": card, "totalCount": 1}})


@pytest.fixture
def upstream():
    card = {**CARD, "goodSaleParams": [CARD["goodSaleParams"][0].copy()]}
    with respx.mock(assert_all_called=False) as router:
        router.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").mock(
            return_value=httpx.Response(200, json={"data": {"url": HOST}}))
        read = router.get(HOST + PATH).mock(side_effect=lambda _: envelope(card))

        def write(request):
            card.update(json.loads(request.content))
            return envelope(card, 201)

        put = router.put(HOST + PATH).mock(side_effect=write)
        yield card, read, put


async def call(*, tool=TOOL, scopes=SCOPES, key="synthetic-key", **arguments):
    headers, runtime = patch_runtime_credentials(DOMAIN, key, scopes=scopes)
    with headers, runtime:
        defaults = ARGS if tool == TOOL else {"good_id": 34}
        result = await mcp.call_tool(tool, {**defaults, **arguments})
    return result.structured_content


@pytest.mark.asyncio
async def test_flag_can_be_read_enabled_and_restored(upstream, sale_setting_storage):
    card, _, put = upstream
    for target in (True, False):
        initial = await call(tool="get_good_by_id", scopes=(SCOPE_INVENTORY_READ,))
        assert initial["data"]["good"]["for_combination"] == int(not target)
        preview = await call(for_combination=target)
        assert preview["current_for_combination"] is not target
        assert preview["new_for_combination"] is target
        assert preview["standalone_invoice_selection"] == ("hidden" if target else "subject_to_sale_conditions")
        assert "филиал" in preview["effect"]
        assert preview["applied"] is False
        assert put.call_count == int(not target)
        result = await call(for_combination=target, confirm=True, confirmation=preview["confirmation"])
        assert result["applied"] is result["verified"] is True
        assert result["after"] is target
        payload = json.loads(put.calls.last.request.content)
        assert payload == {"for_combination": int(target)}
        assert type(payload["for_combination"]) is int
        assert card == {**CARD, "for_combination": int(target)}
        with pytest.raises(ToolError, match="preview again"):
            await call(for_combination=target, confirm=True, confirmation=preview["confirmation"])
    assert put.call_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["title", "target", "connection"])
async def test_confirmation_binds_snapshot_target_and_connection(upstream, sale_setting_storage, change):
    card, _, put = upstream
    preview = await call()
    arguments = {"confirm": True, "confirmation": preview["confirmation"]}
    if change == "title":
        card["title"] = "Изменённая услуга"
    elif change == "target":
        arguments["for_combination"] = False
    else:
        arguments["key"] = "other-synthetic-key"
    with pytest.raises(ToolError, match="preview again"):
        await call(**arguments)
    assert not put.called


@pytest.mark.asyncio
async def test_preview_reads_fresh_and_noop_cannot_be_confirmed(upstream, sale_setting_storage):
    card, _, put = upstream
    await call(tool="get_good_by_id")
    card["for_combination"] = 1
    unchanged = await call()
    assert unchanged["status"] == "unchanged" and unchanged["after"] is True
    assert "confirmation" not in unchanged
    assert not put.called


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value", [("for_combination", None), ("for_combination", 2),
                                         ("id", 35), ("unit_storage_id", None)])
async def test_incomplete_or_wrong_card_blocks_preview(upstream, sale_setting_storage, field, value):
    card, _, put = upstream
    if field == "unit_storage_id":
        del card[field]
    else:
        card[field] = value
    with pytest.raises(ToolError, match="карточк|признак"):
        await call()
    assert not put.called


@pytest.mark.asyncio
async def test_wrong_boolean_and_read_only_are_rejected(upstream, sale_setting_storage):
    _, read, put = upstream
    assert set(TOOL_REQUIRED_SCOPES[TOOL]) == set(SCOPES)
    registered = [SimpleNamespace(name=TOOL)]
    assert visible_tools_for_scopes(registered, SCOPES) == registered
    assert visible_tools_for_scopes(registered, (SCOPE_INVENTORY_READ,)) == []
    assert required_scope_for_request("GET", PATH) == SCOPE_INVENTORY_READ
    assert required_scope_for_request("PUT", PATH) == SCOPE_INVENTORY_WRITE
    with pytest.raises(ToolError, match="inventory.write"):
        await call(scopes=(SCOPE_INVENTORY_READ,))
    with pytest.raises(Exception, match="valid boolean"):
        await call(for_combination="false")
    assert not read.called and not put.called


@pytest.mark.asyncio
@pytest.mark.parametrize("applied", [False, True])
async def test_unknown_flag_put_fences_both_targets_and_legacy_writer(upstream, sale_setting_storage, applied):
    card, _, put = upstream

    def lost(_):
        if applied:
            card["for_combination"] = 1
        raise httpx.ReadTimeout("response lost")

    put.mock(side_effect=lost)
    preview = await call()
    outcome = await call(confirm=True, confirmation=preview["confirmation"])
    assert outcome["status"] == "verification_unknown"
    assert outcome["write_acknowledged"] is outcome["applied"] is False
    for target in (True, False):
        with pytest.raises(ToolError, match="не подтверждён"):
            await call(for_combination=target)
    with pytest.raises(ToolError, match="не подтверждён"):
        await call(tool="update_good", title="Изменение", scopes=(SCOPE_INVENTORY_WRITE,))
    assert put.call_count == 1


@pytest.mark.asyncio
async def test_unknown_legacy_put_fences_card_writers(upstream, sale_setting_storage):
    _, read, put = upstream
    put.mock(side_effect=httpx.ReadTimeout("response lost"))
    with pytest.raises(ToolError, match="Timeout"):
        await call(tool="update_good", title="Изменение", scopes=(SCOPE_INVENTORY_WRITE,))
    assert not read.called
    with pytest.raises(ToolError, match="не подтверждён"):
        await call()
    with pytest.raises(ToolError, match="не подтверждён"):
        await call(tool="update_good", title="Изменение", scopes=(SCOPE_INVENTORY_WRITE,))
    assert put.call_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_json", [False, True])
async def test_reconciles_verified_receipt_only_after_matching_read(upstream, sale_setting_storage, bad_json):
    card, read, put = upstream
    preview = await call()

    def delayed_readback(request):
        card.update(json.loads(request.content))
        read.mock(return_value=httpx.Response(200, content=b"{") if bad_json else httpx.Response(404))
        return envelope(card, 201)

    put.mock(side_effect=delayed_readback)
    result = await call(confirm=True, confirmation=preview["confirmation"])
    assert result["status"] == "verification_unknown" and result["write_acknowledged"] is True
    read.mock(side_effect=lambda _: envelope(card))
    restore = await call(for_combination=False)
    assert restore["confirmation"]
    assert put.call_count == 1


@pytest.mark.asyncio
async def test_wrong_receipt_cannot_be_verified_by_matching_flag(upstream, sale_setting_storage):
    card, _, put = upstream
    preview = await call()

    def wrong_receipt(request):
        card.update(json.loads(request.content))
        return envelope({**card, "id": 35}, 201)

    put.mock(side_effect=wrong_receipt)
    result = await call(confirm=True, confirmation=preview["confirmation"])
    assert result["status"] == "verification_unknown" and result["write_acknowledged"] is False
    with pytest.raises(ToolError, match="не подтверждён"):
        await call(for_combination=False)
    assert put.call_count == 1


@pytest.mark.asyncio
async def test_separate_price_change_during_card_put_is_preserved(upstream, sale_setting_storage):
    card, _, put = upstream
    preview = await call()

    def concurrent_price_change(request):
        card["goodSaleParams"][0]["price"] = "600"
        card["group"] = {"id": 3, "title": "Обновлённое название группы"}
        card.update(json.loads(request.content))
        return envelope(card, 201)

    put.mock(side_effect=concurrent_price_change)
    result = await call(confirm=True, confirmation=preview["confirmation"])
    assert result["verified"] is True
    assert card["goodSaleParams"] == [{"id": 34, "price": "600"}]
    assert card["group"]["title"] == "Обновлённое название группы"
    assert (await call(for_combination=False))["confirmation"]


@pytest.mark.asyncio
async def test_reconciliation_reads_after_identifying_its_attempt(upstream, sale_setting_storage, monkeypatch):
    card, _, put = upstream
    card["for_combination"] = 1
    original_pending = attempts.pending
    paused = ContextVar("pause_card_reservation_read", default=False)
    entered, finish = asyncio.Event(), asyncio.Event()

    async def pending(*args, **kwargs):
        if paused.get() and not entered.is_set():
            entered.set()
            await finish.wait()
        return await original_pending(*args, **kwargs)

    async def older_preview():
        paused.set(True)
        return await call(for_combination=False)

    monkeypatch.setattr(attempts, "pending", pending)
    task = asyncio.create_task(older_preview())
    try:
        await asyncio.wait_for(entered.wait(), 10)
        card["for_combination"] = 0
        preview = await call()
        put.mock(return_value=envelope({**card, "for_combination": 1}, 201))
        outcome = await call(confirm=True, confirmation=preview["confirmation"])
        assert outcome["status"] == "verification_unknown" and outcome["write_acknowledged"] is True
        finish.set()
        with pytest.raises(ToolError, match="не подтверждён"):
            await asyncio.wait_for(task, 10)
        with pytest.raises(ToolError, match="не подтверждён"):
            await call(tool="update_good", title="Изменение", scopes=(SCOPE_INVENTORY_WRITE,))
        assert put.call_count == 1
    finally:
        finish.set()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("boundary", ["reserved-read", "readback"])
async def test_card_snapshot_keeps_scalar_json_types(upstream, sale_setting_storage, boundary):
    card, read, put = upstream
    preview = await call()
    if boundary == "reserved-read":
        read.mock(side_effect=[envelope(card), envelope({**card, "is_active": True})])
        with pytest.raises(ToolError, match="Карточка изменилась"):
            await call(confirm=True, confirmation=preview["confirmation"])
        assert not put.called
    else:
        def body(request):
            card.update(json.loads(request.content))
            card["is_active"] = True
            return envelope(card, 201)

        put.mock(side_effect=body)
        outcome = await call(confirm=True, confirmation=preview["confirmation"])
        assert outcome["status"] == "verification_unknown"


@pytest.mark.asyncio
async def test_legacy_flat_receipt_cannot_override_contradictory_nested_card(upstream, sale_setting_storage):
    _, _, put = upstream
    put.mock(return_value=httpx.Response(201, json={"success": True, "data": {"id": 34, "good": [{"id": 35}]}}))
    await call(tool="update_good", title="Изменение", scopes=(SCOPE_INVENTORY_WRITE,))
    with pytest.raises(ToolError, match="не подтверждён"):
        await call()
    assert put.call_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("contradiction", [{"id": 35}, {"totalCount": 2}], ids=["id", "count"])
async def test_conflicting_receipt_evidence_keeps_both_writers_fenced(
    upstream, sale_setting_storage, legacy, contradiction,
):
    card, _, put = upstream

    def conflicting(request):
        card.update(json.loads(request.content))
        return httpx.Response(201, json={"success": True, "data": {"good": card, **contradiction}})

    put.mock(side_effect=conflicting)
    if legacy:
        await call(tool="update_good", title="Изменение", scopes=(SCOPE_INVENTORY_WRITE,))
    else:
        preview = await call()
        result = await call(confirm=True, confirmation=preview["confirmation"])
        assert result["status"] == "verification_unknown" and result["write_acknowledged"] is False
    with pytest.raises(ToolError, match="не подтверждён"):
        await call(for_combination=False)
    with pytest.raises(ToolError, match="не подтверждён"):
        await call(tool="update_good", title="Повтор", scopes=(SCOPE_INVENTORY_WRITE,))
    assert put.call_count == 1


@pytest.mark.asyncio
async def test_cancelled_verification_keeps_its_terminal_receipt(upstream, sale_setting_storage):
    card, read, put = upstream
    preview = await call()

    def cancelled(_):
        raise asyncio.CancelledError

    def acknowledge(request):
        card.update(json.loads(request.content))
        read.mock(side_effect=cancelled)
        return envelope(card, 201)

    put.mock(side_effect=acknowledge)
    with pytest.raises(asyncio.CancelledError):
        await call(confirm=True, confirmation=preview["confirmation"])
    read.mock(side_effect=lambda _: envelope(card))
    assert (await call(for_combination=False))["confirmation"]
    assert put.call_count == 1


@pytest.mark.asyncio
async def test_rejected_snapshot_is_not_cached_as_the_requested_card(upstream, sale_setting_storage):
    card, read, put = upstream
    preview = await call()

    def acknowledge(request):
        card.update(json.loads(request.content))
        read.mock(side_effect=[envelope({**card, "id": 35}), envelope(card)])
        return envelope(card, 201)

    put.mock(side_effect=acknowledge)
    result = await call(confirm=True, confirmation=preview["confirmation"])
    assert result["status"] == "verification_unknown"
    assert (await call(tool="get_good_by_id"))["data"]["good"] == card


@pytest.mark.asyncio
async def test_reconciler_uses_a_new_snapshot_after_releasing_the_attempt(
    upstream, sale_setting_storage, monkeypatch,
):
    card, read, put = upstream
    preview = await call()

    def acknowledge(request):
        card.update(json.loads(request.content))
        read.mock(return_value=httpx.Response(404))
        return envelope(card, 201)

    put.mock(side_effect=acknowledge)
    outcome = await call(confirm=True, confirmation=preview["confirmation"])
    assert outcome["status"] == "verification_unknown"
    read.mock(side_effect=lambda _: envelope(card))
    original_release = attempts.release
    delayed = ContextVar("delay_reconciler_release", default=False)
    entered, finish = asyncio.Event(), asyncio.Event()

    async def release(attempt):
        if delayed.get() and not entered.is_set():
            entered.set()
            await finish.wait()
        await original_release(attempt)

    async def older_reconciler():
        delayed.set(True)
        return await call()

    monkeypatch.setattr(attempts, "release", release)
    task = asyncio.create_task(older_reconciler())
    try:
        await asyncio.wait_for(entered.wait(), 10)
        restore = await call(for_combination=False)

        def restore_card(request):
            card.update(json.loads(request.content))
            return envelope(card, 201)

        put.mock(side_effect=restore_card)
        result = await call(for_combination=False, confirm=True, confirmation=restore["confirmation"])
        assert result["status"] == "updated"
        finish.set()
        next_preview = await asyncio.wait_for(task, 10)
        assert next_preview["status"] == "preview"
        assert next_preview["current_for_combination"] is False
        assert put.call_count == 2
    finally:
        finish.set()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["timeout", "cancellation", "malformed-put"])
async def test_unknown_flag_put_invalidates_cached_card(upstream, sale_setting_storage, failure):
    card, read, put = upstream
    assert (await call(tool="get_good_by_id"))["data"]["good"]["for_combination"] == 0
    preview = await call()
    dispatched = []

    def uncertain(request):
        payload = json.loads(request.content)
        dispatched.append(payload)
        card.update(payload)
        if failure == "cancellation":
            raise asyncio.CancelledError
        read.mock(side_effect=[httpx.Response(404), envelope(card)])
        if failure == "timeout":
            raise httpx.ReadTimeout("response lost")
        return httpx.Response(201, content=b"{")

    put.mock(side_effect=uncertain)
    if failure == "cancellation":
        with pytest.raises(asyncio.CancelledError):
            await call(confirm=True, confirmation=preview["confirmation"])
    else:
        result = await call(confirm=True, confirmation=preview["confirmation"])
        assert result["status"] == "verification_unknown"
    assert (await call(tool="get_good_by_id"))["data"]["good"]["for_combination"] == 1
    assert dispatched == [{"for_combination": 1}]


@pytest.mark.asyncio
async def test_two_legacy_writes_finish_without_inventory_read(upstream, sale_setting_storage):
    card, read, put = upstream
    for title in ("Первое имя", "Второе имя"):
        result = await call(tool="update_good", title=title, scopes=(SCOPE_INVENTORY_WRITE,))
        assert result["data"]["good"]["title"] == title
    assert card["for_combination"] == 0
    assert not read.called and put.call_count == 2


@pytest.mark.asyncio
async def test_expired_legacy_reservation_cannot_dispatch(upstream, sale_setting_storage, monkeypatch):
    _, read, put = upstream
    dispatch = attempts.mark_dispatched

    async def expire(attempt):
        async with sale_setting_storage.begin() as session:
            await session.execute(update(attempts.SaleSettingAttempt).where(
                attempts.SaleSettingAttempt.attempt_id == attempt.attempt_id,
            ).values(reserved_until=0))
        await dispatch(attempt)

    monkeypatch.setattr(attempts, "mark_dispatched", expire)
    with pytest.raises(ToolError, match="reservation expired"):
        await call(tool="update_good", title="Изменение", scopes=(SCOPE_INVENTORY_WRITE,))
    assert not read.called and not put.called
    monkeypatch.setattr(attempts, "mark_dispatched", dispatch)
    await call(tool="update_good", title="Изменение", scopes=(SCOPE_INVENTORY_WRITE,))
    assert put.call_count == 1


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_card_edit_serializes_both_writers_without_locking_sale_param(upstream, monkeypatch):
    url = os.environ.get("POSTGRES_TEST_DATABASE_URL", "")
    assert url.startswith("postgresql") and url.endswith("/vetmanager_test")
    engine = storage.create_database_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(storage, "get_session_factory", lambda: factory)
    entered, finish = asyncio.Event(), asyncio.Event()
    card, _, put = upstream

    async def hold(request):
        entered.set()
        await finish.wait()
        card.update(json.loads(request.content))
        return envelope(card, 201)

    put.mock(side_effect=hold)
    task = None
    reservation = None
    try:
        async with engine.begin() as connection:
            await connection.run_sync(storage.Base.metadata.create_all)
        preview = await call()
        task = asyncio.create_task(call(confirm=True, confirmation=preview["confirmation"]))
        await asyncio.wait_for(entered.wait(), 10)
        with pytest.raises(ToolError, match="не подтверждён"):
            await call(tool="update_good", title="Изменение", scopes=(SCOPE_INVENTORY_WRITE,))
        credentials = make_runtime_credentials(DOMAIN, "synthetic-key", scopes=SCOPES)
        with use_runtime_credentials(credentials):
            reservation = await attempts.claim({"row": {"id": 34, "price": "500"}}, {"price": "600"}, "price")
        finish.set()
        assert (await asyncio.wait_for(task, 10))["verified"] is True
        assert put.call_count == 1
    finally:
        finish.set()
        if task is not None:
            await asyncio.gather(task, return_exceptions=True)
        if reservation is not None:
            await attempts.release(reservation)
        await engine.dispose()
