"""E2E mock tests for get_doctor_free_slots (Stage 80)."""

import asyncio
import json
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx

from server import mcp
from tests.runtime_factories import patch_runtime_credentials

DOMAIN = "testclinic"
API_KEY = "test-key-mock"
BASE = "https://testclinic.vetmanager.cloud"


def billing_mock():
    return respx.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").mock(
        return_value=httpx.Response(200, json={"data": {"url": BASE}})
    )


def bearer_runtime_patch():
    return patch_runtime_credentials(
        DOMAIN,
        API_KEY,
        bearer_token="mock-token",
        bearer_token_id=1,
        connection_id=1,
    )




@pytest.mark.asyncio
@respx.mock
async def test_missing_doctor_id_rejected():
    billing_mock()
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(Exception) as exc_info:
            await mcp.call_tool("get_doctor_free_slots", {"doctor_id": 0})
    assert "doctor_id" in str(exc_info.value)


@pytest.mark.asyncio
@respx.mock
async def test_range_over_31_days_rejected():
    billing_mock()
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(Exception) as exc_info:
            await mcp.call_tool(
                "get_doctor_free_slots",
                {
                    "doctor_id": 1,
                    "date_from": "2026-04-01",
                    "date_to": "2026-05-15",
                },
            )
    assert "31 days" in str(exc_info.value)


@pytest.mark.asyncio
@respx.mock
async def test_reversed_range_rejected():
    billing_mock()
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(Exception) as exc_info:
            await mcp.call_tool(
                "get_doctor_free_slots",
                {
                    "doctor_id": 1,
                    "date_from": "2026-04-10",
                    "date_to": "2026-04-01",
                },
            )
    assert ">= date_from" in str(exc_info.value) or "date_to" in str(exc_info.value)


@pytest.mark.asyncio
@respx.mock
async def test_bad_slot_minutes_rejected():
    billing_mock()
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(Exception) as exc_info:
            await mcp.call_tool(
                "get_doctor_free_slots",
                {"doctor_id": 1, "slot_minutes": 1},
            )
    assert "slot_minutes" in str(exc_info.value)




@pytest.mark.asyncio
@respx.mock
async def test_empty_timesheet_returns_no_slots():
    billing_mock()
    respx.get(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(
            200,
            json={"success": True, "data": {"totalCount": 0, "timesheet": []}},
        )
    )
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={"success": True, "data": {"totalCount": 0, "admission": []}},
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_doctor_free_slots",
            {
                "doctor_id": 1,
                "date_from": "2026-04-10",
                "date_to": "2026-04-10",
            },
        )
    data = result.structured_content
    assert data["total_slots"] == 0
    assert data["slots"] == []
    assert data["empty_reason"] == "no_working_shift"


@pytest.mark.asyncio
@respx.mock
async def test_no_admissions_full_timesheet_chunked():
    """9:00–11:00 work, no admissions, 30-min slots → 4 slots."""
    billing_mock()
    respx.get(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 2,
                    "timesheet": [
                        {
                            "id": 1,
                            "doctor_id": 1,
                            "ttype": {"id": 2, "is_working_hours": 1},
                            "begin_datetime": "2026-04-10 09:00:00",
                            "end_datetime": "2026-04-10 11:00:00",
                            "clinic_id": 1,
                            "all_day": 0,
                            "night": 0,
                        },
                        {
                            "id": 2,
                            "doctor_id": 1,
                            "ttype": {"id": 3, "is_working_hours": 0},
                            "begin_datetime": "2026-04-10 11:00:00",
                            "end_datetime": "2026-04-10 12:00:00",
                            "clinic_id": 1,
                        },
                    ],
                },
            },
        )
    )
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={"success": True, "data": {"totalCount": 0, "admission": []}},
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_doctor_free_slots",
            {
                "doctor_id": 1,
                "date_from": "2026-04-10",
                "date_to": "2026-04-10",
                "slot_minutes": 30,
            },
        )
    data = result.structured_content
    assert data["diagnostics"]["working_timesheet_rows"] == 1
    assert data["diagnostics"]["nonworking_timesheet_rows"] == 1
    assert data["diagnostics"]["working_intervals"] == 1
    assert data["total_slots"] == 4
    assert data["slots"][0]["start"] == "2026-04-10T09:00:00"
    assert data["slots"][0]["duration_min"] == 30
    assert data["slots"][-1]["end"] == "2026-04-10T11:00:00"
    assert all(s["clinic_id"] == 1 for s in data["slots"])


