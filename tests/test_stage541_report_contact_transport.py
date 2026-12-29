"""Exercise the Report AI read through loopback HTTP and local bearer authorization."""

import asyncio
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn

import server
from bearer_token_manager import generate_bearer_token
from depersonalization import REDACTED_PHONE
from report_catalog_titles import CATALOGS
from storage import get_session_factory
from storage_models import Account, ServiceBearerToken, VetmanagerConnection
from tests.conftest import TEST_ENCRYPTION_KEY, _run_coro_in_thread
from tests.test_stage431_stateless import _result
from tests.test_stage541_report_contact_http import BASE, COLUMNS, JOB_PATH, _page
from token_scopes import SCOPE_ANALYTICS_READ, SCOPE_CLIENTS_READ


async def _local_token(*, scope, depersonalized):
    raw = generate_bearer_token()
    async with get_session_factory()() as session:
        account = Account(email="operator@example.invalid", status="active")
        session.add(account)
        await session.flush()
        connection = VetmanagerConnection(
            account_id=account.id, auth_mode="domain_api_key", status="active", domain="testclinic",
        )
        connection.set_credentials(
            {"domain": "testclinic", "api_key": "test-key-mock"},
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        token = ServiceBearerToken(
            account_id=account.id, name="Synthetic report", is_depersonalized=depersonalized,
            scopes_json=json.dumps([scope]),
        )
        token.set_raw_token(raw)
        session.add_all([connection, token])
        await session.commit()
    return raw


@pytest.fixture
def stateless_mcp_url(prepared_web_db):
    app = server._create_http_app(transport="streamable-http", path="/mcp")
    http_server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False, ws="none"))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        thread = threading.Thread(target=lambda: asyncio.run(http_server.serve(sockets=[listener])),
                                  name="mcp75-loopback-http", daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not http_server.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("Local MCP HTTP server did not start")
                time.sleep(.01)
            yield f"http://127.0.0.1:{listener.getsockname()[1]}"
        finally:
            http_server.should_exit = True
            thread.join(timeout=5)
            if thread.is_alive():
                raise RuntimeError("Local MCP HTTP server did not stop")


@pytest.mark.parametrize(("preview", "depersonalized", "scope"), [
    pytest.param(True, True, SCOPE_ANALYTICS_READ, id="preview"),
    pytest.param(False, True, SCOPE_ANALYTICS_READ, id="final"),
    pytest.param(True, False, SCOPE_ANALYTICS_READ, id="personal"),
    pytest.param(False, True, SCOPE_CLIENTS_READ, id="missing-scope"),
])
def test_loopback_report_http_uses_local_bearer_scope(
    stateless_mcp_url, upstream_mock_router, monkeypatch, caplog, preview, depersonalized, scope,
):
    monkeypatch.delenv("MCP_WORKER_SLOTS", raising=False)
    router = upstream_mock_router
    router.get("https://billing-api.vetmanager.cloud/host/testclinic").respond(
        200, json={"data": {"url": BASE}},
    )
    for catalog in CATALOGS:
        router.get(f"{BASE}/rest/api/{catalog}").respond(
            200, json={"success": True, "data": {catalog: [], "totalCount": 0}},
        )
    fixture = {"synthetic": "loopback-fixture"}
    quantity_heading = "Расход, ед."
    exact_quantity = "15.0000000000"
    phone_shaped_decimal = "15.9100000000"
    payload = _page(3, fixture, preview=preview).json()
    columns = [*COLUMNS, quantity_heading if preview else {"name": quantity_heading, "type": "decimal"}]
    payload["data"]["columns"] = columns
    payload["data"]["rows"][0][quantity_heading] = exact_quantity
    payload["data"]["rows"].extend([
        {quantity_heading: phone_shaped_decimal}, {quantity_heading: 15},
    ])
    report = router.get(f"{BASE}{JOB_PATH}/data").respond(200, json=payload)
    raw = _run_coro_in_thread(_local_token(scope=scope, depersonalized=depersonalized))
    with httpx.Client(base_url=stateless_mcp_url, trust_env=False) as client:
        response = client.post("/mcp", headers={
            "Authorization": f"Bearer {raw}", "Accept": "application/json, text/event-stream",
            "Mcp-Session-Id": "synthetic-prior-session",
        }, json={
            "jsonrpc": "2.0", "id": 541, "method": "tools/call",
            "params": {"name": "get_report_ai_job_data", "arguments": {"job_id": 541}},
        })
    assert response.status_code == 200
    result = _result(response)["result"]
    if scope != SCOPE_ANALYTICS_READ:
        assert result["isError"] and "analytics.read" in result["content"][0]["text"]
        assert not report.called
        return
    assert report.call_count == 1
    assert all(call.request.method == "GET" for call in router.calls
               if call.request.url.host.endswith(".vetmanager.cloud"))
    data = result["structuredContent"]["data"]
    assert data["is_preview"] is preview and data["limited"] is True and data["total"] == 3
    assert data["columns"] == columns
    assert data["rows"] == [
        {"owner_phone": REDACTED_PHONE if depersonalized else fixture,
         "Сумма": 48.25, "Количество": 3, "owner_id": "00042", "Артикул": "007",
         quantity_heading: exact_quantity},
        {quantity_heading: f"15.{REDACTED_PHONE}" if depersonalized else phone_shaped_decimal},
        {quantity_heading: 15},
    ]
    assert "cannot determine an exact total" in data["mcp_quantity_reconciliation"]
    if depersonalized:
        assert "loopback-fixture" not in response.text and "loopback-fixture" not in caplog.text
