"""Unique Report AI measurements across workers and interrupted collection."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
from threading import Barrier

import fakeredis
import httpx
import pytest
import respx
from fastmcp.exceptions import ToolError

import service_metrics
import shared_metric_counters
import report_ai_funnel_metrics
import tools.report_ai as report_ai
from report_ai_funnel_metrics import ReportAiFunnel
from runtime_auth import use_runtime_credentials
from server import mcp
from shared_metric_counters import RedisMetricCounters
from tests.runtime_factories import make_runtime_credentials
from tests.test_stage170_report_ai_tools import BASE, bearer_runtime_patch, billing_mock


EPOCH = 1_800_000_000
JOB = "a" * 64
OTHER_JOB = "b" * 64


def _pair(epoch=EPOCH):
    server = fakeredis.FakeServer()
    redis_a = fakeredis.FakeRedis(server=server, decode_responses=True)
    redis_b = fakeredis.FakeRedis(server=server, decode_responses=True)
    return ReportAiFunnel(redis_a, epoch), ReportAiFunnel(redis_b, epoch), redis_a, redis_b


def _activate(monkeypatch, redis_client, clock=lambda: EPOCH):
    backend = RedisMetricCounters(redis_client)
    monkeypatch.setattr(shared_metric_counters, "get_backend", lambda: backend)
    monkeypatch.setattr(ReportAiFunnel, "_now", lambda self: clock())
    monkeypatch.setattr(report_ai_funnel_metrics, "observation_time", clock)
    monkeypatch.setenv("REPORT_AI_FUNNEL_EPOCH", str(EPOCH))
    monkeypatch.setenv("WEB_SESSION_SECRET", "synthetic-report-ai-funnel-key")


@pytest.mark.parametrize("sweep_first", [False, True])
def test_late_save_deduplicates_between_workers_and_keeps_mature_cohort(sweep_first):
    first, second, _, _ = _pair()
    first.observe(JOB, {"ready", "save_intent"}, now=EPOCH + 1)
    second.observe(JOB, {"ready", "preview_read", "save_intent"}, now=EPOCH + 2)
    first.observe(JOB, {"preview_read"}, now=EPOCH + 3)
    if sweep_first:
        second.settle_due(now=EPOCH + 3604)
    first.observe(JOB, {"saved"}, now=EPOCH + 3650)
    second.observe(JOB, {"saved"}, now=EPOCH + 3651)
    first.settle_due(now=EPOCH + 3652)
    events, conversions = second.snapshot()
    assert {name: events[name] for name in (
        "ready", "preview_read", "save_intent", "ready_without_confirmed_save_1h",
        "saved", "saved_after_ready_1h",
    )} == {
        "ready": 1, "preview_read": 1, "save_intent": 1,
        "ready_without_confirmed_save_1h": 1, "saved": 1,
        "saved_after_ready_1h": 1,
    }
    assert conversions == {"saved": 0, "save_not_confirmed": 1}


def test_exact_deadline_includes_save_across_both_transaction_orders():
    first, second, _, _ = _pair()
    first.observe(JOB, {"ready", "save_intent"}, now=EPOCH)
    first.observe(OTHER_JOB, {"ready", "save_intent"}, now=EPOCH)
    second.observe(JOB, {"saved"}, now=EPOCH + 3600)
    first.settle_due(now=EPOCH + 3600)
    second.observe(OTHER_JOB, {"saved"}, now=EPOCH + 3600)
    second.settle_due(now=EPOCH + 3603)
    events, conversions = first.snapshot()
    assert events["ready_without_confirmed_save_1h"] == 0
    assert events["saved_after_ready_1h"] == 0
    assert conversions == {"saved": 2, "save_not_confirmed": 0}


@pytest.mark.parametrize("mature_before_gap", [False, True])
def test_roll_back_to_legacy_and_resume_excludes_interrupted_pending_windows(mature_before_gap):
    first, _, redis_a, redis_b = _pair()
    original = RedisMetricCounters(redis_a)
    final = RedisMetricCounters(redis_b)
    original.observe_report_ai_lifecycle(JOB, "ready_to_save", EPOCH, 3600)
    first.observe(JOB, {"ready", "save_intent"}, now=EPOCH)
    if mature_before_gap:
        first.settle_due(now=EPOCH + 3603)
    assert final.snapshot() == original.snapshot()
    final.observe_report_ai_lifecycle(JOB, "saved", EPOCH + 20, 3600)

    resumed = ReportAiFunnel(redis_b, EPOCH + 3700)
    resumed.settle_due(now=EPOCH + 3750)
    resumed.observe(JOB, {"ready", "save_intent", "saved"}, now=EPOCH + 3751)
    resumed.settle_due(now=EPOCH + 7400)
    events, conversions = resumed.snapshot()
    assert events["ready"] == events["save_intent"] == events["saved"] == 1
    assert events["ready_without_confirmed_save_1h"] == int(mature_before_gap)
    assert events["saved_after_ready_1h"] == 0
    assert conversions == {"saved": 0, "save_not_confirmed": int(mature_before_gap)}
    assert final.snapshot()["report_ai_job_terminal_outcomes_total"]["saved"] == 1


def test_missing_intent_only_keeps_observed_lifecycle():
    first, second, _, _ = _pair()
    first.observe(JOB, {"ready"}, now=EPOCH)
    second.observe(JOB, {"saved"}, now=EPOCH + 1800)
    first.settle_due(now=EPOCH + 3601)
    events, conversions = second.snapshot()
    assert events["save_intent"] == 0
    assert events["saved"] == 1
    assert conversions == {"saved": 0, "save_not_confirmed": 0}


def test_scope_denial_and_same_numeric_id_do_not_merge_tenant_observations():
    first, second, _, _ = _pair()
    clinic_a_digest = hashlib.sha256(b"synthetic clinic A report 1").hexdigest()
    clinic_b_digest = hashlib.sha256(b"synthetic clinic B report 1").hexdigest()
    first.observe(clinic_a_digest, {"preview_read", "save_intent", "save_access_denied"}, now=EPOCH)
    second.observe(clinic_a_digest, {"preview_read", "save_intent", "save_access_denied"}, now=EPOCH + 1)
    second.observe(clinic_b_digest, {"preview_read", "save_intent"}, now=EPOCH + 2)
    events, _ = first.snapshot()
    assert events["preview_read"] == 2
    assert events["save_intent"] == 2
    assert events["save_access_denied"] == 1


def test_concurrent_slots_claim_the_same_job_only_once():
    first, second, _, _ = _pair()
    ready = Barrier(2)

    def record(worker):
        ready.wait(timeout=5)
        worker.observe(JOB, {"ready", "preview_read", "save_intent"}, now=EPOCH)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(record, worker) for worker in (first, second)]
        for future in futures:
            future.result(timeout=10)

    events, conversions = first.snapshot()
    assert events["ready"] == events["preview_read"] == events["save_intent"] == 1
    assert conversions == {"saved": 0, "save_not_confirmed": 0}


def test_dynamic_event_and_direct_identity_cannot_reach_redis():
    first, _, redis_a, _ = _pair()
    with pytest.raises(ValueError):
        first.observe(JOB, {"free text from a row"}, now=EPOCH)
    with pytest.raises(ValueError):
        first.observe("123", {"ready"}, now=EPOCH)
    assert redis_a.dbsize() == 0


def test_observation_time_survives_queue_delay_and_out_of_order_delivery():
    first, second, _, _ = _pair()
    first.observe(JOB, {"ready", "save_intent"}, now=EPOCH)
    first.settle_due(now=EPOCH + 3601)
    second.observe(JOB, {"saved"}, now=EPOCH + 3602, observed_at=EPOCH + 3600)
    second.observe(OTHER_JOB, {"saved"}, now=EPOCH + 3610)
    first.observe(OTHER_JOB, {"save_intent"}, now=EPOCH + 3611, observed_at=EPOCH + 3609)
    reordered = "c" * 64
    first.observe(reordered, {"ready", "save_intent"}, now=EPOCH)
    second.observe(reordered, {"saved"}, now=EPOCH + 3601)
    first.observe(reordered, {"saved"}, now=EPOCH + 3602, observed_at=EPOCH + 3600)
    first.settle_due(now=EPOCH + 7220)
    events, conversions = first.snapshot()
    assert events["ready_without_confirmed_save_1h"] == events["saved_after_ready_1h"] == 0
    assert conversions == {"saved": 3, "save_not_confirmed": 0}


def test_funnel_dispatch_keeps_the_original_observation_time(monkeypatch):
    first, second, redis_a, _ = _pair()
    current_time = EPOCH
    work = []
    _activate(monkeypatch, redis_a, lambda: current_time)
    monkeypatch.setattr(shared_metric_counters, "dispatch", work.append)
    with use_runtime_credentials(make_runtime_credentials("funnel.test", "synthetic")):
        report_ai._observe_report_ai_funnel(572, "ready", "save_intent")
        work.pop()()
        current_time = EPOCH + 3600
        report_ai._observe_report_ai_funnel(572, "saved")
    current_time = EPOCH + 3602
    second.settle_due()
    work.pop()()
    current_time = EPOCH + 3603
    first.settle_due()
    events, conversions = first.snapshot()
    assert events["ready_without_confirmed_save_1h"] == events["saved_after_ready_1h"] == 0
    assert conversions == {"saved": 1, "save_not_confirmed": 0}


def test_slow_save_delivery_counts_during_open_window():
    first, second, _, _ = _pair()
    first.observe(JOB, {"ready", "save_intent"}, now=EPOCH)
    second.observe(JOB, {"saved"}, now=EPOCH + 1803, observed_at=EPOCH + 1800)
    first.settle_due(now=EPOCH + 3603)
    second.observe(JOB, {"saved"}, now=EPOCH + 3604)

    events, conversions = first.snapshot()
    assert events["saved"] == 1
    assert events["ready_without_confirmed_save_1h"] == events["saved_after_ready_1h"] == 0
    assert conversions == {"saved": 1, "save_not_confirmed": 0}


def test_new_observation_removes_retired_index_members_without_scrape():
    first, _, redis_a, _ = _pair()
    first.observe(JOB, {"ready"}, now=EPOCH)
    due_key = next(redis_a.scan_iter(match="*:due"))
    assert redis_a.zscore(due_key, JOB) is not None
    first.observe(OTHER_JOB, {"ready"}, now=EPOCH + 7 * 86400 + 1)
    assert redis_a.zrange(due_key, 0, -1) == [OTHER_JOB]


def test_funnel_rows_require_active_coverage_and_keep_legacy_scrape(monkeypatch):
    first, _, redis_a, _ = _pair()
    existing = RedisMetricCounters(redis_a)
    existing.observe_report_ai_lifecycle(JOB, "saved", EPOCH, 3600)
    first.observe(OTHER_JOB, {"ready"}, now=EPOCH)
    monkeypatch.setattr(shared_metric_counters, "get_backend", lambda: existing)
    monkeypatch.setattr(ReportAiFunnel, "_now", lambda self: EPOCH)
    monkeypatch.setattr(report_ai_funnel_metrics, "observation_time", lambda: EPOCH)
    monkeypatch.delenv("REPORT_AI_FUNNEL_EPOCH", raising=False)
    before = service_metrics.render_prometheus_metrics()
    assert 'vetmanager_report_ai_job_terminal_outcomes_total{outcome="saved"} 1' in before
    assert "vetmanager_report_ai_funnel_events_total" not in before

    monkeypatch.setenv("REPORT_AI_FUNNEL_EPOCH", str(EPOCH + 1))
    assert "vetmanager_report_ai_funnel_events_total" not in service_metrics.render_prometheus_metrics()

    monkeypatch.setenv("REPORT_AI_FUNNEL_EPOCH", str(EPOCH))
    active = service_metrics.render_prometheus_metrics()
    assert 'vetmanager_report_ai_funnel_events_total{event="ready"} 1' in active
    assert 'vetmanager_report_ai_funnel_events_total{event="preview_read"} 0' in active
    assert 'vetmanager_report_ai_save_intent_1h_total{outcome="saved"} 0' in active
    assert 'vetmanager_report_ai_job_terminal_outcomes_total{outcome="saved"} 1' in active
    assert JOB not in active and OTHER_JOB not in active


@pytest.mark.asyncio
@respx.mock
async def test_failed_privacy_projection_does_not_count_as_preview_read(monkeypatch):
    def reject_projection(*_args, **_kwargs):
        raise ValueError("synthetic sanitizer failure")

    first, _, redis_a, _ = _pair()
    _activate(monkeypatch, redis_a)
    monkeypatch.setattr("tools.depersonalization.sanitize_tool_result", reject_projection)
    billing_mock()
    respx.get(f"{BASE}/rest/api/report-ai-job/572/data").mock(
        return_value=httpx.Response(200, json={
            "success": True, "data": {"rows": [{"Количество": 1}], "is_preview": True},
        }),
    )
    headers, runtime = bearer_runtime_patch(is_depersonalized=True)
    with headers, runtime, pytest.raises(ToolError, match="Depersonalization failed"):
        await mcp.call_tool("get_report_ai_job_data", {"job_id": 572, "user_intent": "save"})
    assert await shared_metric_counters.wait_pending()
    events, conversions = first.snapshot()
    assert events["preview_read"] == events["save_intent"] == 0
    assert conversions == {"saved": 0, "save_not_confirmed": 0}


@pytest.mark.asyncio
@pytest.mark.parametrize(("success", "returned_id"), [(True, 123), (False, 572)])
@respx.mock
async def test_unverified_status_cannot_count_as_a_save(monkeypatch, success, returned_id):
    first, _, redis_a, _ = _pair()
    _activate(monkeypatch, redis_a)
    billing_mock()
    respx.get(f"{BASE}/rest/api/report-ai-job/572").mock(
        return_value=httpx.Response(200, json={
            "success": success, "data": {"job": {"id": returned_id, "status": "saved"}},
        }),
    )
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        await mcp.call_tool("get_report_ai_job", {"job_id": 572})
    assert await shared_metric_counters.wait_pending()
    events, conversions = first.snapshot()
    assert events["saved"] == events["save_intent"] == 0
    assert conversions == {"saved": 0, "save_not_confirmed": 0}


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["mismatched_save", "legacy", "transition", "export"])
@respx.mock
async def test_funnel_records_only_confirmed_same_job_across_status_reads(monkeypatch, kind):
    first, _, redis_a, _ = _pair()
    _activate(monkeypatch, redis_a)
    billing_mock()
    path = f"{BASE}/rest/api/report-ai-job/572"
    saved_job = {"id": 572, "status": "saved", "report_id": 902}
    if kind != "mismatched_save":
        respx.get(path).mock(return_value=httpx.Response(200, json={
            "success": True, "data": {"job": saved_job},
        }))
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        if kind == "mismatched_save":
            respx.post(path + "/save").mock(return_value=httpx.Response(200, json={
                "success": True, "data": {"job": {**saved_job, "id": 123}, "report_id": 902},
            }))
            await mcp.call_tool("save_report_ai_job_as_report", {
                "job_id": 572, "title": "Synthetic report November 2026",
            })
        elif kind == "legacy":
            respx.get(path + "/data").mock(return_value=httpx.Response(200, json={
                "success": True, "data": {"rows": []},
            }))
            await mcp.call_tool("get_report_ai_job_data", {"job_id": 572})
        elif kind == "transition":
            respx.post(path + "/save").mock(return_value=httpx.Response(409, json={
                "success": False, "data": {"error_code": "INVALID_TRANSITION"},
            }))
            with pytest.raises(ToolError, match="INVALID_TRANSITION"):
                await mcp.call_tool("save_report_ai_job_as_report", {
                    "job_id": 572, "title": "Synthetic report November 2026",
                })
        else:
            respx.get(f"{BASE}/rest/api/report/StartReport").mock(
                return_value=httpx.Response(200, json={
                    "success": True, "data": {"report": {"report_file_id": 824}},
                }),
            )
            await mcp.call_tool("get_report_ai_job_export", {"job_id": 572})
    assert await shared_metric_counters.wait_pending()
    events, _ = first.snapshot()
    assert events["saved"] == int(kind != "mismatched_save")