@pytest.mark.asyncio
@respx.mock
async def test_admission_blocks_slots():
    """Admission from 10:00 for 30min blocks one slot."""
    billing_mock()
    respx.get(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "timesheet": [
                        {
                            "id": 1,
                            "doctor_id": 1,
                            "ttype": {"id": 2, "is_working_hours": 1},
                            "begin_datetime": "2026-04-10 09:00:00",
                            "end_datetime": "2026-04-10 11:00:00",
                            "clinic_id": 1,
                        }
                    ],
                },
            },
        )
    )
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "admission": [
                        {
                            "id": 100,
                            "admission_date": "2026-04-10 10:00:00",
                            "admission_length": "00:30:00",
                            "user_id": 1,
                            "status": "accepted",
                        }
                    ],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_doctor_free_slots",
            {
                "doctor_id": 1,
                "date_from": "2026-04-10",
                "date_to": "2026-04-10",
                "slot_minutes": 30,
            },
        )
    data = result.structured_content
    assert data["total_slots"] == 3
    starts = [s["start"] for s in data["slots"]]
    assert "2026-04-10T10:00:00" not in starts
    assert "2026-04-10T10:30:00" in starts


@pytest.mark.asyncio
@respx.mock
async def test_deleted_admission_ignored():
    """Deleted/not_approved admissions don't block slots."""
    billing_mock()
    respx.get(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "timesheet": [
                        {
                            "id": 1,
                            "doctor_id": 1,
                            "ttype": {"id": 2, "is_working_hours": 1},
                            "begin_datetime": "2026-04-10 09:00:00",
                            "end_datetime": "2026-04-10 10:00:00",
                            "clinic_id": 1,
                        }
                    ],
                },
            },
        )
    )
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 2,
                    "admission": [
                        {
                            "id": 100,
                            "admission_date": "2026-04-10 09:00:00",
                            "admission_length": "00:30:00",
                            "user_id": 1,
                            "status": "deleted",
                        },
                        {
                            "id": 101,
                            "admission_date": "2026-04-10 09:30:00",
                            "admission_length": "00:30:00",
                            "user_id": 1,
                            "status": "not_approved",
                        },
                    ],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_doctor_free_slots",
            {
                "doctor_id": 1,
                "date_from": "2026-04-10",
                "date_to": "2026-04-10",
                "slot_minutes": 30,
            },
        )
    data = result.structured_content
    assert data["total_slots"] == 2


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("admission_length", ["00:00:00", "00:0:5"])
async def test_admission_length_zero_fallback(admission_length):
    """admission_length='00:00:00' falls back to slot_minutes duration."""
    billing_mock()
    respx.get(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "timesheet": [
                        {
                            "id": 1,
                            "doctor_id": 1,
                            "ttype": {"id": 2, "is_working_hours": 1},
                            "begin_datetime": "2026-04-10 09:00:00",
                            "end_datetime": "2026-04-10 10:00:00",
                            "clinic_id": 1,
                        }
                    ],
                },
            },
        )
    )
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "admission": [
                        {
                            "id": 100,
                            "admission_date": "2026-04-10 09:00:00",
                            "admission_length": admission_length,
                            "user_id": 1,
                            "status": "accepted",
                        }
                    ],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_doctor_free_slots",
            {
                "doctor_id": 1,
                "date_from": "2026-04-10",
                "date_to": "2026-04-10",
                "slot_minutes": 30,
            },
        )
    data = result.structured_content
    assert data["total_slots"] == 1
    assert data["slots"][0]["start"] == "2026-04-10T09:30:00"
    assert data["diagnostics"]["admission_duration_fallbacks"] == 1
    assert "текущ" in data["calculation_basis"]


