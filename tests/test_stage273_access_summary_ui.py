"""Stage 273 — the page says what the preset gives, and the refusal offers the
smallest key that would work.

Before this, the account page offered seven words and one line of copy claiming
the level decides "what the assistant can see" — while five of the seven
presets also allow writing. Nothing on the page said whether a key could delete
a client, and that silence is what the user report was about.
"""

import pytest

from access_summary import (
    ACCESS_AREAS,
    DELETABLE_RECORDS,
    DELETABLE_SHIFTS,
    NOTHING,
    STALE_SCOPES,
    summarize_access,
)
from tool_access_registry import (
    PRESET_FRONTDESK,
    PRESET_FULL_ACCESS,
    TOKEN_PRESET_CHOICES,
    TOKEN_PRESET_LABELS,
    TOKEN_PRESET_SCOPES,
    TOOL_REQUIRED_SCOPES,
    get_presets_allowing_tool,
    get_presets_granting_scope,
)
from token_scopes import (
    SCOPE_CLIENTS_READ,
    SCOPE_RECORDS_DELETE,
    SUPPORTED_TOKEN_SCOPES,
)


def _lines(preset):
    return dict(summarize_access(TOKEN_PRESET_SCOPES[preset]))


def test_every_right_is_shown_somewhere():
    """A right missing from the table disappears from the page silently, and
    the summary starts understating what the key can do."""
    covered = {area.read_scope for area in ACCESS_AREAS} | {area.write_scope for area in ACCESS_AREAS}
    covered.discard(None)
    covered.add(SCOPE_RECORDS_DELETE)

    assert set(SUPPORTED_TOKEN_SCOPES) == covered | STALE_SCOPES


def test_the_delete_line_names_what_is_actually_deletable():
    """If a third deleting tool appears, this text stops being true — better to
    fail here than to keep telling owners it is only clients and pets."""
    deleting = {
        name for name, scopes in TOOL_REQUIRED_SCOPES.items() if SCOPE_RECORDS_DELETE in scopes
    }

    assert deleting == {"delete_client", "delete_pet"}
    assert DELETABLE_RECORDS == "клиенты и питомцы"


@pytest.mark.parametrize("preset", TOKEN_PRESET_CHOICES)
def test_all_three_lines_are_always_there(preset):
    lines = summarize_access(TOKEN_PRESET_SCOPES[preset])

    assert [name for name, _ in lines] == ["Чтение", "Изменение", "Удаление"]


@pytest.mark.parametrize("preset", [p for p in TOKEN_PRESET_CHOICES if p != PRESET_FULL_ACCESS])
def test_only_full_access_erases_clinic_records(preset):
    """Stage 310 split this in two. Deleting is no longer one thing: front
    desk removes shifts from the schedule, and that is not the worry this line
    was written for — erasing a client is."""
    assert DELETABLE_RECORDS not in _lines(preset)["Удаление"]
    assert DELETABLE_RECORDS in _lines(PRESET_FULL_ACCESS)["Удаление"]


def test_the_line_says_shifts_where_shifts_can_be_erased():
    """A key that erases shifts while the page answers "нет" is the promise
    stage 273 exists to keep, broken in a new place."""
    assert DELETABLE_SHIFTS in _lines(PRESET_FRONTDESK)["Удаление"]
    assert DELETABLE_SHIFTS in _lines(PRESET_FULL_ACCESS)["Удаление"]
    assert _lines("doctor")["Удаление"] == NOTHING


def test_read_only_says_it_changes_nothing():
    assert _lines("read_only")["Изменение"] == NOTHING


def test_front_desk_admits_what_it_changes():
    changing = _lines("frontdesk")["Изменение"]

    assert "клиенты" in changing and "питомцы" in changing and "рассылки" in changing


def test_analytics_reads_widely_and_changes_only_reports():
    lines = _lines("report_ai")

    assert "медкарты и госпитализация" in lines["Чтение"]
    assert lines["Изменение"] == "отчёты"


def _narrower_first(labels):
    """Presets ordered by how much they grant, in the labels' own order."""
    by_label = {TOKEN_PRESET_LABELS[preset]: len(TOKEN_PRESET_SCOPES[preset]) for preset in TOKEN_PRESET_CHOICES}
    return [by_label[label] for label in labels]


