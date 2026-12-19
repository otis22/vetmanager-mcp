"""Stage 420: machine-readable continuation across the Report AI route."""

import httpx
import os
import pytest
import respx
from fastmcp.exceptions import ToolError
from unittest.mock import AsyncMock

import service_metrics
import storage
import tools.report_ai as report_ai
from server import mcp
from storage import Base, create_database_engine
from storage_models import Account
from tests.test_stage170_report_ai_tools import BASE, bearer_runtime_patch, billing_mock
from report_ai_rating_service import rate_job, record_created_job


@pytest.fixture
async def rating_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'rating420.db'}")
    storage.reset_storage_state()
    engine = create_database_engine(os.environ["DATABASE_URL"])
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await engine.dispose()
    async with storage.get_session_factory()() as session:
        session.add(Account(email="stage420@example.test"))
        await session.commit()
    service_metrics.reset_service_metrics()
    yield
    storage.reset_storage_state()


def _job(status, **fields):
    return {"success": True, "data": {"job": {"id": 420, "status": status, **fields}}}


def _action(job):
    report_ai._annotate_report_ai_next_action(job)
    return job.get("next_action")


@pytest.mark.parametrize("status", ["queued", "recognizing", "building_preview"])
def test_active_status_has_bounded_poll(status):
    action = _action({"id": 420, "status": status})
    assert action["call"] == {"tool": "get_report_ai_job", "arguments": {"job_id": 420, "wait_seconds": 1800}}
    assert action["required_args"] == ["job_id"]


@pytest.mark.parametrize("status", ["saved", "existing_report_matched"])
def test_ready_rows_status_has_data_call(status):
    action = _action({"id": 420, "status": status})
    assert action["call"] == {"tool": "get_report_ai_job_data", "arguments": {"job_id": 420}}
    assert action["required_args"] == ["job_id"]


def test_choice_save_and_terminal_keep_contract():
    choose = _action({"id": "420", "status": "needs_confirmation", "candidates": [{"report_id": 17}]})
    assert {call["tool"] for call in choose["calls"]} == {
        "confirm_report_ai_job_candidate", "reject_report_ai_job_candidate"}
    assert {call["tool"]: call["required_args"] for call in choose["calls"]} == {
        "confirm_report_ai_job_candidate": ["job_id", "report_id"],
        "reject_report_ai_job_candidate": ["job_id"]}
    assert choose["required_args"] == ["job_id"]
    assert "approval" in choose["guidance"].lower()
    preview = _action({"id": 420, "status": "ready_to_save"})
    assert preview["call"]["tool"] == "get_report_ai_job_data"
    assert preview["required_args"] == ["job_id"]
    assert "consent" in preview["guidance"].lower()
    failed = _action({"id": 420, "status": "failed"})
    assert failed["call"] == {"tool": "rate_report_ai_job", "arguments": {"job_id": 420, "score": 1}}
    assert failed["required_args"] == ["job_id", "score", "intent_text"]
    for status in ("rejected", "cancelled", "built"):
        action = _action({"id": 420, "status": status})
        assert action and "call" not in action
    for job in ({"id": None, "status": "saved"}, {"id": 420, "status": "future_status"}):
        assert _action(job) is None


def test_poll_diagnostics_override_active_call():
    stalled = _action({"id": 420, "status": "queued", "mcp_queue_diagnostics": {"stop_automatic_polling": True}})
    assert stalled["type"] == "poll_paused" and "call" not in stalled
    timeout = _action({"id": 420, "status": "queued", "mcp_wait_diagnostics": {"code": "wait_timeout"}})
    assert timeout["type"] == "poll" and timeout["call"]["arguments"]["job_id"] == 420
    denied = _action({"id": 420, "status": "queued", "mcp_wait_diagnostics": {"code": "missing_analytics_scope"}})
    assert denied["type"] == "access_required" and "call" not in denied