@pytest.mark.asyncio
@respx.mock
async def test_night_shift_slots():
    """Timesheet crossing midnight is treated as one continuous interval."""
    billing_mock()
    respx.get(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "timesheet": [
                        {
                            "id": 1,
                            "doctor_id": 1,
                            "ttype": {"id": 2, "is_working_hours": 1},
                            "begin_datetime": "2026-04-10 22:00:00",
                            "end_datetime": "2026-04-11 00:00:00",
                            "clinic_id": 1,
                            "night": 1,
                        }
                    ],
                },
            },
        )
    )
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={"success": True, "data": {"totalCount": 0, "admission": []}},
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_doctor_free_slots",
            {
                "doctor_id": 1,
                "date_from": "2026-04-10",
                "date_to": "2026-04-10",
                "slot_minutes": 60,
            },
        )
    data = result.structured_content
    assert data["total_slots"] == 2
    assert data["slots"][0]["start"] == "2026-04-10T22:00:00"
    assert data["slots"][-1]["end"] == "2026-04-11T00:00:00"


@pytest.mark.asyncio
@respx.mock
async def test_long_admission_started_before_window_blocks_slot():
    """Admission 2026-04-10 23:30 + 2h must block 2026-04-11 00:00-01:30."""
    billing_mock()
    respx.get(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "timesheet": [
                        {
                            "id": 1,
                            "doctor_id": 1,
                            "ttype": {"id": 2, "is_working_hours": 1},
                            "begin_datetime": "2026-04-11 00:00:00",
                            "end_datetime": "2026-04-11 03:00:00",
                            "clinic_id": 1,
                        }
                    ],
                },
            },
        )
    )
    admission_route = respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "admission": [
                        {
                            "id": 100,
                            "admission_date": "2026-04-10 23:30:00",
                            "admission_length": "02:00:00",
                            "user_id": 1,
                            "status": "accepted",
                        }
                    ],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_doctor_free_slots",
            {
                "doctor_id": 1,
                "date_from": "2026-04-11",
                "date_to": "2026-04-11",
                "slot_minutes": 30,
            },
        )
    data = result.structured_content
    assert data["total_slots"] == 3
    assert data["slots"][0]["start"] == "2026-04-11T01:30:00"
    query = parse_qs(urlparse(str(admission_route.calls.last.request.url)).query)
    filters = json.loads(query["filter"][0])
    assert {item["operator"]: item["value"] for item in filters if item["property"] == "admission_date"} == {
        ">=": "2026-04-10 00:00:00",
        "<": "2026-04-12 00:00:00",
    }


@pytest.mark.asyncio
@respx.mock
async def test_admission_ended_before_window_ignored():
    """Admission 2026-04-10 22:00 + 30m ends at 22:30 — must not affect Apr 11."""
    billing_mock()
    respx.get(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "timesheet": [
                        {
                            "id": 1,
                            "doctor_id": 1,
                            "ttype": {"id": 2, "is_working_hours": 1},
                            "begin_datetime": "2026-04-11 00:00:00",
                            "end_datetime": "2026-04-11 01:00:00",
                            "clinic_id": 1,
                        }
                    ],
                },
            },
        )
    )
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "admission": [
                        {
                            "id": 100,
                            "admission_date": "2026-04-10 22:00:00",
                            "admission_length": "00:30:00",
                            "clinic_id": "1_0",
                            "user_id": 1,
                            "status": "accepted",
                        }
                    ],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_doctor_free_slots",
            {
                "doctor_id": 1,
                "date_from": "2026-04-11",
                "date_to": "2026-04-11",
                "slot_minutes": 30,
            },
        )
    data = result.structured_content
    assert data["total_slots"] == 2
    assert data["diagnostics"]["skipped_admissions"] == 0


