import json

import httpx
import pytest
import respx
from fastmcp.exceptions import ToolError

from server import mcp
from tests.runtime_factories import patch_runtime_credentials
from token_scopes import SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE


DOMAIN = "transfer-test"
BASE = "https://transfer-test.vetmanager.cloud"
GOOD = f"{BASE}/rest/api/good/51"
GROUP = f"{BASE}/rest/api/GoodGroup"
INVENTORY = (SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE)


def _record(key, **record):
    return httpx.Response(200, json={"success": True, "data": {key: record}})


@pytest.fixture
def routes(sale_setting_storage):
    with respx.mock(assert_all_called=False) as router:
        router.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").mock(
            return_value=httpx.Response(200, json={"data": {"url": BASE}})
        )
        yield router


async def _update(*, scopes=INVENTORY, **arguments):
    headers, runtime = patch_runtime_credentials(DOMAIN, "mock-api-key", scopes=scopes)
    with headers, runtime:
        return await mcp.call_tool("update_good", {"good_id": 51, **arguments})


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", [0, 1], ids=["products", "services"])
async def test_same_type_transfer_sends_only_requested_fields(routes, kind):
    card = routes.get(GOOD).mock(return_value=_record("good", id=51, group_id=11))
    source = routes.get(f"{GROUP}/11").mock(
        return_value=_record("goodGroup", id=11, title="Первая группа", is_service=kind)
    )
    target = routes.get(f"{GROUP}/12").mock(
        return_value=_record("goodGroup", id=12, title="Вторая группа", is_service=kind)
    )
    put = routes.put(GOOD).mock(return_value=_record("good", id=51, group_id=12))

    await _update(group_id=12)

    assert card.call_count == source.call_count == target.call_count == put.call_count == 1
    assert json.loads(put.calls.last.request.content) == {"group_id": 12}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("source_kind", "target_kind", "source_label", "target_label"),
    [(1, 0, "услуги", "товары"), (0, 1, "товары", "услуги")],
    ids=["service-to-product", "product-to-service"],
)
async def test_cross_type_transfer_is_denied_before_put(
    routes, source_kind, target_kind, source_label, target_label
):
    routes.get(GOOD).mock(return_value=_record("good", id=51, group_id=11))
    routes.get(f"{GROUP}/11").mock(
        return_value=_record("goodGroup", id=11, title="Первая группа", is_service=source_kind)
    )
    routes.get(f"{GROUP}/12").mock(
        return_value=_record("goodGroup", id=12, title="Вторая группа", is_service=target_kind)
    )
    put = routes.put(GOOD).mock(return_value=_record("good", id=51, group_id=12))

    with pytest.raises(ToolError) as error:
        await _update(group_id=12)

    assert f"Первая группа» ({source_label})" in str(error.value)
    assert f"Вторая группа» ({target_label})" in str(error.value)
    assert not put.called


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", [None, 2, True, 1.0], ids=["missing", "unknown", "boolean", "float"])
async def test_unconfirmed_type_is_denied_before_put(routes, kind):
    routes.get(GOOD).mock(return_value=_record("good", id=51, group_id=11))
    routes.get(f"{GROUP}/11").mock(
        return_value=_record("goodGroup", id=11, title="Первая группа", is_service=1)
    )
    routes.get(f"{GROUP}/12").mock(
        return_value=_record("goodGroup", id=12, title="Вторая группа", is_service=kind)
    )
    put = routes.put(GOOD).mock(return_value=_record("good", id=51, group_id=12))

    with pytest.raises(ToolError, match="подтвердить тип"):
        await _update(group_id=12)

    assert not put.called


@pytest.mark.asyncio
@pytest.mark.parametrize("missing", [11, 12], ids=["source", "target"])
@pytest.mark.parametrize("kind", [0, 1], ids=["products", "services"])
async def test_omitted_group_type_is_denied_before_put(routes, missing, kind):
    routes.get(GOOD).mock(return_value=_record("good", id=51, group_id=11))
    for group_id in (11, 12):
        fields = {"id": group_id, "title": f"Группа {group_id}"}
        if group_id != missing:
            fields["is_service"] = kind
        routes.get(f"{GROUP}/{group_id}").mock(return_value=_record("goodGroup", **fields))
    put = routes.put(GOOD).mock(return_value=_record("good", id=51, group_id=12))

    with pytest.raises(ToolError, match="подтвердить тип"):
        await _update(group_id=12)

    assert not put.called


