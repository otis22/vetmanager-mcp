"""Этап 298.7 — превью не предлагает вариант, который само же отклонит.

Найдено 06.09.2026 первым живым прогоном инструмента сквозь MCP. Превью выдаёт
групповой вариант с готовым вызовом `confirm=true`, но число **строк** у него не
считает — в ответе стоит только число товаров. На группе 66 стенда `devtr6` это
57 товаров и 112 пишущихся строк, и предел в 50 строк отклоняет ровно тот вызов,
который превью предложило. Для `row` и `good` строки считаются, для `group` —
нет.

Это расходится с собственным критерием приёмки этапа 298 («перечень вариантов
`row` / `good` / `group` **с числом затрагиваемых строк у каждого**»), и
расхождение держал зелёный тест: он проверял `variants["group"]["goods"] == 2`,
то есть закреплял единицу измерения «товары» там, где предел считает строки.

Считать строки дорого только на первый взгляд: апстрим принимает оператор `IN`
списком, и одного запроса с `limit=1` хватает, чтобы узнать `totalCount`.
Проверено на `devtr6` 06.09.2026: 114 строк всего, 2 из них `increase`, 112
пишущихся — ровно то число, которым инструмент и отказывал.
"""

from __future__ import annotations

import json

import httpx
import pytest

pytestmark = pytest.mark.usefixtures("sale_setting_storage")
import respx
from fastmcp.exceptions import ToolError

from exceptions import ToolInputError

from server import mcp
from tests.runtime_factories import patch_runtime_credentials
from tool_scope_security import ScopeDeniedToolError

DOMAIN = "testclinic"
API_KEY = "test-key-mock"
BASE = "https://testclinic.vetmanager.cloud"

_ROW = {
    "id": 38, "good_id": 34, "price": "2100.0000000000", "coefficient": 1,
    "unit_sale_id": 0, "min_price": "0.0000000000", "max_price": "0.0000000000",
    "status": "active", "clinic_id": 1, "markup": "0.0000000000",
    "price_formation": "fixed",
}
_GOOD = {"id": 34, "title": "Первичный приём врача", "group_id": 72}


def _filters_of(request: httpx.Request) -> list[dict]:
    raw = request.url.params.get("filter")
    return json.loads(raw) if raw else []


def _clause(request: httpx.Request, prop: str) -> dict | None:
    return next((c for c in _filters_of(request) if c.get("property") == prop), None)