@pytest.mark.asyncio
@respx.mock
async def test_too_many_rows_raises():
    """paginate_all max_rows guard fires when totalCount exceeds cap."""
    billing_mock()
    respx.get(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 99999,
                    "timesheet": [
                        {
                            "id": 1,
                            "doctor_id": 1,
                            "ttype": {"id": 2, "is_working_hours": 1},
                            "begin_datetime": "2026-04-10 09:00:00",
                            "end_datetime": "2026-04-10 10:00:00",
                            "clinic_id": 1,
                        }
                    ],
                },
            },
        )
    )
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={"success": True, "data": {"totalCount": 0, "admission": []}},
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(Exception) as exc_info:
            await mcp.call_tool(
                "get_doctor_free_slots",
                {
                    "doctor_id": 1,
                    "date_from": "2026-04-10",
                    "date_to": "2026-04-10",
                },
            )
    assert "too large" in str(exc_info.value) or "max_rows" in str(exc_info.value)


@pytest.mark.asyncio
@respx.mock
async def test_filter_contains_doctor_id_and_date_range():
    """Verify the outgoing request filter carries doctor_id and date range."""
    billing_mock()
    ts_route = respx.get(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(
            200,
            json={"success": True, "data": {"totalCount": 0, "timesheet": []}},
        )
    )
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={"success": True, "data": {"totalCount": 0, "admission": []}},
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "get_doctor_free_slots",
            {
                "doctor_id": 42,
                "date_from": "2026-04-10",
                "date_to": "2026-04-12",
            },
        )
    q = parse_qs(urlparse(str(ts_route.calls.last.request.url)).query)
    filters = json.loads(q["filter"][0])
    props = {(f["property"], f["operator"]) for f in filters}
    assert ("doctor_id", "=") in props
    assert ("begin_datetime", "<") in props
    assert ("end_datetime", ">") in props
    assert {f["property"]: f["value"] for f in filters if f["property"] != "doctor_id"} == {
        "begin_datetime": "2026-04-13 00:00:00",
        "end_datetime": "2026-04-10 00:00:00",
    }


@pytest.mark.asyncio
@respx.mock
async def test_multi_clinic_admission_blocks_only_its_own_clinic():
    """Admission in clinic 1 must not hide the same slot in clinic 2."""
    billing_mock()
    respx.get(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 2,
                    "timesheet": [
                        {
                            "id": 1,
                            "doctor_id": 1,
                            "ttype": {"id": 2, "is_working_hours": 1},
                            "begin_datetime": "2026-04-10 09:00:00",
                            "end_datetime": "2026-04-10 10:00:00",
                            "clinic_id": 1,
                        },
                        {
                            "id": 2,
                            "doctor_id": 1,
                            "ttype": {"id": 2, "is_working_hours": 1},
                            "begin_datetime": "2026-04-10 09:00:00",
                            "end_datetime": "2026-04-10 10:00:00",
                            "clinic_id": 2,
                        },
                    ],
                },
            },
        )
    )
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "admission": [
                        {
                            "id": 100,
                            "admission_date": "2026-04-10 09:00:00",
                            "admission_length": "01:00:00",
                            "user_id": 1,
                            "clinic_id": 1,
                            "status": "accepted",
                        }
                    ],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_doctor_free_slots",
            {
                "doctor_id": 1,
                "date_from": "2026-04-10",
                "date_to": "2026-04-10",
                "slot_minutes": 60,
            },
        )

    data = result.structured_content
    assert data["total_slots"] == 1
    assert data["slots"][0]["clinic_id"] == 2
    assert data["slots"][0]["start"] == "2026-04-10T09:00:00"


