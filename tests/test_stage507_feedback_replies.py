"""Feedback lookup and the account dashboard may only show the caller's replies."""

from argparse import Namespace

import httpx
import pytest
from sqlalchemy import select, text

import auth.request as auth_request
from scripts.triage_agent_feedback import _reply_to_report
from server import mcp
from service_token_service import issue_service_bearer_token
from storage import get_session_factory, reset_storage_state
from storage_models import AgentFeedbackReport
from tests.runtime_factories import patch_runtime_credentials
from tests.test_stage173_oauth_metadata import (
    _authorize_and_consent,
    _exchange_authorization_code,
    _pkce_challenge,
    _prepare_oauth_db,
    _register_account_with_connection,
    _register_oauth_client,
)
from tests.test_stage316_account_feedback import _prepare_db
from web_auth import SESSION_COOKIE_NAME, create_account_session_token


async def _register(client, address):
    page = await client.get("/register")
    token = page.text.split('name="csrf_token" value="', 1)[1].split('"', 1)[0]
    response = await client.post("/register", data={
        "email": address, "password": "Stage507-Synthetic-123", "csrf_token": token,
    })
    assert response.status_code == 303


@pytest.mark.asyncio
async def test_mcp_feedback_lookup_filters_the_owner(tmp_path, monkeypatch):
    await _prepare_db(tmp_path, monkeypatch)
    app = mcp.http_app(path="/mcp", transport="streamable-http")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
        await _register(client, "first@example.test")
        client.cookies.clear()
        await _register(client, "second@example.test")

    first_headers, first_runtime = patch_runtime_credentials("testclinic", "test-key-mock", account_id=1)
    with first_headers, first_runtime:
        submitted = (await mcp.call_tool("report_problem", {
            "category": "bug", "severity": "low", "summary": "Question", "details": "Internal context",
        })).structured_content
        feedback_id = submitted["feedback_id"]
        own = (await mcp.call_tool("get_my_feedback", {"feedback_id": feedback_id})).structured_content

    assert own["feedback"]["feedback_id"] == feedback_id
    assert own["feedback"]["status"] == "received"
    assert own["feedback"]["reply"] is None
    assert set(own["feedback"]) == {"feedback_id", "submitted_at", "subject", "status", "reply"}

    second_headers, second_runtime = patch_runtime_credentials("testclinic", "test-key-mock", account_id=2)
    with second_headers, second_runtime:
        foreign = (await mcp.call_tool("get_my_feedback", {"feedback_id": feedback_id})).structured_content
        missing = (await mcp.call_tool("get_my_feedback", {"feedback_id": 100_000})).structured_content
    assert foreign == missing == {"found": False}


@pytest.mark.asyncio
@pytest.mark.parametrize("auth_mode", ["bearer", "oauth"])
async def test_auth_token_can_create_and_read_own_feedback(auth_mode, tmp_path, monkeypatch):
    engine = await _prepare_oauth_db(tmp_path, monkeypatch)
    monkeypatch.setenv("SITE_BASE_URL", "https://test.example.com")
    owner = await _register_account_with_connection(email="real-owner@example.test")
    stranger = await _register_account_with_connection(email="real-stranger@example.test")

    async def mint_token(account_id):
        if auth_mode == "bearer":
            async with get_session_factory()() as session:
                _, token = await issue_service_bearer_token(
                    session, account_id=account_id, name="Synthetic feedback", ip_mask="*.*.*.*",
                )
                await session.commit()
            return token
        verifier = "Verifier-1234567890-abcdefghijklmnopqrstuvwxyz"
        scope = "clients.read offline_access"
        app = mcp.http_app(path="/mcp", transport="streamable-http")
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            client.cookies.set(SESSION_COOKIE_NAME, create_account_session_token(account_id), path="/")
            client_id = await _register_oauth_client(client, scope=scope)
            code = await _authorize_and_consent(
                client, client_id=client_id, scope=scope, code_challenge=_pkce_challenge(verifier),
            )
            response = await _exchange_authorization_code(
                client, raw_code=code, client_id=client_id, verifier=verifier,
            )
        assert response.status_code == 200
        return response.json()["access_token"]

    try:
        owner_token = await mint_token(owner)
        stranger_token = await mint_token(stranger)
        monkeypatch.setattr(auth_request, "_get_request_headers",
                            lambda: {"authorization": f"Bearer {owner_token}"})
        submitted = (await mcp.call_tool("report_problem", {
            "category": "bug", "severity": "low", "summary": "Question", "details": "Synthetic context",
        })).structured_content
        arguments = {"feedback_id": submitted["feedback_id"]}
        own = (await mcp.call_tool("get_my_feedback", arguments)).structured_content
        assert own["found"] is True
        assert own["feedback"]["feedback_id"] == submitted["feedback_id"]
        monkeypatch.setattr(auth_request, "_get_request_headers",
                            lambda: {"authorization": f"Bearer {stranger_token}"})
        other = (await mcp.call_tool("get_my_feedback", arguments)).structured_content
        assert other == {"found": False}
    finally:
        await engine.dispose()
        reset_storage_state()


