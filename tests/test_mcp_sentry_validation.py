"""Regression coverage for Sentry capture at the real MCP call boundary."""

from unittest.mock import Mock

import pytest
import sentry_sdk
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from pydantic import TypeAdapter
from sentry_sdk.integrations.mcp import MCPIntegration
from sentry_sdk.transport import Transport

import error_tracking
import tool_error_tracking
from server import mcp as service_mcp
from tools import feedback


INVALID_INPUT = "synthetic_noninteger"


class OfflineTransport(Transport):
    def capture_envelope(self, envelope):
        pytest.fail("The SDK attempted to send a synthetic envelope")


@pytest.fixture
def sentry_mcp(monkeypatch):
    outcomes = []

    def before_send(event, hint):
        entries = event.get("exception", {}).get("values", [])
        mechanisms = [entry.get("mechanism", {}).get("type") for entry in entries]
        outcomes.append((mechanisms, error_tracking._sanitize_event(event, hint)))
        return None

    global_scope = sentry_sdk.get_global_scope()
    previous_client = global_scope.client
    monkeypatch.setattr(error_tracking, "_configured", True)
    sentry_sdk.init(
        dsn="https://synthetic@sentry.invalid/1",
        default_integrations=False,
        integrations=[MCPIntegration()],
        before_send=before_send,
        send_client_reports=False,
        auto_session_tracking=False,
        transport=OfflineTransport,
    )
    sdk_client = global_scope.client
    try:
        yield FastMCP("synthetic", middleware=service_mcp.middleware), outcomes
    finally:
        global_scope.set_client(previous_client)
        sdk_client.close()


@pytest.mark.asyncio
async def test_sdk_event_for_invalid_tool_arguments_is_dropped(sentry_mcp, monkeypatch):
    mcp, outcomes = sentry_mcp
    manual_capture = Mock(wraps=error_tracking.capture_tool_failure)
    monkeypatch.setattr(tool_error_tracking, "capture_tool_failure", manual_capture)

    @mcp.tool
    def synthetic_count(count: int) -> int:
        return count

    async with Client(mcp) as client:
        result = await client.call_tool(
            "synthetic_count", {"count": INVALID_INPUT}, raise_on_error=False
        )

    assert result.is_error
    assert "count" in result.content[0].text
    assert any("mcp" in mechanisms for mechanisms, _ in outcomes)
    assert all(event is None for _, event in outcomes)
    manual_capture.assert_not_called()


@pytest.mark.asyncio
async def test_sdk_event_for_pydantic_failure_in_tool_body_is_kept(sentry_mcp):
    mcp, outcomes = sentry_mcp

    @mcp.tool
    def synthetic_count(count: int) -> int:
        return TypeAdapter(int).validate_python("synthetic_runtime_failure")

    async with Client(mcp) as client:
        result = await client.call_tool(
            "synthetic_count", {"count": 1}, raise_on_error=False
        )

    assert result.is_error
    assert any(event is not None and "mcp" in mechanisms for mechanisms, event in outcomes)


@pytest.mark.asyncio
async def test_semantic_capture_for_unexpected_tool_error_is_kept(sentry_mcp):
    mcp, outcomes = sentry_mcp

    @mcp.tool
    def synthetic_failure() -> None:
        raise ToolError("Synthetic execution failure.")

    async with Client(mcp) as client:
        result = await client.call_tool("synthetic_failure", {}, raise_on_error=False)

    assert result.is_error
    accepted = [event for _, event in outcomes if event is not None]
    assert len(accepted) == 1
    assert accepted[0]["tags"]["mcp_tool_failure_capture"] == "manual"


@pytest.mark.asyncio
async def test_invalid_feedback_keeps_safe_guidance_and_drops_sdk_event(sentry_mcp):
    mcp, outcomes = sentry_mcp
    feedback.register(mcp)

    async with Client(mcp) as client:
        result = await client.call_tool(
            "report_problem",
            {
                "category": "bug",
                "severity": "medium",
                "summary": "Synthetic summary",
                "details": "Synthetic details",
                "http_status": INVALID_INPUT,
            },
            raise_on_error=False,
        )

    assert result.is_error
    assert "http_status=422 or omit it" in result.content[0].text
    assert INVALID_INPUT not in result.content[0].text
    assert any("mcp" in mechanisms for mechanisms, _ in outcomes)
    assert all(event is None for _, event in outcomes)