@pytest.mark.asyncio
@respx.mock
async def test_create_and_status_public_payloads(monkeypatch):
    billing_mock()
    async def registered(**_kwargs):
        return True
    monkeypatch.setattr(report_ai, "record_created_job", registered)
    respx.post(f"{BASE}/rest/api/report-ai-job").mock(return_value=httpx.Response(201, json=_job("queued")))
    respx.get(f"{BASE}/rest/api/report-ai-job/420").mock(return_value=httpx.Response(200, json=_job("saved")))
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        created = (await mcp.call_tool("create_report_ai_job", {"intent_text": "Счёт приёмов"})).structured_content
        status = (await mcp.call_tool("get_report_ai_job", {"job_id": 420})).structured_content
    assert created["data"]["job"]["next_action"]["call"]["tool"] == "get_report_ai_job"
    assert status["data"]["job"]["next_action"]["call"]["tool"] == "get_report_ai_job_data"
    assert created["data"]["job"]["mcp_rating_guidance"] == report_ai.REPORT_AI_RATING_GUIDANCE
    assert status["data"]["job"]["status"] == "saved"


@pytest.mark.asyncio
@respx.mock
async def test_data_rating_then_complete_preserves_rows_and_reminder(rating_db):
    billing_mock()
    rows = {"success": True, "data": {"columns": ["count"], "rows": [{"count": "2"}], "is_preview": False, "total": 1, "limited": False}}
    respx.get(f"{BASE}/rest/api/report-ai-job/420/data").mock(return_value=httpx.Response(200, json=rows))
    await record_created_job(account_id=1, connection_id=1, domain="testclinic", job_id=420,
                             intent_text="Счёт приёмов")
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        before = (await mcp.call_tool("get_report_ai_job_data", {"job_id": 420})).structured_content
        await rate_job(account_id=1, connection_id=1, domain="testclinic", job_id=420,
                       score=8, intent_text="Счёт приёмов")
        after = (await mcp.call_tool("get_report_ai_job_data", {"job_id": 420})).structured_content
    action = before["data"]["next_action"]
    assert action["call"] == {"tool": "rate_report_ai_job", "arguments": {"job_id": 420}}
    assert action["required_args"] == ["job_id", "score", "intent_text"]
    assert "get_client_by_id(client_id)" in action["guidance"]
    assert "clients.read" in action["guidance"]
    assert before["data"]["mcp_rating_reminder"] == report_ai.REPORT_AI_RATING_REMINDER
    assert before["data"]["rows"] == after["data"]["rows"]
    assert after["data"]["next_action"]["type"] == "complete"
    assert "call" not in after["data"]["next_action"]
    assert "mcp_rating_reminder" not in after["data"]


@pytest.mark.asyncio
@respx.mock
async def test_write_only_create_names_missing_read_access(monkeypatch):
    from token_scopes import SCOPE_REPORT_AI_WRITE
    billing_mock()
    async def registered(**_kwargs):
        return True
    monkeypatch.setattr(report_ai, "record_created_job", registered)
    respx.post(f"{BASE}/rest/api/report-ai-job").mock(return_value=httpx.Response(201, json=_job("queued")))
    headers, runtime = bearer_runtime_patch(scopes=(SCOPE_REPORT_AI_WRITE,))
    with headers, runtime:
        created = (await mcp.call_tool("create_report_ai_job", {"intent_text": "Счёт приёмов"})).structured_content
    action = created["data"]["job"]["next_action"]
    assert action["type"] == "access_required" and action["required_scope"] == "analytics.read"
    assert "call" not in action


@pytest.mark.asyncio
@respx.mock
async def test_successful_save_and_confirm_return_data_action():
    billing_mock()
    for suffix in ("save", "confirm"):
        respx.post(f"{BASE}/rest/api/report-ai-job/420/{suffix}").mock(
            return_value=httpx.Response(200, json={"success": True, "data": {"report_id": 91}}))
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        saved = (await mcp.call_tool("save_report_ai_job_as_report", {
            "job_id": 420, "title": "MCP Счёт приёмов за октябрь 2026"})).structured_content
        confirmed = (await mcp.call_tool("confirm_report_ai_job_candidate", {
            "job_id": 420, "report_id": 91})).structured_content
    for payload in (saved, confirmed):
        assert payload["data"]["report_id"] == 91
        assert payload["data"]["next_action"]["call"] == {
            "tool": "get_report_ai_job_data", "arguments": {"job_id": 420}}