@pytest.mark.asyncio
async def test_dashboard_shows_only_own_feedback_after_sign_in(tmp_path, monkeypatch):
    await _prepare_db(tmp_path, monkeypatch)
    app = mcp.http_app(path="/mcp", transport="streamable-http")
    transport = httpx.ASGITransport(app=app)
    async with (httpx.AsyncClient(transport=transport, base_url="http://testserver") as first,
                httpx.AsyncClient(transport=transport, base_url="http://testserver") as second):
        await _register(first, "owner@example.test")
        await _register(second, "other@example.test")
        async with get_session_factory()() as session:
            own = AgentFeedbackReport(account_id=1, source="human", category="bug", severity="low",
                                      status="linked", summary="Synthetic", details="Raw details marker")
            foreign = AgentFeedbackReport(account_id=2, source="model", category="bug", severity="low",
                                          status="new", summary="Synthetic", details="Foreign details")
            session.add_all((own, foreign))
            await session.commit()
            own_id, foreign_id = own.id, foreign.id
        response = await first.get("/account")
        assert response.status_code == 200
        assert f'data-feedback-id="{own_id}"' in response.text
        assert f'data-feedback-id="{foreign_id}"' not in response.text
        assert "Raw details marker" not in response.text
        assert "Ответа пока нет" in response.text

        reply_file = tmp_path / "reply.txt"
        reply_file.write_text("Personal reply <script>fictional</script>", encoding="utf-8")
        await _reply_to_report(Namespace(report_id=own_id, reply_file=reply_file))
        own_page = await first.get("/account")
        other_page = await second.get("/account", params={"before_feedback_id": foreign_id + 1})
        assert "Personal reply &lt;script&gt;fictional&lt;/script&gt;" in own_page.text
        assert "Мои обращения · есть ответы" in own_page.text
        assert "<script>fictional</script>" not in own_page.text
        assert "Personal reply" not in other_page.text

    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock", account_id=1)
    with headers, runtime:
        own = (await mcp.call_tool("get_my_feedback", {"feedback_id": own_id})).structured_content
    assert own["feedback"]["reply"] == "Personal reply <script>fictional</script>"


@pytest.mark.asyncio
async def test_history_is_opt_in_for_mcp_and_visible_in_the_dashboard(tmp_path, monkeypatch):
    await _prepare_db(tmp_path, monkeypatch)
    app = mcp.http_app(path="/mcp", transport="streamable-http")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
        await _register(client, "author@example.test")
        async with get_session_factory()() as session:
            await session.execute(text(
                "INSERT INTO agent_feedback_reports "
                "(id, account_id, source, category, severity, status, summary, details, "
                "reply_origin, reply_origin_evidence, held_reply, reply, reply_sequence) "
                "VALUES (91, 1, 'human', 'other', 'medium', 'linked', 'Synthetic', 'Synthetic', "
                "'reviewed_legacy', 'synthetic-proof', 'Old <b>synthetic</b>', 'New synthetic', 1)"
            ))
            await session.execute(text(
                "INSERT INTO agent_feedback_replies "
                "(operation_id, feedback_id, position, phase, result_version, body, operator, storage_epoch) "
                "VALUES ('synthetic-op', 91, 1, 'release', 'synthetic-v1', 'New synthetic', 'test', 'synthetic-epoch')"
            ))
            await session.commit()
        page = await client.get("/account")
        assert page.status_code == 200
        assert "New synthetic" in page.text
        assert "Old &lt;b&gt;synthetic&lt;/b&gt;" in page.text
        assert "Old <b>synthetic</b>" not in page.text

    args = {"feedback_id": 91}
    for account_id in (1, 2):
        headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock", account_id=account_id)
        with headers, runtime:
            basic = (await mcp.call_tool("get_my_feedback", args)).structured_content
            history = (await mcp.call_tool(
                "get_my_feedback", {**args, "include_history": True},
            )).structured_content
        if account_id == 1:
            assert set(basic) == {"found", "feedback"}
            assert set(basic["feedback"]) == {"feedback_id", "submitted_at", "subject", "status", "reply"}
            assert basic["feedback"] == history["feedback"]
            assert [entry["reply"] for entry in history["reply_history"]] == [
                "New synthetic", "Old <b>synthetic</b>",
            ]
        else:
            assert basic == history == {"found": False}