def test_the_refusal_offers_the_smallest_key_first():
    """The list is what an agent reads to decide what to ask its owner for.
    Full access first taught it to ask for everything."""
    for tool_name, required in TOOL_REQUIRED_SCOPES.items():
        if not required:
            continue
        labels = get_presets_allowing_tool(tool_name)
        if len(labels) < 2:
            continue
        sizes = _narrower_first(labels)

        assert sizes == sorted(sizes), (tool_name, labels)
        if set(required) <= set(TOKEN_PRESET_SCOPES[PRESET_FULL_ACCESS]):
            assert labels[-1] == TOKEN_PRESET_LABELS[PRESET_FULL_ACCESS], (tool_name, labels)


def test_the_rest_path_refusal_orders_the_same_way():
    """`get_presets_granting_scope` is the other place that names presets — the
    refusal a REST call gets. One order, or half the refusals keep teaching the
    old lesson."""
    labels = get_presets_granting_scope(SCOPE_CLIENTS_READ)
    sizes = _narrower_first(labels)

    assert sizes == sorted(sizes), labels
    assert labels[-1] == TOKEN_PRESET_LABELS[PRESET_FULL_ACCESS], labels


def _account_html(**overrides):
    from storage_models import Account
    from web_html import render_account_page

    account = Account(id=1, email="owner@example.com", status="active")
    defaults = dict(
        csrf_token="csrf-token",
        script_nonce="nonce",
        active_connection_count=1,
        bearer_token_count=0,
        active_connection=None,
        integration_health_status="active",
        integration_health_reason="ok",
        bearer_tokens=[],
        oauth_grants=[],
    )
    defaults.update(overrides)
    return render_account_page(account, **defaults)


def _rendered(name, value):
    return f"<strong>{name}:</strong> {value}"


def _summary_block(html):
    """The whole summary container, not its first line.

    Slicing to the first `</div>` stopped inside the first row and made the
    checks below pass on a fragment — the rest of the block, and every other
    preset, went unexamined.
    """
    start = html.index('<div data-testid="token-access-summary"')
    depth = 0
    index = start
    while True:
        opening = html.find("<div", index)
        closing = html.index("</div>", index)
        if opening != -1 and opening < closing:
            depth += 1
            index = opening + 4
            continue
        depth -= 1
        index = closing + 6
        if depth == 0:
            return html[start:index]


def test_the_account_page_says_see_and_change_not_just_see():
    html = _account_html()

    assert "видеть и менять" in html
    assert "определяет, что помощник сможет видеть." not in html


def test_the_account_page_shows_the_summary_of_every_preset():
    html = _account_html()

    for preset in TOKEN_PRESET_CHOICES:
        for name, value in summarize_access(TOKEN_PRESET_SCOPES[preset]):
            assert _rendered(name, value) in html
    assert _rendered("Удаление", NOTHING) in html


def test_the_summary_does_not_bring_a_card_inside_a_card_or_block_wrapping():
    """The owner asked that the page not get worse looking. Nested cards and a
    no-wrap list are the two ways a summary of ten areas does that."""
    html = _account_html()
    summary = _summary_block(html)

    assert "panel-card" not in summary
    assert "<code>" not in summary
    assert "nowrap" not in summary


def test_the_consent_screen_shows_the_same_three_lines():
    from web_html import render_oauth_consent_page

    html = render_oauth_consent_page(
        client_name="ChatGPT",
        request_state="state",
        csrf_token="csrf",
        connections=[{"id": 1, "domain": "clinic-a"}],
        script_nonce="nonce",
    )

    assert _rendered("Удаление", "нет") in html
    assert _rendered("Изменение", "отчёты") in html