@pytest.mark.asyncio
@respx.mock
async def test_truncated_and_read_only_data_prioritize_export(rating_db):
    from token_scopes import SCOPE_ANALYTICS_READ
    billing_mock()
    rows = {"success": True, "data": {"columns": ["count"], "rows": [{"count": "2"}], "is_preview": False,
                                      "total": 10001, "limited": True}}
    respx.get(f"{BASE}/rest/api/report-ai-job/420/data").mock(return_value=httpx.Response(200, json=rows))
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        writable = (await mcp.call_tool("get_report_ai_job_data", {"job_id": 420})).structured_content
    action = writable["data"]["next_action"]
    assert action["call"]["tool"] == "get_report_ai_job_export"
    assert action["after_export"]["tool"] == "get_report_export_download"
    assert action["after_export"]["required_args"] == ["report_file_id"]
    assert action["after_export"]["argument_source"] == "data.report.report_file_id"
    assert action["after_download"]["tool"] == "rate_report_ai_job"
    assert action["after_download"]["required_args"] == ["job_id", "score", "intent_text"]
    await rate_job(account_id=1, connection_id=1, domain="testclinic", job_id=420,
                   score=7, intent_text="Счёт приёмов")
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        rated = (await mcp.call_tool("get_report_ai_job_data", {"job_id": 420})).structured_content
    assert rated["data"]["next_action"]["after_download"] == {"type": "complete"}
    headers, runtime = bearer_runtime_patch(scopes=(SCOPE_ANALYTICS_READ,))
    with headers, runtime:
        readonly = (await mcp.call_tool("get_report_ai_job_data", {"job_id": 420})).structured_content
    assert readonly["data"]["next_action"]["type"] == "access_required"
    assert "call" not in readonly["data"]["next_action"]


@pytest.mark.asyncio
@respx.mock
async def test_unregistered_data_can_rate_but_read_only_cannot(rating_db):
    from token_scopes import SCOPE_ANALYTICS_READ
    billing_mock()
    rows = {"success": True, "data": {"columns": ["count"], "rows": [], "total": 0, "limited": False, "is_preview": False}}
    respx.get(f"{BASE}/rest/api/report-ai-job/420/data").mock(return_value=httpx.Response(200, json=rows))
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        writable = (await mcp.call_tool("get_report_ai_job_data", {"job_id": 420})).structured_content
    assert writable["data"]["next_action"]["call"]["tool"] == "rate_report_ai_job"
    assert "mcp_rating_reminder" not in writable["data"]
    headers, runtime = bearer_runtime_patch(scopes=(SCOPE_ANALYTICS_READ,))
    with headers, runtime:
        readonly = (await mcp.call_tool("get_report_ai_job_data", {"job_id": 420})).structured_content
    assert readonly["data"]["next_action"]["required_scope"] == "report_ai.write"


@pytest.mark.asyncio
async def test_bounded_wait_observed_age_stops_machine_poll(monkeypatch):
    monkeypatch.setattr(report_ai, "_observe_report_ai_queue", lambda *_args, **_kwargs: 1801)
    payload = await report_ai._annotate_report_ai_wait_payload(_job("queued"))
    report_ai._finish_report_ai_job_action(payload)
    job = payload["data"]["job"]
    assert job["mcp_queue_diagnostics"]["stop_automatic_polling"] is True
    assert job["next_action"]["type"] == "poll_paused"
    assert "call" not in job["next_action"]


@pytest.mark.asyncio
@respx.mock
async def test_read_only_status_does_not_advertise_save():
    from token_scopes import SCOPE_ANALYTICS_READ
    billing_mock()
    respx.get(f"{BASE}/rest/api/report-ai-job/420").mock(
        return_value=httpx.Response(200, json=_job("ready_to_save")))
    headers, runtime = bearer_runtime_patch(scopes=(SCOPE_ANALYTICS_READ,))
    with headers, runtime:
        status = (await mcp.call_tool("get_report_ai_job", {"job_id": 420})).structured_content
    action = status["data"]["job"]["next_action"]
    assert action["call"] == {"tool": "get_report_ai_job_data", "arguments": {"job_id": 420}}
    assert "required_scope" not in action


def test_failed_payload_never_advertises_next_action():
    payload = {"success": False, "data": {"job": {"id": 420, "status": "saved"}}}
    annotated = report_ai._annotate_report_ai_workarounds(payload)
    assert "next_action" not in annotated["data"]["job"]


def test_reject_pending_respects_wait_diagnostics(monkeypatch):
    monkeypatch.setattr(report_ai, "_is_reject_pending", lambda _job: True)
    paused = _action({"id": 420, "status": "needs_confirmation",
                      "mcp_wait_diagnostics": {"code": "wait_timeout"}})
    assert paused["type"] == "wait_after_reject" and paused["call"]["arguments"]["job_id"] == 420
    denied = _action({"id": 420, "status": "needs_confirmation",
                      "mcp_wait_diagnostics": {"code": "missing_analytics_scope"}})
    assert denied["required_scope"] == "analytics.read" and "call" not in denied


