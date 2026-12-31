"""Contract checks for the bounded cash expense order read."""

import json
from unittest.mock import Mock

import httpx
import pytest
import respx
from fastmcp import Client, FastMCP

import tool_error_tracking
from exceptions import AuthError, NotFoundError, VetmanagerError
from request_cache import REQUEST_CACHE
from server import mcp
from service_metrics import render_prometheus_metrics
from tests.runtime_factories import patch_runtime_credentials, make_client_with_resolved_runtime
from tests.test_e2e_mock_finance_warehouse import BASE, billing_mock
from tests.test_sentry_envelope_privacy import _events, sentry_wire as sentry_wire
from token_scopes import REQUEST_NOT_MAPPED, SCOPE_FINANCE_READ, required_scope_for_request
from tool_access_registry import TOOL_REQUIRED_SCOPES
from tool_scope_security import visible_tools_for_scopes
from tools import _ToolRegistrationProxy
from tools.crud_helpers import crud_get_by_id

ENDPOINT = "/rest/api/cassarashod"
TOOL = "get_cash_expense_orders"
MARKER = "Synthetic expense order diagnostic k8w7 specimen"
PERIOD = {"start_at": "2023-02-01T03:00:00+03:00", "end_before": "2023-03-01T03:00:00+03:00",
          "operation_type_id": 101}


def credentials(scopes=(SCOPE_FINANCE_READ,), *, masked=False):
    return patch_runtime_credentials("testclinic", "test-key-mock", scopes=scopes, is_depersonalized=masked)


def row(**overrides):
    return {"id": 5, "date": "2023-02-01 00:00:00", "document_date": "2023-01-30 11:41:00",
            "status": "exec", "operation_type_id": 101, "summa": "12.340", "summa_cashless": None,
            "RecipientOfFunds": {"title": MARKER}, "descr": MARKER, "invoice": MARKER, **overrides}


def payload(rows, total):
    return {"success": True, "data": {"cassarashod": rows, "totalCount": total}}


async def call(args=PERIOD, *, scopes=(SCOPE_FINANCE_READ,), masked=False, server=mcp, name=TOOL):
    headers, runtime = credentials(scopes, masked=masked)
    with headers, runtime:
        async with Client(server) as client:
            return await client.call_tool(name, args, raise_on_error=False)


@pytest.mark.parametrize("masked", [False, True])
@pytest.mark.asyncio
@respx.mock
async def test_read_projects_and_pages(masked):
    billing_mock()
    route = respx.get(f"{BASE}{ENDPOINT}").mock(return_value=httpx.Response(200, json=payload([row()], 2)))
    result = await call({**PERIOD, "limit": 1, "after_id": 3}, masked=masked)
    assert not result.is_error
    data = result.structured_content
    assert data == {
        "orders": [{"id": 5, "date": "2023-02-01T00:00:00Z", "document_date": "2023-01-30T11:41:00Z",
                    "status": "exec", "operation_type_id": 101, "summa": "12.340", "summa_cashless": None}],
        "complete": False, "next_after_id": 5, "operation_type_status": "observed",
    }
    request = route.calls.last.request
    assert request.headers["X-REST-TIME-ZONE"] == "+00:00"
    assert request.url.params["limit"] == "1"
    assert request.url.params["offset"] == "0"
    assert json.loads(request.url.params["sort"]) == [{"property": "id", "direction": "ASC"}]
    assert json.loads(request.url.params["filter"]) == [
        {"property": "operation_type_id", "operator": "=", "value": 101},
        {"property": "date", "operator": ">=", "value": "2023-02-01 00:00:00"},
        {"property": "date", "operator": "<", "value": "2023-03-01 00:00:00"},
        {"property": "id", "operator": ">", "value": 3},
    ]
    assert MARKER not in repr(result.content)


@pytest.mark.asyncio
@respx.mock
async def test_empty_page_does_not_establish_operation():
    billing_mock()
    respx.get(f"{BASE}{ENDPOINT}").mock(return_value=httpx.Response(200, json=payload([], 0)))
    result = await call()
    assert not result.is_error
    assert result.structured_content == {
        "orders": [], "complete": True, "next_after_id": None, "operation_type_status": "unverified",
    }


@pytest.mark.parametrize(("rows", "total"), [
    pytest.param([], 1, id="short"),
    pytest.param([row(), row()], 2, id="duplicate"),
    pytest.param([row(id=3)], 1, id="at-cursor"),
    pytest.param([row(operation_type_id=102)], 1, id="other-operation"),
    pytest.param([row(date="2023-03-01 00:00:00")], 1, id="end-exclusive"),
    pytest.param([row()], None, id="unconfirmed-count"),
    pytest.param([{k: v for k, v in row().items() if k != "summa"}], 1, id="missing-cash"),
    pytest.param([{k: v for k, v in row().items() if k != "summa_cashless"}], 1, id="missing-cashless"),
])
@pytest.mark.asyncio
@respx.mock
async def test_incomplete_or_inconsistent_page_is_an_error(rows, total):
    billing_mock()
    route = respx.get(f"{BASE}{ENDPOINT}").mock(return_value=httpx.Response(200, json=payload(rows, total)))
    result = await call({**PERIOD, "limit": 2, "after_id": 3})
    assert route.call_count == 1
    assert result.is_error
    assert result.structured_content is None
    assert MARKER not in repr(result.content)
    assert "Cannot confirm the cash expense order page" in result.content[0].text


