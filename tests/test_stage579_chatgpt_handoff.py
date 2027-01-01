"""The ChatGPT choice travels through the existing RU account forms."""

import re

from oauth_metadata import DEFAULT_SITE_BASE_URL
from tests.account_page_fixtures import _account_page
from tests.web_auth_fixtures import (
    TEST_ACCOUNT_PASSWORD,
    _app_client,
    _extract_csrf_token,
    _post_with_csrf,
)
from web_auth import SESSION_COOKIE_NAME


EMAIL = "chatgpt-handoff@example.invalid"
CREDENTIALS = {"email": EMAIL, "password": TEST_ACCOUNT_PASSWORD}


def _has_choice(response, link):
    assert f'href="{link}?agent=chatgpt"' in response.text
    assert 'name="agent" value="chatgpt"' in response.text
    assert "Вы выбрали ChatGPT" in response.text


def test_ru_registration_and_login_keep_chatgpt_choice(prepared_web_db, monkeypatch, run_async):
    async def exercise():
        monkeypatch.setenv("SITE_BASE_URL", DEFAULT_SITE_BASE_URL + "/")
        monkeypatch.setenv("REGISTRATION_HINT_REGION", "ru")
        monkeypatch.setenv("REGISTRATION_HINT_RU_ORIGIN", DEFAULT_SITE_BASE_URL)
        monkeypatch.setenv("REGISTRATION_HINT_EU_ORIGIN", "https://eu.example")
        async with _app_client() as client:
            register = await client.get("/register?agent=chatgpt")
            _has_choice(register, "/login")
            assert register.text.count('name="agent" value="chatgpt"') == 2
            assert {"no-store", "no-cache"} <= set(register.headers["cache-control"].replace(" ", "").split(","))
            assert register.cookies["vm_csrf"] == _extract_csrf_token(register.text)
            login = await client.get("/login?agent=chatgpt")
            _has_choice(login, "/register")
            submitted = await client.post("/register", follow_redirects=False, data={
                **CREDENTIALS, "agent": "chatgpt", "csrf_token": _extract_csrf_token(register.text),
            })
            assert submitted.status_code == 303
            assert submitted.headers["location"] == "/account?agent=chatgpt"
            assert SESSION_COOKIE_NAME in client.cookies

    run_async(exercise())


def test_chatgpt_login_uses_existing_next_before_choice(prepared_web_db, monkeypatch, run_async):
    async def exercise():
        monkeypatch.delenv("SITE_BASE_URL", raising=False)
        async with _app_client() as client:
            await _post_with_csrf(client, "/register", CREDENTIALS)
            client.cookies.clear()
            for next_value, expected in (
                ("", "/account?agent=chatgpt"),
                ("/account?agent=manus", "/account?agent=manus"),
                ("https://elsewhere.invalid/account", "/account?agent=chatgpt"),
                ("//elsewhere.invalid/account", "/account?agent=chatgpt"),
            ):
                response = await _post_with_csrf(client, "/login", {
                    **CREDENTIALS, "agent": "chatgpt", "next": next_value,
                }, follow_redirects=False)
                assert response.status_code == 303
                assert response.headers["location"] == expected
                session_cookie = next(value for value in response.headers.get_list("set-cookie")
                                      if value.startswith(SESSION_COOKIE_NAME + "="))
                assert "HttpOnly" in session_cookie and "SameSite=strict" in session_cookie
                client.cookies.clear()

    run_async(exercise())


def test_ru_login_post_errors_keep_choice_for_retry(prepared_web_db, monkeypatch, run_async):
    async def exercise():
        monkeypatch.delenv("SITE_BASE_URL", raising=False)
        monkeypatch.setenv("WEB_LOGIN_RATE_LIMIT_ATTEMPTS", "1")
        async with _app_client() as client:
            token = _extract_csrf_token((await client.get("/login?agent=chatgpt")).text)
            for status, csrf in ((403, "invalid"), (401, token), (429, token)):
                response = await client.post("/login", data={
                    **CREDENTIALS, "agent": "chatgpt", "next": "/account", "csrf_token": csrf,
                })
                assert response.status_code == status
                _has_choice(response, "/register")
                assert 'name="next" value="/account"' in response.text
                assert SESSION_COOKIE_NAME not in client.cookies

    run_async(exercise())


def test_other_sites_and_agent_values_keep_general_login(prepared_web_db, monkeypatch, run_async):
    async def exercise():
        async with _app_client() as client:
            await _post_with_csrf(client, "/register", CREDENTIALS)
            client.cookies.clear()
            for origin, agent in (
                (DEFAULT_SITE_BASE_URL, ""), (DEFAULT_SITE_BASE_URL, "unknown"),
                (DEFAULT_SITE_BASE_URL, "claude"), (DEFAULT_SITE_BASE_URL, "manus"),
                ("https://drcloudy-mcp.vromanichev.online", "chatgpt"), ("invalid-origin", "chatgpt"),
            ):
                monkeypatch.setenv("SITE_BASE_URL", origin)
                page = await client.get("/login", params={"agent": agent})
                assert 'href="/register"' in page.text and 'name="agent"' not in page.text
                submitted = await _post_with_csrf(client, "/login", {
                    **CREDENTIALS, "agent": agent,
                }, follow_redirects=False)
                assert submitted.status_code == 303 and submitted.headers["location"] == "/account"
                client.cookies.clear()

    run_async(exercise())


def test_selected_account_uses_chatgpt_steps_when_connection_is_ready(monkeypatch):
    monkeypatch.setenv("SITE_BASE_URL", DEFAULT_SITE_BASE_URL)
    waiting = _account_page(selected_agent="chatgpt", active_connection=None, active_connection_count=0,
                            integration_health_status="unknown")
    assert re.search(r"<p>Вы выбрали ChatGPT\..*Подключения ChatGPT.*</p>", waiting)
    ready = _account_page(selected_agent="chatgpt")
    assert re.search(r'<p>Вы выбрали ChatGPT\. <a[^>]+href="#chatgpt-section">', ready)
    monkeypatch.setenv("SITE_BASE_URL", "https://drcloudy-mcp.vromanichev.online")
    assert "<p>Вы выбрали ChatGPT. Сначала подключите клинику.</p>" in _account_page(selected_agent="chatgpt")
