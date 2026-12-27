"""E2E mock tests for Stage 81 convenience tools.

- get_client_upcoming_visits
- get_daily_schedule
"""

import json
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx

from server import mcp
from tests.runtime_factories import patch_runtime_credentials
from token_scopes import SCOPE_ADMISSIONS_READ

DOMAIN = "testclinic"
API_KEY = "test-key-mock"
BASE = "https://testclinic.vetmanager.cloud"


def billing_mock():
    return respx.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").mock(
        return_value=httpx.Response(200, json={"data": {"url": BASE}})
    )


def bearer_runtime_patch(*, is_depersonalized: bool = False):
    return patch_runtime_credentials(
        DOMAIN,
        API_KEY,
        bearer_token="mock-token",
        bearer_token_id=1,
        connection_id=1,
        is_depersonalized=is_depersonalized,
    )


def _filter_from(route) -> list[dict]:
    url = str(route.calls.last.request.url)
    q = parse_qs(urlparse(url).query)
    return json.loads(q["filter"][0])


def _sort_from(route) -> list[dict]:
    url = str(route.calls.last.request.url)
    q = parse_qs(urlparse(url).query)
    return json.loads(q["sort"][0])




@pytest.mark.asyncio
@respx.mock
async def test_upcoming_visits_requires_client_id():
    billing_mock()
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(Exception) as exc_info:
            await mcp.call_tool("get_client_upcoming_visits", {"client_id": 0})
    assert "client_id" in str(exc_info.value)


@pytest.mark.asyncio
@respx.mock
async def test_upcoming_visits_builds_filter_with_date_range_and_client():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 2,
                    "admission": [
                        {"id": 1, "status": "accepted", "admission_date": "2026-04-10 10:00:00"},
                        {"id": 3, "status": "directed", "admission_date": "2026-04-12 09:00:00"},
                    ],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_client_upcoming_visits",
            {"client_id": 42, "date_from": "2026-04-08", "days": 30},
        )
    data = result.structured_content
    assert data["data"]["totalCount"] == 2
    assert {a["id"] for a in data["data"]["admission"]} == {1, 3}

    filters = _filter_from(route)
    props = {f["property"] for f in filters}
    assert "client_id" in props
    assert "status" in props
    status_filter = next(f for f in filters if f["property"] == "status")
    assert status_filter["operator"].upper() == "IN"
    assert "accepted" in status_filter["value"]
    assert "deleted" not in status_filter["value"]
    date_filters = [f for f in filters if f["property"] == "admission_date"]
    assert {f["operator"] for f in date_filters} == {">=", "<"}
    sort = _sort_from(route)
    assert sort == [{"property": "admission_date", "direction": "ASC"}]


@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_returns_addressed_doctor_name_without_user_lookup():
    billing_mock()
    admission_route = respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(200, json={
            "success": True,
            "data": {"totalCount": 1, "admission": [{"id": 7, "user_id": 3}]},
        })
    )
    user_route = respx.get(f"{BASE}/rest/api/user/3").mock(
        return_value=httpx.Response(500)
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool("get_daily_schedule", {"date": "2026-04-10"})

    row = result.structured_content["data"]["admission"][0]
    assert row["doctor_name"] == "[user:3:first_name]"
    assert admission_route.call_count == 1
    assert user_route.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_keeps_doctor_placeholder_for_depersonalized_access():
    billing_mock()
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(200, json={
            "success": True,
            "data": {"totalCount": 1, "admission": [{"id": 7, "user_id": 3}]},
        })
    )
    headers_patch, runtime_patch = bearer_runtime_patch(is_depersonalized=True)
    with headers_patch, runtime_patch:
        result = await mcp.call_tool("get_daily_schedule", {"date": "2026-04-10"})

    assert result.structured_content["data"]["admission"][0]["doctor_name"] == "[user:3:first_name]"


@pytest.mark.asyncio
@respx.mock
async def test_upcoming_visits_pet_id_filter():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200, json={"success": True, "data": {"totalCount": 0, "admission": []}}
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "get_client_upcoming_visits",
            {"client_id": 42, "pet_id": 7},
        )
    filters = _filter_from(route)
    patient = [f for f in filters if f["property"] == "patient_id"]
    assert patient and patient[0]["value"] == 7


