"""Verify HTTP response codes through the registered Report AI tools."""

import httpx
import pytest
import respx
from fastmcp.exceptions import ToolError

import service_metrics
from server import mcp
from tests.test_stage170_report_ai_tools import BASE, bearer_runtime_patch, billing_mock
from vm_transport.retry import MAX_RETRIES_READ


@respx.mock
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method,status,code,metric_code,message",
    [
        ("POST", 401, "UNAUTHORIZED", "UNAUTHORIZED", "failed (unknown)."),
        ("POST", 401, None, "no_code_http_4xx", "failed (unknown)."),
        ("POST", 403, "NO_ACCESS", "NO_ACCESS", "failed (FORBIDDEN). Check access to Report AI"),
        ("POST", 403, "FORBIDDEN", "FORBIDDEN", "failed (FORBIDDEN). Check access to Report AI"),
        ("GET", 404, "UNKNOWN_ENDPOINT", "UNKNOWN_ENDPOINT", "failed (unknown)."),
        ("GET", 404, "NOT_FOUND", "NOT_FOUND", "failed (NOT_FOUND). Check the job ID."),
        ("GET", 500, "INTERNAL_ERROR", "INTERNAL_ERROR", "The outcome may be uncertain."),
        ("POST", 500, "INTERNAL_ERROR", "INTERNAL_ERROR", "Do not send another POST automatically."),
        ("GET", 502, None, "no_code_http_5xx", "The outcome may be uncertain."),
        ("GET", 504, None, "no_code_http_5xx", "The outcome may be uncertain."),
        ("POST", 502, None, "REPORT_AI_CREATE_HTTP_5XX", "Do not send another POST automatically."),
        ("POST", 504, None, "REPORT_AI_CREATE_HTTP_5XX", "Do not send another POST automatically."),
    ],
)
async def test_report_ai_http_code_classification(method, status, code, metric_code, message, monkeypatch):
    billing_mock()
    monkeypatch.setattr("vetmanager_client._backoff_seconds", lambda *_: 0)
    if method == "POST":
        route = respx.post(f"{BASE}/rest/api/report-ai-job")
        tool = "create_report_ai_job"
        arguments = {"intent_text": "Количество приёмов по месяцам за прошлый год"}
    else:
        route = respx.get(f"{BASE}/rest/api/report-ai-job/22")
        tool = "get_report_ai_job"
        arguments = {"job_id": 22}
    if status in {502, 504}:
        response = httpx.Response(status, html="<html><title>nginx</title></html>")
    else:
        response = httpx.Response(status, json={
            "error_code": "INTENT_REJECTED",
            "data": {"error_code": code} if code else {},
            "message": "untrusted upstream text",
        })
    route.mock(return_value=response)

    headers, runtime = bearer_runtime_patch()
    with headers, runtime, pytest.raises(ToolError) as raised:
        await mcp.call_tool(tool, arguments)

    body = str(raised.value)
    assert message in body
    assert "untrusted upstream text" not in body
    assert "INTENT_REJECTED" not in body
    if method == "POST" and status >= 500:
        assert "REPORT_AI_CREATE_HTTP_5XX" in body
    expected_calls = 1 + MAX_RETRIES_READ if method == "GET" and status in {502, 504} else 1
    assert route.call_count == expected_calls
    assert service_metrics.snapshot_service_metrics()["report_ai_outcomes_by_code_total"] == {
        f"job|{metric_code}": 1,
    }
