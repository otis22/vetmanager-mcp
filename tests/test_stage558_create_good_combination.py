import asyncio
import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
import pytest_asyncio
import respx
from fastmcp.exceptions import ToolError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import agent_feedback_service
import cache_write_barrier
import pet_status_confirmation
import request_cache
import storage
import token_expiry_notice
from tools import good_combination
import vetmanager_client
from exceptions import AuthError, VetmanagerUpstreamUnavailable
from server import mcp
from storage_models import GoodCombinationAttempt
from tests.runtime_factories import make_client_with_resolved_runtime, patch_runtime_credentials
from token_scopes import REQUEST_NOT_MAPPED, required_scope_for_request
from tool_scope_security import visible_tools_for_scopes


TOOL = "create_good_combination"
DOMAIN = "stage558-test"
BASE = f"https://{DOMAIN}.vetmanager.cloud"
GOOD_TAG = "/rest/api/goodTag"
SCOPES = ("inventory.write", "inventory.read", "reference.read")
INPUT = {
    "title": "Синтетический набор",
    "type_id": 4,
    "goods": [{"good_id": 31, "quantity": 1.5}, {"good_id": 32, "quantity": 2}],
}
pytestmark = pytest.mark.asyncio


def envelope(key, value, *, count=None):
    data = {key: value}
    if count is not None:
        data["totalCount"] = count
    return {"success": True, "data": data}


def page(key, rows, *, count=None):
    return envelope(key, rows, count=len(rows) if count is None else count)


def clinic_page(clinic_id=3):
    return page("clinics", [{"id": clinic_id, "status": "ACTIVE"}])


def sale_option(good_id, *, clinic_id=3, sale_id=None):
    return {"id": sale_id or good_id + 100, "good_id": good_id, "clinic_id": clinic_id, "status": "active"}


def combination(*, sale_id=None):
    return {
        "id": 601, "title": INPUT["title"], "is_active": 1, "is_template": 0, "type_id": 4,
        "positions": [
            {
                "tag_id": 601, "quantity": str(item["quantity"]),
                "good": {"id": item["good_id"]},
                "sale_param_id": option["id"], "good_sale_param": option,
            }
            for item in INPUT["goods"]
            for option in [sale_option(item["good_id"], sale_id=sale_id)]
        ],
    }


@contextmanager
def credentials(domain=DOMAIN, **kwargs):
    headers, runtime = patch_runtime_credentials(domain, "synthetic-stage558", scopes=kwargs.pop("scopes", SCOPES), **kwargs)
    with headers, runtime:
        yield


@pytest_asyncio.fixture(autouse=True)
async def attempt_storage(tmp_path, monkeypatch, sqlite_session_factory_builder):
    factory = await sqlite_session_factory_builder(tmp_path / "combinations.db")
    monkeypatch.setattr(storage, "get_session_factory", lambda: factory)
    monkeypatch.setattr(agent_feedback_service, "get_session_factory", lambda: factory)
    monkeypatch.setattr(token_expiry_notice, "get_session_factory", lambda: factory)
    monkeypatch.setenv("WEB_SESSION_SECRET", "synthetic-stage558-session")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("MCP_WORKER_SLOTS", raising=False)
    return factory


@pytest.fixture
def upstream():
    with respx.mock(assert_all_called=False) as http:
        http.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").respond(200, json={"data": {"url": BASE}})
        clinics = http.get(f"{BASE}/rest/api/clinics").respond(200, json=clinic_page())
        http.get(f"{BASE}/rest/api/ComboManualName").respond(200, json=page(
            "comboManualName", [{"id": 11, "name": "combination_type"}],
        ))
        http.get(f"{BASE}/rest/api/ComboManualItem").respond(200, json=page(
            "comboManualItem", [{"id": 9, "value": "4", "combo_manual_id": 11, "is_active": 1}],
        ))
        for good_id in (31, 32):
            http.get(f"{BASE}/rest/api/good/{good_id}").respond(200, json=envelope(
                "good", {"id": good_id, "is_active": 1, "is_for_sale": 1},
            ))

        def sale_response(request):
            filters = json.loads(request.url.params["filter"])
            values = {item["property"]: int(item["value"]) for item in filters if item["property"] != "status"}
            return httpx.Response(200, json=page("goodSaleParam", [sale_option(**values)]))

        sale = http.get(f"{BASE}/rest/api/goodSaleParam").mock(side_effect=sale_response)
        post = http.post(f"{BASE}{GOOD_TAG}").respond(201, json=envelope("goodTag", {"id": 601}, count=1))

        def tag_response(request):
            filters = json.loads(request.url.params["filter"])
            assert request.url.params["clinic_id"] == "3"
            if filters[0]["property"] == "title":
                assert filters[0]["value"] == INPUT["title"]
                return httpx.Response(200, json=page("goodTag", []))
            assert filters[0]["property"] == "id"
            assert int(filters[0]["value"]) == 601
            return httpx.Response(200, json=page("goodTag", [combination()]))

        tags = http.get(f"{BASE}{GOOD_TAG}").mock(side_effect=tag_response)
        calculation = {"success": True, "data": {
            "good": {"id": "-601", "tag_id": 601, "qty": "1", "price": "72.50", "amount": "72.50"},
            "action_is_possible": 1, "allowed_quantity": 0,
        }}
        price = http.get(f"{BASE}/rest/api/good/checkProductData").respond(200, json=calculation)
        yield SimpleNamespace(http=http, clinics=clinics, sale=sale, post=post, tags=tags, price=price, calculation=calculation)