@pytest.mark.asyncio
@respx.mock
async def test_upcoming_visits_relative_date():
    from datetime import date

    billing_mock()
    route = respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200, json={"success": True, "data": {"totalCount": 0, "admission": []}}
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "get_client_upcoming_visits",
            {"client_id": 42, "date_from": "today", "days": 7},
        )
    filters = _filter_from(route)
    date_filters = [f for f in filters if f["property"] == "admission_date"]
    gte = [f for f in date_filters if f["operator"] == ">="][0]
    assert gte["value"].startswith(date.today().isoformat())


@pytest.mark.asyncio
@respx.mock
async def test_upcoming_visits_bad_days_rejected():
    billing_mock()
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(Exception):
            await mcp.call_tool(
                "get_client_upcoming_visits", {"client_id": 42, "days": 0}
            )




@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_default_today():
    from datetime import date

    billing_mock()
    route = respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200, json={"success": True, "data": {"totalCount": 0, "admission": []}}
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool("get_daily_schedule", {})
    data = result.structured_content
    assert data["date"] == date.today().isoformat()

    sort = _sort_from(route)
    assert sort == [
        {"property": "admission_date", "direction": "ASC"},
        {"property": "id", "direction": "ASC"},
    ]

    filters = _filter_from(route)
    date_filters = [f for f in filters if f["property"] == "admission_date"]
    assert {f["operator"] for f in date_filters} == {">=", "<"}


@pytest.mark.parametrize(
    ("count", "limit"),
    [(0, 1), (1, 2), (3, 1), (3, 2), (100, 20), (101, 100), (433, 100)],
)
@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_pages_include_each_admission_once(count, limit):
    billing_mock()
    day = "2026-04-10"
    rows = [
        {
            "id": row_id, "user_id": 5,
            "admission_date": f"{day} {'09' if row_id % 4 == 0 else '10'}:00:00",
        }
        for row_id in range(1, count + 1)
    ]
    expected_ids = sorted(range(1, count + 1), key=lambda row_id: (row_id % 4 != 0, row_id))
    offsets = []

    def rest_page(request):
        params = request.url.params
        offset = int(params["offset"])
        offsets.append(offset)
        sort = json.loads(params["sort"])
        fields = [clause["property"] for clause in sort]
        physical_order = list(reversed(rows)) if offset else rows
        ordered = sorted(physical_order, key=lambda row: tuple(row[field] for field in fields))
        return httpx.Response(200, json={
            "success": True,
            "data": {"totalCount": count, "admission": ordered[offset:offset + int(params["limit"])]},
        })

    route = respx.get(f"{BASE}/rest/api/admission").mock(side_effect=rest_page)
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY, scopes=(SCOPE_ADMISSIONS_READ,))
    seen = []
    with headers, runtime:
        for expected_offset in range(0, max(count, 1), limit):
            previous_calls = route.call_count
            result = await mcp.call_tool("get_daily_schedule", {
                "date": day, "doctor_id": 5, "clinic_id": 2, "limit": limit,
                "offset": seen[-1]["next_offset"] if seen else 0,
            })
            assert route.call_count == previous_calls + 1
            data = result.structured_content
            assert data["offset"] == expected_offset
            assert data["totalCount"] == data["data"]["totalCount"] == count
            assert all(row["doctor_name"] == "[user:5:first_name]" for row in data["data"]["admission"])
            seen.append(data)

    assert offsets == list(range(0, max(count, 1), limit))
    assert seen[-1]["has_more"] is False
    actual_ids = [row["id"] for page in seen for row in page["data"]["admission"]]
    assert actual_ids == expected_ids


@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_without_admissions_read_does_not_read_rest():
    route = respx.get(f"{BASE}/rest/api/admission").mock(return_value=httpx.Response(200))
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY, scopes=())
    with headers, runtime, pytest.raises(Exception, match="admissions.read"):
        await mcp.call_tool("get_daily_schedule", {"date": "2026-04-10"})
    assert not route.called


@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_doctor_filter():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200, json={"success": True, "data": {"totalCount": 0, "admission": []}}
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "get_daily_schedule",
            {"date": "2026-04-10", "doctor_id": 5, "clinic_id": 2},
        )
    filters = _filter_from(route)
    props = {f["property"]: f["value"] for f in filters}
    assert props.get("user_id") == 5
    assert props.get("clinic_id") == 2


