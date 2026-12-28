"""Report AI continuation follows authorized preliminary rows and human consent."""

from unittest.mock import AsyncMock

import httpx
import pytest
import respx
from fastmcp.exceptions import ToolError

from server import mcp
from tests.test_stage170_report_ai_tools import BASE, bearer_runtime_patch, billing_mock
from token_scopes import SCOPE_ANALYTICS_READ, SCOPE_REPORT_AI_WRITE


JOB_PATH = "/rest/api/report-ai-job/571"
TITLE = "Отчёт по оплатам за ноябрь 2026"
PHONE = "+7 999 123-45-67"
LINK = "/rest/api/report/startReport?report_id=571"


def _preview(*, legacy=False, limited=True, empty=False):
    data = {
        "rows": [] if empty else [{"Телефон": PHONE, "Количество": "1.000"}],
        "total": 0 if empty else 1,
        "limited": limited,
        "csv_export_url": LINK,
    }
    if not legacy:
        data["is_preview"] = True
    return {"success": True, "data": data}


def _status(status):
    return {"success": True, "data": {"job": {"id": 571, "status": status}}}


def _read(user_intent=None):
    arguments = {"job_id": 571}
    if user_intent is not None:
        arguments["user_intent"] = user_intent
    return mcp.call_tool("get_report_ai_job_data", arguments)


@pytest.mark.asyncio
@pytest.mark.parametrize("consent", ["yes", "no", "unknown"])
@respx.mock
async def test_save_continuation_from_private_preview_requires_consent(monkeypatch, consent):
    monkeypatch.setattr("tools.load_report_catalog_titles", AsyncMock(return_value=frozenset()))
    billing_mock()
    respx.get(f"{BASE}{JOB_PATH}/data").mock(
        return_value=httpx.Response(200, json=_preview()),
    )
    save = respx.post(f"{BASE}{JOB_PATH}/save").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"report_id": 572}}),
    )
    headers, runtime = bearer_runtime_patch(is_depersonalized=True)
    with headers, runtime:
        reply = (await _read("save")).structured_content["data"]
        action = reply["next_action"]
        assert action["type"] == "review_preview"
        assert "call" not in action
        continuation = action["continuation"]
        assert continuation["type"] == "confirm_save"
        assert continuation["requires_user_confirmation"] is True
        assert "call" not in continuation
        guidance = continuation["guidance"].lower()
        assert guidance.index("show the preliminary result and its limits") < guidance.index(
            "ask once for explicit consent"
        )
        assert "if the person declines or gives no clear consent, finish with the available result" in guidance
        assert continuation["on_decline"]["type"] == "answer"
        assert "call" not in continuation["on_decline"]
        assert PHONE not in str(reply) and LINK not in str(reply)
        assert reply["is_preview"] is True and reply["limited"] is True
        assert save.call_count == 0
        if consent == "yes":
            call = continuation["on_confirm"]["call"]
            assert call == {"tool": "save_report_ai_job_as_report", "arguments": {"job_id": 571}}
            result = await mcp.call_tool(call["tool"], {**call["arguments"], "title": TITLE})
            assert result.structured_content["data"]["report_id"] == 572
    assert save.call_count == int(consent == "yes")


@pytest.mark.asyncio
@pytest.mark.parametrize("limited,empty", [(False, False), (True, False), (False, True)])
@respx.mock
async def test_analysis_continuation_keeps_boundary_and_no_save(limited, empty):
    billing_mock()
    respx.get(f"{BASE}{JOB_PATH}/data").mock(
        return_value=httpx.Response(200, json=_preview(limited=limited, empty=empty)),
    )
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        reply = (await _read("analysis")).structured_content["data"]
    continuation = reply["next_action"]["continuation"]
    assert continuation["type"] == "answer"
    assert "call" not in continuation
    assert "preliminary" in reply["next_action"]["guidance"]
    assert "period total" in reply["next_action"]["guidance"]
    assert ("truncated" in reply["next_action"]["guidance"]) is limited
    assert ("source records" in reply["next_action"]["guidance"]) is empty
    assert {call.request.method for call in respx.calls} == {"GET"}


