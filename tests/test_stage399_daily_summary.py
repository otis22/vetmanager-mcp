"""Bounded daily aggregate: privacy, completeness, and access guards."""

from unittest.mock import AsyncMock
from datetime import date as Date
import json

import pytest

from server import mcp
from tests.runtime_factories import patch_runtime_credentials


async def _call(args, *, scopes=None, tool_name="get_admissions_daily_summary"):
    options = {} if scopes is None else {"scopes": scopes}
    headers, runtime = patch_runtime_credentials(
        "testclinic", "test-key-mock", bearer_token="mock", bearer_token_id=1,
        connection_id=1, **options,
    )
    with headers, runtime:
        return (await mcp.call_tool(tool_name, args)).structured_content


@pytest.mark.asyncio
async def test_daily_summary_bounded_and_no_personal_rows(monkeypatch):
    import tools.admission as admission

    async def page(_path, *, limit, offset, **_kwargs):
        assert limit == 100
        rows = [{"id": offset + i + 1, "status": "save" if i % 2 else "accepted",
                 "client": {"cell_phone": "+7 999 123 45 67"}, "description": "secret"}
                for i in range(100)]
        return {"success": True, "data": {"admission": rows, "totalCount": 600}}

    mock = AsyncMock(side_effect=page)
    monkeypatch.setattr(admission, "crud_list", mock)
    result = await _call({"date": "2026-10-16"})
    assert mock.await_count == 5
    assert result["processed_count"] == 500
    assert result["total_count"] == 600
    assert result["truncated"] is True and result["complete"] is False
    assert result["status_counts"] == {"accepted": 250, "save": 250}
    assert len(json.dumps(result).encode()) < 1000
    assert not any(key in result for key in ("admission", "client", "description", "rows"))
    assert "+7 999" not in str(result)


@pytest.mark.asyncio
async def test_daily_summary_complete_and_scope(monkeypatch):
    import tools.admission as admission
    mock = AsyncMock(return_value={"success": True, "data": {
        "admission": [{"id": 1, "status": "save"}], "totalCount": 1,
    }})
    monkeypatch.setattr(admission, "crud_list", mock)
    result = await _call({"date": "2026-10-16"})
    assert result["processed_count"] == 1
    assert result["complete"] is True and result["truncated"] is False
    assert mock.await_count == 1
    mock.reset_mock()
    with pytest.raises(Exception):
        await _call({"date": "2026-10-16"}, scopes=())
    mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_daily_summary_registered_and_visible():
    from tool_access_registry import TOOL_REQUIRED_SCOPES
    from tool_scope_security import visible_tools_for_scopes
    assert "get_admissions_daily_summary" in TOOL_REQUIRED_SCOPES
    tools = await mcp.list_tools()
    names = {tool.name for tool in tools}
    assert "get_admissions_daily_summary" in names
    assert "get_admissions_daily_summary" not in {
        tool.name for tool in visible_tools_for_scopes(tools, ())
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["duplicate", "failed_page", "premature_empty", "premature_short"])
async def test_daily_summary_fails_closed_on_page_drift(monkeypatch, failure):
    import tools.admission as admission

    async def page(_path, *, offset, **_kwargs):
        if offset == 0:
            return {"success": True, "data": {"admission": [
                {"id": i + 1, "status": "save"} for i in range(100)
            ], "totalCount": 150}}
        if failure == "failed_page":
            return {"success": False, "message": "upstream error"}
        if failure == "premature_empty":
            return {"success": True, "data": {"admission": [], "totalCount": 150}}
        if failure == "premature_short":
            return {"success": True, "data": {
                "admission": [{"id": 101, "status": "save"}], "totalCount": 150,
            }}
        return {"success": True, "data": {"admission": [
            {"id": i + 1, "status": "save"} for i in range(50)
        ], "totalCount": 150}}

    monkeypatch.setattr(admission, "crud_list", AsyncMock(side_effect=page))
    with pytest.raises(Exception, match="Daily summary"):
        await _call({"date": "2026-10-16"})


@pytest.mark.asyncio
async def test_daily_summary_unknown_total_and_status_bucket(monkeypatch):
    import tools.admission as admission
    mock = AsyncMock(return_value={"success": True, "data": {"admission": [
        {"id": 1, "status": "person@example.test"},
    ]}})
    monkeypatch.setattr(admission, "crud_list", mock)
    result = await _call({"date": "2026-10-16"})
    assert result["total_count"] is None
    assert result["complete"] is True
    assert result["status_counts"] == {"other": 1}
    assert "person@example.test" not in str(result)


@pytest.mark.asyncio
async def test_daily_summary_uses_clinic_day_and_filter(monkeypatch):
    import tools.admission as admission
    today = AsyncMock(return_value=Date(2026, 10, 17))
    mock = AsyncMock(return_value={"success": True, "data": {
        "admission": [], "totalCount": 0,
    }})
    monkeypatch.setattr(admission, "clinic_local_today", today)
    monkeypatch.setattr(admission, "crud_list", mock)
    result = await _call({"date": "today", "clinic_id": 7})
    today.assert_awaited_once_with(7, relative=True)
    assert result["date"] == "2026-10-17"
    assert any(item.property == "clinic_id" for item in mock.call_args.kwargs["filters"])