def _mocks(*, group_goods: int, group_rows: int, derived_rows: int = 0):
    """Стенд с группой заданного размера.

    Число строк группы задаётся отдельно от числа товаров: именно их
    расхождение и делает подсчёт по товарам негодным для проверки предела.
    """
    respx.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").mock(
        return_value=httpx.Response(200, json={"data": {"url": BASE}})
    )
    respx.get(f"{BASE}/rest/api/goodSaleParam/38").mock(
        return_value=httpx.Response(200, json={"data": {"goodSaleParam": dict(_ROW)}})
    )
    respx.get(f"{BASE}/rest/api/good/34").mock(
        return_value=httpx.Response(200, json={"data": {"good": dict(_GOOD)}})
    )

    goods = [dict(_GOOD, id=34 + i) for i in range(group_goods)]
    def _goods(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params.get("offset", 0))
        limit = int(request.url.params.get("limit", 100))
        return httpx.Response(200, json={"data": {
            "good": goods[offset:offset + limit], "totalCount": len(goods),
        }})

    respx.get(f"{BASE}/rest/api/good").mock(side_effect=_goods)

    seen: list[httpx.Request] = []

    def _rows(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        good_clause = _clause(request, "good_id")
        formation = _clause(request, "price_formation")
        is_group_query = bool(good_clause) and str(good_clause.get("operator", "")).upper() == "IN"
        if is_group_query:
            if formation and formation.get("value") == "increase":
                total = derived_rows
            else:
                total = group_rows
            rows = [dict(_ROW, id=1000 + i, good_id=34) for i in range(min(total, 100))]
            return httpx.Response(200, json={"data": {"goodSaleParam": rows, "totalCount": total}})
        return httpx.Response(200, json={"data": {"goodSaleParam": [dict(_ROW)], "totalCount": 1}})

    respx.get(f"{BASE}/rest/api/goodSaleParam").mock(side_effect=_rows)
    return seen


async def _call(**kwargs):
    headers_patch, runtime_patch = patch_runtime_credentials(
        DOMAIN, API_KEY, bearer_token="mock-token"
    )
    with headers_patch, runtime_patch:
        result = await mcp.call_tool("update_good_sale_price", kwargs)
    return result.structured_content if hasattr(result, "structured_content") else result


def _group(answer: dict) -> dict:
    return next(v for v in answer["variants"] if v["scope"] == "group")


@pytest.mark.asyncio
@respx.mock
async def test_group_variant_reports_rows_not_only_goods() -> None:
    """Предел считает строки — значит и вариант обязан называть строки."""
    _mocks(group_goods=8, group_rows=16, derived_rows=1)

    answer = await _call(sale_param_id=38, change_percent=10)
    group = _group(answer)

    assert group["goods"] == 8
    assert group["rows"] == 16, "число строк группы должно быть в ответе"
    assert group["writable_rows"] == 15, "строка с наценкой не пишется и в счёт не идёт"


@pytest.mark.asyncio
@respx.mock
async def test_variant_over_the_limit_is_not_offered_as_a_ready_call() -> None:
    """Главный случай: 57 товаров и 112 строк на `devtr6` — вызов отклонялся."""
    _mocks(group_goods=57, group_rows=114, derived_rows=2)

    answer = await _call(sale_param_id=38, change_percent=10)
    group = _group(answer)

    assert group["writable_rows"] == 112
    assert group["exceeds_limit"] is True
    assert group["call"] is None, "готовый вызов, который будет отклонён, хуже его отсутствия"
    assert "50" in group["note"] and "112" in group["note"], (
        "отказ должен называть и предел, и фактическое число строк"
    )


@pytest.mark.asyncio
@respx.mock
async def test_variant_within_the_limit_is_still_offered() -> None:
    """Проверка предела не должна превратиться в запрет группового варианта."""
    _mocks(group_goods=8, group_rows=16, derived_rows=1)

    group = _group(await _call(sale_param_id=38, change_percent=10))

    assert group["exceeds_limit"] is False
    assert group["call"]["scope"] == "group"
    assert group["call"]["confirm"] is True


@pytest.mark.asyncio
@respx.mock
async def test_row_and_good_variants_also_say_whether_they_fit() -> None:
    """Признак один для всех вариантов: иначе читающий гадает, где он значим."""
    _mocks(group_goods=8, group_rows=16)

    answer = await _call(sale_param_id=38, change_percent=10)

    for variant in answer["variants"]:
        assert "exceeds_limit" in variant, f"вариант {variant['scope']} без признака"
        assert "writable_rows" in variant


@pytest.mark.asyncio
@respx.mock
async def test_group_rows_are_counted_by_one_bulk_query_not_one_per_good() -> None:
    """57 запросов ради одного числа сделали бы превью дороже самой записи."""
    seen = _mocks(group_goods=57, group_rows=114, derived_rows=2)

    await _call(sale_param_id=38, change_percent=10)

    bulk = [r for r in seen if (_clause(r, "good_id") or {}).get("operator", "").upper() == "IN"]
    assert bulk, "подсчёта не было вовсе — проверка прошла бы и на пустом месте"
    assert len(bulk) <= 2, f"на подсчёт ушло {len(bulk)} запросов вместо двух"
    assert all(r.url.params.get("limit") == "1" for r in bulk), (
        "для счёта нужен только totalCount, строки тянуть незачем"
    )


@pytest.mark.asyncio
@respx.mock
async def test_bulk_filter_passes_a_list_never_a_comma_string() -> None:
    """Апстрим принимает `IN` списком; строкой через запятую он на `devtr6`
    молча вернул 2 записи из 114 — не отказ, а неверное число."""
    seen = _mocks(group_goods=57, group_rows=114, derived_rows=2)

    await _call(sale_param_id=38, change_percent=10)

    checked = 0
    for request in seen:
        clause = _clause(request, "good_id")
        if clause and str(clause.get("operator", "")).upper() == "IN":
            assert isinstance(clause["value"], list), "значение IN должно быть списком"
            checked += 1
    assert checked, "ни одного запроса с IN — проверять было нечего"


@pytest.mark.asyncio
@respx.mock
async def test_good_without_a_group_asks_for_nothing(monkeypatch) -> None:
    """Пустой список в `IN` апстрим отдаёт 500 (проверено на `devtr6`), поэтому
    запроса быть не должно вовсе."""
    seen = _mocks(group_goods=0, group_rows=0)
    respx.get(f"{BASE}/rest/api/good/34").mock(
        return_value=httpx.Response(200, json={"data": {"good": dict(_GOOD, group_id=0)}})
    )

    group = _group(await _call(sale_param_id=38, change_percent=10))

    assert group["rows"] == 0
    assert group["call"] is None
    assert not [r for r in seen if (_clause(r, "good_id") or {}).get("operator", "").upper() == "IN"]




@pytest.mark.asyncio
@respx.mock
async def test_count_without_a_trustworthy_total_fails_closed() -> None:
    """Этап 322.2 усилил прежнее «не предлагать вариант» до полного отказа.

    Без `totalCount` нельзя доказать полноту даже строк одного товара, поэтому
    preview не должен продолжаться с частичным набором.
    """
    _mocks(group_goods=57, group_rows=114, derived_rows=2)
    respx.get(f"{BASE}/rest/api/goodSaleParam").mock(
        side_effect=lambda request: httpx.Response(
            200, json={"data": {"goodSaleParam": [dict(_ROW)]}}
        )
    )

    with pytest.raises(Exception) as exc_info:
        await _call(sale_param_id=38, change_percent=10)

    assert "totalCount" in str(exc_info.value)


@pytest.mark.asyncio
@respx.mock
async def test_writing_one_row_does_not_depend_on_counting_the_group() -> None:
    """Finding ревью (medium). Превью считает группу — записи это не нужно.
    Пока счёт стоял до проверки `confirm`, запись одной строки падала бы вместе
    с любым отказом на групповом запросе, которого она не использует.
    """
    seen = _mocks(group_goods=57, group_rows=114, derived_rows=2)
    respx.get(f"{BASE}/rest/api/goodSaleParam/38").mock(side_effect=[
        httpx.Response(200, json={"data": {"goodSaleParam": dict(_ROW)}}),
        httpx.Response(200, json={"data": {"goodSaleParam": dict(_ROW)}}),
        httpx.Response(200, json={"data": {
            "goodSaleParam": dict(_ROW, price="2310.0000000000"),
        }}),
    ])
    respx.put(f"{BASE}/rest/api/goodSaleParam/38").mock(
        return_value=httpx.Response(200, json={"data": {
            "goodSaleParam": dict(_ROW, price="2310.0000000000"),
        }})
    )
    answer = await _call(sale_param_id=38, change_percent=10, scope="row", confirm=True)

    assert answer["applied"] is True
    bulk = [r for r in seen if (_clause(r, "good_id") or {}).get("operator", "").upper() == "IN"]
    assert not bulk, f"запись одной строки сделала {len(bulk)} групповых запросов"


@pytest.mark.asyncio
@respx.mock
async def test_group_call_is_absent_when_the_percent_is_not_known_yet() -> None:
    """Finding второго прогона ревью (medium). Групповая переоценка идёт только
    процентом. Если спросили абсолютной ценой, готового вызова у группы быть не
    может: `change_percent="укажите процент"` — записка, а не вызов, и повтор
    падает на валидации типа. Непустой `call` обязан означать «выполнимо».
    """
    _mocks(group_goods=8, group_rows=16, derived_rows=1)

    group = _group(await _call(sale_param_id=38, new_price=2500))

    assert group["exceeds_limit"] is False, "по объёму вариант проходит"
    assert group["call"] is None
    assert "change_percent" in group["note"]


@pytest.mark.asyncio
@pytest.mark.parametrize("scope", ["row", "good"])
@respx.mock
async def test_addressed_preview_preserves_the_group_limit(scope):
    seen = _mocks(group_goods=501, group_rows=501)
    price = {"new_price": 2500} if scope == "row" else {"change_percent": 10}
    answer = await _call(sale_param_id=38, scope=scope, **price)
    assert answer["applied"] is False
    assert answer["scope"] == scope
    assert "из поля call выбранного варианта" in answer["next_step"]
    assert "call=null" in answer["next_step"]
    variants = {variant["scope"]: variant for variant in answer["variants"]}
    assert variants["row"]["call"]["confirm"] is True
    assert variants["good"]["call"]["confirm"] is True
    assert variants["group"] == {
        "scope": "group",
        "goods": 501,
        "rows": None,
        "writable_rows": None,
        "exceeds_limit": True,
        "call": None,
        "note": variants["group"]["note"],
    }
    assert "повторите вызов с" not in variants["group"]["note"]
    assert "501" in variants["group"]["note"] and "500" in variants["group"]["note"]
    assert [(_clause(request, "good_id") or {}).get("value") for request in seen] == [34]
    group_requests = [call.request for call in respx.calls if call.request.url.path == "/rest/api/good"]
    assert [int(request.url.params["offset"]) for request in group_requests] == [0]
    assert all(call.request.method == "GET" for call in respx.calls)


@pytest.mark.asyncio
@pytest.mark.parametrize("confirm", [False, True])
@respx.mock
async def test_explicit_group_still_fails_at_501_goods(confirm):
    _mocks(group_goods=501, group_rows=501)
    with pytest.raises(ToolInputError, match="501 records, above the 500"):
        await _call(sale_param_id=38, change_percent=10, scope="group", confirm=confirm)
    assert all(call.request.method == "GET" for call in respx.calls)


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", [
    "extra_item", "wrong_group", "failed_response", "short_page", "zero_id", "duplicate_id",
])
@respx.mock
async def test_bad_large_group_page_preserves_the_error(fault):
    _mocks(group_goods=501, group_rows=501)
    goods = [dict(_GOOD, id=34 + index) for index in range(100)]
    if fault == "extra_item":
        goods.append(None)
    elif fault == "wrong_group":
        goods[0]["group_id"] = 73
    elif fault == "short_page":
        goods = goods[:1]
    elif fault == "zero_id":
        goods[0]["id"] = 0
    elif fault == "duplicate_id":
        goods[1]["id"] = goods[0]["id"]
    respx.get(f"{BASE}/rest/api/good").respond(
        200, json={"success": fault != "failed_response", "data": {"good": goods, "totalCount": 501}},
    )

    with pytest.raises(ToolError) as error:
        await _call(sale_param_id=38, change_percent=10, scope="row")
    assert "above the 500" not in str(error.value)


