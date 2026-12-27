"""Contract checks for confirmed totals in the daily schedule."""

import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock

import httpx
import pytest
import respx
from fastmcp import Client
from fastmcp.exceptions import ToolError

from server import mcp
from tests.test_convenience_tools import BASE, bearer_runtime_patch, billing_mock

DAY = "2026-04-10"
UNCONFIRMED = (
    "Не удалось подтвердить полноту страницы расписания. "
    "Сверьте день в расписании клиники по тем же врачу и филиалу"
)
SOURCE_MARKER = "synthetic-private-upstream-detail"


def _rows(count, offset=0):
    start = datetime.fromisoformat(f"{DAY} 09:00:00")
    return [
        {"id": 8000 + index, "admission_date": str(start + timedelta(minutes=index)), "user_id": 5}
        for index in range(offset, offset + count)
    ]


async def _call(payload, *, limit=100, offset=0, masked=False, tool="get_daily_schedule", status=200):
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/admission").mock(return_value=httpx.Response(status, json=payload))
    headers, runtime = bearer_runtime_patch(is_depersonalized=masked)
    args = {"date": DAY, "doctor_id": 5, "clinic_id": 2, "limit": limit, "offset": offset}
    if tool == "get_client_upcoming_visits":
        args = {"client_id": 7, "date_from": DAY, "limit": limit}
    with headers, runtime:
        async with Client(mcp) as client:
            result = await client.call_tool(tool, args, raise_on_error=False)
    assert route.call_count == 1
    return result


def _assert_refused(result):
    assert result.is_error, result.structured_content
    assert result.structured_content is None
    text = " ".join(block.text for block in result.content)
    assert UNCONFIRMED in text
    assert SOURCE_MARKER not in text
    assert "totalCount" not in text
    assert "next_offset" not in text
    assert "has_more" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("shape", ["admission", "admissions", "legacy"])
@pytest.mark.parametrize("limit", [1, 20, 100])
@pytest.mark.parametrize("offset_is_limit", [False, True])
@pytest.mark.parametrize("has_remaining", [False, True], ids=["known-only-to-test-end", "known-only-to-test-more"])
@respx.mock
async def test_daily_schedule_without_total_has_no_false_end(shape, limit, offset_is_limit, has_remaining):
    offset = limit if offset_is_limit else 0
    specimen = _rows(offset + limit + has_remaining)
    rows = specimen[offset:offset + limit]
    data = rows if shape == "legacy" else {shape: rows}
    result = await _call({"success": True, "data": data}, limit=limit, offset=offset)
    _assert_refused(result)


@pytest.mark.asyncio
@pytest.mark.parametrize(("payload", "offset"), [
    pytest.param({"data": {"totalCount": 0}}, 0, id="absent-array"),
    pytest.param({"success": False, "data": {"admission": [], "totalCount": 0}}, 0, id="explicit-false"),
    pytest.param({"success": False, "data": {"admission": [None], "totalCount": {}}}, 0, id="false-before-projection"),
    pytest.param({"data": {"admission": {}, "admissions": "bad", "totalCount": 0}}, 0, id="non-array-fields"),
    pytest.param({"totalCount": 100, "data": {"admission": []}}, 0, id="root-only"),
    pytest.param({"totalCount": 0, "data": []}, 0, id="legacy-with-root-total"),
    pytest.param({"data": {"admissions": [], "totalCount": None}}, 0, id="unknown-empty"),
    pytest.param({"data": {"admissions": _rows(1)}}, 1, id="unknown-short"),
    pytest.param({"data": {"admission": _rows(1), "totalCount": 0}}, 0, id="less-than-first-page"),
    pytest.param({"data": {"admission": _rows(1), "totalCount": 5}}, 5, id="equal-to-offset"),
    pytest.param({"data": {"admissions": _rows(3), "totalCount": 7}}, 5, id="between-offset-and-end"),
    pytest.param({"data": {"admissions": _rows(2), "totalCount": 2}}, 5, id="less-than-offset"),
])
@respx.mock
async def test_daily_schedule_refuses_unconfirmed_envelopes(payload, offset):
    result = await _call({**payload, "message": SOURCE_MARKER}, offset=offset)
    _assert_refused(result)


@pytest.mark.asyncio
@pytest.mark.parametrize("shape", ["admission", "admissions"])
@pytest.mark.parametrize("limit", [1, 20, 100])
@pytest.mark.parametrize("offset_is_limit", [False, True])
@pytest.mark.parametrize("total", [None, SOURCE_MARKER], ids=["null", "nonnumeric"])
@pytest.mark.parametrize("full", [True, False], ids=["full", "short"])
@respx.mock
async def test_daily_schedule_refuses_null_and_nonnumeric_total(shape, limit, offset_is_limit, total, full):
    offset = limit if offset_is_limit else 0
    rows = _rows(limit if full else limit - 1, offset)
    result = await _call({"data": {shape: rows, "totalCount": total}}, limit=limit, offset=offset)
    _assert_refused(result)