@pytest.mark.asyncio
async def test_transfer_ignores_cached_card_group(routes):
    card = routes.get(GOOD).mock(side_effect=[
        _record("good", id=51, group_id=12),
        _record("good", id=51, group_id=11),
    ])
    routes.get(f"{GROUP}/11").mock(
        return_value=_record("goodGroup", id=11, title="Первая группа", is_service=1)
    )
    routes.get(f"{GROUP}/12").mock(
        return_value=_record("goodGroup", id=12, title="Вторая группа", is_service=0)
    )
    put = routes.put(GOOD).mock(return_value=_record("good", id=51, group_id=12))
    headers, runtime = patch_runtime_credentials(DOMAIN, "mock-api-key", scopes=INVENTORY)
    with headers, runtime:
        await mcp.call_tool("get_good_by_id", {"good_id": 51})

    with pytest.raises(ToolError, match="услуги"):
        await _update(group_id=12)

    assert card.call_count == 2
    assert not put.called


@pytest.mark.asyncio
@pytest.mark.parametrize("stale_group_id", [11, 12], ids=["source", "target"])
async def test_transfer_ignores_cached_group_type(routes, stale_group_id):
    routes.get(GOOD).mock(return_value=_record("good", id=51, group_id=11))
    for group_id, kind in ((11, 1), (12, 0)):
        live = _record("goodGroup", id=group_id, title=f"Группа {group_id}", is_service=kind)
        route = routes.get(f"{GROUP}/{group_id}")
        if group_id == stale_group_id:
            stale = _record("goodGroup", id=group_id, title=f"Группа {group_id}", is_service=1 - kind)
            route.mock(side_effect=[stale, live])
        else:
            route.mock(return_value=live)
    put = routes.put(GOOD).mock(return_value=_record("good", id=51, group_id=12))
    headers, runtime = patch_runtime_credentials(DOMAIN, "mock-api-key", scopes=INVENTORY)
    with headers, runtime:
        await mcp.call_tool("get_good_group_by_id", {"group_id": stale_group_id})

    with pytest.raises(ToolError, match="Выберите группу того же типа"):
        await _update(group_id=12)

    assert routes.get(f"{GROUP}/{stale_group_id}").call_count == 2
    assert not put.called


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("card", "source", "target", "message"),
    [
        (52, 11, 12, "другую карточку"),
        (51, 21, 12, "другую группу"),
        (51, 11, 22, "другую группу"),
        (51, None, 12, "текущую группу"),
    ],
    ids=["card-id", "source-id", "target-id", "no-current-group"],
)
async def test_unconfirmed_records_block_before_put(routes, card, source, target, message):
    routes.get(GOOD).mock(return_value=_record("good", id=card, group_id=11 if source else None))
    routes.get(f"{GROUP}/11").mock(
        return_value=_record("goodGroup", id=source, title="Первая группа", is_service=1)
    )
    routes.get(f"{GROUP}/12").mock(
        return_value=_record("goodGroup", id=target, title="Вторая группа", is_service=1)
    )
    put = routes.put(GOOD).mock(return_value=_record("good", id=51, group_id=12))

    with pytest.raises(ToolError, match=message):
        await _update(group_id=12)

    assert not put.called


@pytest.mark.asyncio
async def test_renaming_with_the_current_group_does_not_write_group_id(routes):
    routes.get(GOOD).mock(return_value=_record("good", id=51, group_id=11))
    group = routes.get(f"{GROUP}/11").mock(
        return_value=_record("goodGroup", id=11, title="Первая группа", is_service=1)
    )
    put = routes.put(GOOD).mock(return_value=_record("good", id=51, title="Новое название"))

    await _update(group_id=11, title="Новое название")

    assert not group.called
    assert put.call_count == 1
    assert json.loads(put.calls.last.request.content) == {"title": "Новое название"}


@pytest.mark.asyncio
async def test_write_only_scope_can_rename_but_cannot_transfer(routes):
    card = routes.get(GOOD).mock(return_value=_record("good", id=51, group_id=11))
    put = routes.put(GOOD).mock(return_value=_record("good", id=51, title="Новое название"))

    with pytest.raises(ToolError):
        await _update(group_id=12, scopes=(SCOPE_INVENTORY_WRITE,))

    assert not card.called
    assert not put.called

    await _update(title="Новое название", scopes=(SCOPE_INVENTORY_WRITE,))

    assert not card.called
    assert put.call_count == 1
    assert json.loads(put.calls.last.request.content) == {"title": "Новое название"}
