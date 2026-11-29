"""Stage 494: full diagnosis catalog is distinct from recorded diagnoses."""

import httpx
import pytest
import respx

from server import mcp
import tools.clinical as clinical_module
from tests.runtime_factories import patch_runtime_credentials
from token_scopes import SCOPE_MEDICAL_CARDS_READ, required_scope_for_request
from tool_access_registry import TOOL_REQUIRED_SCOPES


BASE = "https://testclinic.vetmanager.cloud"
PATH = "/rest/api/Diagnoses"


def _billing():
    respx.get("https://billing-api.vetmanager.cloud/host/testclinic").mock(
        return_value=httpx.Response(200, json={"data": {"url": BASE}})
    )


@pytest.mark.asyncio
@respx.mock
async def test_catalog_pages_preserve_upstream_total_and_forward_params():
    _billing()
    seen = []

    def reply(request):
        limit = int(request.url.params["limit"])
        offset = int(request.url.params["offset"])
        seen.append((limit, offset))
        rows = [{"id": n, "title": f"Diagnosis {n}", "status": "ACTIVE"}
                for n in range(offset + 1, min(offset + limit, 24) + 1)]
        return httpx.Response(200, json={"success": True, "data": {
            "diagnoses": rows, "totalCount": 24,
        }})

    respx.get(f"{BASE}{PATH}").mock(side_effect=reply)
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock")
    with headers, runtime:
        pages = [(await mcp.call_tool("list_diagnosis_catalog", {
            "limit": 10, "offset": offset,
        })).structured_content for offset in (0, 10, 30)]
    assert seen == [(10, 0), (10, 10), (10, 30)]
    assert [len(page["data"]["diagnoses"]) for page in pages] == [10, 10, 0]
    assert all(page["data"]["totalCount"] == 24 for page in pages)
    assert {row["id"] for row in pages[0]["data"]["diagnoses"]}.isdisjoint(
        row["id"] for row in pages[1]["data"]["diagnoses"]
    )


@pytest.mark.asyncio
@respx.mock
async def test_catalog_by_id_is_a_read_only_singleton():
    _billing()
    route = respx.get(f"{BASE}{PATH}/194").mock(return_value=httpx.Response(
        200, json={"success": True, "data": {"diagnoses": {
            "id": 194, "title": "Diagnosis 194", "status": "ACTIVE",
        }, "totalCount": 1}},
    ))
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock")
    with headers, runtime:
        result = (await mcp.call_tool("get_diagnosis_catalog_by_id", {
            "diagnosis_id": 194,
        })).structured_content
    assert route.called
    assert result["data"]["diagnoses"]["id"] == 194


def test_catalog_rights_and_old_tool_warning():
    assert TOOL_REQUIRED_SCOPES["list_diagnosis_catalog"] == (SCOPE_MEDICAL_CARDS_READ,)
    assert TOOL_REQUIRED_SCOPES["get_diagnosis_catalog_by_id"] == (SCOPE_MEDICAL_CARDS_READ,)
    assert required_scope_for_request("GET", PATH) == SCOPE_MEDICAL_CARDS_READ
    assert required_scope_for_request("GET", f"{PATH}/194") == SCOPE_MEDICAL_CARDS_READ
    assert required_scope_for_request("POST", PATH) != SCOPE_MEDICAL_CARDS_READ


@pytest.mark.asyncio
async def test_old_tool_explicitly_warns_about_ignored_pagination_and_no_total():
    tools = {tool.name: tool for tool in await mcp.list_tools()}
    description = tools["get_diagnoses"].description.lower()
    assert (
        "limit and offset are ignored by the upstream endpoint, "
        "which provides no totalcount"
    ) in description
    assert "use list_diagnosis_catalog for bounded pages" in description


@pytest.mark.asyncio
async def test_legacy_recorded_diagnoses_keeps_upstream_endpoint_without_local_slice(monkeypatch):
    calls = []
    upstream = {"success": True, "data": {"diagnoses": [{"id": n} for n in range(24)]}}

    async def fake_list(endpoint, **kwargs):
        calls.append((endpoint, kwargs))
        return upstream

    monkeypatch.setattr(clinical_module, "crud_list", fake_list)
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock")
    with headers, runtime:
        result = (await mcp.call_tool("get_diagnoses", {
            "limit": 10, "offset": 10,
        })).structured_content
    assert calls == [("/rest/api/MedicalCards/AllDiagnoses", {"limit": 10, "offset": 10})]
    assert result["data"]["diagnoses"] == upstream["data"]["diagnoses"]
    assert "totalCount" not in result["data"]
