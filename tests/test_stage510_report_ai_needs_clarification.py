"""Stage 510: Report AI asks clarifying questions instead of guessing.

Upstream finishes such a job as ``failed`` with ``error_code=NEEDS_CLARIFICATION``
and a list of questions in ``clarification_questions``. The agent must see the
code, a bounded copy of the questions and a hint to ask the person, extend
``intent_text`` and create one new job. Rating the job as a failed report is
the wrong continuation, and MCP must never create the new job by itself.

Questions are model output from an external API: untrusted text.
"""

import asyncio
from unittest.mock import AsyncMock

import httpx
import pytest
import respx

import service_metrics
import tools.report_ai as report_ai
from server import mcp
from tests.test_stage170_report_ai_tools import BASE, bearer_runtime_patch, billing_mock
from token_scopes import SCOPE_ANALYTICS_READ
from tool_descriptions import SPECIAL_TOOL_DESCRIPTIONS


JOB_ID = 510
CREATE_PATH = f"{BASE}/rest/api/report-ai-job"
STATUS_PATH = f"{BASE}/rest/api/report-ai-job/{JOB_ID}"
INTENT = "Количество анализов за период"
QUESTIONS = [
    "За какой период нужен отчёт?",
    "Учитывать только выполненные анализы или все назначенные?",
]
PATHS = ("get", "get_wait", "create", "create_wait")


@pytest.fixture(autouse=True)
def _isolated_job_observations():
    report_ai._reset_report_ai_queue_observations()
    yield
    report_ai._reset_report_ai_queue_observations()


def _job(status, **fields):
    return {"success": True, "data": {"job": {"id": JOB_ID, "status": status, **fields}}}


def _clarification_job(questions=QUESTIONS, **extra):
    fields = {
        "error_code": "NEEDS_CLARIFICATION",
        "error_message_safe": "Уточните запрос: " + " ".join(
            q for q in (questions if isinstance(questions, list) else []) if isinstance(q, str)),
        "clarification_questions": questions,
    }
    fields.update(extra)
    return _job("failed", **fields)


def _rating_state(monkeypatch, *, rated=False, error=None, stall=False):
    """Mock only the rating storage boundary used by the tools."""

    async def lookup(**_kwargs):
        if stall:
            await asyncio.sleep(1)
        if error is not None:
            raise error
        return rated

    async def unrated_lookup(**_kwargs):
        if stall:
            await asyncio.sleep(1)
        if error is not None:
            raise error
        return not rated

    monkeypatch.setattr(report_ai, "has_rated_job", lookup)
    monkeypatch.setattr(report_ai, "has_unrated_job", unrated_lookup)
    monkeypatch.setattr(report_ai, "record_created_job", AsyncMock(return_value=True))
    if stall:
        monkeypatch.setattr(report_ai, "REPORT_AI_RATING_REMINDER_TIMEOUT_SECONDS", 0.01)


async def _call(path, monkeypatch, payload, *, scopes=None):
    """Run one public tool path that ends on ``payload``; return job and routes."""

    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(report_ai, "_report_ai_wait_sleep", no_sleep)
    billing_mock()
    if path == "create":
        deduplicated = {**payload, "data": {**payload["data"], "is_deduplicated": True}}
        post = respx.post(CREATE_PATH).mock(return_value=httpx.Response(200, json=deduplicated))
    else:
        post = respx.post(CREATE_PATH).mock(return_value=httpx.Response(201, json=_job("queued")))
    if path == "get_wait":
        get = respx.get(STATUS_PATH).mock(side_effect=[
            httpx.Response(200, json=_job("recognizing")),
            httpx.Response(200, json=payload),
        ])
    else:
        get = respx.get(STATUS_PATH).mock(return_value=httpx.Response(200, json=payload))
    tool, arguments = {
        "get": ("get_report_ai_job", {"job_id": JOB_ID}),
        "get_wait": ("get_report_ai_job", {"job_id": JOB_ID, "wait_seconds": 30}),
        "create": ("create_report_ai_job", {"intent_text": INTENT}),
        "create_wait": ("create_report_ai_job", {"intent_text": INTENT, "wait_seconds": 30}),
    }[path]
    headers, runtime = bearer_runtime_patch(**({"scopes": scopes} if scopes else {}))
    with headers, runtime:
        result = await mcp.call_tool(tool, arguments)
    return result.structured_content["data"]["job"], post, get


