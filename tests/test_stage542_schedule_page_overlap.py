"""Page integrity checks for doctor availability."""

import asyncio
import json

import httpx
import pytest
import respx
from fastmcp import Client
from fastmcp.exceptions import ToolError

from server import mcp
from tests.runtime_factories import patch_runtime_credentials
from tests.test_get_doctor_free_slots import API_KEY, BASE, DOMAIN, billing_mock
from token_scopes import SCOPE_ADMISSIONS_READ, SCOPE_ANALYTICS_READ, SCOPE_REFERENCE_READ
from tool_scope_security import visible_tools_for_scopes

DAY = "2026-04-10"
TOOL = "get_doctor_free_slots"
SCOPES = (SCOPE_ADMISSIONS_READ, SCOPE_ANALYTICS_READ)
ARGS = {"doctor_id": 777, "clinic_id": 1, "date_from": DAY, "date_to": DAY}
REPEATED = "Записи повторились на разных страницах"
PRIVATE_MARKER = "synthetic-private-timesheet-title"


def _shift(row_id, *, work=True):
    return {
        "id": row_id, "clinic_id": 1, "doctor_id": 777,
        "ttype": {"is_working_hours": int(work)},
        "begin_datetime": f"{DAY} 10:00:00", "end_datetime": f"{DAY} 10:30:00",
    }


def _visit(row_id, *, hour="14"):
    return {
        "id": row_id, "clinic_id": 1, "user_id": 777, "status": "accepted",
        "admission_date": f"{DAY} {hour}:00:00", "admission_length": "00:30:00",
    }


def _mock_pages(entity, pages, total):
    replies = []
    for page in pages:
        data = {entity: page}
        if total is not None:
            data["totalCount"] = total
        replies.append(httpx.Response(200, json={"success": True, "data": data}))
    return respx.get(f"{BASE}/rest/api/{entity}").mock(side_effect=replies)


async def _call(*, doctor_id=777, **overrides):
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY, scopes=SCOPES, is_depersonalized=True)
    with headers, runtime:
        async with Client(mcp) as client:
            return await client.call_tool(TOOL, {**ARGS, "doctor_id": doctor_id, **overrides}, raise_on_error=False)


def _assert_requests(route, offsets, entity, doctor_id=777):
    assert route.call_count == len(offsets)
    for call, offset in zip(route.calls, offsets, strict=True):
        query = call.request.url.params
        assert query["limit"] == "100"
        assert query["offset"] == str(offset)
        assert json.loads(query["sort"]) == [{"property": "id", "direction": "ASC"}]
        filters = {
            (clause["property"], clause["operator"].lower()): clause["value"]
            for clause in json.loads(query["filter"])
        }
        if entity == "timesheet":
            assert json.loads(query["parameters"]) == {"attach_timesheet_type": 1}
            expected = {
                ("doctor_id", "="): doctor_id, ("begin_datetime", "<"): "2026-04-11 00:00:00",
                ("end_datetime", ">"): "2026-04-10 00:00:00", ("clinic_id", "in"): [0, 1],
            }
        else:
            assert "parameters" not in query
            expected = {
                ("user_id", "="): doctor_id, ("admission_date", ">="): "2026-04-09 00:00:00",
                ("admission_date", "<"): "2026-04-11 00:00:00", ("clinic_id", "in"): [0, 1],
            }
        assert filters == expected


def _assert_failure(result, *phrases):
    assert result.is_error, result.structured_content
    assert result.structured_content is None
    text = " ".join(block.text for block in result.content)
    assert all(phrase in text for phrase in phrases)
    assert PRIVATE_MARKER not in text
    assert "total_slots" not in text
    assert "2026-04-10 10:00" not in text
    return text


@pytest.mark.asyncio
@pytest.mark.parametrize("repeat_id", [100, "100", "00100"], ids=["number", "decimal", "padded"])
@respx.mock
async def test_repeated_last_admission_cannot_release_busy_time(repeat_id):
    billing_mock()
    timesheet = _mock_pages("timesheet", [[_shift(77)]], 1)
    first = [_visit(i) for i in range(1, 101)]
    admission = _mock_pages("admission", [first, [_visit(repeat_id)]], 101)
    answer = await _call()
    _assert_failure(answer, REPEATED, "списка приёмов")
    _assert_requests(timesheet, [0], "timesheet")
    _assert_requests(admission, [0, 100], "admission")