async def preview(**kwargs):
    return (await mcp.call_tool(TOOL, {**INPUT, **kwargs})).structured_content


async def confirm(proposed, **kwargs):
    return (await mcp.call_tool(TOOL, {
        **INPUT, "confirm": True, "confirmation": proposed["confirmation"],
        "preview_clinic_id": proposed["clinic_id"], **kwargs,
    })).structured_content


@pytest.mark.parametrize("auth_mode", ("domain_api_key", "user_token"))
async def test_one_fresh_clinic_check_before_the_entire_post_and_recheck_after(upstream, auth_mode):
    with credentials(auth_mode=auth_mode):
        goods = json.dumps(INPUT["goods"]) if auth_mode == "user_token" else INPUT["goods"]
        proposed = await preview(goods=goods)
        assert proposed["clinic_id"] == 3
        assert [row["sale_param_id"] for row in proposed["goods"]] == [131, 132]
        assert not upstream.post.called
        result = await confirm(proposed)
        with pytest.raises(ToolError):
            await confirm(proposed)

    assert upstream.clinics.call_count == 2
    for call in upstream.clinics.calls:
        assert dict(call.request.url.params) == {"limit": "2", "offset": "0"}
    assert upstream.post.call_count == 1
    assert json.loads(upstream.post.calls.last.request.content) == {
        **INPUT, "is_template": 0, "department_id": 0, "forAllClinics": 1,
    }
    requests = [call.request for call in upstream.http.calls]
    write = next(index for index, request in enumerate(requests) if request.method == "POST")
    assert requests[write - 1].url.path == "/rest/api/clinics"
    assert requests[write + 1].url.path == GOOD_TAG
    assert requests[write + 2].url.path == "/rest/api/good/checkProductData"
    assert result["tag_id"] == 601
    assert result["creation_status"] == "created"
    assert result["verification"]["status"] == "verified"
    assert result["verification"]["calculation"]["good"]["amount"] == "72.50"


async def test_fresh_multiple_clinics_invalidate_warm_preview_without_post(upstream, attempt_storage):
    with credentials(auth_mode="user_token"):
        proposed = await preview()
        upstream.clinics.respond(200, json=page("clinics", [
            {"id": 3, "status": "ACTIVE"}, {"id": 7, "status": "INACTIVE"},
        ]))
        with pytest.raises(ToolError):
            await confirm(proposed)
        with pytest.raises(ToolError):
            await preview()
    assert upstream.clinics.call_count == 3
    assert not upstream.post.called


async def test_invalid_fresh_clinic_responses_cannot_authorize_post(upstream, attempt_storage):
    malformed = [
        (200, page("clinics", [])),
        (200, page("clinics", [{"id": 3, "status": "INACTIVE"}])),
        (200, page("clinics", [{"id": 3, "status": "ACTIVE"}], count=True)),
        (200, page("clinics", [{"id": 3, "status": "ACTIVE"}], count="1")),
        (200, page("clinics", [{"id": 3, "status": "ACTIVE"}], count=2)),
        (200, page("clinics", [{"id": 3, "status": "ACTIVE"}, {"id": 4, "status": "ACTIVE"}], count=1)),
        (200, page("clinics", [{"id": True, "status": "ACTIVE"}])),
        (200, {"success": True, "data": {"clinics": [{"id": 3, "status": "ACTIVE"}]}}),
        (200, {"success": False, "data": clinic_page()["data"]}),
        (206, clinic_page()),
        (302, clinic_page()),
        (502, {"success": False}),
        (200, clinic_page(4)),
    ]
    with credentials():
        for status, response in malformed:
            upstream.clinics.respond(200, json=clinic_page())
            proposed = await preview()
            before = upstream.clinics.call_count
            upstream.clinics.respond(status, json=response)
            with pytest.raises(ToolError):
                await confirm(proposed)
            assert upstream.clinics.call_count == before + 1
            if status in (206, 302):
                with pytest.raises(ToolError):
                    await preview()
                assert upstream.clinics.call_count == before + 2
    assert not upstream.post.called


