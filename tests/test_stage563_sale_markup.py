"""A confirmed sale markup change writes and verifies one active sale option."""

import json

import httpx
import pytest

import respx

from exceptions import AuthError
from server import mcp
from tests.runtime_factories import patch_runtime_credentials
from token_scopes import SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE, required_scope_for_request
from tool_access_registry import TOOL_REQUIRED_SCOPES, TOKEN_PRESET_SCOPES
from tool_scope_security import visible_tools_for_scopes
from vetmanager_client import VetmanagerClient

pytestmark = pytest.mark.usefixtures("sale_setting_storage")

TOOL = "update_good_sale_markup"
BASE = "https://stage563.vetmanager.cloud"
ARGS = {"sale_param_id": 38, "good_id": 34, "clinic_id": 1, "new_markup_percent": "30.125"}
ROW = {
    "id": 38, "good_id": 34, "clinic_id": 1, "unit_sale_id": 4, "status": "active",
    "price_formation": "increase", "price": "500.0000000000", "markup": "25.5000000000",
    "min_price": "10.0000000000", "max_price": "20.0000000000", "coefficient": 1,
    "is_last": 1, "unitSale": {"title": "шт."},
}




def mocks():
    row = dict(ROW)
    card = {"id": 34, "title": "Синтетический товар", "prime_cost": "100.0000000000"}
    respx.get("https://billing-api.vetmanager.cloud/host/stage563").mock(
        return_value=httpx.Response(200, json={"data": {"url": BASE}}))
    read = respx.get(f"{BASE}/rest/api/goodSaleParam/38").mock(
        side_effect=lambda _: httpx.Response(200, json={"success": True, "data": {"goodSaleParam": row}}))
    respx.get(f"{BASE}/rest/api/good/34").mock(
        side_effect=lambda _: httpx.Response(200, json={"success": True, "data": {"good": card}}))
    respx.get(f"{BASE}/rest/api/clinics/1").mock(
        return_value=httpx.Response(200, json={"data": {"clinics": {"id": 1, "title": "Филиал"}}}))

    def write(request):
        payload = json.loads(request.content)
        assert payload == {"markup": "30.125"}
        row.update(markup="30.1250000000")
        return httpx.Response(201, json={"success": True, "data": {"goodSaleParam": [row]}})

    put = respx.put(f"{BASE}/rest/api/goodSaleParam/38").mock(side_effect=write)
    return row, card, read, put


async def call(*, scopes=None, **changes):
    kwargs = {} if scopes is None else {"scopes": scopes}
    headers, runtime = patch_runtime_credentials("stage563", "test-key", **kwargs)
    with headers, runtime:
        response = await mcp.call_tool(TOOL, {**ARGS, **changes})
    return response.structured_content


@pytest.mark.asyncio
@respx.mock
async def test_preview_confirmation_preserves_all_other_fields():
    row, card, read, put = mocks()
    row["coefficient"] = "0.5"
    preview = await call()
    assert preview["applicable"] is True
    assert preview["current_markup_percent"] == ROW["markup"]
    assert preview["new_markup_percent"] == "30.125"
    assert preview["unit_sale_id"] == 4
    assert preview["good"]["id"] == card["id"]
    assert put.call_count == 0

    with pytest.raises(Exception, match="Confirmation"):
        await call(confirm=True)
    with pytest.raises(Exception, match="valid boolean"):
        await call(confirm="yes", confirmation=preview["confirmation"])
    with pytest.raises(Exception, match="preview again"):
        await call(confirm=True, confirmation=preview["confirmation"], new_markup_percent="0")
    assert put.call_count == 0

    preview = await call()
    result = await call(confirm=True, confirmation=preview["confirmation"])
    assert put.call_count == 1
    assert read.call_count >= 4
    assert result["applied"] is result["verified"] is True
    assert result["after"] == "30.1250000000"
    assert row == dict(ROW, coefficient="0.5", markup=result["after"])
    with pytest.raises(Exception, match="preview again"):
        await call(confirm=True, confirmation=preview["confirmation"])
    assert put.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_no_write_for_mismatched_identity_inactive_or_fixed():
    row, _, _, put = mocks()
    with pytest.raises(Exception, match="different good or clinic"):
        await call(good_id=35)
    with pytest.raises(Exception, match="different good or clinic"):
        await call(clinic_id=2)
    row["status"] = "disabled"
    with pytest.raises(Exception, match="active"):
        await call()
    row.update(status="active", price_formation="fixed")
    preview = await call()
    assert preview["applicable"] is False
    assert "confirmation" not in preview
    assert "fixed" in preview["effect"]
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_stale_price_or_cost_blocks_confirmation():
    row, card, _, put = mocks()
    preview = await call()
    row["price"] = "501.00"
    with pytest.raises(Exception, match="preview again"):
        await call(confirm=True, confirmation=preview["confirmation"])
    row["price"] = ROW["price"]
    preview = await call()
    card["prime_cost"] = "200.00"
    with pytest.raises(Exception, match="preview again"):
        await call(confirm=True, confirmation=preview["confirmation"])
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_unknown_put_reconciles_once_without_claiming_acknowledgement():
    row, _, read, put = mocks()

    def lost_response(_request):
        row["markup"] = "30.1250000000"
        raise httpx.ReadTimeout("response lost")

    put.mock(side_effect=lost_response)
    preview = await call()
    result = await call(confirm=True, confirmation=preview["confirmation"])
    assert put.call_count == 1
    assert read.call_count == 4
    assert result["applied"] is False
    assert result["verified"] is True
    assert result["write_acknowledged"] is False
    assert result["after"] == row["markup"]


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize(
    ("http_status", "message"),
    [(403, "Access forbidden"), (200, "rejected the markup update")],
    ids=["http", "envelope"],
)
async def test_definitive_put_denial_remains_an_error(http_status, message):
    _, _, read, put = mocks()
    put.mock(return_value=httpx.Response(http_status, json={"success": False}))
    preview = await call()
    with pytest.raises(Exception, match=message):
        await call(confirm=True, confirmation=preview["confirmation"])
    assert put.call_count == 1
    assert read.call_count == 3


