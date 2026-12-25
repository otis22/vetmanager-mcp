import json
from types import SimpleNamespace

import httpx
import pytest
import respx
from fastmcp.exceptions import ToolError, ValidationError

from exceptions import AuthError
from server import mcp
from tests.runtime_factories import make_client_with_resolved_runtime, patch_runtime_credentials
from token_scopes import SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE, SCOPE_RECORDS_DELETE, required_scope_for_request
from tool_scope_security import visible_tools_for_scopes


DOMAIN = "good-group-test"
BASE = "https://good-group-test.vetmanager.cloud"
ENDPOINT = "/rest/api/GoodGroup"
GROUP_URL = BASE + ENDPOINT
ITEM_URL = f"{GROUP_URL}/72"
INVENTORY = (SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE)


def _group(title="Хирургия", kind=1, **fields):
    return {"id": 72, "title": title, "is_service": kind, "markup": "8.00",
            "is_show_in_vaccines": 0, "price_id": 13, **fields}


def _read(group):
    return httpx.Response(200, json={"success": True, "data": {"goodGroup": group}})


def _receipt(*groups):
    rows = [{**group, "id": str(group["id"])} for group in groups]
    return httpx.Response(201, json={"success": True, "data": {"totalCount": len(rows), "goodGroup": rows}})


@pytest.fixture
def routes():
    with respx.mock(assert_all_called=False) as router:
        router.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").mock(
            return_value=httpx.Response(200, json={"data": {"url": BASE}})
        )
        yield router


async def _call(name, arguments, scopes=INVENTORY):
    headers, runtime = patch_runtime_credentials(DOMAIN, "mock-api-key", scopes=scopes)
    with headers, runtime:
        result = await mcp.call_tool(name, arguments)
    return result.structured_content


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", [0, 1], ids=["products", "services"])
async def test_create_confirms_exact_id_even_when_the_name_can_be_shared(routes, kind):
    group = _group(kind=kind)
    post = routes.post(GROUP_URL).mock(return_value=_receipt(group))
    get = routes.get(ITEM_URL).mock(return_value=_read(group))
    lookup_by_name = routes.get(GROUP_URL).mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"goodGroup": [_group(id=17), group]}})
    )

    result = await _call("create_good_group", {"title": "Хирургия", "is_service": kind})

    assert result == {"status": "confirmed", "id": 72, "title": "Хирургия", "is_service": kind}
    assert post.call_count == get.call_count == 1
    assert not lookup_by_name.called
    assert json.loads(post.calls.last.request.content) == {"title": "Хирургия", "is_service": kind}


@pytest.mark.asyncio
async def test_create_requires_an_explicit_group_type(routes):
    post = routes.post(GROUP_URL).mock(return_value=_receipt(_group(kind=0)))
    routes.get(ITEM_URL).mock(return_value=_read(_group(kind=0)))

    with pytest.raises(ValidationError, match="is_service"):
        await _call("create_good_group", {"title": "Хирургия"})

    assert not post.called


@pytest.mark.asyncio
@pytest.mark.parametrize("lost_response", [True, False], ids=["timeout", "ambiguous-receipt"])
async def test_unconfirmed_creation_is_never_repeated_or_selected_by_title(routes, lost_response):
    post = routes.post(GROUP_URL)
    if lost_response:
        post.mock(side_effect=httpx.ReadTimeout("response lost"))
    else:
        post.mock(return_value=_receipt(_group(), _group(id=55)))
    list_groups = routes.get(GROUP_URL).mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"goodGroup": [_group(id=17)]}})
    )
    move = routes.put(f"{BASE}/rest/api/good/51").mock(return_value=_read(_group()))

    result = await _call("create_good_group", {"title": "Хирургия", "is_service": 1})
    if result["status"] == "confirmed":
        await _call("update_good", {"good_id": 51, "group_id": result["id"]})

    assert result["status"] == "outcome_unknown"
    assert "id" not in result
    assert post.call_count == 1
    assert not list_groups.called
    assert not move.called


@pytest.mark.asyncio
async def test_accepted_create_keeps_receipt_id_when_readback_fails(routes):
    post = routes.post(GROUP_URL).mock(return_value=_receipt(_group()))
    routes.get(ITEM_URL).mock(return_value=httpx.Response(404, json={"success": False}))

    result = await _call("create_good_group", {"title": "Хирургия", "is_service": 1})

    assert result["status"] == "check_failed"
    assert result["id"] == 72
    assert post.call_count == 1