@pytest.mark.asyncio
@pytest.mark.parametrize("total", [
    pytest.param(False, id="false"), pytest.param(True, id="true"),
    pytest.param(-1, id="negative"), pytest.param("-1", id="negative-string"),
    pytest.param("+1", id="positive-sign"), pytest.param(" 1", id="whitespace"),
    pytest.param("1\n", id="newline"), pytest.param("١", id="unicode"),
    pytest.param(1.0, id="float"), pytest.param("1.0", id="decimal-string"),
    pytest.param("1e2", id="exponent"), pytest.param("", id="empty-string"),
    pytest.param("1\0", id="nul"), pytest.param("9" * 5000, id="over-int-limit"),
    pytest.param([], id="list"), pytest.param({}, id="dict"),
])
@respx.mock
async def test_daily_schedule_refuses_other_invalid_totals(total):
    result = await _call({"data": {"admission": _rows(1), "totalCount": total}})
    _assert_refused(result)


def _published_rows(rows):
    return [
        {"id": row["id"], "admission_date": row["admission_date"], "doctor_id": row["user_id"]}
        for row in rows
    ]


def _expected(rows, total, limit, offset):
    returned = len(rows)
    end = offset + returned
    truncated = total > end
    limited = truncated and end > 10000
    stalled = truncated and not rows
    has_more = truncated and not limited and not stalled
    return {
        "success": True,
        "date": DAY,
        "limit": limit,
        "offset": offset,
        "returnedCount": returned,
        "totalCount": total,
        "has_more": has_more,
        "next_offset": end if has_more else None,
        "pagination_limit_reached": limited,
        "pagination_stalled": stalled,
        "truncated": truncated,
        "data": {"admission": [dict(row, doctor_name="[user:5:first_name]") for row in _published_rows(rows)], "totalCount": total},
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("shape", ["admission", "admissions"])
@pytest.mark.parametrize("limit", [1, 20, 100])
@pytest.mark.parametrize("offset_is_limit", [False, True])
@pytest.mark.parametrize("total_as_text", [False, True])
@pytest.mark.parametrize("has_remaining", [False, True])
@respx.mock
async def test_daily_schedule_known_total_retains_full_result(shape, limit, offset_is_limit, total_as_text, has_remaining):
    offset = limit if offset_is_limit else 0
    total = offset + limit + has_remaining
    rows = _rows(limit, offset)
    supplied = str(total) if total_as_text else total
    result = await _call({"data": {shape: rows, "totalCount": supplied}},
                         limit=limit, offset=offset, masked=total_as_text)
    assert not result.is_error
    expected = _expected(rows, total, limit, offset)
    assert result.structured_content == expected
    assert json.loads(result.content[0].text) == expected
    assert type(result.structured_content["totalCount"]) is int


@pytest.mark.asyncio
@pytest.mark.parametrize(("offset", "count", "supplied"), [
    (0, 0, 0), (0, 0, "0"), (0, 2, "002"), (4, 0, 7), (7, 0, 7), (8, 0, 7),
    (4, 1, 5), (4, 1, 6), (9999, 1, 10001), (10000, 1, 10002),
])
@respx.mock
async def test_daily_schedule_preserves_known_pagination_boundaries(offset, count, supplied):
    rows = _rows(count)
    result = await _call({"data": {"admission": rows, "totalCount": supplied}}, offset=offset)
    assert not result.is_error
    assert result.structured_content == _expected(rows, int(supplied), 100, offset)


@pytest.mark.asyncio
@pytest.mark.parametrize("primary", [[], {"invalid": True}, _rows(1)])
@respx.mock
async def test_daily_schedule_selects_existing_array(primary):
    plural = _rows(1, 1)
    result = await _call({"data": {"admission": primary, "admissions": plural, "totalCount": 1}})
    assert not result.is_error
    assert result.structured_content == _expected(primary if primary == _rows(1) else plural, 1, 100, 0)


@pytest.mark.asyncio
@pytest.mark.parametrize("known_issue", [False, True])
@respx.mock
async def test_daily_schedule_redacts_failure_at_reporting_boundary(monkeypatch, known_issue):
    async def augment(tool_name, credentials, error):
        assert tool_name == "get_daily_schedule"
        assert error.args == (UNCONFIRMED + ".",)
        assert error.__cause__ is None and error.__context__ is None
        return ToolError(f"{error} Safe hint") if known_issue else error

    service = AsyncMock(side_effect=augment)
    monkeypatch.setattr("tools.augment_tool_error", service)
    payload = {"success": False, "data": {"admission": [{"description": SOURCE_MARKER}],
                                         "totalCount": SOURCE_MARKER}, "message": SOURCE_MARKER}
    result = await _call(payload)
    _assert_refused(result)
    service.assert_awaited_once()
    assert ("Safe hint" in result.content[0].text) is known_issue


@pytest.mark.asyncio
@pytest.mark.parametrize("rows", [[], _rows(1)])
@pytest.mark.parametrize("shape", ["admission", "admissions", "legacy"])
@respx.mock
async def test_upcoming_visits_preserves_compatibility_without_total(rows, shape):
    data = rows if shape == "legacy" else {shape: rows}
    result = await _call({"data": data}, tool="get_client_upcoming_visits")
    assert not result.is_error
    assert result.structured_content == {
        "success": True, "data": {"admission": _published_rows(rows), "totalCount": len(rows)},
    }


@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_preserves_http_403():
    result = await _call({"success": False, "data": {}}, status=403)
    assert result.is_error
    assert "Access forbidden" in result.content[0].text
    assert UNCONFIRMED not in result.content[0].text