@pytest.mark.parametrize(
    ("preset", "reads_tasks", "creates_tasks"),
    [
        ("full_access", True, True),
        ("report_ai", True, False),
        ("frontdesk", True, False),
        ("doctor", True, False),
        ("read_only", False, False),
        ("finance", False, False),
        ("inventory", False, False),
        ("tasks_read", True, False),
        ("tasks_manage", True, True),
    ],
)
def test_stage530_task_access_summary(preset, reads_tasks, creates_tasks):
    from web_html import render_access_summary

    lines = _lines(preset)
    summary = render_access_summary(preset)

    assert ("задачи" in lines["Чтение"].split(", ")) is reads_tasks
    task_creation = "создание задач (только при подключении по логину и паролю Vetmanager)"
    assert (task_creation in lines["Изменение"].split(", ")) is creates_tasks
    assert "задач" not in lines["Удаление"]
    assert ("С API-ключом задачи доступны для просмотра." in summary) is creates_tasks
    assert ("подтвердите её после предпросмотра" in summary) is creates_tasks
    assert "Сервер проверяет одноразовый токен" not in summary


def test_stage530_consent_includes_doctor_and_shows_new_task_scope():
    from web_html import render_oauth_consent_page

    html = render_oauth_consent_page(
        client_name="Тестовый помощник",
        request_state="state",
        csrf_token="csrf",
        connections=[{"id": 1, "domain": "clinic-a", "auth_mode": "domain_api_key"}],
        selected_access_preset="doctor",
        script_nonce="nonce",
    )

    assert '<option value="doctor" selected>Врач</option>' in html
    assert '<div data-oauth-access-summary="doctor"' in html
    assert "clinic-a — API-ключ Vetmanager" in html
    assert "Права на задачи выдаются отдельным уровнем." not in html


@pytest.mark.browser
def test_stage530_switching_task_access_in_bearer_and_oauth_forms(page):
    from storage_models import VetmanagerConnection
    from web_html import render_oauth_consent_page

    page.route("**/*", lambda route: route.abort())
    connection = VetmanagerConnection(domain="synthetic-clinic", auth_mode="domain_api_key", status="active")
    page.set_content(_account_html(active_connection=connection), wait_until="domcontentloaded")
    manual = page.get_by_test_id("token-manual-form")
    quick_issue = page.get_by_test_id("token-quick-issue")
    quick_summary = quick_issue.get_by_test_id("token-quick-access-summary")
    assert quick_summary.get_attribute("open") is None
    assert "Доступно чтение задач." in quick_issue.inner_text()
    quick_summary.locator("summary").click()
    assert "задачи" in quick_summary.inner_text()
    assert "Изменение: отчёты" in quick_summary.inner_text()
    manual.locator("summary").click()

    pages = (
        (
            "token",
            "token-access-summary",
            "[data-manual-report-privacy]",
            "clinical_staff",
        ),
        (
            "oauth",
            "oauth-selected-access-summary",
            "[data-oauth-report-privacy]",
            "doctor",
        ),
    )
    for form, summary_id, report_note, doctor in pages:
        if form == "oauth":
            page.set_content(
                render_oauth_consent_page(
                    csrf_token="fixture-csrf",
                    request_state="fixture-state",
                    client_name="Тестовый помощник",
                    connections=[{"id": 1, "domain": connection.domain, "auth_mode": connection.auth_mode}],
                    script_nonce="fixture-nonce",
                ),
                wait_until="domcontentloaded",
            )
            assert page.get_by_text("synthetic-clinic — API-ключ Vetmanager").is_visible()
        selector = page.get_by_test_id(f"{form}-access-preset")
        summary = page.get_by_test_id(summary_id)
        confirmation = page.get_by_test_id(f"{form}-confirm-full-access")

        selector.select_option("full_access")
        assert "создание задач" in summary.inner_text()
        assert "С API-ключом задачи доступны для просмотра." in summary.inner_text()
        confirmation.check()

        selector.select_option(doctor)
        assert "задачи" in summary.inner_text()
        assert "создание задач" not in summary.inner_text()
        assert confirmation.is_hidden()

        selector.select_option("tasks_read")
        assert "Чтение: задачи" in summary.inner_text()
        assert "Изменение: нет" in summary.inner_text()
        assert page.locator(report_note).is_hidden()

        selector.select_option("tasks_manage")
        assert "Изменение: создание задач" in summary.inner_text()
        assert "С API-ключом задачи доступны для просмотра." in summary.inner_text()
        assert page.locator(report_note).is_hidden()
        assert confirmation.is_hidden()

        selector.select_option("full_access")
        assert page.locator(report_note).is_visible()
        assert not confirmation.is_checked()
