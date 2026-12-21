import json

import httpx
import pytest
import respx
from fastmcp import Client

from exceptions import ToolInputError
from server import mcp
from tests.runtime_factories import patch_runtime_credentials


BASE_URL = "https://testclinic.vetmanager.cloud"


def _test_runtime():
    return patch_runtime_credentials(
        "testclinic", "test-key-mock", bearer_token="mock-token",
        bearer_token_id=1, connection_id=1,
    )


async def _call(tool, arguments):
    headers, runtime = _test_runtime()
    with headers, runtime:
        return await mcp.call_tool(tool, arguments)


@pytest.mark.asyncio
@respx.mock(assert_all_called=False)
@pytest.mark.parametrize(("tool", "parameter"), [
    pytest.param("get_admissions", "date", id="list-date"),
    pytest.param("get_admissions", "date_to", id="list-date-to"),
    pytest.param("get_admissions_daily_summary", "date", id="summary-date"),
])
async def test_unrepresentable_upper_boundary(tool, parameter):
    arguments = {parameter: "9999-12-31"}
    expected_message = f"{parameter} must be on or before 9999-12-30"
    with pytest.raises(ToolInputError, match=expected_message):
        await _call(tool, arguments)

    headers, runtime = _test_runtime()
    with headers, runtime:
        async with Client(mcp) as client:
            response = await client.call_tool(tool, arguments, raise_on_error=False)

    assert response.is_error
    assert response.content[0].text == expected_message
    assert len(respx.calls) == 0


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize(("tool", "arguments", "expected"), [
    pytest.param("get_admissions", {"date": "2026-12-19"},
                 [(">=", "2026-12-19"), ("<", "2026-12-20")], id="list-day"),
    pytest.param("get_admissions_daily_summary", {"date": "2026-12-19"},
                 [(">=", "2026-12-19"), ("<", "2026-12-20")], id="summary-day"),
    pytest.param("get_admissions", {"date": "9999-12-30"},
                 [(">=", "9999-12-30"), ("<", "9999-12-31")], id="list-last-complete-day"),
    pytest.param("get_admissions_daily_summary", {"date": "9999-12-30"},
                 [(">=", "9999-12-30"), ("<", "9999-12-31")], id="summary-last-complete-day"),
    pytest.param("get_admissions", {"date_to": "9999-12-30"},
                 [("<", "9999-12-31")], id="upper-only"),
    pytest.param("get_admissions", {"date_from": "9999-12-31"},
                 [(">=", "9999-12-31")], id="lower-only"),
    pytest.param("get_admissions", {"date_from": "2026-12-19", "date_to": "2026-12-20"},
                 [(">=", "2026-12-19"), ("<", "2026-12-21")], id="range"),
])
async def test_representable_bounds_reach_rest(tool, arguments, expected):
    respx.get("https://billing-api.vetmanager.cloud/host/testclinic").mock(
        return_value=httpx.Response(200, json={"data": {"url": BASE_URL}}),
    )
    admissions = respx.get(f"{BASE_URL}/rest/api/admission").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"admission": [], "totalCount": 0}}),
    )
    result = await _call(tool, arguments)
    assert result.structured_content["success"] is True
    assert admissions.call_count == 1
    filters = json.loads(admissions.calls.last.request.url.params["filter"])
    assert filters == [
        {"property": "admission_date", "operator": operator, "value": f"{day} 00:00:00"}
        for operator, day in expected
    ]
