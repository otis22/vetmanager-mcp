"""Privacy checks against the serialized Sentry request, with no network."""

from contextlib import contextmanager
from gzip import decompress
from types import SimpleNamespace

import pytest
import sentry_sdk
from sentry_sdk.envelope import Envelope, Item
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from pydantic import TypeAdapter

import error_tracking
from service_metrics import reset_service_metrics, snapshot_service_metrics
from tool_error_tracking import ToolErrorTrackingMiddleware


SYNTHETIC_CLINIC = "private-clinic-fixture.invalid"
SYNTHETIC_TEXT = "Synthetic freeform failure prose"
SYNTHETIC_ACCOUNT = 123456789027


@pytest.fixture
def sentry_wire(monkeypatch, request):
    class MemoryTransport(error_tracking.ObservableSentryTransport):
        def _request(self, method, endpoint_type, body, headers):
            packets.append(decompress(body) if headers.get("Content-Encoding") == "gzip" else body)
            return SimpleNamespace(status=200, headers={}, close=lambda: None)

    packets = []
    global_scope = sentry_sdk.get_global_scope()
    previous_client = global_scope.client
    monkeypatch.setattr(error_tracking, "ObservableSentryTransport", MemoryTransport)
    monkeypatch.setattr(error_tracking, "_configured", False)
    monkeypatch.setenv("ERROR_TRACKING_DSN", "https://synthetic@sentry.invalid/1")
    monkeypatch.setenv("ERROR_TRACKING_ENVIRONMENT", getattr(request, "param", "production"))
    monkeypatch.setenv("ERROR_TRACKING_RELEASE", "c0ffeec")
    monkeypatch.setenv("ERROR_TRACKING_TRACES_SAMPLE_RATE", "1")
    reset_service_metrics()
    with sentry_sdk.isolation_scope() as scope:
        assert error_tracking.configure_error_tracking()
        sdk_client = global_scope.client
        try:
            yield packets, scope, sdk_client
        finally:
            global_scope.set_client(previous_client)
            sdk_client.close()
            reset_service_metrics()


@contextmanager
def _raised_failure():
    try:
        raise RuntimeError(SYNTHETIC_TEXT)
    except RuntimeError as exc:
        yield exc


def _events(packets):
    return [
        item.get_event()
        for packet in packets
        for item in Envelope.deserialize(packet).items
        if item.type == "event"
    ]


def _assert_absent(packets, marker):
    assert all(str(marker).encode() not in packet for packet in packets), (
        f"synthetic marker reached outgoing envelope: {marker}"
    )


def test_handled_connection_failure_drops_clinic_context_on_wire(sentry_wire):
    packets, scope, sdk_client = sentry_wire

    def request_context(event, hint):
        event["request"] = {"data": {"domain": SYNTHETIC_CLINIC}}
        return event

    scope.add_event_processor(request_context)
    with _raised_failure() as exc:
        error_tracking.capture_handled_connection_failure(exc, account_id=SYNTHETIC_ACCOUNT)
    sdk_client.flush()
    event, = _events(packets)
    assert event["tags"]["handled_connection_failure"] == "true"
    _assert_absent(packets, SYNTHETIC_CLINIC)
    _assert_absent(packets, SYNTHETIC_ACCOUNT)
    _assert_absent(packets, SYNTHETIC_TEXT)


def test_unknown_exception_drops_original_text_on_wire(sentry_wire):
    packets, scope, sdk_client = sentry_wire
    def private_context(event, hint):
        event["request"] = {
            "headers": {"X-Arbitrary": SYNTHETIC_CLINIC},
            "env": {"RAW_VARIABLE": "synthetic raw environment"},
        }
        event["contexts"]["unbounded"] = {"user": str(SYNTHETIC_ACCOUNT)}
        return event

    scope.add_event_processor(private_context)
    scope.set_user({"id": str(SYNTHETIC_ACCOUNT)})
    scope.add_attachment(bytes=b"synthetic attachment body", filename="private-fixture.txt")
    with _raised_failure() as exc:
        sentry_sdk.capture_exception(exc)
    sdk_client.flush()
    event, = _events(packets)
    exception, = event["exception"]["values"]
    assert exception["type"] == "RuntimeError"
    assert exception["stacktrace"]["frames"][-1]["function"] == "_raised_failure"
    _assert_absent(packets, SYNTHETIC_TEXT)
    for marker in (SYNTHETIC_CLINIC, SYNTHETIC_ACCOUNT, "synthetic raw environment",
                   "synthetic attachment body", "private-fixture.txt", "X-Arbitrary"):
        _assert_absent(packets, marker)
    envelope, = map(Envelope.deserialize, packets)
    assert set(envelope.headers) == {"event_id", "sent_at"}
    item, = envelope.items
    assert set(item.headers) == {"type", "content_type", "length"}
    assert event["environment"] == "production"
    assert event["release"] == "vetmanager-mcp@c0ffeec"
    assert snapshot_service_metrics()["sentry_delivery_accepted_total"] == 1