def _assert_clarify_intent(job):
    action = job["next_action"]
    assert action["type"] == "clarify_intent"
    assert action["call"]["tool"] == "create_report_ai_job"
    assert "intent_text" in action["required_args"]
    assert "rate_report_ai_job" not in str(action)


def _assert_workaround(job):
    workaround = job["mcp_workaround"]
    assert workaround["code"] == "NEEDS_CLARIFICATION"
    assert workaround["safe_to_retry"] is True
    steps = " ".join(workaround["steps"])
    assert "create_report_ai_job" in steps
    assert "intent_text" in steps


# Test cases 1, 6, 10: the job read keeps the code, questions and the clarification hint.
@pytest.mark.asyncio
@respx.mock
async def test_get_job_returns_code_questions_and_clarification_hint(monkeypatch):
    _rating_state(monkeypatch)
    job, _post, _get = await _call("get", monkeypatch, _clarification_job())

    assert job["status"] == "failed"
    assert job["error_code"] == "NEEDS_CLARIFICATION"
    assert job["clarification_questions"] == QUESTIONS
    _assert_workaround(job)
    _assert_clarify_intent(job)
    # Questions reach the person from job.clarification_questions, as data.
    assert "clarification_questions" in " ".join(job["mcp_workaround"]["steps"])


# Test case 3 (+ 1 and 6 on every path): waiting paths end with the same hint.
@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("path", PATHS)
async def test_every_job_path_ends_with_same_clarification_hint(monkeypatch, path):
    _rating_state(monkeypatch)
    job, _post, _get = await _call(path, monkeypatch, _clarification_job())

    assert job["id"] == JOB_ID
    assert job["error_code"] == "NEEDS_CLARIFICATION"
    assert job["clarification_questions"] == QUESTIONS
    _assert_workaround(job)
    _assert_clarify_intent(job)


# Raw questions are not returned through error_message_safe: the list is the only channel.
@pytest.mark.asyncio
@respx.mock
async def test_error_message_stays_neutral_for_clarification(monkeypatch):
    _rating_state(monkeypatch)
    payload = _clarification_job()
    raw_message = payload["data"]["job"]["error_message_safe"]
    job, _post, _get = await _call("get", monkeypatch, payload)

    assert job["error_message_safe"] != raw_message
    for question in QUESTIONS:
        assert question not in str(job["error_message_safe"])


# Test case 2: outcome metric counts the code itself.
@pytest.mark.asyncio
@respx.mock
async def test_outcome_metric_counts_needs_clarification(monkeypatch):
    _rating_state(monkeypatch)
    await _call("get", monkeypatch, _clarification_job())

    outcomes = service_metrics.snapshot_service_metrics()["report_ai_outcomes_by_code_total"]
    assert any(key.endswith("|NEEDS_CLARIFICATION") for key in outcomes), outcomes
    assert not any(key.endswith("|unlisted_code_seen") for key in outcomes), outcomes


def test_outcome_recorder_accepts_needs_clarification_as_known_code():
    service_metrics.record_report_ai_outcome_code(
        operation="status", code="NEEDS_CLARIFICATION", upstream_code=True,
    )
    assert service_metrics.snapshot_service_metrics()["report_ai_outcomes_by_code_total"] == {
        "status|NEEDS_CLARIFICATION": 1,
    }


# Test case 4: missing or malformed questions do not break the answer or the hint.
@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("questions", [
    None,
    [],
    "За какой период нужен отчёт?",
    {"question": "За какой период нужен отчёт?"},
    42,
    [1, None, True, {"q": "Период?"}, ["Период?"], ""],
], ids=["null", "empty", "string", "dict", "number", "only-garbage"])
async def test_unusable_questions_become_null_and_hint_stays(monkeypatch, questions):
    _rating_state(monkeypatch)
    job, _post, _get = await _call("get", monkeypatch, _clarification_job(questions))

    assert job["error_code"] == "NEEDS_CLARIFICATION"
    assert job["clarification_questions"] is None
    _assert_workaround(job)
    _assert_clarify_intent(job)


@pytest.mark.asyncio
@respx.mock
async def test_only_non_empty_string_questions_reach_agent(monkeypatch):
    _rating_state(monkeypatch)
    mixed = [QUESTIONS[0], 7, None, "", {"q": "x"}, ["y"], QUESTIONS[1]]
    job, _post, _get = await _call("get", monkeypatch, _clarification_job(mixed))

    assert job["clarification_questions"] == QUESTIONS
    _assert_clarify_intent(job)