@pytest.mark.asyncio
async def test_daily_summary_rejects_contradictory_more_flag(monkeypatch):
    import tools.admission as admission
    monkeypatch.setattr(admission, "crud_list", AsyncMock(return_value={
        "success": True, "data": {"admission": [{"id": 1, "status": "save"}],
                                  "has_more": True},
    }))
    with pytest.raises(Exception, match="Daily summary"):
        await _call({"date": "2026-10-16"})


@pytest.mark.asyncio
@pytest.mark.parametrize("later_total", ["missing", None, 101])
async def test_daily_summary_rejects_total_metadata_drift(monkeypatch, later_total):
    import tools.admission as admission

    async def page(_path, *, offset, **_kwargs):
        return {"success": True, "data": {
            "admission": [{"id": offset + i + 1, "status": "save"}
                          for i in range(100 if offset == 0 else 1)],
            **({"totalCount": 102} if offset == 0 else
               {} if later_total == "missing" else {"totalCount": later_total}),
        }}

    monkeypatch.setattr(admission, "crud_list", AsyncMock(side_effect=page))
    with pytest.raises(Exception, match="Daily summary"):
        await _call({"date": "2026-10-16"})


@pytest.mark.asyncio
@pytest.mark.parametrize(("total", "reported", "pages", "complete"), [
    (0, True, 1, True),
    (100, True, 1, True),
    (100, False, 2, True),
    (101, True, 2, True),
    (101, False, 2, True),
    (500, True, 5, True),
    (500, False, 5, False),
    (501, True, 5, False),
])
async def test_daily_summary_observed_coverage(monkeypatch, total, reported, pages, complete):
    import tools.admission as admission

    async def page(_path, *, limit, offset, **_kwargs):
        rows = [{"id": i + 1, "status": "save"}
                for i in range(offset, min(offset + limit, total))]
        data = {"admission": rows}
        if reported:
            data["totalCount"] = total
        elif total == 101 and offset == 0:
            data["has_more"] = True
        return {"success": True, "data": data}

    mock = AsyncMock(side_effect=page)
    monkeypatch.setattr(admission, "crud_list", mock)
    result = await _call({"date": "2026-10-16"})
    assert [call.kwargs["offset"] for call in mock.await_args_list] == list(range(0, pages * 100, 100))
    assert result["processed_count"] == min(total, 500)
    assert result["total_count"] == (total if reported else None)
    assert result["status_counts"] == ({"save": min(total, 500)} if total else {})
    assert result["complete"] is complete and result["truncated"] is not complete
    assert set(result["limitations"]) == (
        ({"page_limit"} if not complete else set())
        | ({"no_consistent_snapshot"} if pages > 1 else set())
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("flag_location", ["envelope", "data"])
@pytest.mark.parametrize("flag_name", ["has_more", "truncated"])
async def test_daily_summary_rejects_empty_page_after_explicit_continuation(
    monkeypatch, flag_location, flag_name,
):
    import tools.admission as admission

    data = {"admission": [{"id": i + 1} for i in range(100)]}
    first = {"success": True, "data": data}
    target = first if flag_location == "envelope" else data
    target[flag_name] = True
    empty = {"success": True, "data": {"admission": []}}
    monkeypatch.setattr(admission, "crud_list", AsyncMock(side_effect=[first, empty]))
    with pytest.raises(Exception, match="Daily summary"):
        await _call({"date": "2026-10-16"})


@pytest.mark.asyncio
@pytest.mark.parametrize(("args", "expected"), [
    ({}, [("id", "ASC")]),
    ({"date": "2026-10-16"}, [("admission_date", "ASC"), ("id", "ASC")]),
    ({"date": "2026-10-16", "sort": []}, [("id", "ASC")]),
    ({"filter": [{"property": "admission_date", "operator": "=", "value": "2026-10-16"}]},
     [("id", "ASC")]),
    ({"sort": [{"property": "admission_date", "direction": "desc"}]},
     [("admission_date", "DESC"), ("id", "ASC")]),
    ({"sort": [{"property": "id", "direction": "DESC"}, {"property": "admission_date"}]},
     [("id", "DESC"), ("admission_date", "ASC")]),
])
async def test_admissions_sends_stable_sort(monkeypatch, args, expected):
    import tools.admission as admission

    mock = AsyncMock(return_value={"success": True, "data": {"admission": []}})
    monkeypatch.setattr(admission, "crud_list", mock)
    await _call(args, tool_name="get_admissions")
    sort = mock.await_args.kwargs["sort"]
    assert [(item["property"], item["direction"]) for item in sort] == expected


@pytest.mark.asyncio
async def test_admissions_equal_dates_across_pages_with_status_filter(monkeypatch):
    import tools.admission as admission

    async def page(_path, *, limit, offset, sort, filters, **_kwargs):
        assert any(item.property == "status" and item.value == "accepted" for item in filters)
        ids = [1, 2, 3, 4] if sort[-1]["property"] == "id" else (
            [1, 2, 3, 4] if offset == 0 else [1, 3, 2, 4]
        )
        return {"success": True, "data": {"admission": [
            {"id": record_id, "admission_date": "2026-10-16 12:00:00", "status": "accepted"}
            for record_id in ids[offset:offset + limit]
        ], "totalCount": 4}}

    monkeypatch.setattr(admission, "crud_list", AsyncMock(side_effect=page))
    ids = []
    for offset in (0, 2):
        result = await _call({
            "date": "2026-10-16", "status": "accepted", "limit": 2, "offset": offset,
        }, tool_name="get_admissions")
        ids.extend(row["id"] for row in result["data"]["admission"])
    assert ids == [1, 2, 3, 4]