@pytest.mark.asyncio
async def test_mcp_reply_and_sentry_event_keep_separate_contracts(sentry_wire):
    packets, _, sdk_client = sentry_wire
    mcp = FastMCP("synthetic", middleware=[ToolErrorTrackingMiddleware()])

    @mcp.tool(name="get_pet_types")
    def synthetic_reference(limit: int) -> int:
        if limit == 2:
            error = ToolError(SYNTHETIC_TEXT)
            error.status_code = 503
            raise error
        if limit == 3:
            return TypeAdapter(int).validate_python(SYNTHETIC_TEXT)
        return limit

    async with Client(mcp) as client:
        invalid = await client.call_tool("get_pet_types", {"limit": SYNTHETIC_TEXT}, raise_on_error=False)
        success = await client.call_tool("get_pet_types", {"limit": 1})
        failure = await client.call_tool("get_pet_types", {"limit": 2}, raise_on_error=False)
        runtime_validation = await client.call_tool("get_pet_types", {"limit": 3}, raise_on_error=False)

    assert invalid.is_error and "limit" in invalid.content[0].text
    assert not success.is_error and success.data == 1
    assert failure.is_error and SYNTHETIC_TEXT in failure.content[0].text
    assert runtime_validation.is_error
    sdk_client.flush()
    events = _events(packets)
    assert len(events) == 2
    manual, = [event for event in events if event.get("tags", {}).get("mcp_tool_failure_capture") == "manual"]
    assert manual["tags"]["tool"] == "get_pet_types"
    assert manual["tags"]["upstream_status"] == "503"
    assert manual["transaction"] == "get_pet_types"
    assert any(value["type"] == "ValidationError"
               for event in events for value in event["exception"]["values"])
    _assert_absent(packets, SYNTHETIC_TEXT)
    assert snapshot_service_metrics()["sentry_delivery_accepted_total"] == 2


def test_report_ai_keeps_fixed_signal_and_known_operation(sentry_wire):
    packets, _, sdk_client = sentry_wire
    with _raised_failure() as exc:
        error_tracking.capture_report_ai_observation_failure(exc, operation="status_queue")
    sdk_client.flush()
    event, = _events(packets)
    assert event["message"] == "report_ai_observation_failed"
    assert event["tags"] == {
        "report_ai_observation_failure": "true",
        "operation": "status_queue",
        "exc_type": "RuntimeError",
    }
    _assert_absent(packets, SYNTHETIC_TEXT)


@pytest.mark.parametrize("sentry_wire", ["drcloudy"], indirect=True)
def test_transaction_is_delivered_without_freeform_fields_or_auxiliary_packets(sentry_wire):
    packets, scope, sdk_client = sentry_wire
    scope.add_attachment(bytes=b"synthetic attachment", filename="raw.txt", add_to_transactions=True)
    with sentry_sdk.start_transaction(name=SYNTHETIC_CLINIC, op="http.server"):
        scope.set_extra("raw", SYNTHETIC_TEXT)
    sdk_client.transport.capture_envelope(Envelope(
        headers={"arbitrary": SYNTHETIC_CLINIC},
        items=[Item(SYNTHETIC_TEXT, type=kind) for kind in (
            "session", "sessions", "client_report", "attachment", "log",
            "trace_metric", "span", "profile", "profile_chunk", "check_in",
        )],
    ))
    sdk_client.flush()
    envelope, = map(Envelope.deserialize, packets)
    item, = envelope.items
    assert set(envelope.headers) == {"event_id", "sent_at"}
    assert item.type == "transaction"
    transaction = item.get_transaction_event()
    assert transaction["transaction"] == "MCP request"
    assert transaction["environment"] == "drcloudy"
    assert transaction["release"] == "vetmanager-mcp@c0ffeec"
    assert transaction["start_timestamp"] <= transaction["timestamp"]
    assert transaction["contexts"]["trace"]["op"] == "http.server"
    for marker in (SYNTHETIC_CLINIC, SYNTHETIC_TEXT, "synthetic attachment", "raw.txt"):
        _assert_absent(packets, marker)
    assert snapshot_service_metrics()["sentry_delivery_accepted_total"] == 0