@pytest.mark.asyncio
async def test_feedback_pagination_and_ownerless_records(tmp_path, monkeypatch):
    await _prepare_db(tmp_path, monkeypatch)
    app = mcp.http_app(path="/mcp", transport="streamable-http")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
        await _register(client, "pager@example.test")
        async with get_session_factory()() as session:
            reports = [AgentFeedbackReport(
                account_id=1, source="human", category="bug", severity="low",
                status="linked", summary="Synthetic", details="Synthetic details",
            ) for _ in range(51)]
            unowned = AgentFeedbackReport(source="auto", category="bug", severity="low",
                                          summary="Synthetic", details="Ownerless details")
            session.add_all([*reports, unowned])
            await session.commit()
            oldest_id, boundary_id = reports[0].id, reports[1].id
            unowned_id = unowned.id

        page = await client.get("/account")
        assert page.text.count('data-feedback-id=') == 50
        assert f'before_feedback_id={boundary_id}' in page.text
        assert f'data-feedback-id="{oldest_id}"' not in page.text
        assert f'data-feedback-id="{unowned_id}"' not in page.text
        next_page = await client.get("/account", params={"before_feedback_id": boundary_id})
        assert next_page.text.count('data-feedback-id=') == 1
        assert f'data-feedback-id="{oldest_id}"' in next_page.text

    reply_file = tmp_path / "reply.txt"
    reply_file.write_text("Synthetic reply", encoding="utf-8")
    with pytest.raises(SystemExit, match="No feedback report with an owner"):
        await _reply_to_report(Namespace(report_id=unowned_id, reply_file=reply_file))


@pytest.mark.browser
def test_browser_reply_is_visible_to_the_author_only(page, live_server_url, run_async, tmp_path):
    def register(visitor, email):
        visitor.goto(f"{live_server_url}/register")
        visitor.get_by_test_id("register-email").fill(email)
        visitor.get_by_test_id("register-password").fill("Stage507-Synthetic-123")
        visitor.get_by_test_id("register-submit").click()
        visitor.get_by_test_id("feedback-history").wait_for()

    register(page, "writer@example.test")
    history = page.get_by_test_id("feedback-history")
    assert "Здесь появятся ваши обращения" in history.inner_text()
    form = page.get_by_test_id("agent-feedback-section")
    form.locator("summary").click()
    form.get_by_test_id("agent-feedback-asked").fill("Проверочная просьба")
    form.get_by_test_id("agent-feedback-received").fill("Проверочный результат")
    form.get_by_test_id("agent-feedback-expected").fill("Ожидаемый результат")
    form.get_by_test_id("agent-feedback-submit").click()
    history.get_by_text("Ответа пока нет").wait_for()

    reply_file = tmp_path / "reply.txt"
    reply_file.write_text("Проверочный персональный ответ", encoding="utf-8")

    async def publish_reply():
        async with get_session_factory()() as session:
            feedback_id = await session.scalar(
                select(AgentFeedbackReport.id)
                .where(AgentFeedbackReport.account_id == 1, AgentFeedbackReport.is_human_web_submission.is_(True))
                .order_by(AgentFeedbackReport.id.desc())
                .limit(1)
            )
        await _reply_to_report(Namespace(report_id=feedback_id, reply_file=reply_file))
        return feedback_id

    feedback_id = run_async(publish_reply())
    page.reload()
    history.get_by_text("Проверочный персональный ответ").wait_for()

    async def record_history():
        async with get_session_factory()() as session:
            await session.execute(text(
                "UPDATE agent_feedback_reports SET reply_origin = 'reviewed_legacy', "
                "reply_origin_evidence = 'synthetic-proof', held_reply = reply, "
                "reply = 'Проверочный итог выпуска', reply_sequence = 1 WHERE id = :feedback_id"
            ), {"feedback_id": feedback_id})
            await session.execute(text(
                "INSERT INTO agent_feedback_replies "
                "(operation_id, feedback_id, position, phase, result_version, body, operator, storage_epoch) "
                "SELECT 'synthetic-op', id, 1, 'release', 'synthetic-v1', reply, 'test', 'synthetic-epoch' "
                "FROM agent_feedback_reports WHERE id = :feedback_id"
            ), {"feedback_id": feedback_id})
            await session.commit()

    run_async(record_history())
    page.reload()
    history.get_by_text("Проверочный итог выпуска").wait_for()
    previous = history.get_by_text("Проверочный персональный ответ")
    assert not previous.is_visible()
    history.get_by_text("Предыдущие ответы").click()
    previous.wait_for()
    other_context = page.context.browser.new_context()
    try:
        other = other_context.new_page()
        register(other, "reader@example.test")
        assert other.get_by_test_id("feedback-history").get_by_text(
            "Проверочный персональный ответ",
        ).count() == 0
        assert other.get_by_test_id("feedback-history").get_by_text("Проверочный итог выпуска").count() == 0
    finally:
        other_context.close()