@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_filters_inactive_statuses_via_api():
    """API-level status IN filter means the response already excludes inactive."""
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 2,
                    "admission": [
                        {"id": 1, "status": "accepted"},
                        {"id": 4, "status": "save"},
                    ],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool("get_daily_schedule", {"date": "2026-04-10"})
    data = result.structured_content
    ids = {a["id"] for a in data["data"]["admission"]}
    assert ids == {1, 4}

    filters = _filter_from(route)
    status_filter = next(f for f in filters if f["property"] == "status")
    assert status_filter["operator"].upper() == "IN"
    assert set(status_filter["value"]) >= {"save", "accepted", "directed"}
    assert "deleted" not in status_filter["value"]
    assert "not_approved" not in status_filter["value"]


@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_reports_truncation_when_total_exceeds_returned_rows():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 150,
                    "admission": [{"id": index} for index in range(100)],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_daily_schedule",
            {"date": "2026-04-10", "limit": 100},
        )

    data = result.structured_content
    params = route.calls[0].request.url.params
    assert params["offset"] == "0"
    assert data["limit"] == 100
    assert data["offset"] == 0
    assert data["returnedCount"] == 100
    assert data["totalCount"] == 150
    assert data["has_more"] is True
    assert data["next_offset"] == 100
    assert data["truncated"] is True


@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_second_page_uses_offset_and_reports_no_more_rows():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 150,
                    "admission": [{"id": index} for index in range(100, 150)],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_daily_schedule",
            {"date": "2026-04-10", "limit": 100, "offset": 100},
        )

    params = route.calls[0].request.url.params
    assert params["limit"] == "100"
    assert params["offset"] == "100"

    data = result.structured_content
    assert data["limit"] == 100
    assert data["offset"] == 100
    assert data["returnedCount"] == 50
    assert data["totalCount"] == 150
    assert data["has_more"] is False
    assert data["next_offset"] is None
    assert data["truncated"] is False
    assert [row["id"] for row in data["data"]["admission"]] == list(range(100, 150))


@respx.mock
@pytest.mark.asyncio
@pytest.mark.parametrize("offset", [-1, 10001])
async def test_daily_schedule_invalid_offset_rejected_before_upstream(offset):
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(500, json={"success": False})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(Exception):
            await mcp.call_tool(
                "get_daily_schedule",
                {"date": "2026-04-10", "offset": offset},
            )

    assert route.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_does_not_return_unusable_next_offset():
    billing_mock()
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 10060,
                    "admission": [{"id": index} for index in range(100)],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_daily_schedule",
            {"date": "2026-04-10", "limit": 100, "offset": 9950},
        )

    data = result.structured_content
    assert data["truncated"] is True
    assert data["has_more"] is False
    assert data["next_offset"] is None
    assert data["pagination_limit_reached"] is True
    assert data["pagination_stalled"] is False


@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_allows_exact_maximum_next_offset():
    billing_mock()
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 10001,
                    "admission": [{"id": index} for index in range(100)],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_daily_schedule",
            {"date": "2026-04-10", "limit": 100, "offset": 9900},
        )

    data = result.structured_content
    assert data["truncated"] is True
    assert data["has_more"] is True
    assert data["next_offset"] == 10000
    assert data["pagination_limit_reached"] is False
    assert data["pagination_stalled"] is False


@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_empty_page_does_not_return_same_next_offset():
    billing_mock()
    respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 150,
                    "admission": [],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_daily_schedule",
            {"date": "2026-04-10", "limit": 100, "offset": 100},
        )

    data = result.structured_content
    assert data["truncated"] is True
    assert data["has_more"] is False
    assert data["next_offset"] is None
    assert data["pagination_limit_reached"] is False
    assert data["pagination_stalled"] is True


@pytest.mark.asyncio
@respx.mock
async def test_daily_schedule_tomorrow_relative():
    from datetime import date, timedelta

    billing_mock()
    route = respx.get(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(
            200, json={"success": True, "data": {"totalCount": 0, "admission": []}}
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool("get_daily_schedule", {"date": "tomorrow"})
    data = result.structured_content
    assert data["date"] == (date.today() + timedelta(days=1)).isoformat()