@pytest.mark.asyncio
@pytest.mark.parametrize("group_size,offsets", [(2, [0]), (101, [0, 100])])
@respx.mock
async def test_confirmed_group_rejects_foreign_goods_before_any_write(group_size, offsets):
    seen = _mocks(group_goods=group_size, group_rows=group_size)
    goods = [dict(_GOOD, id=34 + index) for index in range(group_size)]
    goods[-1]["group_id"] = 73

    def page(request):
        offset = int(request.url.params["offset"])
        limit = int(request.url.params["limit"])
        return httpx.Response(200, json={"data": {
            "good": goods[offset:offset + limit], "totalCount": len(goods),
        }})

    respx.get(f"{BASE}/rest/api/good").mock(side_effect=page)

    with pytest.raises(ToolError, match="outside the requested group"):
        await _call(sale_param_id=38, change_percent=10, scope="group", confirm=True)

    group_requests = [call.request for call in respx.calls if call.request.url.path == "/rest/api/good"]
    assert [int(request.url.params["offset"]) for request in group_requests] == offsets
    assert [_clause(request, "good_id")["value"] for request in seen] == [34]
    assert all(call.request.method == "GET" for call in respx.calls)


@pytest.mark.asyncio
@pytest.mark.parametrize("scope,confirm", [("good", False), ("group", True)])
@respx.mock
async def test_oversized_sale_rows_for_one_good_still_fail(scope, confirm):
    _mocks(group_goods=2 if confirm else 1, group_rows=501)
    oversized_good = 35 if confirm else 34

    def _rows(request):
        good_id = _clause(request, "good_id")["value"]
        if good_id == oversized_good:
            rows = [dict(_ROW, id=100 + index, good_id=good_id) for index in range(100)]
            count = 501
        else:
            rows = [dict(_ROW)]
            count = 1
        return httpx.Response(200, json={"data": {"goodSaleParam": rows, "totalCount": count}})

    respx.get(f"{BASE}/rest/api/goodSaleParam").mock(side_effect=_rows)

    with pytest.raises(ToolInputError, match=rf"price rows of good {oversized_good}:.*501 records"):
        await _call(sale_param_id=38, change_percent=10, scope=scope, confirm=confirm)
    assert all(call.request.method == "GET" for call in respx.calls)


