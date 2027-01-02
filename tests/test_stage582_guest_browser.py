"""Browser round trips with no requests leaving the synthetic MCP app."""

import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect
import pytest

from tests.test_stage316_account_feedback import _prepare_db
from tests.test_stage582_guest_support import RU, _client, _enable, _reply_from_operator


@pytest.mark.browser
@pytest.mark.asyncio
@pytest.mark.parametrize(("layout", "entry", "topic", "text"), [
    ("desktop", "/login", "login", "Не могу войти в кабинет MCP"),
    ("phone", "/register?agent=chatgpt", "connection", "Не получается подключить помощника"),
])
async def test_guest_route_and_reply_browser(tmp_path, monkeypatch, layout, entry, topic, text):
    await _prepare_db(tmp_path, monkeypatch)
    _enable(monkeypatch)

    async def allow(*_args, **_kwargs):
        return True

    async def local_route(route):
        request = route.request
        url = urlsplit(request.url)
        if f"{url.scheme}://{url.netloc}" != RU:
            await route.abort()
            return
        async with _client() as client:
            response = await client.request(request.method, request.url, headers=await request.all_headers(),
                                            content=request.post_data_buffer)
        await route.fulfill(status=response.status_code, headers=dict(response.headers), body=response.content)

    async def capture(page, state, *, mask=()):
        location = os.environ.get("GUEST_BROWSER_EVIDENCE")
        if location:
            directory = Path(location)
            await page.screenshot(path=directory / f"guest-{layout}-{state}.png", full_page=True, mask=list(mask))
            if layout == "phone":
                await page.screenshot(path=directory / f"guest-{layout}-{state}-first.png", mask=list(mask))

    monkeypatch.setattr("web_routes_guest_support.consume_guest_quota", allow)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        options = pw.devices["Pixel 7"] if layout == "phone" else {"viewport": {"width": 1440, "height": 900}}
        try:
            context = await browser.new_context(**options, service_workers="block")
            await context.route("**/*", local_route)
            page = await context.new_page()
            await page.goto(RU)
            help_block = page.get_by_role("heading", name="Нужна помощь?").locator("..")
            help_link = help_block.get_by_role("link", name="Помощь со входом и подключением")
            await expect(help_link).to_have_attribute("href", "/help")
            await expect(help_link).to_have_css("color", "rgb(245, 245, 240)")
            await expect(help_block.locator('a[href$="/issues"]')).to_have_count(0)
            await capture(page, "landing")
            await page.locator(f'main a[href="{entry}"]').first.click()
            await capture(page, "entry")
            await page.locator(f'a[href="/help?topic={topic}"]').click()
            await expect(page.get_by_label("Тема")).to_have_value(topic)
            await expect(page.get_by_role("option", name=text)).to_have_count(1)
            await capture(page, "form")
            await page.get_by_label("На каком шаге возникла проблема?").fill("Синтетическое затруднение")
            await page.get_by_role("button", name="Отправить обращение").click()
            number_node = page.get_by_test_id("guest-ticket-number")
            code_node = page.get_by_test_id("guest-ticket-code")
            number, code = await number_node.inner_text(), await code_node.inner_text()
            await capture(page, "receipt", mask=(number_node, code_node))
            await context.close()

            await _reply_from_operator(tmp_path, monkeypatch, int(number))
            reader = await browser.new_context(**options, service_workers="block")
            await reader.route("**/*", local_route)
            page = await reader.new_page()
            await page.goto(f"{RU}/help")
            await page.get_by_label("Номер").fill(number)
            await page.get_by_label("Код доступа").fill(code)
            await page.get_by_role("button", name="Проверить обращение").click()
            await expect(page.get_by_test_id("guest-ticket-reply")).to_have_text("Ответ для автора гостевого обращения")
            assert code not in page.url
            await capture(page, "reply", mask=(page.get_by_role("heading", level=1),))
            await reader.close()
        finally:
            await browser.close()
