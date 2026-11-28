"""Stage 490: one bounded diagnostic event without clinic data."""

import logging
from unittest.mock import AsyncMock

import pytest

from exceptions import RateLimitError, VetmanagerError, VetmanagerTimeoutError
from server import mcp
from tests.runtime_factories import patch_runtime_credentials
import tools.invoice as invoice


def _records(caplog):
    return [r for r in caplog.records if getattr(r, "event_name", None) == "get_invoices_failure"]


def _assert_private(record, secrets):
    allowed = {
        "event_category", "event_name", "tool_name", "request_id",
        "correlation_id", "worker_id", "failure_source", "error_class",
        "status_code", "argument_shape",
    }
    standard = set(logging.makeLogRecord({}).__dict__) | {"message", "taskName"}
    extra = {key: value for key, value in record.__dict__.items()
             if key not in standard}
    assert set(extra) == allowed
    assert record.msg == "get_invoices failure"
    assert record.exc_info is None
    assert record.stack_info is None
    rendered = str(extra) + record.getMessage()
    assert all(secret not in rendered for secret in secrets)


@pytest.mark.asyncio
async def test_schema_failure_is_logged_once_without_raw_args(caplog):
    sentinel = "PRIVATE-INVOICE-FILTER-490"
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock")
    with headers, runtime, caplog.at_level(logging.WARNING, logger="vetmanager.runtime"):
        with pytest.raises(Exception):
            await mcp.call_tool("get_invoices", {"limit": sentinel, "client_id": 987654321})
    records = _records(caplog)
    assert len(records) == 1
    record = records[0]
    _assert_private(record, (sentinel, "987654321"))
    assert (record.failure_source, record.error_class, record.status_code) == (
        "input", "input_validation", None)
    assert record.request_id is None and record.correlation_id is None
    assert record.argument_shape["limit"]["present"] is True
    assert record.argument_shape["client_id"]["type"] == "integer"


@pytest.mark.asyncio
async def test_upstream_status_and_shape_are_safe(caplog, monkeypatch):
    sentinel = "PRIVATE-VM-MESSAGE-490"
    monkeypatch.setattr(invoice, "crud_list", AsyncMock(side_effect=VetmanagerError(
        sentinel, status_code=422, error_code="PRIVATE-CODE-490")))
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock")
    with headers, runtime, caplog.at_level(logging.WARNING, logger="vetmanager.runtime"):
        with pytest.raises(Exception):
            await mcp.call_tool("get_invoices", {"filter": [{"property": "id", "value": sentinel}]})
    records = _records(caplog)
    assert len(records) == 1
    record = records[0]
    _assert_private(record, (sentinel, "PRIVATE-CODE-490"))
    assert (record.failure_source, record.error_class, record.status_code) == (
        "upstream", "http_status", 422)
    assert record.argument_shape["filter"]["count"] == 1
    assert record.argument_shape["filter"]["properties"] == ["id"]


@pytest.mark.asyncio
async def test_unknown_error_and_unknown_properties_remain_unknown(caplog, monkeypatch):
    sentinel = "PRIVATE-EXCEPTION-490"
    monkeypatch.setattr(invoice, "crud_list", AsyncMock(side_effect=RuntimeError(sentinel)))
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock")
    with headers, runtime, caplog.at_level(logging.WARNING, logger="vetmanager.runtime"):
        with pytest.raises(Exception):
            await mcp.call_tool("get_invoices", {"sort": [{"property": sentinel}]})
    records = _records(caplog)
    assert len(records) == 1
    record = records[0]
    _assert_private(record, (sentinel,))
    assert (record.failure_source, record.error_class, record.status_code) == (
        "unknown", "unknown", None)
    assert record.argument_shape["sort"]["properties"] == ["unknown"]


@pytest.mark.asyncio
async def test_other_tool_never_emits_invoice_diagnostics(caplog):
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock")
    with headers, runtime, caplog.at_level(logging.WARNING, logger="vetmanager.runtime"):
        with pytest.raises(Exception):
            await mcp.call_tool("get_clients", {"limit": "PRIVATE-OTHER-490"})
    assert _records(caplog) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("failure,expected", [
    (RateLimitError("PRIVATE-LOCAL-LIMIT-490"), ("unknown", "unknown", None)),
    (VetmanagerTimeoutError("PRIVATE-TIMEOUT-490"), ("transport", "timeout", None)),
])
async def test_local_limit_is_not_upstream_and_timeout_has_no_status(
    caplog, monkeypatch, failure, expected,
):
    monkeypatch.setattr(invoice, "crud_list", AsyncMock(side_effect=failure))
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock")
    with headers, runtime, caplog.at_level(logging.WARNING, logger="vetmanager.runtime"):
        with pytest.raises(Exception):
            await mcp.call_tool("get_invoices", {})
    records = _records(caplog)
    assert len(records) == 1
    _assert_private(records[0], ("PRIVATE-LOCAL-LIMIT-490", "PRIVATE-TIMEOUT-490"))
    assert (records[0].failure_source, records[0].error_class, records[0].status_code) == expected


@pytest.mark.asyncio
async def test_alias_rejection_reaches_event_and_http_ids_are_preserved(caplog, monkeypatch):
    import tools.invoice_failure_diagnostics as diagnostics

    monkeypatch.setattr(diagnostics, "get_current_request_context", lambda: {
        "request_id": "req_490", "correlation_id": "corr_490",
    })
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock")
    with headers, runtime, caplog.at_level(logging.WARNING, logger="vetmanager.runtime"):
        with pytest.raises(Exception):
            await mcp.call_tool("get_invoices", {"client_id": 10, "owner_id": 11})
    records = _records(caplog)
    assert len(records) == 1
    _assert_private(records[0], ())
    assert records[0].argument_shape == "unknown"
    assert (records[0].request_id, records[0].correlation_id) == ("req_490", "corr_490")
    assert len(records[0].worker_id) == 16


@pytest.mark.asyncio
async def test_failed_payload_without_exception_is_reported_without_body(caplog, monkeypatch):
    sentinel = "PRIVATE-RESPONSE-BODY-490"
    monkeypatch.setattr(invoice, "crud_list", AsyncMock(return_value={
        "success": False, "message": sentinel, "data": {"invoice": []},
    }))
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock")
    with headers, runtime, caplog.at_level(logging.WARNING, logger="vetmanager.runtime"):
        await mcp.call_tool("get_invoices", {})
    records = _records(caplog)
    assert len(records) == 1
    _assert_private(records[0], (sentinel,))
    assert (records[0].failure_source, records[0].error_class) == ("unknown", "unknown")