@pytest.mark.asyncio
@respx.mock
async def test_exactly_500_goods_keep_the_group_variant():
    _mocks(group_goods=500, group_rows=16)
    group = _group(await _call(sale_param_id=38, change_percent=10))
    assert group["goods"] == 500
    assert group["rows"] == 16
    assert group["call"]["confirm"] is True
    requests = [call.request for call in respx.calls if call.request.url.path == "/rest/api/good"]
    assert [int(request.url.params["offset"]) for request in requests] == [0, 100, 200, 300, 400]


@pytest.mark.asyncio
@pytest.mark.parametrize("scope", ["good", "group"])
@pytest.mark.parametrize("clinic_id", [0, 1])
@respx.mock
async def test_confirmation_keeps_the_preview_clinic_selection(scope, clinic_id):
    seen = _mocks(group_goods=1, group_rows=2)
    clinic_rows = [dict(_ROW), dict(_ROW, id=39, clinic_id=2)]

    def _rows(request):
        seen.append(request)
        clinic = _clause(request, "clinic_id")
        records = [row for row in clinic_rows if not clinic or row["clinic_id"] == clinic["value"]]
        if _clause(request, "price_formation"):
            records = []
        return httpx.Response(200, json={"data": {
            "goodSaleParam": records[:int(request.url.params["limit"])], "totalCount": len(records),
        }})

    writes = []
    by_id = {row["id"]: row for row in clinic_rows}

    def _read(request):
        row_id = int(request.url.path.rsplit("/", 1)[-1])
        return httpx.Response(200, json={"data": {"goodSaleParam": by_id[row_id]}})

    def _write(request):
        row_id = int(request.url.path.rsplit("/", 1)[-1])
        by_id[row_id]["price"] = json.loads(request.content)["price"]
        writes.append(by_id[row_id]["clinic_id"])
        return _read(request)

    respx.get(f"{BASE}/rest/api/goodSaleParam").mock(side_effect=_rows)
    for row_id in by_id:
        respx.get(f"{BASE}/rest/api/goodSaleParam/{row_id}").mock(side_effect=_read)
        respx.put(f"{BASE}/rest/api/goodSaleParam/{row_id}").mock(side_effect=_write)

    args = {"clinic_id": clinic_id} if clinic_id else {}
    expected_clinics = [clinic_id] if clinic_id else [1, 2]
    preview = await _call(sale_param_id=38, change_percent=10, scope=scope, **args)
    variant = next(variant for variant in preview["variants"] if variant["scope"] == scope)
    assert variant["rows"] == len(expected_clinics)
    assert variant["call"].get("clinic_id") == (clinic_id or None)
    answer = await _call(**variant["call"])
    assert answer["applied"] is True, answer
    assert writes == expected_clinics
    assert seen and all(
        (_clause(request, "clinic_id") or {}).get("value") == (clinic_id or None)
        for request in seen
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("price_changed", [False, True])
@respx.mock
async def test_row_confirmation_checks_preview_price(price_changed):
    _mocks(group_goods=501, group_rows=501)
    current = dict(_ROW)

    def _rows(request):
        clinic = _clause(request, "clinic_id")
        if clinic == {"property": "clinic_id", "operator": "=", "value": 1}:
            rows, count = [current], 1
        else:
            rows = [dict(_ROW, id=100 + index) for index in range(100)]
            count = 501
        return httpx.Response(200, json={"data": {"goodSaleParam": rows, "totalCount": count}})

    respx.get(f"{BASE}/rest/api/goodSaleParam").mock(side_effect=_rows)

    def _read(_request):
        return httpx.Response(200, json={"data": {"goodSaleParam": current}})

    def _write(request):
        current["price"] = json.loads(request.content)["price"]
        return _read(request)

    respx.get(f"{BASE}/rest/api/goodSaleParam/38").mock(side_effect=_read)
    write = respx.put(f"{BASE}/rest/api/goodSaleParam/38").mock(side_effect=_write)
    preview = await _call(sale_param_id=38, change_percent=10, clinic_id=1)
    hint = next(variant["call"] for variant in preview["variants"] if variant["scope"] == "row")
    assert hint["expected_price"] == preview["current_price"]
    assert hint["clinic_id"] == 1
    if price_changed:
        current["price"] = "2200.00"
        with pytest.raises(ToolInputError, match="expected_price does not match"):
            await _call(**hint)
        assert not write.called
    else:
        response = await _call(**hint)
        assert response["applied"] is True
        assert write.call_count == 1
        assert current["price"] == "2310.00"


@pytest.mark.asyncio
@respx.mock
async def test_group_total_change_between_pages_stops_the_preview():
    _mocks(group_goods=101, group_rows=4)
    first = [dict(_GOOD, id=34 + index) for index in range(100)]
    respx.get(f"{BASE}/rest/api/good").mock(side_effect=[
        httpx.Response(200, json={"data": {"good": first, "totalCount": 101}}),
        httpx.Response(200, json={"data": {"good": [dict(_GOOD, id=134)], "totalCount": 102}}),
    ])
    with pytest.raises(ToolError, match="changed totalCount"):
        await _call(sale_param_id=38, change_percent=10)


@pytest.mark.asyncio
@pytest.mark.parametrize("confirm", [False, True])
@respx.mock
async def test_addressed_price_scope_denial_precedes_rest(confirm):
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY, scopes=("inventory.read",))
    with headers, runtime, pytest.raises(ScopeDeniedToolError, match="Missing scopes: inventory.write"):
        await mcp.call_tool(
            "update_good_sale_price",
            {"sale_param_id": 38, "scope": "row", "confirm": confirm, "change_percent": 10},
        )
    assert not respx.calls



@pytest.mark.asyncio
@respx.mock
async def test_explicit_zero_total_tolerates_absent_or_null_rows():
    _mocks(group_goods=0, group_rows=0)
    respx.get(f"{BASE}/rest/api/good").respond(
        200, json={"success": True, "data": {"totalCount": 0}},
    )
    respx.get(f"{BASE}/rest/api/goodSaleParam").respond(
        200, json={"success": True, "data": {"goodSaleParam": None, "totalCount": 0}},
    )

    answer = await _call(sale_param_id=38, change_percent=10, scope="row", clinic_id=2)
    assert answer["applied"] is False
    variants = {variant["scope"]: variant for variant in answer["variants"]}
    assert variants["good"]["rows"] == 0
    assert variants["group"]["goods"] == 0
    assert variants["group"]["call"] is None