@pytest.mark.asyncio
@respx.mock
async def test_failed_job_does_not_offer_second_rating(rating_db):
    billing_mock()
    respx.get(f"{BASE}/rest/api/report-ai-job/420").mock(
        return_value=httpx.Response(200, json=_job("failed")))
    await record_created_job(account_id=1, connection_id=1, domain="testclinic", job_id=420,
                             intent_text="Счёт приёмов")
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        before = (await mcp.call_tool("get_report_ai_job", {"job_id": 420})).structured_content
        await rate_job(account_id=1, connection_id=1, domain="testclinic", job_id=420,
                       score=1, intent_text="Счёт приёмов")
        after = (await mcp.call_tool("get_report_ai_job", {"job_id": 420})).structured_content
    assert before["data"]["job"]["next_action"]["call"]["tool"] == "rate_report_ai_job"
    assert after["data"]["job"]["next_action"]["type"] == "complete"
    assert "call" not in after["data"]["job"]["next_action"]


@pytest.mark.asyncio
async def test_shared_stage_age_stops_bounded_poll(monkeypatch):
    class Backend:
        def report_ai_stage_age(self, *_args):
            return 1801
    monkeypatch.setattr(report_ai.shared_metric_counters, "get_backend", lambda: Backend())
    monkeypatch.setattr(report_ai, "_report_ai_terminal_digest", lambda _key: "test-digest")
    monkeypatch.setattr(report_ai, "_observe_report_ai_queue", lambda *_args, **_kwargs: 1)
    monkeypatch.setattr(report_ai, "_observe_report_ai_lifecycle", lambda *_args, **_kwargs: None)
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        payload = await report_ai._annotate_report_ai_wait_payload(_job("recognizing"))
    assert payload["data"]["job"]["mcp_queue_diagnostics"]["stop_automatic_polling"] is True


@pytest.mark.asyncio
async def test_waiter_stops_without_another_get(monkeypatch):
    payload = _job("queued")
    payload["data"]["job"]["mcp_queue_diagnostics"] = {"stop_automatic_polling": True}
    async def annotated(value):
        return value
    async def no_sleep(_seconds):
        return None
    monkeypatch.setattr(report_ai, "_annotate_report_ai_wait_payload", annotated)
    monkeypatch.setattr(report_ai, "_report_ai_wait_sleep", no_sleep)
    upstream = AsyncMock()
    monkeypatch.setattr(report_ai, "_call_vm", upstream)
    result = await report_ai._wait_for_report_ai_job(
        payload, job_id=420, deadline=report_ai._monotonic_seconds() + 30)
    assert result is payload
    upstream.assert_not_awaited()


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("data", [
    {"total": 1}, {"rows": None}, {"rows": {}}, {"rows": "oops"},
    {"rows": [None]}, {"rows": ["oops"]}, {"rows": [[1]]},
])
async def test_incomplete_success_data_has_no_rating_action(rating_db, data, monkeypatch):
    billing_mock()
    await record_created_job(account_id=1, connection_id=1, domain="testclinic", job_id=420,
                             intent_text="Счёт приёмов")
    respx.get(f"{BASE}/rest/api/report-ai-job/420/data").mock(
        return_value=httpx.Response(200, json={"success": True, "data": data}))
    reminder = AsyncMock()
    monkeypatch.setattr(report_ai, "_attach_rating_reminder", reminder)
    headers, runtime = bearer_runtime_patch()
    with headers, runtime, pytest.raises(ToolError, match="Report AI data is unavailable"):
        await mcp.call_tool("get_report_ai_job_data", {"job_id": 420})
    reminder.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_id", [None, False, "unexpected"])
@respx.mock
async def test_ready_to_save_without_valid_id_has_no_stale_actions(invalid_id):
    billing_mock()
    payload = _job("ready_to_save", id=invalid_id,
                   next_action={"call": {"tool": "save_report_ai_job_as_report"}},
                   mcp_rating_guidance="stale rating guidance",
                   mcp_rating_reminder="stale rating reminder",
                   mcp_rating_unavailable="stale rating unavailable")
    route = respx.get(f"{BASE}/rest/api/report-ai-job/420").mock(
        return_value=httpx.Response(200, json=payload),
    )
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        response = await mcp.call_tool("get_report_ai_job", {"job_id": 420})
    job = response.structured_content["data"]["job"]
    assert job["status"] == "ready_to_save"
    assert not ({"next_action", "mcp_rating_guidance", "mcp_rating_reminder",
                 "mcp_rating_unavailable"} & job.keys())
    assert route.call_count == 1
    assert {call.request.method for call in respx.calls} == {"GET"}