async def test_preview_cache_expires_one_hour_after_write_and_skips_regular_cache(upstream, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(request_cache, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    with credentials():
        await preview()
        clock[0] += 3599
        await preview()
        assert upstream.clinics.call_count == 1
        client = make_client_with_resolved_runtime(DOMAIN, "synthetic-stage558", scopes=SCOPES)
        await client.get("/rest/api/clinics", params={"limit": 2, "offset": 0})
        assert upstream.clinics.call_count == 2
        clock[0] += 1
        upstream.clinics.respond(502, json={"success": False})
        with pytest.raises(ToolError):
            await preview()
    assert upstream.clinics.call_count == 3
    assert not upstream.post.called


async def test_preview_cache_isolates_cabinets_and_connections(upstream):
    other = "stage558-other"
    other_base = f"https://{other}.vetmanager.cloud"
    upstream.http.get(f"https://billing-api.vetmanager.cloud/host/{other}").respond(200, json={"data": {"url": other_base}})
    other_clinics = upstream.http.get(f"{other_base}/rest/api/clinics").respond(200, json=page("clinics", []))
    with credentials():
        await preview()
    upstream.clinics.respond(200, json=page("clinics", []))
    with credentials(connection_id=22), pytest.raises(ToolError):
        await preview()
    with credentials(other), pytest.raises(ToolError):
        await preview()
    with credentials():
        await preview()
    assert upstream.clinics.call_count == 2
    assert other_clinics.call_count == 1
    assert not upstream.post.called


async def test_confirmation_is_bound_to_connection_initiator_and_current_options(upstream, attempt_storage):
    from_context = [("connection_id", 22), ("bearer_token_id", 99)]
    for key, value in from_context:
        with credentials():
            proposed = await preview()
        with credentials(**{key: value}), pytest.raises(ToolError):
            await confirm(proposed)
    with credentials():
        proposed = await preview()

        def changed_sale(request):
            filters = json.loads(request.url.params["filter"])
            good_id = int(next(item["value"] for item in filters if item["property"] == "good_id"))
            return httpx.Response(200, json=page("goodSaleParam", [
                sale_option(good_id, sale_id=999 if good_id == 31 else None),
            ]))

        upstream.sale.mock(side_effect=changed_sale)
        with pytest.raises(ToolError, match="Confirmation expired, reused or changed"):
            await confirm(proposed)
        assert not upstream.post.called
        refreshed = await preview()
        assert refreshed["goods"][0]["sale_param_id"] == 999
        assert refreshed["goods"][1]["sale_param_id"] == 132
        record = combination()
        record["positions"][0]["sale_param_id"] = 999
        record["positions"][0]["good_sale_param"] = sale_option(31, sale_id=999)

        def refreshed_tag(request):
            filters = json.loads(request.url.params["filter"])
            rows = [record] if filters[0]["property"] == "id" else []
            return httpx.Response(200, json=page("goodTag", rows))

        upstream.tags.mock(side_effect=refreshed_tag)
        assert (await confirm(refreshed))["verification"]["status"] == "verified"
    assert upstream.post.call_count == 1


async def test_boolean_card_flags_do_not_authorize_creation(upstream):
    with credentials():
        proposed = await preview()
        upstream.http.get(f"{BASE}/rest/api/good/31").respond(200, json=envelope(
            "good", {"id": 31, "is_active": True, "is_for_sale": True},
        ))
        with pytest.raises(ToolError, match="должна действовать"):
            await confirm(proposed)
    assert not upstream.post.called


async def test_ambiguous_post_receipts_only_reconcile_by_name(upstream):
    for index, (status, post_id, count) in enumerate((
        (302, 601, 1),
        (201, 601, 0),
        (201, 601, 2),
        (201, 601, True),
        (201, "9" * 5000, 1),
        (201, 2**31, 1),
    )):
        title = f"{INPUT['title']} {index}"
        post_before = upstream.post.call_count
        read_before = upstream.tags.call_count
        upstream.post.respond(status, json=envelope("goodTag", {"id": post_id}, count=count))
        upstream.tags.respond(200, json=page("goodTag", []))
        with credentials():
            result = await confirm(await preview(title=title), title=title)
            assert result["creation_status"] == "unknown"
            assert result["tag_id"] is None
            assert upstream.post.call_count == post_before + 1
            assert upstream.tags.call_count == read_before + 2
            assert all(
                json.loads(call.request.url.params["filter"])[0]["property"] == "title"
                for call in list(upstream.tags.calls)[-2:]
            )
            again = await confirm(await preview(title=title), title=title)
            assert again["creation_status"] == "unknown"
            assert upstream.post.call_count == post_before + 1


async def test_timeout_unknown_never_resends_and_can_reconcile_by_exact_name(upstream, monkeypatch):
    monkeypatch.setattr(vetmanager_client, "MAX_RETRIES_WRITE", 1)
    upstream.post.mock(side_effect=httpx.ReadTimeout("synthetic timeout"))
    with credentials():
        result = await confirm(await preview())
        assert result["creation_status"] == "unknown"
    with credentials(connection_id=22):
        again = await confirm(await preview())
        assert again["creation_status"] == "unknown"
        upstream.tags.respond(200, json=page("goodTag", [combination()]))
        reconciled = await confirm(await preview())
        assert reconciled["creation_status"] == "reconciled"
        assert reconciled["tag_id"] == 601
    assert upstream.post.call_count == 1


async def test_conflict_reconciles_using_fresh_exact_read_with_no_repeat(upstream, attempt_storage):
    upstream.post.respond(409, json={"success": False})
    upstream.tags.mock(side_effect=[
        httpx.Response(200, json=page("goodTag", [])),
        httpx.Response(200, json=page("goodTag", [combination()])),
    ])
    with credentials():
        result = await confirm(await preview())
    assert result["creation_status"] == "reconciled"
    assert result["tag_id"] == 601
    assert upstream.post.call_count == 1
    assert upstream.tags.call_count == 2


async def test_matching_response_sale_ids_still_must_match_preview(upstream, attempt_storage):
    upstream.tags.mock(side_effect=[
        httpx.Response(200, json=page("goodTag", [])),
        httpx.Response(200, json=page("goodTag", [combination(sale_id=999)])),
    ])
    with credentials():
        result = await confirm(await preview())
    assert result["tag_id"] == 601
    assert result["creation_status"] == "created"
    assert result["verification"]["status"] == "check_failed"
    assert not upstream.price.called


async def test_fresh_server_calculation_refusal_preserves_original_id(upstream, attempt_storage):
    with credentials():
        client = make_client_with_resolved_runtime(DOMAIN, "synthetic-stage558", scopes=SCOPES)
        await client.get("/rest/api/good/checkProductData", params={"good_id": "-601", "tag_id": 601, "qty": 1.0, "clinic_id": 3})
        upstream.calculation["data"]["action_is_possible"] = 0
        upstream.price.respond(200, json=upstream.calculation)
        result = await confirm(await preview())
    assert result["tag_id"] == 601
    assert result["verification"]["status"] == "not_available"
    assert upstream.price.call_count == 2


async def test_scopes_apply_to_catalogue_tool_and_exact_rest_post(upstream):
    catalog = await mcp.list_tools()
    assert TOOL in {tool.name for tool in visible_tools_for_scopes(catalog, SCOPES)}
    for excluded in SCOPES:
        scopes = tuple(scope for scope in SCOPES if scope != excluded)
        assert TOOL not in {tool.name for tool in visible_tools_for_scopes(catalog, scopes)}
        with credentials(scopes=scopes), pytest.raises(ToolError):
            await preview()
    assert required_scope_for_request("POST", GOOD_TAG) == "inventory.write"
    assert required_scope_for_request("POST", f"{GOOD_TAG}/601") == REQUEST_NOT_MAPPED
    assert required_scope_for_request("PUT", f"{GOOD_TAG}/601") == REQUEST_NOT_MAPPED
    client = make_client_with_resolved_runtime(DOMAIN, "synthetic-stage558", scopes=("inventory.read",))
    with pytest.raises(AuthError):
        await client.post(GOOD_TAG, retry=False)
    assert not upstream.post.called
    assert not upstream.clinics.called


async def test_two_confirmations_cannot_send_the_same_name_concurrently(upstream):
    entered = asyncio.Event()
    release = asyncio.Event()
    written = False

    async def delayed_post(_request):
        nonlocal written
        entered.set()
        await release.wait()
        written = True
        return httpx.Response(201, json=envelope("goodTag", {"id": 601}, count=1))

    def read_tag(_request):
        return httpx.Response(200, json=page("goodTag", [combination()] if written else []))

    upstream.post.mock(side_effect=delayed_post)
    upstream.tags.mock(side_effect=read_tag)
    with credentials():
        proposed = await preview()
        second_confirmation = await preview()
        first = asyncio.create_task(confirm(proposed))
        try:
            await asyncio.wait_for(entered.wait(), timeout=5)
            with pytest.raises(ToolError):
                await confirm(proposed)
            with credentials(connection_id=22):
                assert (await confirm(await preview()))["creation_status"] == "unknown"
            assert (await confirm(second_confirmation))["creation_status"] == "unknown"
        finally:
            release.set()
            result = await first
        assert result["creation_status"] == "created"
        latest = await confirm(await preview())
    assert latest["creation_status"] == "existing"
    assert latest["tag_id"] == 601
    assert upstream.post.call_count == 1


async def test_interruption_before_clinic_confirmation_rolls_back_unsent_claim(upstream):
    checking = asyncio.Event()

    async def delayed_clinics(_request):
        checking.set()
        await asyncio.Event().wait()

    with credentials():
        proposed = await preview()
        upstream.clinics.mock(side_effect=delayed_clinics)
        first = asyncio.create_task(confirm(proposed))
        await asyncio.wait_for(checking.wait(), timeout=5)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert not upstream.post.called
        upstream.clinics.respond(200, json=clinic_page())
        assert (await confirm(await preview()))["creation_status"] == "created"
    assert upstream.post.call_count == 1


async def test_interruption_during_post_keeps_the_attempt_after_reconnect(upstream):
    sending = asyncio.Event()
    dispatched = 0

    async def delayed_post(_request):
        nonlocal dispatched
        dispatched += 1
        sending.set()
        await asyncio.Event().wait()

    upstream.post.mock(side_effect=delayed_post)
    with credentials():
        first = asyncio.create_task(confirm(await preview()))
        await asyncio.wait_for(sending.wait(), timeout=5)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
    with credentials(connection_id=22):
        assert (await confirm(await preview()))["creation_status"] == "unknown"
    assert dispatched == 1


async def test_invoice_picker_rereads_a_previously_empty_search(upstream):
    picker = upstream.http.get(f"{BASE}/rest/api/good/productsDataForInvoice").respond(200, json=page("good", []))
    args = {"query": INPUT["title"], "clinic_id": 3}
    with credentials():
        before = (await mcp.call_tool("search_invoice_goods", args)).structured_content
        assert before["data"]["items"] == []
        assert (await confirm(await preview()))["creation_status"] == "created"
        picker.respond(200, json=page("good", [{"id": "-601", "tag_id": 601, "name": INPUT["title"], "good_group": "GoodsSets"}]))
        upstream.tags.respond(200, json=page("goodTag", [combination()]))
        after = (await mcp.call_tool("search_invoice_goods", args)).structured_content
    assert after["data"]["items"][0]["combination_tag_id"] == 601
    assert picker.call_count == 2


async def test_goodtag_write_refreshes_another_workers_invoice_picker_cache(upstream, attempt_storage, monkeypatch):
    monkeypatch.setenv("MCP_WORKER_SLOTS", "3")
    monkeypatch.setattr(cache_write_barrier, "get_session_factory", lambda: attempt_storage)
    picker_path = "/rest/api/good/productsDataForInvoice"
    picker = upstream.http.get(f"{BASE}{picker_path}").respond(200, json=page("good", []))
    reader = make_client_with_resolved_runtime(DOMAIN, "synthetic-stage558", scopes=SCOPES)
    writer = make_client_with_resolved_runtime(DOMAIN, "synthetic-stage558", scopes=SCOPES)
    await reader.get(picker_path)
    await reader.get(picker_path)
    assert picker.call_count == 1
    with monkeypatch.context() as write_worker:
        write_worker.setattr(vetmanager_client, "REQUEST_CACHE", request_cache.InMemoryTaggedCache())
        await writer.post(GOOD_TAG, retry=False)
    picker.respond(200, json=page("good", [{"id": "-601", "tag_id": 601}]))
    assert (await reader.get(picker_path))["data"]["good"] == [{"id": "-601", "tag_id": 601}]
    assert picker.call_count == 2


async def test_duplicate_goods_and_ambiguous_sale_options_do_not_issue_preview(upstream):
    with credentials():
        with pytest.raises(ToolError):
            await preview(goods=[{"good_id": 31, "quantity": 1}, {"good_id": 31, "quantity": 2}])
        upstream.sale.respond(200, json=page("goodSaleParam", [sale_option(31), sale_option(31, sale_id=999)]))
        with pytest.raises(ToolError):
            await preview()
    assert not upstream.post.called


async def test_cancelled_verification_preserves_post_id_against_another_exact_match(upstream):
    verifying = asyncio.Event()
    cancelled = False

    async def tag_response(request):
        filters = json.loads(request.url.params["filter"])
        if filters[0]["property"] == "id":
            verifying.set()
            await asyncio.Event().wait()
        record = combination()
        record["id"] = 602
        for row in record["positions"]:
            row["tag_id"] = 602
        return httpx.Response(200, json=page("goodTag", [record] if cancelled else []))

    upstream.tags.mock(side_effect=tag_response)
    with credentials():
        first = asyncio.create_task(confirm(await preview()))
        await asyncio.wait_for(verifying.wait(), timeout=5)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        cancelled = True
        result = await confirm(await preview())
    assert result["creation_status"] == "created"
    assert result["tag_id"] == 601
    assert result["verification"]["status"] == "conflict"
    assert upstream.post.call_count == 1


async def test_reconciliation_of_different_confirmation_does_not_claim_creation(upstream):
    upstream.tags.mock(side_effect=[
        httpx.Response(200, json=page("goodTag", [])),
        httpx.Response(200, json=page("goodTag", [combination(sale_id=999)])),
        httpx.Response(200, json=page("goodTag", [combination()])),
    ])
    with credentials():
        first = await confirm(await preview())
        assert first["creation_status"] == "created"
        assert first["verification"]["status"] == "check_failed"
        different_goods = [{"good_id": 31, "quantity": 2.5}, {"good_id": 32, "quantity": 3}]
        second = await confirm(await preview(goods=different_goods), goods=different_goods)
    assert second["creation_status"] == "unknown"
    assert second["verification"]["status"] == "conflict"
    assert second["tag_id"] is None
    assert upstream.post.call_count == 1


async def test_started_local_picker_cannot_recache_empty_result_after_goodtag_write(upstream):
    before_write = asyncio.Event()
    release = asyncio.Event()
    product = {"id": "-601", "tag_id": 601}

    async def read_picker(_request):
        if release.is_set():
            return httpx.Response(200, json=page("good", [product]))
        before_write.set()
        await release.wait()
        return httpx.Response(200, json=page("good", []))

    picker_path = "/rest/api/good/productsDataForInvoice"
    picker = upstream.http.get(f"{BASE}{picker_path}").mock(side_effect=read_picker)
    reader = make_client_with_resolved_runtime(DOMAIN, "synthetic-stage558", scopes=SCOPES)
    writer = make_client_with_resolved_runtime(DOMAIN, "synthetic-stage558", scopes=SCOPES)
    old_read = asyncio.create_task(reader.get(picker_path))
    try:
        await asyncio.wait_for(before_write.wait(), timeout=5)
        await writer.post(GOOD_TAG, retry=False)
    finally:
        release.set()
        assert (await old_read)["data"]["good"] == []
    assert (await reader.get(picker_path))["data"]["good"] == [product]
    assert picker.call_count == 2


async def test_started_goodtag_read_cannot_recache_stale_metadata_after_write(upstream):
    before_write = asyncio.Event()
    release = asyncio.Event()

    async def read_tag(_request):
        if release.is_set():
            return httpx.Response(200, json=page("goodTag", [combination()]))
        before_write.set()
        await release.wait()
        return httpx.Response(200, json=page("goodTag", []))

    upstream.tags.mock(side_effect=read_tag)
    reader = make_client_with_resolved_runtime(DOMAIN, "synthetic-stage558", scopes=SCOPES)
    writer = make_client_with_resolved_runtime(DOMAIN, "synthetic-stage558", scopes=SCOPES)
    old_read = asyncio.create_task(reader.get(GOOD_TAG))
    try:
        await asyncio.wait_for(before_write.wait(), timeout=5)
        await writer.post(GOOD_TAG, retry=False)
    finally:
        release.set()
        assert (await old_read)["data"]["goodTag"] == []
    assert (await reader.get(GOOD_TAG))["data"]["goodTag"] == [combination()]
    assert upstream.tags.call_count == 2


async def test_unknown_attempt_survives_web_session_secret_rotation(upstream, monkeypatch):
    upstream.post.mock(side_effect=httpx.ReadTimeout("synthetic timeout"))
    with credentials():
        assert (await confirm(await preview()))["creation_status"] == "unknown"
        monkeypatch.setenv("WEB_SESSION_SECRET", "rotated-synthetic-session")
        assert (await confirm(await preview()))["creation_status"] == "unknown"
    assert upstream.post.call_count == 1


async def test_known_post_id_is_returned_if_storage_temporarily_cannot_record_it(upstream, monkeypatch):
    monkeypatch.setattr("tools.good_combination._record_outcome", AsyncMock(return_value=False))
    with credentials():
        result = await confirm(await preview())
    assert result["creation_status"] == "created"
    assert result["tag_id"] == 601
    assert result["verification"]["status"] == "check_failed"
    assert upstream.tags.call_count == 1
    assert not upstream.price.called


async def test_cancellation_and_successful_reconciliation_refresh_the_picker(upstream):
    entered = asyncio.Event()
    picker_path = "/rest/api/good/productsDataForInvoice"
    picker = upstream.http.get(f"{BASE}{picker_path}").respond(200, json=page("good", []))

    async def delayed_post(_request):
        entered.set()
        await asyncio.Event().wait()

    upstream.post.mock(side_effect=delayed_post)
    client = make_client_with_resolved_runtime(DOMAIN, "synthetic-stage558", scopes=SCOPES)
    await client.get(picker_path)
    with credentials():
        first = asyncio.create_task(confirm(await preview()))
        await asyncio.wait_for(entered.wait(), timeout=5)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        await client.get(picker_path)
        assert picker.call_count == 2
        upstream.tags.respond(200, json=page("goodTag", [combination()]))
        result = await confirm(await preview())
    assert result["creation_status"] == "reconciled"
    picker.respond(200, json=page("good", [{"id": "-601", "tag_id": 601}]))
    assert (await client.get(picker_path))["data"]["good"] == [{"id": "-601", "tag_id": 601}]
    assert picker.call_count == 3


async def test_proven_predispatch_failure_allows_a_new_confirmation(upstream, monkeypatch):
    original = vetmanager_client.VetmanagerClient._request

    async def stop_before_sending(client, method, path, **kwargs):
        if method == "POST":
            raise VetmanagerUpstreamUnavailable("synthetic failure before sending")
        return await original(client, method, path, **kwargs)

    with credentials():
        proposed = await preview()
        with monkeypatch.context() as failed_transport:
            failed_transport.setattr(vetmanager_client.VetmanagerClient, "_request", stop_before_sending)
            with pytest.raises(ToolError):
                await confirm(proposed)
        assert not upstream.post.called
        assert (await confirm(await preview()))["creation_status"] == "created"
    assert upstream.post.call_count == 1


async def test_pool_timeout_releases_attempt_and_shared_barrier(upstream, attempt_storage, monkeypatch):
    monkeypatch.setenv("MCP_WORKER_SLOTS", "3")
    monkeypatch.setattr(pet_status_confirmation, "_redis", lambda: None)
    monkeypatch.setattr(cache_write_barrier, "get_session_factory", lambda: attempt_storage)
    upstream.post.mock(side_effect=httpx.PoolTimeout("synthetic pool timeout"))
    barrier = cache_write_barrier.tag_hash(domain=DOMAIN, entity="goodtag")
    with credentials():
        with pytest.raises(ToolError):
            await confirm(await preview())
        assert await cache_write_barrier.read_generation(barrier) is not None
        upstream.post.respond(201, json=envelope("goodTag", {"id": 601}, count=1))
        assert (await confirm(await preview()))["creation_status"] == "created"
    assert upstream.post.call_count == 2


async def test_cancelled_shared_cache_finish_preserves_the_received_post_id(upstream, attempt_storage, monkeypatch):
    finishing = asyncio.Event()
    cancelled = False
    monkeypatch.setenv("MCP_WORKER_SLOTS", "3")
    monkeypatch.setattr(pet_status_confirmation, "_redis", lambda: None)
    monkeypatch.setattr(cache_write_barrier, "get_session_factory", lambda: attempt_storage)

    async def delayed_finish(_tag):
        finishing.set()
        await asyncio.Event().wait()

    def tag_response(_request):
        record = combination()
        record["id"] = 602
        for row in record["positions"]:
            row["tag_id"] = 602
        return httpx.Response(200, json=page("goodTag", [record] if cancelled else []))

    monkeypatch.setattr(vetmanager_client.VetmanagerClient, "_finish_cache_write_barrier", staticmethod(delayed_finish))
    upstream.tags.mock(side_effect=tag_response)
    with credentials():
        first = asyncio.create_task(confirm(await preview()))
        await asyncio.wait_for(finishing.wait(), timeout=5)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        cancelled = True
        result = await confirm(await preview())
    assert result["creation_status"] == "created"
    assert result["tag_id"] == 601
    assert result["verification"]["status"] == "conflict"
    assert upstream.post.call_count == 1


async def test_fresh_goodtag_reads_do_not_use_a_second_storage_connection(upstream, attempt_storage, monkeypatch):
    monkeypatch.setenv("MCP_WORKER_SLOTS", "3")
    monkeypatch.setattr(pet_status_confirmation, "_redis", lambda: None)
    monkeypatch.setattr(cache_write_barrier, "get_session_factory", lambda: attempt_storage)
    original = cache_write_barrier.read_generation
    goodtag_reads = 0
    goodtag = cache_write_barrier.tag_hash(domain=DOMAIN, entity="goodtag")

    async def count_read(tag):
        nonlocal goodtag_reads
        if tag == goodtag:
            goodtag_reads += 1
        return await original(tag)

    monkeypatch.setattr(cache_write_barrier, "read_generation", count_read)
    with credentials():
        assert (await confirm(await preview()))["creation_status"] == "created"
    assert goodtag_reads == 0


async def test_reconciliation_of_saved_id_completes_the_fresh_calculation(upstream):
    upstream.tags.mock(side_effect=[
        httpx.Response(200, json=page("goodTag", [])),
        httpx.Response(200, json=page("goodTag", [combination(sale_id=999)])),
        httpx.Response(200, json=page("goodTag", [combination()])),
        httpx.Response(200, json=page("goodTag", [combination()])),
    ])
    with credentials():
        first = await confirm(await preview())
        assert first["verification"]["status"] == "check_failed"
        second = await confirm(await preview())
        assert second["tag_id"] == first["tag_id"] == 601
        assert second["verification"]["status"] == "verified"
        third = await confirm(await preview())
    assert third["creation_status"] == "existing"
    assert upstream.post.call_count == 1
    assert upstream.price.call_count == 1


async def test_other_connection_cannot_obtain_known_post_id_from_a_denied_read(upstream):
    upstream.tags.mock(side_effect=[
        httpx.Response(200, json=page("goodTag", [])),
        httpx.Response(200, json=page("goodTag", [combination(sale_id=999)])),
        httpx.Response(403, json={"success": False}),
        httpx.Response(403, json={"success": False}),
    ])
    with credentials():
        first = await confirm(await preview())
    assert first["tag_id"] == 601
    with credentials(connection_id=22, bearer_token_id=92):
        second = await confirm(await preview())
    assert second["creation_status"] == "unknown"
    assert second["tag_id"] is None
    with credentials():
        original_owner = await confirm(await preview())
    assert (original_owner["creation_status"], original_owner["tag_id"], original_owner["verification"]["status"]) == (
        "created", 601, "check_failed",
    )
    assert not upstream.price.called
    assert upstream.post.call_count == 1


async def test_cancellation_cannot_interrupt_persistence_of_a_received_id(upstream, monkeypatch):
    persistence_started = asyncio.Event()
    release = asyncio.Event()
    cancelled = False
    original = good_combination._record_outcome

    async def delayed_update(attempt, *, confirmed, tag_id=None):
        if tag_id is not None and not confirmed:
            persistence_started.set()
            await release.wait()
        return await original(attempt, confirmed=confirmed, tag_id=tag_id)

    def tag_response(_request):
        record = combination()
        record["id"] = 602
        for row in record["positions"]:
            row["tag_id"] = 602
        return httpx.Response(200, json=page("goodTag", [record] if cancelled else []))

    monkeypatch.setattr(good_combination, "_record_outcome", delayed_update)
    upstream.tags.mock(side_effect=tag_response)
    with credentials():
        first = asyncio.create_task(confirm(await preview()))
        await asyncio.wait_for(persistence_started.wait(), timeout=5)
        first.cancel()
        await asyncio.sleep(0)
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await first
        cancelled = True
        result = await confirm(await preview())
    assert result["creation_status"] == "created"
    assert result["tag_id"] == 601
    assert result["verification"]["status"] == "conflict"


async def test_post_id_survives_storage_connection_oserror(upstream, attempt_storage, monkeypatch):
    calls = 0

    def get_factory():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("synthetic database connection failure")
        return attempt_storage

    monkeypatch.setattr(storage, "get_session_factory", get_factory)
    with credentials():
        result = await confirm(await preview())
    assert result["creation_status"] == "created"
    assert result["tag_id"] == 601
    assert result["verification"]["status"] == "check_failed"
    assert upstream.tags.call_count == 1


async def test_reconciled_result_invalidates_a_picker_cached_by_another_worker(upstream, attempt_storage, monkeypatch):
    monkeypatch.setenv("MCP_WORKER_SLOTS", "3")
    monkeypatch.setattr(pet_status_confirmation, "_redis", lambda: None)
    monkeypatch.setattr(cache_write_barrier, "get_session_factory", lambda: attempt_storage)
    upstream.post.respond(200, json=envelope("goodTag", {}, count=1))
    picker_path = "/rest/api/good/productsDataForInvoice"
    picker = upstream.http.get(f"{BASE}{picker_path}").respond(200, json=page("good", []))
    worker_cache = request_cache.InMemoryTaggedCache()
    reader = make_client_with_resolved_runtime(DOMAIN, "synthetic-stage558", scopes=SCOPES)
    with credentials():
        assert (await confirm(await preview()))["creation_status"] == "unknown"
        with monkeypatch.context() as reader_worker:
            reader_worker.setattr(vetmanager_client, "REQUEST_CACHE", worker_cache)
            await reader.get(picker_path)
        upstream.tags.respond(200, json=page("goodTag", [combination()]))
        assert (await confirm(await preview()))["creation_status"] == "reconciled"
    product = {"id": "-601", "tag_id": 601}
    picker.respond(200, json=page("good", [product]))
    with monkeypatch.context() as reader_worker:
        reader_worker.setattr(vetmanager_client, "REQUEST_CACHE", worker_cache)
        assert (await reader.get(picker_path))["data"]["good"] == [product]
    assert picker.call_count == 2


async def test_failed_shared_invalidation_leaves_original_id_available_for_read_only_retry(
    upstream, attempt_storage, monkeypatch,
):
    monkeypatch.setenv("MCP_WORKER_SLOTS", "3")
    monkeypatch.setattr(pet_status_confirmation, "_redis", lambda: None)
    monkeypatch.setattr(cache_write_barrier, "get_session_factory", lambda: attempt_storage)
    upstream.price.respond(200, json={"success": False})
    with credentials():
        first = await confirm(await preview())
        assert (first["creation_status"], first["tag_id"], first["verification"]["status"]) == (
            "created", 601, "check_failed",
        )
        upstream.tags.respond(200, json=page("goodTag", [combination()]))
        upstream.price.respond(200, json=upstream.calculation)
        with monkeypatch.context() as unavailable:
            unavailable.setattr(cache_write_barrier, "invalidate", AsyncMock(side_effect=OSError))
            second = await confirm(await preview())
        assert (second["creation_status"], second["tag_id"], second["verification"]["status"]) == (
            "created", 601, "check_failed",
        )
        third = await confirm(await preview())
    assert (third["creation_status"], third["tag_id"], third["verification"]["status"]) == (
        "created", 601, "verified",
    )
    assert upstream.post.call_count == 1


async def test_calculation_failure_stays_recoverable_without_another_post(upstream):
    upstream.price.mock(side_effect=[
        httpx.Response(406, json={"success": False}),
        httpx.Response(200, json=upstream.calculation),
    ])
    upstream.tags.mock(side_effect=[
        httpx.Response(200, json=page("goodTag", [])),
        httpx.Response(200, json=page("goodTag", [combination()])),
        httpx.Response(200, json=page("goodTag", [combination()])),
    ])
    with credentials():
        first = await confirm(await preview())
        second = await confirm(await preview())
    assert first["creation_status"] == second["creation_status"] == "created"
    assert first["verification"]["status"] == "check_failed"
    assert second["verification"]["status"] == "verified"
    assert upstream.price.call_count == 2
    assert upstream.post.call_count == 1


async def test_two_exact_names_are_a_conflict_before_send_and_during_reconciliation(upstream):
    one = combination()
    other = {**combination(), "id": 602}
    ambiguous = page("goodTag", [one, other])
    upstream.tags.respond(200, json=ambiguous)
    with credentials():
        first = await confirm(await preview())
        assert first["creation_status"] == "conflict"
        assert first["verification"]["status"] == "conflict"
        assert not upstream.post.called
        upstream.post.respond(409, json={"success": False})
        upstream.tags.mock(side_effect=[
            httpx.Response(200, json=page("goodTag", [])),
            httpx.Response(200, json=ambiguous),
        ])
        second = await confirm(await preview())
    assert second["creation_status"] == "unknown"
    assert second["verification"]["status"] == "conflict"
    assert second["tag_id"] is None
    assert upstream.post.call_count == 1


async def _delayed_second_insert(upstream, monkeypatch, first_factory, second_engine):
    first_sending = asyncio.Event()
    let_first_finish = asyncio.Event()
    second_at_insert = asyncio.Event()
    let_second_insert = asyncio.Event()
    second_context = ContextVar("stage558_second_attempt", default=False)
    written = False

    class DelayedSession(AsyncSession):
        async def flush(self, objects=None):
            if any(isinstance(row, GoodCombinationAttempt) for row in self.new):
                second_at_insert.set()
                await let_second_insert.wait()
            return await super().flush(objects)

    second_factory = async_sessionmaker(second_engine, class_=DelayedSession, expire_on_commit=False)
    monkeypatch.setattr(storage, "get_session_factory", lambda: second_factory if second_context.get() else first_factory)

    async def delayed_post(_request):
        nonlocal written
        first_sending.set()
        await let_first_finish.wait()
        written = True
        return httpx.Response(201, json=envelope("goodTag", {"id": 601}, count=1))

    def tag_response(_request):
        return httpx.Response(200, json=page("goodTag", [combination()] if written else []))

    async def second_confirm(proposed):
        marker = second_context.set(True)
        try:
            return await confirm(proposed)
        finally:
            second_context.reset(marker)

    upstream.post.mock(side_effect=delayed_post)
    upstream.tags.mock(side_effect=tag_response)
    with credentials():
        proposed = await preview()
        first = asyncio.create_task(confirm(await preview()))
        try:
            await asyncio.wait_for(first_sending.wait(), timeout=5)
            second = asyncio.create_task(second_confirm(proposed))
            await asyncio.wait_for(second_at_insert.wait(), timeout=5)
            let_first_finish.set()
            assert (await first)["creation_status"] == "created"
        finally:
            let_first_finish.set()
            let_second_insert.set()
        assert (await second)["creation_status"] == "existing"
    assert upstream.post.call_count == 1


async def test_second_attempt_rereads_name_after_first_releases_the_claim(upstream, attempt_storage, monkeypatch):
    await _delayed_second_insert(upstream, monkeypatch, attempt_storage, attempt_storage.kw["bind"])


@pytest.mark.postgres
async def test_postgres_workers_reread_name_after_first_releases_the_claim(upstream, monkeypatch):
    url = os.environ.get("POSTGRES_TEST_DATABASE_URL", "")
    assert url.startswith("postgresql") and url.endswith("/vetmanager_test")
    first_engine = storage.create_database_engine(url)
    second_engine = storage.create_database_engine(url)
    try:
        async with first_engine.begin() as connection:
            await connection.run_sync(storage.Base.metadata.create_all)
        first_factory = async_sessionmaker(first_engine, expire_on_commit=False)
        await _delayed_second_insert(upstream, monkeypatch, first_factory, second_engine)
    finally:
        await second_engine.dispose()
        await first_engine.dispose()