@pytest.mark.asyncio
async def test_schedule_fetches_timesheet_and_admission_in_parallel(monkeypatch):
    """timesheet/admission fetch should overlap, not run serially."""
    import tools.schedule as schedule_module

    async def fake_paginate_all(endpoint, **kwargs):
        await asyncio.sleep(0.05)
        if endpoint == "/rest/api/timesheet":
            return ([{
                "id": 1,
                "doctor_id": 1,
                "ttype": {"id": 2, "is_working_hours": 1},
                "begin_datetime": "2026-04-10 09:00:00",
                "end_datetime": "2026-04-10 10:00:00",
                "clinic_id": 1,
            }], 1)
        return ([], 0)

    monkeypatch.setattr(schedule_module, "paginate_all", fake_paginate_all)

    headers_patch, runtime_patch = bearer_runtime_patch()
    started = time.perf_counter()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_doctor_free_slots",
            {
                "doctor_id": 1,
                "date_from": "2026-04-10",
                "date_to": "2026-04-10",
                "slot_minutes": 30,
            },
        )
    elapsed = time.perf_counter() - started

    assert elapsed < 0.09, f"expected parallel fetch, got serial latency {elapsed:.3f}s"
    data = result.structured_content
    assert data["total_slots"] == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("booked", "fully_booked"),
        ("boundary", "gaps_too_short"),
        ("bad_admission", "insufficient_data"),
        ("bad_timesheet", "insufficient_data"),
        ("bad_admission_clinic", "insufficient_data"),
        ("bad_timesheet_clinic", "insufficient_data"),
        ("shared_unknown", "fully_booked"),
    ],
)
async def test_empty_slots_diagnostics(monkeypatch, case, reason):
    import tools.schedule as schedule_module

    timesheet = {
        "ttype": {"is_working_hours": 1},
        "begin_datetime": "2026-04-10 09:00:00",
        "end_datetime": "2026-04-10 10:00:00",
        "clinic_id": 1,
    }
    admission = {
        "status": "accepted",
        "admission_date": "2026-04-10 09:00:00",
        "admission_length": "01:00:00",
    }
    if case == "boundary":
        timesheet.update(
            begin_datetime="2026-04-09 23:40:00",
            end_datetime="2026-04-10 00:20:00",
        )
    elif case == "bad_admission":
        admission["admission_date"] = None
    elif case == "bad_timesheet":
        timesheet["end_datetime"] = None
    elif case == "bad_timesheet_clinic":
        timesheet["clinic_id"] = "1_0"
    elif case == "bad_admission_clinic":
        admission["clinic_id"] = "1_0"

    async def fake_paginate_all(endpoint, **kwargs):
        clinic_filters = [item.to_dict() for item in kwargs["filters"] if item.property == "clinic_id"]
        assert clinic_filters == [{"property": "clinic_id", "operator": "IN", "value": [0, 1]}]
        if endpoint.endswith("/timesheet"):
            if case == "bad_timesheet_clinic":
                nonworking = {**timesheet, "ttype": {"is_working_hours": 0}}
                valid = {**timesheet, "clinic_id": 1}
                return [valid, timesheet, nonworking], 3
            if case == "booked":
                shared_work = {**timesheet, "clinic_id": 0}
                shared_off = {**shared_work, "ttype": {"is_working_hours": 0}}
                return [timesheet, shared_work, shared_off], 3
            if case == "shared_unknown":
                work = {**timesheet, "ttype": None, "title": "Рабочее время"}
                block = {**timesheet, "ttype": None, "clinic_id": None}
                return [work, block], 2
            return [timesheet], 1
        if case in {"booked", "bad_admission", "bad_admission_clinic"}:
            other_branch = {**admission, "clinic_id": 2, "admission_date": None}
            return [admission, other_branch], 2
        return [], 0

    monkeypatch.setattr(schedule_module, "paginate_all", fake_paginate_all)
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_doctor_free_slots",
            {
                "doctor_id": 1, "date_from": "2026-04-10", "date_to": "2026-04-10",
                "clinic_id": 1, "work_title": "Рабочее время",
            },
        )
    data = result.structured_content
    assert data["slots"] == []
    assert data["total_slots"] == 0
    assert data["empty_reason"] == reason
    assert data["diagnostics"]["skipped_admissions"] == (case in {"bad_admission", "bad_admission_clinic"})
    assert data["diagnostics"]["skipped_timesheets"] == (case in {"bad_timesheet", "bad_timesheet_clinic"})
    if case in {"booked", "bad_timesheet_clinic"}:
        assert data["diagnostics"]["working_timesheet_rows"] == 2
        assert data["diagnostics"]["nonworking_timesheet_rows"] == 1