@pytest.mark.asyncio
@respx.mock
async def test_legacy_preview_save_intent_requires_write_scope():
    billing_mock()
    ready = respx.get(f"{BASE}{JOB_PATH}").mock(return_value=httpx.Response(200, json=_status("ready_to_save")))
    respx.get(f"{BASE}{JOB_PATH}/data").mock(
        return_value=httpx.Response(200, json=_preview(legacy=True)),
    )
    headers, runtime = bearer_runtime_patch(scopes=(SCOPE_ANALYTICS_READ,))
    with headers, runtime:
        reply = (await _read("save")).structured_content["data"]
        with pytest.raises(ToolError, match="report_ai.write"):
            await mcp.call_tool("save_report_ai_job_as_report", {"job_id": 571, "title": TITLE})
    assert ready.call_count == 1
    assert reply["is_preview"] is True
    continuation = reply["next_action"]["continuation"]
    assert continuation["type"] == "access_required"
    assert continuation["required_scope"] == SCOPE_REPORT_AI_WRITE
    assert "call" not in continuation and "on_confirm" not in continuation
    assert {call.request.method for call in respx.calls} == {"GET"}


@pytest.mark.asyncio
@respx.mock
async def test_missing_intent_retains_legacy_preview_action():
    billing_mock()
    respx.get(f"{BASE}{JOB_PATH}/data").mock(
        return_value=httpx.Response(200, json=_preview()),
    )
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        reply = (await _read()).structured_content["data"]
    assert set(reply["next_action"]) == {"type", "guidance"}
    assert reply["next_action"]["type"] == "review_preview"


@pytest.mark.asyncio
@respx.mock
async def test_explicit_intent_does_not_continue_after_failed_read():
    billing_mock()
    route = respx.get(f"{BASE}{JOB_PATH}/data").mock(return_value=httpx.Response(
        403, json={"success": False, "data": {"error_code": "FORBIDDEN"}},
    ))
    headers, runtime = bearer_runtime_patch()
    with headers, runtime, pytest.raises(ToolError, match="Do not save"):
        await _read("save")
    assert route.call_count == 1
    assert {call.request.method for call in respx.calls} == {"GET"}


@pytest.mark.asyncio
@respx.mock
async def test_unknown_save_outcome_can_only_be_reconciled_by_reading_same_job():
    billing_mock()
    respx.get(f"{BASE}{JOB_PATH}/data").mock(
        return_value=httpx.Response(200, json=_preview()),
    )
    saved_status = respx.get(f"{BASE}{JOB_PATH}").mock(
        return_value=httpx.Response(200, json=_status("saved")),
    )
    save = respx.post(f"{BASE}{JOB_PATH}/save").mock(side_effect=httpx.ReadTimeout("synthetic"))
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        reply = (await _read("save")).structured_content["data"]
        call = reply["next_action"]["continuation"]["on_confirm"]["call"]
        with pytest.raises(ToolError, match="get_report_ai_job"):
            await mcp.call_tool(call["tool"], {**call["arguments"], "title": TITLE})
        assert save.call_count == 1 and saved_status.call_count == 0
        result = await mcp.call_tool("get_report_ai_job", call["arguments"])
        assert result.structured_content["data"]["job"]["status"] == "saved"
    assert save.call_count == saved_status.call_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("final_status", ["saved", "existing_report_matched"])
@respx.mock
async def test_final_legacy_status_disallows_save_even_if_fresh_rows_are_preview(final_status):
    billing_mock()
    status = respx.get(f"{BASE}{JOB_PATH}").mock(
        return_value=httpx.Response(200, json=_status(final_status)),
    )
    read = respx.get(f"{BASE}{JOB_PATH}/data").mock(
        side_effect=[
            httpx.Response(200, json=_preview(legacy=True)),
            httpx.Response(200, json=_preview()),
        ],
    )
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        reply = (await _read("save")).structured_content["data"]
    assert reply["is_preview"] is True
    assert "csv_export_url" not in reply
    continuation = reply["next_action"]["continuation"]
    assert continuation["type"] == "answer"
    assert "on_confirm" not in continuation and "call" not in continuation
    assert status.call_count == 1 and read.call_count == 2
    assert {call.request.method for call in respx.calls} == {"GET"}