@pytest.mark.asyncio
@respx.mock
async def test_invalid_period_rejected_before_upstream():
    route = respx.get(f"{BASE}{ENDPOINT}").mock()
    for bad in ({"start_at": "2023-02-01T03:00:00"}, {"end_before": PERIOD["start_at"]}):
        result = await call({**PERIOD, **bad})
        assert result.is_error
        assert "period" in result.content[0].text
    assert not route.called


@pytest.mark.asyncio
@respx.mock
async def test_finance_scope_controls_catalogue_call_and_both_rest_paths():
    async with Client(mcp) as client:
        catalogue = await client.list_tools()
    assert TOOL in {t.name for t in visible_tools_for_scopes(catalogue, (SCOPE_FINANCE_READ,))}
    assert TOOL not in {t.name for t in visible_tools_for_scopes(catalogue, ("reference.read",))}
    route = respx.get(f"{BASE}{ENDPOINT}").mock()
    result = await call(scopes=("reference.read",))
    assert result.is_error and "finance.read" in result.content[0].text
    assert not route.called
    vm_client = make_client_with_resolved_runtime("testclinic", "test-key-mock", scopes=("reference.read",))
    detail = respx.get(f"{BASE}{ENDPOINT}/5").mock()
    for path in (ENDPOINT, ENDPOINT + "/5"):
        assert required_scope_for_request("GET", path) == SCOPE_FINANCE_READ
        assert required_scope_for_request("POST", path) == REQUEST_NOT_MAPPED
        assert required_scope_for_request("DELETE", path) == REQUEST_NOT_MAPPED
        with pytest.raises(AuthError) as denied:
            await vm_client.get(path)
        assert denied.value.status_code == 403
    assert not route.called and not detail.called


@pytest.mark.asyncio
@respx.mock
async def test_timezone_and_raw_cache_policy_are_confined_to_order_reads():
    billing_mock()
    client = make_client_with_resolved_runtime("testclinic", "test-key-mock")
    for path, sensitive in [(ENDPOINT, True), (ENDPOINT + "/5", True), ("/rest/api/cassa", False)]:
        safe_response = {"success": True, "data": {}}
        key = client._cache_key("GET", f"{BASE}{path}")
        stale_response = {"success": True, "data": {"descr": MARKER}}
        if sensitive:
            await REQUEST_CACHE.set(key, stale_response, ttl_seconds=60, tags=())
        endpoint = respx.get(f"{BASE}{path}").mock(return_value=httpx.Response(200, json=safe_response))
        assert await client.get(path) == safe_response
        assert await client.get(path) == safe_response
        if sensitive:
            assert await REQUEST_CACHE.get(key) == stale_response
        assert endpoint.call_count == (2 if sensitive else 1)
        assert endpoint.calls.last.request.headers.get("X-REST-TIME-ZONE") == ("+00:00" if sensitive else None)


def chain(exc):
    pending, seen = [exc], set()
    while pending:
        current = pending.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        yield current
        pending.extend((current.__cause__, current.__context__))


@pytest.mark.parametrize("status", [400, 404, 500, 200])
@pytest.mark.parametrize("detail", [False, True], ids=["list", "detail"])
@pytest.mark.asyncio
@respx.mock
async def test_upstream_error_is_safe_at_transport_mcp_and_telemetry(status, detail, sentry_wire, monkeypatch, caplog):
    billing_mock()
    packets, _, sdk = sentry_wire
    path = ENDPOINT + "/5" if detail else ENDPOINT
    route = respx.get(f"{BASE}{path}").mock(return_value=httpx.Response(status, json={
        "success": False, "message": MARKER, "arbitrary_payload": MARKER,
        "data": {"error_code": MARKER, "details": {"note": MARKER}},
    }))
    client = make_client_with_resolved_runtime("testclinic", "test-key-mock")
    expected = NotFoundError if status == 404 else VetmanagerError
    with pytest.raises(expected) as raised:
        await client.get(path, retry=False)
    assert raised.value.status_code == status
    capture = Mock(wraps=tool_error_tracking.capture_tool_failure)
    monkeypatch.setattr(tool_error_tracking, "capture_tool_failure", capture)
    if detail:
        service = FastMCP("closed-detail-probe", middleware=[tool_error_tracking.ToolErrorTrackingMiddleware()])
        monkeypatch.setitem(TOOL_REQUIRED_SCOPES, "expense_detail_probe", (SCOPE_FINANCE_READ,))

        async def expense_detail_probe() -> dict:
            return await crud_get_by_id(ENDPOINT, 5)

        _ToolRegistrationProxy(service).tool(expense_detail_probe)
        result = await call({}, server=service, name="expense_detail_probe")
    else:
        result = await call()
    assert route.call_count >= 2
    assert result.is_error and result.structured_content is None
    assert MARKER not in repr(result.content)
    for exc in chain(raised.value):
        assert MARKER not in repr((exc, vars(exc)))
    if status != 404:
        capture.assert_called_once()
        captured_chain = list(chain(capture.call_args.args[0]))
        for exc in captured_chain:
            assert MARKER not in repr((exc, vars(exc)))
        if status == 200:
            assert any(getattr(exc, "error_code", None) == "cash_expense_application_failure"
                       for exc in captured_chain)
    sdk.flush()
    if status != 404:
        event, = _events(packets)
        assert event["tags"]["mcp_tool_failure_capture"] == "manual"
        assert event["tags"]["upstream_status"] == str(status)
    assert all(MARKER.encode() not in packet for packet in packets)
    assert MARKER not in repr([(record.getMessage(), vars(record)) for record in caplog.records])
    assert MARKER not in render_prometheus_metrics()