@pytest.mark.asyncio
async def test_rename_sends_only_title_and_compares_fresh_settings(routes):
    before = _group(title="Операции")
    after = _group()
    get = routes.get(ITEM_URL).mock(side_effect=[
        _read({**before, "markup": "5.00"}), _read(before), _read(after),
    ])
    put = routes.put(ITEM_URL).mock(return_value=_receipt(after))
    await _call("get_good_group_by_id", {"group_id": 72})

    result = await _call("rename_good_group", {"group_id": 72, "title": "Хирургия"})

    assert result == {"status": "confirmed", "id": 72, "title": "Хирургия", "is_service": 1}
    assert get.call_count == 3 and put.call_count == 1
    assert json.loads(put.calls.last.request.content) == {"title": "Хирургия"}


@pytest.mark.asyncio
@pytest.mark.parametrize("applied", [True, False], ids=["verified", "unknown"])
async def test_rename_reconciles_a_lost_receipt_by_known_id(routes, applied):
    before = _group(title="Операции")
    get = routes.get(ITEM_URL).mock(side_effect=[_read(before), _read(_group() if applied else before)])
    put = routes.put(ITEM_URL).mock(side_effect=httpx.ReadTimeout("response lost"))

    result = await _call("rename_good_group", {"group_id": 72, "title": "Хирургия"})

    assert result["id"] == 72
    assert result["status"] == ("confirmed" if applied else "outcome_unknown")
    assert get.call_count == 2 and put.call_count == 1


@pytest.mark.asyncio
async def test_rename_rejects_missing_original_settings_before_put(routes):
    before = _group(title="Операции")
    del before["price_id"]
    routes.get(ITEM_URL).mock(return_value=_read(before))
    put = routes.put(ITEM_URL).mock(return_value=_receipt(_group()))

    with pytest.raises(ToolError, match="настройки"):
        await _call("rename_good_group", {"group_id": 72, "title": "Хирургия"})

    assert not put.called


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid",
    [{"price_id": {"id": 13}}, {"markup": []}, {"markup": "NaN"}, {"is_show_in_vaccines": True}],
    ids=["category-object", "markup-array", "markup-nonfinite", "vaccine-boolean"],
)
async def test_rename_rejects_malformed_original_settings_before_put(routes, invalid):
    before = _group(title="Операции", **invalid)
    routes.get(ITEM_URL).mock(side_effect=[_read(before), _read({**before, "title": "Хирургия"})])
    put = routes.put(ITEM_URL).mock(return_value=_receipt(_group()))

    with pytest.raises(ToolError, match="настройки"):
        await _call("rename_good_group", {"group_id": 72, "title": "Хирургия"})

    assert not put.called


@pytest.mark.asyncio
async def test_rename_reports_an_observed_settings_change(routes):
    before = _group(title="Операции")
    after = _group(markup="2.00")
    routes.get(ITEM_URL).mock(side_effect=[_read(before), _read(after)])
    routes.put(ITEM_URL).mock(return_value=_receipt(after))

    result = await _call("rename_good_group", {"group_id": 72, "title": "Хирургия"})

    assert result["status"] == "check_failed"
    assert result["id"] == 72
    assert result["title"] == "Хирургия"
    assert result["is_service"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("scope", INVENTORY)
async def test_either_scope_alone_hides_and_blocks_both_writes(routes, scope):
    names = ("create_good_group", "rename_good_group")
    tools = [SimpleNamespace(name=name) for name in names]
    assert not visible_tools_for_scopes(tools, (scope,))
    assert visible_tools_for_scopes(tools, INVENTORY) == tools

    for name, arguments in zip(names, ({"title": "Хирургия", "is_service": 1}, {"group_id": 72, "title": "Хирургия"})):
        with pytest.raises(ToolError):
            await _call(name, arguments, scopes=(scope,))

    assert not routes.calls


def test_rest_permissions_cover_exact_writes_and_keep_delete_separate():
    assert required_scope_for_request("POST", ENDPOINT) == SCOPE_INVENTORY_WRITE
    assert required_scope_for_request("PUT", f"{ENDPOINT}/72") == SCOPE_INVENTORY_WRITE
    assert required_scope_for_request("DELETE", f"{ENDPOINT}/72") == SCOPE_RECORDS_DELETE


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "suffix"), [
    ("POST", "/72"), ("PUT", ""), ("PUT", "/abc"), ("PUT", "/72/extra"),
])
async def test_rest_blocks_other_write_routes_before_upstream(routes, method, suffix):
    client = make_client_with_resolved_runtime(DOMAIN, "mock-api-key", scopes=INVENTORY)

    with pytest.raises(AuthError) as error:
        await getattr(client, method.lower())(ENDPOINT + suffix, json={"title": "Хирургия"})

    assert error.value.status_code == 403
    assert not routes.calls
