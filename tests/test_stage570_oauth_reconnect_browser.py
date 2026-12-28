"""Browser acceptance for reconnecting the same synthetic OAuth client."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import pytest
from playwright.sync_api import expect
from sqlalchemy import select

import auth.request as auth_request
import storage
from server import mcp
from storage_models import OAuthGrant
from tests.test_stage173_oauth_metadata import _pkce_challenge, _register_account_with_connection
from tests.test_stage570_oauth_connection_rights import REDIRECT, SITE, USED_AT, authorize_params
from tool_access_registry import PRESET_FULL_ACCESS, PRESET_REPORT_AI
from web_auth import SESSION_COOKIE_NAME, create_account_session_token
from web_html import OAuthGrantUsage, render_oauth_consent_page


async def _grant_rows(account_id):
    async with storage.get_session_factory()() as session:
        grants = (await session.execute(
            select(OAuthGrant).where(OAuthGrant.account_id == account_id).order_by(OAuthGrant.id)
        )).scalars()
        return {grant.id: (grant.access_preset, grant.last_used_at, grant.is_depersonalized, grant.status)
                for grant in grants}


def _capture(page, viewport, state):
    evidence = os.environ.get("MCP_110_SCREENSHOT_DIR")
    if evidence:
        page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path=Path(evidence) / f"{state}-{viewport}-full.png", full_page=True, animations="disabled")
        if viewport == "phone":
            page.screenshot(path=Path(evidence) / f"{state}-{viewport}-first.png", animations="disabled")


def _issue_in_browser(page, http, client_id, verifier):
    with page.expect_response("**/oauth/authorize/consent") as event:
        page.get_by_role("button", name="Разрешить", exact=True).click()
    response = event.value
    assert response.status == 303
    location = response.headers["location"]
    assert location.split("?", 1)[0] == REDIRECT
    assert "https://127.0.0.1:9" in response.headers["content-security-policy"]
    code = parse_qs(urlsplit(location).query)["code"][0]
    response = http.post("/oauth/token", data={
        "grant_type": "authorization_code", "code": code, "client_id": client_id,
        "redirect_uri": REDIRECT, "resource": f"{SITE}/mcp", "code_verifier": verifier,
    })
    assert response.status_code == 200
    return response.json()


def _open_consent(page, url):
    response = page.goto(url)
    assert response.status == 200
    assert "no-store" in response.headers["cache-control"]
    nonce = page.locator("script[nonce]").evaluate("node => node.nonce")
    assert nonce and f"'nonce-{nonce}'" in response.headers["content-security-policy"]
    select_preset = page.get_by_test_id("oauth-new-rights").locator("select")
    expect(select_preset).to_have_value(PRESET_REPORT_AI)
    expect(select_preset.locator("option:checked")).to_have_text("Аналитика")
    return page.get_by_test_id("oauth-last-use")


@pytest.mark.browser
@pytest.mark.parametrize("viewport", ["desktop", "phone"])
def test_browser_reconnect_keeps_previous_grants_and_shows_first_use(
    page, live_server_url, mock_domain_api_key_upstream, upstream_mock_router, monkeypatch, run_async, viewport,
):
    monkeypatch.setenv("SITE_BASE_URL", SITE)
    mock = mock_domain_api_key_upstream(domain="clinic", api_key="secret-key")
    analytics_read = upstream_mock_router.get(f"{mock.resolved_host}/rest/api/client/42").respond(
        200, json={"data": {"id": 42, "firstName": "Синтетическое имя"}}
    )
    full_read = upstream_mock_router.get(f"{mock.resolved_host}/rest/api/client/43").respond(
        200, json={"data": {"id": 43, "firstName": "Синтетическое имя"}}
    )
    account_id = run_async(_register_account_with_connection("browser@example.invalid"))
    page.set_viewport_size({"width": 390, "height": 844} if viewport == "phone"
                           else {"width": 1440, "height": 900})
    page.context.add_cookies([{
        "name": SESSION_COOKIE_NAME, "value": create_account_session_token(account_id),
        "url": live_server_url,
    }])
    verifier = "Synthetic-verifier-for-the-local-consent-scenario"
    with httpx.Client(base_url=live_server_url) as http:
        dcr = http.post("/oauth/register", json={
            "client_name": "Демо-помощник", "redirect_uris": [REDIRECT], "scope": "clients.read offline_access",
        })
        assert dcr.status_code == 201
        client_id = dcr.json()["client_id"]
        url = f"{live_server_url}/oauth/authorize?{urlencode(authorize_params(client_id, challenge=_pkce_challenge(verifier)))}"
        history = _open_consent(page, url)
        expect(history).to_contain_text("ещё не обращался")
        _capture(page, viewport, "consent-unused")

        analytics_tokens = _issue_in_browser(page, http, client_id, verifier)
        with monkeypatch.context() as patch:
            patch.setattr(auth_request, "_get_request_headers",
                          lambda: {"authorization": f'Bearer {analytics_tokens["access_token"]}'})
            result = run_async(mcp.call_tool("get_client_by_id", {"client_id": 42}))
        assert result.structured_content["data"]["firstName"] == "[client:42:firstName]"
        old_id, = run_async(_grant_rows(account_id))

        history = _open_consent(page, url)
        expect(history).to_contain_text("Аналитика")
        preset = page.get_by_test_id("oauth-access-preset")
        default_hint = page.get_by_text("По умолчанию выбрана «Аналитика».", exact=True)
        expect(default_hint).to_be_visible()
        preset.select_option(PRESET_FULL_ACCESS)
        expect(default_hint).to_be_hidden()
        expect(page.get_by_test_id("oauth-confirm-full-access")).to_be_visible()
        expect(page.get_by_test_id("oauth-confirm-full-access")).not_to_be_checked()
        page.get_by_role("button", name="Разрешить", exact=True).click()
        expect(page.locator(".error")).to_be_visible()
        assert len(run_async(_grant_rows(account_id))) == 1

        _open_consent(page, url)
        preset.select_option(PRESET_FULL_ACCESS)
        page.get_by_test_id("oauth-confirm-full-access").check()
        page.get_by_test_id("oauth-privacy-personal-data").check()
        _capture(page, viewport, "consent-confirm-full")
        full_tokens = _issue_in_browser(page, http, client_id, verifier)
        refreshed = http.post("/oauth/token", data={
            "grant_type": "refresh_token", "client_id": client_id, "resource": f"{SITE}/mcp",
            "refresh_token": full_tokens["refresh_token"],
        })
        assert refreshed.status_code == 200
        assert set(full_tokens["scope"].split()) == set(refreshed.json()["scope"].split())

        rows_before = run_async(_grant_rows(account_id))
        assert len(rows_before) == 2
        full_id = next(grant_id for grant_id, row in rows_before.items() if row[0] == PRESET_FULL_ACCESS)
        assert rows_before[old_id][1] is not None
        assert rows_before[full_id][1:] == (None, False, "active")
        expect(_open_consent(page, url)).to_contain_text("Аналитика")
        page.goto(f"{live_server_url}/account")
        table = page.get_by_test_id("oauth-grant-list")
        expect(table.get_by_role("row").filter(has_text="Полный доступ")).to_contain_text("Ещё не использовалось")
        _capture(page, viewport, "account-before-use")

        with monkeypatch.context() as patch:
            patch.setattr(auth_request, "_get_request_headers",
                          lambda: {"authorization": f'Bearer {refreshed.json()["access_token"]}'})
            result = run_async(mcp.call_tool("get_client_by_id", {"client_id": 43}))
        assert result.structured_content["data"]["firstName"] == "Синтетическое имя"
        assert analytics_read.call_count == full_read.call_count == 1
        rows_after = run_async(_grant_rows(account_id))
        assert rows_after[old_id] == rows_before[old_id]
        assert rows_after[full_id][1] > rows_after[old_id][1]

        history = _open_consent(page, url)
        expect(history).to_contain_text("Полный доступ")
        last_use_time = history.locator("time").inner_text()
        expect(page.get_by_test_id("oauth-new-rights")).to_contain_text("Прежние подключения сохраняют свои права")
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        _capture(page, viewport, "consent-repeat")

        page.goto(f"{live_server_url}/account")
        full_row = table.get_by_role("row").filter(has_text="Полный доступ")
        expect(full_row).to_contain_text("Самое недавнее обращение")
        expect(full_row.locator("time[data-local-time=seconds]")).to_have_text(last_use_time)
        badge = full_row.locator(".badge-in-use")
        assert badge.evaluate(
            "node => node.getBoundingClientRect().right <= node.closest('td').getBoundingClientRect().right"
        )
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        _capture(page, viewport, "account-after-use")

        _open_consent(page, url)
        _issue_in_browser(page, http, client_id, verifier)
        final_rows = run_async(_grant_rows(account_id))
        assert len(final_rows) == 3 and final_rows[full_id] == rows_after[full_id]
    print(f"local browser {viewport}: DCR 201, consent 200, explicit full confirmation, token/refresh 200, two GET 200 upstream fixtures")


@pytest.mark.browser
def test_browser_connection_selector_switches_history_without_changing_proposed_profile(page):
    html = render_oauth_consent_page(
        csrf_token="synthetic", request_state="synthetic", client_name="Демо-помощник",
        connections=[{"id": 1, "domain": "Первая"}, {"id": 2, "domain": "Вторая"}],
        grant_usage={1: OAuthGrantUsage(PRESET_FULL_ACCESS, USED_AT, "active")},
        script_nonce="synthetic",
    )
    page.set_content(html)
    last_use = page.get_by_test_id("oauth-last-use")
    expect(last_use.get_by_text("Полный доступ")).to_be_visible()
    page.locator('select[name="connection_id"]').select_option("2")
    expect(last_use.get_by_text("ещё не обращался", exact=False)).to_be_visible()
    expect(last_use.get_by_text("Полный доступ")).to_be_hidden()
    expect(page.get_by_test_id("oauth-access-preset")).to_have_value(PRESET_REPORT_AI)