@pytest.mark.asyncio
@pytest.mark.parametrize("private", [False, True])
@pytest.mark.parametrize(("limited", "empty"), [(True, False), (False, False), (False, True)])
@respx.mock
async def test_ready_to_save_reads_preview_without_write_actions(monkeypatch, private, limited, empty):
    from token_scopes import SCOPE_ANALYTICS_READ

    monkeypatch.setattr("tools.load_report_catalog_titles", AsyncMock(return_value=frozenset()))
    reminder = AsyncMock(return_value=None)
    monkeypatch.setattr(report_ai, "_attach_rating_reminder", reminder)
    billing_mock()
    status_route = respx.get(f"{BASE}/rest/api/report-ai-job/420").mock(
        return_value=httpx.Response(200, json=_job("ready_to_save")),
    )
    phone = "+7 999 123-45-67"
    link = "/rest/api/report/startReport?report_id=84"
    rows = [] if empty else [{"Телефон": phone, "Количество": "1.000"}]
    data_route = respx.get(f"{BASE}/rest/api/report-ai-job/420/data").mock(
        return_value=httpx.Response(200, json={
            "success": True,
            "data": {"rows": rows, "total": len(rows), "limited": limited,
                     "is_preview": True, "csv_export_url": link,
                     "mcp_large_result_guidance": {"export_available": True},
                     "mcp_rating_reminder": "stale rating reminder"},
        }),
    )
    headers, runtime = bearer_runtime_patch(
        scopes=(SCOPE_ANALYTICS_READ,), is_depersonalized=private,
    )
    with headers, runtime:
        status = (await mcp.call_tool("get_report_ai_job", {"job_id": 420})).structured_content
        data = (await mcp.call_tool("get_report_ai_job_data", {"job_id": 420})).structured_content["data"]
    assert status_route.call_count == data_route.call_count == 1
    assert {call.request.method for call in respx.calls} == {"GET"}
    job = status["data"]["job"]
    assert job["next_action"]["call"] == {"tool": "get_report_ai_job_data", "arguments": {"job_id": 420}}
    assert "mcp_rating_guidance" not in job
    assert data["is_preview"] is True and data["limited"] is limited
    assert len(data["rows"]) == len(rows)
    assert data["next_action"]["type"] == "review_preview"
    assert "call" not in data["next_action"]
    assert "period" in data["next_action"]["guidance"]
    assert "mcp_large_result_guidance" not in data
    assert "mcp_rating_reminder" not in data
    assert "csv_export_url" not in data and link not in str(data)
    if rows:
        assert data["rows"][0]["Количество"] == "1.000"
        assert (phone in str(data["rows"])) == (not private)
    reminder.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("private", [False, True])