@pytest.mark.asyncio
@pytest.mark.parametrize("total", [None, 102], ids=["unknown", "known"])
@pytest.mark.parametrize("entity", ["timesheet", "admission", "both"])
@respx.mock
async def test_cross_page_overlap_uses_independent_entity_sets(entity, total):
    billing_mock()
    work = [_shift(i) for i in range(1, 101)]
    visits = [_visit(str(i)) for i in range(1, 101)]
    time_pages = [work, [_shift("7"), _shift(101)]] if entity in ("timesheet", "both") else [[_shift(77)]]
    visit_pages = [visits, [_visit(7), _visit(101)]] if entity in ("admission", "both") else [[_visit(77)]]
    ts = _mock_pages("timesheet", time_pages, total if len(time_pages) == 2 else 1)
    adm = _mock_pages("admission", visit_pages, total if len(visit_pages) == 2 else 1)
    expected = {"timesheet": "табеля", "admission": "списка приёмов", "both": "табеля и списка приёмов"}
    text = _assert_failure(await _call(), REPEATED, expected[entity])
    if entity != "both":
        assert ("табеля" in text) is (entity == "timesheet")
        assert ("списка приёмов" in text) is (entity == "admission")
    _assert_requests(ts, [0, 100] if len(time_pages) == 2 else [0], "timesheet")
    _assert_requests(adm, [0, 100] if len(visit_pages) == 2 else [0], "admission")


@pytest.mark.asyncio
@respx.mock
async def test_nonadjacent_overlap_with_other_unusable_ids_is_detected():
    billing_mock()
    _mock_pages("timesheet", [[_shift(42)]], 1)
    first = [_visit(i) for i in range(1, 101)]
    second = [_visit(i) for i in range(101, 201)]
    last = [_visit(True), _visit(None), _visit(0), _visit("synthetic-nonnumeric"), _visit("007")]
    adm = _mock_pages("admission", [first, second, last], 205)
    _assert_failure(await _call(), REPEATED, "списка приёмов")
    _assert_requests(adm, [0, 100, 200], "admission")


@pytest.mark.asyncio
@pytest.mark.parametrize("entity", ["admission", "timesheet"])
@respx.mock
async def test_unparseable_row_with_overlap_keeps_insufficient_data(entity):
    billing_mock()
    if entity == "admission":
        _mock_pages("timesheet", [[_shift(55)]], 1)
        first = [_visit(i) for i in range(1, 101)]
        bad = dict(_visit("7"), admission_date="unparseable")
        _mock_pages("admission", [first, [bad]], 101)
    else:
        _mock_pages("admission", [[]], 0)
        first = [_shift(i) for i in range(1, 101)]
        bad = dict(_shift("7"), begin_datetime="unparseable")
        _mock_pages("timesheet", [first, [bad]], 101)
    result = await _call()
    assert not result.is_error
    data = result.structured_content
    assert data["empty_reason"] == "insufficient_data"
    assert data["slots"] == [] and data["total_slots"] == 0
    assert data["diagnostics"][f"skipped_{entity}s"] == 1
    assert data["diagnostics"]["working_intervals"] == 1


@pytest.mark.asyncio
@respx.mock
async def test_unknown_type_with_overlap_keeps_timesheet_remedy():
    billing_mock()
    first = [_shift(i) for i in range(1, 101)]
    first[0] = dict(first[0], ttype={}, title=PRIVATE_MARKER)
    timesheet = _mock_pages("timesheet", [first, [_shift("7")]], 101)
    _mock_pages("admission", [[]], 0)
    text = _assert_failure(await _call(), "timesheet_types", "work_title")
    assert REPEATED not in text
    _assert_requests(timesheet, [0, 100], "timesheet")


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["early-empty", "full-repeat"])
@respx.mock
async def test_existing_later_pagination_refusal_has_priority(kind):
    billing_mock()
    _mock_pages("timesheet", [[_shift(4)]], 1)
    first = [_visit(i) for i in range(1, 101)]
    if kind == "early-empty":
        rest = [[_visit("7")], []]
        total, offsets, expected = 102, [0, 100, 101], "pagination ended before totalCount"
    else:
        rest = [[_visit(i) for i in range(100, 200)], first]
        total, offsets, expected = 300, [0, 100, 200], "pagination made no progress"
    route = _mock_pages("admission", [first, *rest], total)
    text = _assert_failure(await _call(), expected)
    assert REPEATED not in text
    _assert_requests(route, offsets, "admission")


