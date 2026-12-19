"""Store stock contract through the read-only MCP tool and REST pagination."""

import json
from types import SimpleNamespace

import pytest
from fastmcp.exceptions import ToolError

from server import mcp
from tests.runtime_factories import patch_runtime_credentials
from token_scopes import SCOPE_INVENTORY_READ
from tool_scope_security import visible_tools_for_scopes
from vetmanager_client import VetmanagerClient

_TOOL = "get_good_stock_balance_by_store"


def _party(row_id=1, **overrides):
    return dict(
        id=row_id, good_id=7, document_id=20, status="active",
        document={"id": 20, "store_id": 1, "status": "exec"},
        quantity="1.2346", written_of_quantity="0.0001",
    ) | overrides


async def _call(store_id=1, *, scopes=(SCOPE_INVENTORY_READ,)):
    headers, credentials = patch_runtime_credentials("testclinic", "test-key", scopes=scopes)
    with headers, credentials:
        result = await mcp.call_tool(_TOOL, {"good_id": 7, "clinic_id": 3, "store_id": store_id})
    return result.structured_content


@pytest.fixture
def upstream(monkeypatch):
    state = SimpleNamespace(
        stores={
            1: {"id": 1, "clinic_id": 3, "type": "sale", "status": "active"},
            2: {"id": 2, "clinic_id": 3, "type": "sale", "status": "deleted"},
            3: {"id": 3, "clinic_id": 4, "type": "sale", "status": "active"},
            4: {"id": 4, "clinic_id": 3, "type": "storage", "status": "active"},
        },
        good={"id": 7, "unit_storage_id": "4", "is_warehouse_account": "1"},
        pages=[([], 0)],
        calls=[],
    )

    async def get(_client, endpoint, *, params=None, fresh=False):
        state.calls.append((endpoint, params, fresh))
        if endpoint.startswith("/rest/api/stores/"):
            row = state.stores.get(int(endpoint.rsplit("/", 1)[1]))
            return {"success": row is not None, "data": {"stores": row}}
        if endpoint == "/rest/api/Good/7":
            return {"success": True, "data": {"good": state.good}}
        assert endpoint == "/rest/api/PartyAccountDoc"
        rows, total = state.pages.pop(0)
        return {"success": True, "data": {"partyAccountDoc": rows, "totalCount": total}}

    monkeypatch.setattr(VetmanagerClient, "get", get)
    return state


@pytest.mark.asyncio
async def test_store_stock_sums_eligible_fresh_keyset_pages(upstream):
    upstream.pages = [
        ([_party(), _party(2, status="disabled")], 4),
        ([_party(3, quantity="2", written_of_quantity="0",
                 document_id=21, document={"id": 21, "store_id": 1, "status": "temporary"}),
          _party(4, document_id=22, document={"id": 22, "store_id": 4, "status": "exec"})], 2),
    ]
    result = await _call()
    assert result == {"good_id": 7, "clinic_id": 3, "store_id": 1, "store_type": "sale",
                      "unit_storage_id": 4, "quantity": 3.235, "quantity_str": "3.235"}
    assert all(fresh for _, _, fresh in upstream.calls)
    pages = [params for endpoint, params, _ in upstream.calls if endpoint.endswith("PartyAccountDoc")]
    assert len(pages) == 2 and pages[1]["offset"] == 0
    assert json.loads(pages[1]["filter"]) == [
        {"property": "good_id", "operator": "=", "value": 7},
        {"property": "id", "operator": ">", "value": 2},
    ]


@pytest.mark.asyncio
async def test_archive_only_stock_is_excluded_from_all_active_store_types(upstream):
    for store_id, kind in [(1, "sale"), (4, "storage")]:
        upstream.pages = [([_party(document={"id": 20, "store_id": 2, "status": "exec"})], 1)]
        result = await _call(store_id)
        assert result["quantity_str"] == "0.000" and result["store_type"] == kind


@pytest.mark.asyncio
async def test_empty_verified_scan_is_fresh_and_returns_zero(upstream):
    result = await _call()
    assert result["quantity_str"] == "0.000"
    assert upstream.calls[-1][0] == "/rest/api/PartyAccountDoc"
    assert upstream.calls[-1][2] is True