@pytest.mark.asyncio
@respx.mock
async def test_questions_are_capped_at_five(monkeypatch):
    _rating_state(monkeypatch)
    many = [f"Вопрос номер {n}: уточните фильтр?" for n in range(1, 9)]
    job, _post, _get = await _call("get", monkeypatch, _clarification_job(many))

    kept = job["clarification_questions"]
    assert len(kept) == 5
    assert all(question in many for question in kept)
    _assert_clarify_intent(job)


@pytest.mark.asyncio
@respx.mock
async def test_long_question_is_truncated_keeping_its_beginning(monkeypatch):
    _rating_state(monkeypatch)
    long_question = "Уточните группировку: " + "по месяцам и по врачам, " * 200
    exact_limit = "Б" * 500
    job, _post, _get = await _call(
        "get", monkeypatch, _clarification_job([long_question, exact_limit]))

    kept = job["clarification_questions"]
    assert len(kept) == 2
    assert 0 < len(kept[0]) <= 500
    assert kept[0].startswith(long_question[:400])
    assert kept[1] == exact_limit
    _assert_clarify_intent(job)


# Test case 9: a rated job or a broken rating lookup keeps clarify_intent.
@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("path", PATHS)
async def test_already_rated_job_keeps_clarify_intent(monkeypatch, path):
    _rating_state(monkeypatch, rated=True)
    job, _post, _get = await _call(path, monkeypatch, _clarification_job())

    _assert_clarify_intent(job)
    _assert_workaround(job)


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("path", PATHS)
async def test_rating_lookup_error_keeps_clarify_intent(monkeypatch, path):
    _rating_state(monkeypatch, error=RuntimeError("rating storage is down"))
    job, _post, _get = await _call(path, monkeypatch, _clarification_job())

    _assert_clarify_intent(job)
    _assert_workaround(job)


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("path", ("get", "create_wait"))
async def test_rating_lookup_timeout_keeps_clarify_intent(monkeypatch, path):
    _rating_state(monkeypatch, stall=True)
    job, _post, _get = await _call(path, monkeypatch, _clarification_job())

    _assert_clarify_intent(job)
    _assert_workaround(job)


# Without the right to create a job the existing access hint stays.
@pytest.mark.asyncio
@respx.mock
async def test_without_write_scope_next_action_is_access_hint(monkeypatch):
    _rating_state(monkeypatch)
    job, _post, _get = await _call(
        "get", monkeypatch, _clarification_job(), scopes=(SCOPE_ANALYTICS_READ,))

    action = job["next_action"]
    assert action["type"] == "access_required"
    assert action["required_scope"] == "report_ai.write"
    assert "call" not in action
    assert job["error_code"] == "NEEDS_CLARIFICATION"


# Test case 8: MCP never creates the new job by itself.
@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("path,expected_posts", [
    ("get", 0), ("get_wait", 0), ("create", 1), ("create_wait", 1),
])
async def test_clarification_never_triggers_automatic_create(monkeypatch, path, expected_posts):
    _rating_state(monkeypatch)
    job, post, _get = await _call(path, monkeypatch, _clarification_job())

    assert job["error_code"] == "NEEDS_CLARIFICATION"
    assert post.call_count == expected_posts


# Test cases 5 and 6: other failed codes keep their previous answers.
@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("code,workaround_code", [
    ("INTENT_REJECTED", "INTENT_REJECTED"),
    ("QUEUE_TIMEOUT", "QUEUE_TIMEOUT"),
    ("LLM_UNAVAILABLE", "LLM_UNAVAILABLE"),
    ("PREVIEW_FAILED", None),
])
async def test_other_failed_codes_keep_rate_failed_job(monkeypatch, code, workaround_code):
    _rating_state(monkeypatch)
    payload = _job("failed", error_code=code, error_message_safe="Синтетическая ошибка",
                   clarification_questions=None)
    job, post, _get = await _call("get", monkeypatch, payload)

    assert job["error_code"] == code
    assert job["error_message_safe"] != "Синтетическая ошибка"
    assert job.get("clarification_questions") is None
    if workaround_code is not None:
        assert job["mcp_workaround"]["code"] == workaround_code
    action = job["next_action"]
    assert action["type"] == "rate_failed_job"
    assert action["call"] == {"tool": "rate_report_ai_job", "arguments": {"job_id": JOB_ID, "score": 1}}
    assert post.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_intent_rejected_workaround_is_unchanged(monkeypatch):
    _rating_state(monkeypatch)
    payload = _job("failed", error_code="INTENT_REJECTED", clarification_questions=None)
    job, _post, _get = await _call("get", monkeypatch, payload)

    workaround = job["mcp_workaround"]
    assert workaround["code"] == "INTENT_REJECTED"
    assert workaround["safe_to_retry"] is True
    assert "rephrase" in " ".join(workaround["steps"]).lower()