@pytest.mark.asyncio
@pytest.mark.parametrize("is_booked", [False, True])
@respx.mock
async def test_clean_pages_and_same_id_in_two_entities_preserve_windows(is_booked):
    billing_mock()
    time = _mock_pages("timesheet", [[_shift(1)]], 1)
    first = [_visit(i) for i in range(1, 101)]
    first[1] = _visit(1)
    last = _visit(101, hour="10" if is_booked else "14")
    admission = _mock_pages("admission", [first, [last]], 101)
    answer = await _call()
    assert not answer.is_error
    result = answer.structured_content
    expected = [{"start": f"{DAY}T10:00:00", "end": f"{DAY}T10:30:00", "duration_min": 30, "clinic_id": 1}]
    assert result["total_slots"] == int(not is_booked)
    assert result["slots"] == ([] if is_booked else expected)
    assert result.get("empty_reason") == ("fully_booked" if is_booked else None)
    _assert_requests(time, [0], "timesheet")
    _assert_requests(admission, [0, 100], "admission")


@pytest.mark.asyncio
@respx.mock
async def test_clean_short_pages_keep_gaps_in_ids_when_count_present():
    billing_mock()
    _mock_pages("timesheet", [[_shift(4)]], 1)
    admission = _mock_pages("admission", [[_visit(1), _visit(4)], [_visit(709)]], 3)
    result = await _call()
    assert not result.is_error
    assert result.structured_content["total_slots"] == 1
    _assert_requests(admission, [0, 2], "admission")


@pytest.mark.asyncio
@pytest.mark.parametrize("parallel", [False, True], ids=["sequential", "parallel"])
@respx.mock
async def test_distinct_invocations_keep_their_own_ids(parallel):
    billing_mock()
    ts = respx.get(f"{BASE}/rest/api/timesheet").mock(
        side_effect=lambda _request: httpx.Response(200, json={
            "success": True, "data": {"timesheet": [_shift(1)], "totalCount": 1},
        }),
    )
    adm = respx.get(f"{BASE}/rest/api/admission").mock(
        side_effect=lambda _request: httpx.Response(200, json={
            "success": True, "data": {"admission": [_visit(1)], "totalCount": 1},
        }),
    )
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY, scopes=SCOPES)
    with headers, runtime:
        async with Client(mcp) as client:
            first = client.call_tool(TOOL, ARGS, raise_on_error=False)
            second = client.call_tool(TOOL, {**ARGS, "doctor_id": 778}, raise_on_error=False)
            results = await asyncio.gather(first, second) if parallel else [await first, await second]
    assert all(not result.is_error and result.structured_content["total_slots"] == 1 for result in results)
    assert ts.call_count == adm.call_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("scope", SCOPES)
@respx.mock
async def test_missing_either_scope_refuses_before_rest(scope):
    resolver = billing_mock()
    ts = respx.get(f"{BASE}/rest/api/timesheet").mock(return_value=httpx.Response(200))
    adm = respx.get(f"{BASE}/rest/api/admission").mock(return_value=httpx.Response(200))
    granted = (scope, SCOPE_REFERENCE_READ)
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY, scopes=granted)
    with headers, runtime, pytest.raises(ToolError, match="Missing scopes"):
        await mcp.call_tool(TOOL, ARGS)
    assert not resolver.called and not ts.called and not adm.called
    tools = await mcp.list_tools()
    assert TOOL in {tool.name for tool in visible_tools_for_scopes(tools, SCOPES)}
    assert TOOL not in {tool.name for tool in visible_tools_for_scopes(tools, granted)}


@pytest.mark.asyncio
@pytest.mark.parametrize("entity", ["timesheet", "admission"])
@pytest.mark.parametrize("limit_case", ["unknown-at-cap", "known-over-cap", "over-cap-with-overlap"])
@respx.mock
async def test_page_caps_are_preserved(entity, limit_case):
    billing_mock()
    make = _shift if entity == "timesheet" else _visit
    records = [make(i) for i in range(1, 3002)]
    if limit_case == "known-over-cap":
        pages, offsets, count = [records[:100]], [0], 3001
    else:
        pages = [records[i:i + 100] for i in range(0, 3000, 100)]
        offsets = list(range(0, 3001, 100))
        count = None
        if limit_case == "over-cap-with-overlap":
            pages[1][0] = records[99]
            pages.append(records[-1:])
        else:
            pages.append([])
    changed = _mock_pages(entity, pages, count)
    if entity == "timesheet":
        _mock_pages("admission", [[]], 0)
    else:
        _mock_pages("timesheet", [[_shift(1)]], 1)
    result = await _call()
    if limit_case == "unknown-at-cap":
        assert not result.is_error
        assert result.structured_content["total_slots"] == 1
    else:
        text = _assert_failure(result, "exceeds max_rows=3000")
        assert REPEATED not in text
    _assert_requests(changed, offsets, entity)