@pytest.mark.asyncio
@pytest.mark.parametrize("store_id", [2, 3, 5])
async def test_invalid_store_fails_before_reading_other_entities(upstream, store_id):
    with pytest.raises(ToolError, match="store"):
        await _call(store_id)
    assert len(upstream.calls) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [
    {"document_id": 0, "document": {"id": 0, "store_id": 1, "status": "exec"}},
    {"document_id": 21},
    {"document": {"id": 20, "store_id": 5, "status": "exec"}},
    {"document": {"id": 20, "store_id": 1, "status": "unknown"}},
    {"id": 1.5}, {"good_id": 999}, {"status": None}, {"quantity": None},
    {"written_of_quantity": "NaN"}, {"quantity": "9E15"},
])
async def test_invalid_party_data_never_produces_a_balance(upstream, changes):
    upstream.pages = [([_party(**changes)], 1)]
    with pytest.raises(ToolError, match="stock|store"):
        await _call()


@pytest.mark.asyncio
@pytest.mark.parametrize("pages", [
    [([_party()], None)],
    [([_party()], 10_001)],
    [([_party()], 3), ([_party(2), _party(3)], 1)],
    [([_party()], 2), ([_party()], 1)],
])
async def test_unreliable_pagination_never_produces_a_balance(upstream, pages):
    upstream.pages = pages
    with pytest.raises(ToolError, match="totalCount|pagination"):
        await _call()


@pytest.mark.asyncio
@pytest.mark.parametrize("good", [
    {"id": 8, "unit_storage_id": 4, "is_warehouse_account": 1},
    {"id": 7, "unit_storage_id": None, "is_warehouse_account": 1},
    {"id": 7, "unit_storage_id": 4, "is_warehouse_account": "0"},
])
async def test_unit_and_stock_tracking_must_match_requested_product(upstream, good):
    upstream.good = good
    with pytest.raises(ToolError, match="good|storage|stock"):
        await _call()
    assert len(upstream.calls) == 2


@pytest.mark.asyncio
async def test_decimal_string_preserves_thousandths_on_large_balances(upstream):
    upstream.pages = [([_party(quantity="999999999999999.001", written_of_quantity="0")], 1)]
    assert (await _call())["quantity_str"] == "999999999999999.001"


@pytest.mark.asyncio
async def test_store_stock_requires_inventory_read_before_rest(upstream):
    tools = await mcp.list_tools()
    assert _TOOL in {tool.name for tool in visible_tools_for_scopes(tools, (SCOPE_INVENTORY_READ,))}
    assert _TOOL not in {tool.name for tool in visible_tools_for_scopes(tools, ())}
    with pytest.raises(ToolError):
        await _call(scopes=())
    assert upstream.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("party", [
    {"id": 20, "store_id": 4, "status": "exec"},
    {"id": 20, "store_id": 1, "status": "temporary"},
])
async def test_conflicting_versions_of_a_party_never_produce_a_balance(upstream, party):
    upstream.pages = [([_party()], 2), ([_party(2, document=party)], 1)]
    with pytest.raises(ToolError, match="inconsistent stock party link"):
        await _call()


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["quantity", "written_of_quantity"])
async def test_underscores_are_invalid_in_decimal_wire_values(upstream, field):
    upstream.pages = [([_party(**{field: "1__2.000"})], 1)]
    with pytest.raises(ToolError, match="invalid stock quantity"):
        await _call()


@pytest.mark.asyncio
async def test_full_page_requires_fresh_terminal_page(upstream):
    upstream.pages = [([_party(index, quantity="0", written_of_quantity="0") for index in range(1, 101)], 100),
                      ([], 0)]
    assert (await _call())["quantity_str"] == "0.000"
    pages = [(params, fresh) for endpoint, params, fresh in upstream.calls
             if endpoint.endswith("PartyAccountDoc")]
    assert len(pages) == 2
    params, fresh = pages[-1]
    assert fresh and params["offset"] == 0
    assert json.loads(params["filter"])[-1] == {"property": "id", "operator": ">", "value": 100}
