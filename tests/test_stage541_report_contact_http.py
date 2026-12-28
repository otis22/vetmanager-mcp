"""The registered Report AI tool preserves its read modes and contact policy."""

from unittest.mock import AsyncMock

import httpx
import pytest
import respx
from fastmcp import FastMCP

import report_catalog_titles
import tools.report_ai as report_ai
from depersonalization import REDACTED_PHONE
from tests.test_stage170_report_ai_tools import BASE, bearer_runtime_patch, billing_mock
from token_scopes import SCOPE_ANALYTICS_READ, SCOPE_CLIENTS_READ
from tools import _ToolRegistrationProxy


JOB_PATH = "/rest/api/report-ai-job/541"
COLUMNS = ["owner_phone", "Сумма", "Количество", "owner_id", "Артикул"]
CSV_URL = "/rest/api/report/startReport?report_id=42"
EMPTY = object()


async def _call_report(*, depersonalized, scopes=(SCOPE_ANALYTICS_READ,)):
    mcp = FastMCP("stage541-synthetic")
    report_ai.register(_ToolRegistrationProxy(mcp))
    app = mcp.http_app(path="/mcp", transport="streamable-http", stateless_http=True,
                       json_response=True)
    headers, runtime = bearer_runtime_patch(scopes=scopes, is_depersonalized=depersonalized)
    with headers, runtime:
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client,
        ):
            return await client.post("/mcp", json={
                "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "get_report_ai_job_data", "arguments": {"job_id": 541}},
            }, headers={"Accept": "application/json, text/event-stream"})


@pytest.fixture
def local_rating(monkeypatch):
    monkeypatch.delenv("MCP_WORKER_SLOTS", raising=False)
    monkeypatch.setattr(report_ai, "has_unrated_job", AsyncMock(return_value=False))
    monkeypatch.setattr(report_ai, "has_rated_job", AsyncMock(return_value=False))


def _catalog_mocks():
    for name in report_catalog_titles.CATALOGS:
        respx.get(f"{BASE}/rest/api/{name}").mock(return_value=httpx.Response(
            200, json={"success": True, "data": {name: [], "totalCount": 0}},
        ))


def _page(count, cell, *, preview=EMPTY, columns=COLUMNS):
    data = {
        "columns": columns,
        "rows": [{"owner_phone": cell, "Сумма": "48.2500000000", "Количество": str(count),
                  "owner_id": "00042", "Артикул": "007"}],
        "total": count, "limited": True, "csv_export_url": CSV_URL,
    }
    if preview is not EMPTY:
        data["is_preview"] = preview
    return httpx.Response(200, json={"success": True, "data": data})


@pytest.mark.parametrize("depersonalized", [True, False], ids=["private", "personal"])
@pytest.mark.parametrize(("status", "preview"), [
    pytest.param(None, True, id="preview"),
    pytest.param(None, False, id="final"),
    pytest.param("ready_to_save", True, id="legacy-preview"),
    pytest.param("saved", False, id="legacy-saved"),
    pytest.param("existing_report_matched", False, id="legacy-matched"),
    pytest.param("saved", True, id="legacy-fresh-preview"),
])
@respx.mock
async def test_registered_read_uses_the_selected_rows(
    local_rating, caplog, depersonalized, status, preview,
):
    billing_mock()
    if depersonalized:
        _catalog_mocks()
    discarded = {"synthetic": "first-fixture"}
    cell = {"synthetic": "current-fixture"}
    use_fresh = status in {"saved", "existing_report_matched"}
    primary_cell = discarded if use_fresh else cell
    pages = [_page(3, primary_cell, preview=preview if status is None else EMPTY)]
    if use_fresh:
        pages.append(_page(7, cell, preview=True if preview else EMPTY))
    respx.get(f"{BASE}{JOB_PATH}/data").mock(side_effect=pages)
    expected_paths = [f"{JOB_PATH}/data"]
    if status is not None:
        respx.get(f"{BASE}{JOB_PATH}").respond(
            200, json={"success": True, "data": {"job": {"id": 541, "status": status}}},
        )
        expected_paths.append(JOB_PATH)
    if use_fresh:
        expected_paths.append(f"{JOB_PATH}/data")
    response = await _call_report(depersonalized=depersonalized)
    assert response.status_code == 200
    body = response.json()["result"]["structuredContent"]
    assert body["success"] is True
    data = body["data"]
    assert [call.request.url.path for call in respx.calls
            if call.request.url.path.startswith("/rest/api/report-ai-job/")] == expected_paths
    assert {call.request.method for call in respx.calls} == {"GET"}
    count = 7 if use_fresh else 3
    assert data["rows"] == [{"owner_phone": REDACTED_PHONE if depersonalized else cell,
                             "Сумма": 48.25, "Количество": count, "owner_id": "00042",
                             "Артикул": "007"}]
    assert data["columns"] == COLUMNS and data["total"] == count and data["limited"] is True
    assert data["is_preview"] is preview
    assert data["next_action"]["type"] == ("review_preview" if preview else "access_required")
    assert data.get("csv_export_url") == (None if preview else CSV_URL)
    assert "first-fixture" not in response.text and "first-fixture" not in caplog.text
    if depersonalized:
        assert "current-fixture" not in response.text and "current-fixture" not in caplog.text


@respx.mock
async def test_missing_analytics_scope_is_refused_before_upstream():
    response = await _call_report(depersonalized=True, scopes=(SCOPE_CLIENTS_READ,))
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["isError"] and "analytics.read" in result["content"][0]["text"]
    assert not respx.calls


@respx.mock
async def test_column_collision_does_not_expose_the_report_cell(local_rating, caplog):
    billing_mock()
    _catalog_mocks()
    respx.get(f"{BASE}{JOB_PATH}/data").mock(return_value=_page(
        3, {"synthetic": "collision-fixture"}, preview=True,
        columns=["owner_phone", {"name": "owner_phone", "type": "integer"}],
    ))
    response = await _call_report(depersonalized=True)
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["isError"]
    assert "Depersonalization failed." in result["content"][0]["text"]
    assert "collision-fixture" not in response.text and "collision-fixture" not in caplog.text