@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("saved", "export_data"),
        ("existing_report_matched", "export_data"),
        ("saved_fresh_preview", "review_preview"),
        ("saved_fresh_final", "export_data"),
        ("saved_fresh_invalid_string", None),
        ("saved_fresh_invalid_null", None),
        ("saved_fresh_invalid_number", None),
        ("malformed_status", None),
        ("ready_to_save", "review_preview"),
        ("unknown", None),
        ("forbidden", None),
        ("wrong_id", None),
    ],
)
@respx.mock
async def test_legacy_rows_verify_status_before_continuation(monkeypatch, status, expected, private):
    monkeypatch.setattr("tools.load_report_catalog_titles", AsyncMock(return_value=frozenset()))
    reminder = AsyncMock(return_value=None)
    monkeypatch.setattr(report_ai, "_attach_rating_reminder", reminder)
    from request_cache import REQUEST_CACHE

    monkeypatch.delenv("MCP_WORKER_SLOTS", raising=False)
    billing_mock()
    phone = "+7 999 123-45-67"
    read_cached_response = REQUEST_CACHE.get

    async def read_cache_with_stale_status(key, **kwargs):
        if "/rest/api/report-ai-job/420|" in key:
            return _job("ready_to_save")
        return await read_cached_response(key, **kwargs)

    cache_get = AsyncMock(side_effect=read_cache_with_stale_status)
    monkeypatch.setattr(REQUEST_CACHE, "get", cache_get)

    def page(count, *, preview=False):
        data = {
            "rows": [{"Количество": count, "Телефон": phone}], "total": 1,
            "limited": status not in {"ready_to_save", "saved_fresh_preview"},
            "csv_export_url": "/rest/api/report/startReport?report_id=84",
        }
        if preview:
            data["is_preview"] = True
        elif count == 2:
            fresh_flags = {
                "saved_fresh_final": False,
                "saved_fresh_invalid_string": "true",
                "saved_fresh_invalid_null": None,
                "saved_fresh_invalid_number": 0,
            }
            if status in fresh_flags:
                data["is_preview"] = fresh_flags[status]
        return httpx.Response(200, json={"success": True, "data": data})

    data_route = respx.get(f"{BASE}/rest/api/report-ai-job/420/data").mock(
        side_effect=[page(1), page(2, preview=status == "saved_fresh_preview")],
    )
    status_route = respx.get(f"{BASE}/rest/api/report-ai-job/420").mock(
        return_value=(
            httpx.Response(403, json={"success": False, "data": {"error_code": "FORBIDDEN"}})
            if status == "forbidden" else httpx.Response(
                200, json=(
                    _job("saved", id=421) if status == "wrong_id" else
                    _job([] if status == "malformed_status" else
                         "saved" if status.startswith("saved_fresh_") else status)
                ),
            )
        ),
    )
    headers, runtime = bearer_runtime_patch(is_depersonalized=private)
    with headers, runtime:
        if expected is None:
            with pytest.raises(ToolError, match="(?i)status|forbidden|mode") as raised:
                await mcp.call_tool("get_report_ai_job_data", {"job_id": 420})
            assert phone not in str(raised.value) and "/rest/api/" not in str(raised.value)
            assert status_route.call_count == 1
            assert data_route.call_count == (2 if status.startswith("saved_fresh_invalid_") else 1)
            assert {call.request.method for call in respx.calls} == {"GET"}
            reminder.assert_not_awaited()
            return
        data = (await mcp.call_tool("get_report_ai_job_data", {"job_id": 420})).structured_content["data"]
    assert status_route.call_count == 1
    if data_route.call_count == 2:
        assert [call.request.url.path for call in respx.calls
                if call.request.url.path.startswith("/rest/api/report-ai-job/")] == [
                    "/rest/api/report-ai-job/420/data",
                    "/rest/api/report-ai-job/420",
                    "/rest/api/report-ai-job/420/data",
                ]
    assert not any("/rest/api/report-ai-job/420|" in call.args[0]
                   for call in cache_get.await_args_list)
    assert data["next_action"]["type"] == expected
    assert (phone in str(data["rows"])) == (not private)
    assert {call.request.method for call in respx.calls} == {"GET"}
    if expected == "export_data":
        assert data_route.call_count == 2
        assert data["is_preview"] is False
        assert data["rows"][0]["Количество"] == 2
        assert data["next_action"]["call"]["tool"] == "get_report_ai_job_export"
        assert data["csv_export_url"]
    else:
        assert data_route.call_count == (2 if status == "saved_fresh_preview" else 1)
        assert data["is_preview"] is True and data["limited"] is False
        assert "call" not in data["next_action"]
        assert "csv_export_url" not in data
        reminder.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("code", ["FORBIDDEN", "INVALID_TRANSITION"])
@respx.mock
async def test_preview_read_refusal_never_suggests_write_or_elevation(code):
    from token_scopes import SCOPE_ANALYTICS_READ

    billing_mock()
    route = respx.get(f"{BASE}/rest/api/report-ai-job/420/data").mock(
        return_value=httpx.Response(
            403 if code == "FORBIDDEN" else 409,
            json={"success": False, "data": {"error_code": code},
                  "message": "private-fixture /rest/api/report/startReport?report_id=84"},
        ),
    )
    headers, runtime = bearer_runtime_patch(scopes=(SCOPE_ANALYTICS_READ,))
    with headers, runtime, pytest.raises(ToolError) as raised:
        await mcp.call_tool("get_report_ai_job_data", {"job_id": 420})
    message = str(raised.value)
    assert code in message
    assert "do not save" in message.lower()
    assert "private-fixture" not in message and "/rest/api/" not in message
    assert route.call_count == 1
    assert {call.request.method for call in respx.calls} == {"GET"}