@pytest.mark.asyncio
@respx.mock
async def test_receipt_for_other_row_does_not_acknowledge_this_write():
    row, _, _, put = mocks()

    def other_receipt(_request):
        row["markup"] = "30.125"
        return httpx.Response(201, json={"success": True, "data": {"goodSaleParam": [{"id": 39}]}})

    put.mock(side_effect=other_receipt)
    preview = await call()
    result = await call(confirm=True, confirmation=preview["confirmation"])
    assert result["verified"] is True
    assert result["applied"] is result["write_acknowledged"] is False
    assert put.call_count == 1


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("changed", [{"min_price": "0"}, {"is_last": True}], ids=["value", "type"])
async def test_acknowledged_put_with_drift_is_unverified(changed):
    row, _, _, put = mocks()

    def drift(_request):
        row.update(markup="30.125", **changed)
        return httpx.Response(201, json={"success": True, "data": {"goodSaleParam": [row]}})

    put.mock(side_effect=drift)
    preview = await call()
    result = await call(confirm=True, confirmation=preview["confirmation"])
    assert result["applied"] is result["verified"] is False
    assert result["write_acknowledged"] is True
    assert result["status"] == "verification_unknown"
    assert put.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_invalid_settings_cannot_issue_confirmation():
    row, card, _, put = mocks()
    for field, value in (("price", "nan"), ("coefficient", None), ("min_price", "bad"), ("markup", True)):
        row[field] = value
        with pytest.raises(Exception, match=field):
            await call()
        row[field] = ROW[field]
    card["prime_cost"] = "bad"
    with pytest.raises(Exception, match="prime_cost"):
        await call()
    card["prime_cost"] = "100.0000000000"
    respx.get(f"{BASE}/rest/api/good/34").mock(
        return_value=httpx.Response(200, json={"success": False, "data": {"good": card}}))
    with pytest.raises(Exception, match="good details"):
        await call()
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_nullable_markup_is_reported_as_unset():
    row, _, _, put = mocks()
    row["markup"] = None
    preview = await call()
    assert preview["current_markup_percent"] is None
    assert preview["applicable"] is True
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_decimal_bounds_and_read_only_denial():
    _, _, _, put = mocks()
    for value in ("-1", "30.12345678901", "1e2", "9999999999999999", ""):
        with pytest.raises(Exception, match="pattern"):
            await call(new_markup_percent=value)
    with pytest.raises(Exception, match="inventory.write"):
        await call(scopes=TOKEN_PRESET_SCOPES["read_only"])
    headers, runtime = patch_runtime_credentials(
        "stage563", "test-key", scopes=TOKEN_PRESET_SCOPES["read_only"],
    )
    with headers, runtime:
        with pytest.raises(AuthError, match="inventory.write"):
            await VetmanagerClient().put("/rest/api/goodSaleParam/38", json={"markup": "30"})
    assert put.call_count == 0
    assert not respx.calls


def test_catalogue_and_rest_write_scope():
    assert TOOL_REQUIRED_SCOPES[TOOL] == (SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE)
    assert required_scope_for_request("PUT", "/rest/api/goodSaleParam/38") == SCOPE_INVENTORY_WRITE

    class Tool:
        name = TOOL
        meta = {}

    assert visible_tools_for_scopes([Tool()], TOKEN_PRESET_SCOPES["inventory"])
    assert not visible_tools_for_scopes([Tool()], TOKEN_PRESET_SCOPES["read_only"])
    assert not visible_tools_for_scopes([Tool()], (SCOPE_INVENTORY_WRITE,))