@pytest.mark.asyncio
@respx.mock
async def test_queue_timeout_workaround_is_unchanged(monkeypatch):
    _rating_state(monkeypatch)
    payload = _job("failed", error_code="QUEUE_TIMEOUT", clarification_questions=None)
    job, _post, _get = await _call("get", monkeypatch, payload)

    workaround = job["mcp_workaround"]
    assert workaround["code"] == "QUEUE_TIMEOUT"
    assert workaround["safe_to_retry"] is True
    assert "same intent" in " ".join(workaround["steps"])


# Test cases 7 and 10: public texts name the scenario (guard, accepted only red).
@pytest.mark.parametrize("tool_name", [
    "create_report_ai_job", "get_report_ai_job", "rate_report_ai_job",
])
def test_tool_descriptions_mention_needs_clarification(tool_name):
    assert "NEEDS_CLARIFICATION" in SPECIAL_TOOL_DESCRIPTIONS[tool_name]


def test_rating_guidance_excludes_needs_clarification():
    assert "NEEDS_CLARIFICATION" in report_ai.REPORT_AI_RATING_GUIDANCE


@pytest.mark.asyncio
async def test_live_tool_descriptions_mention_needs_clarification():
    tools = {tool.name: tool for tool in await mcp.list_tools()}
    for name in ("create_report_ai_job", "get_report_ai_job"):
        assert "NEEDS_CLARIFICATION" in (tools[name].description or "")


# Clarified behaviour: a clarification job is not a report to rate, so the
# "rating could not be registered" notice must not appear on it; other failed
# jobs keep that notice.
def _registration_unavailable(monkeypatch):
    _rating_state(monkeypatch)

    async def broken_registration(**_kwargs):
        raise RuntimeError("rating storage is down")

    monkeypatch.setattr(report_ai, "record_created_job", broken_registration)


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("path", ("create", "create_wait"))
async def test_clarification_create_has_no_rating_unavailable_notice(monkeypatch, path):
    _registration_unavailable(monkeypatch)
    job, post, _get = await _call(path, monkeypatch, _clarification_job())

    assert post.call_count == 1
    assert job["error_code"] == "NEEDS_CLARIFICATION"
    assert "mcp_rating_unavailable" not in job
    _assert_clarify_intent(job)


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("path", ("create", "create_wait"))
async def test_other_failed_create_keeps_rating_unavailable_notice(monkeypatch, path):
    _registration_unavailable(monkeypatch)
    payload = _job("failed", error_code="INTENT_REJECTED", clarification_questions=None)
    job, post, _get = await _call(path, monkeypatch, payload)

    assert post.call_count == 1
    assert job["error_code"] == "INTENT_REJECTED"
    assert "mcp_rating_unavailable" in job


# Clarified behaviour: without questions the hint asks the person for period,
# filters and grouping instead of pointing at an empty list.
@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("questions", [None, []], ids=["null", "empty"])
async def test_no_questions_guidance_asks_for_period_filters_grouping(monkeypatch, questions):
    _rating_state(monkeypatch)
    job, _post, _get = await _call("get", monkeypatch, _clarification_job(questions))

    _assert_clarify_intent(job)
    guidance = job["next_action"]["guidance"]
    # The empty list may be named, but not offered as the source of questions.
    assert "ask the person job.clarification_questions" not in guidance.lower()
    for word in ("period", "filters", "grouping"):
        assert word in guidance.lower()


@pytest.mark.asyncio
@respx.mock
async def test_questions_guidance_points_at_question_list(monkeypatch):
    _rating_state(monkeypatch)
    job, _post, _get = await _call("get", monkeypatch, _clarification_job())

    _assert_clarify_intent(job)
    assert "job.clarification_questions" in job["next_action"]["guidance"]
