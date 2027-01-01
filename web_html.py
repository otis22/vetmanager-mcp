"""HTML rendering helpers for the web UI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from oauth_metadata import get_mcp_path, get_site_base_url, is_ru_public_site
import re
from datetime import datetime, timezone
from html import escape
from guest_support_protocol import GUEST_HELP_PATH, get_guest_support_settings
from first_request_examples import EXAMPLE_DISCLAIMER, FIRST_REQUEST_EXAMPLES

from env_utils import env_email
from observability_logging import RUNTIME_LOGGER
from privacy_utils import REGISTRATION_ADDRESS_PATH
from storage_models import OAUTH_STATUS_ACTIVE, Account, VetmanagerConnection
from access_summary import summarize_access
from oauth_service import CHATGPT_OAUTH_ACCESS_PRESETS
from token_scopes import SCOPE_TASKS_READ, SCOPE_TASKS_WRITE
from tool_access_registry import (
    PRESET_DOCTOR,
    PRESET_FINANCE,
    PRESET_FRONTDESK,
    PRESET_FULL_ACCESS,
    PRESET_INVENTORY,
    PRESET_READ_ONLY,
    PRESET_REPORT_AI,
    PRESET_TASKS_READ,
    PRESET_TASKS_MANAGE,
    TOKEN_PRESET_SCOPES,
    get_token_preset_label,
)
from vetmanager_auth import (
    VETMANAGER_AUTH_MODE_DOMAIN_API_KEY,
    VETMANAGER_AUTH_MODE_USER_TOKEN,
)
from vetmanager_connection_service import (
    INTEGRATION_HEALTH_ACTIVE,
    INTEGRATION_HEALTH_REAUTH_REQUIRED,
)
from web_security import CSRF_FIELD_NAME

TOKEN_PRESET_DISPLAY_LABELS: dict[str, str] = {
    PRESET_FULL_ACCESS: "Полный доступ",
    PRESET_READ_ONLY: "Только чтение",
    PRESET_FRONTDESK: "Регистратура",
    PRESET_DOCTOR: "Врач",
    PRESET_FINANCE: "Финансы",
    PRESET_INVENTORY: "Номенклатура и склад",
    PRESET_REPORT_AI: "Аналитика",
    PRESET_TASKS_READ: "Чтение задач",
    PRESET_TASKS_MANAGE: "Работа с задачами",
}

TOKEN_STATUS_DISPLAY: dict[str, str] = {
    "active": "Работает",
    "expired": "Истёк",
    "revoked": "Отозван",
}


REPORT_PRIVACY_NOTE = (
    "Отчёты строятся по свободному запросу, поэтому полной гарантии скрытия персональных данных нет. "
    "Мы применяем три слоя защиты: персональные колонки скрываются по названию, распознаваемые телефоны, "
    "почта, адреса и формы ФИО — в значениях; генератору поручено не включать персональные данные.\n\n"
    "Числовые значения в колонках количества сохраняются: телефон без явной подписи может остаться видимым. "
    "Явно помеченные телефонные номера распознаваемых форм скрываются. Одинокая фамилия, склонённая "
    "или слитная запись и редкое имя могут не распознаться.\n\n"
    "Поля записи с ID возвращаются как адресный плейсхолдер для подстановки приложением. "
    "Отчёты, свободный текст и выгрузки очищаются необратимо; ссылка на очищенную выгрузку "
    "живёт трое суток, пока действует выдавший её доступ."
)


def render_access_summary(preset: str) -> str:
    """Показать состав прав и условие создания задач."""
    scopes = TOKEN_PRESET_SCOPES[preset]
    rows = "".join(
        f"<div><strong>{escape(name)}:</strong> {escape(value)}</div>"
        for name, value in summarize_access(scopes)
    )
    if SCOPE_TASKS_WRITE in scopes:
        rows += (
            '<div style="margin-top: 6px;">С API-ключом задачи доступны для просмотра. '
            "Для создания задачи подключите Vetmanager по логину и паролю "
            "и подтвердите её после предпросмотра.</div>"
        )
    return rows


def display_access_label(inferred_preset: str | None) -> str:
    """Russian access label for the cabinet.

    Deliberately separate from `get_token_preset_label`, whose English labels go
    into MCP scope-denied messages read by an AI agent rather than by a person.
    """
    if inferred_preset is None:
        return "Настроен вручную"
    return TOKEN_PRESET_DISPLAY_LABELS.get(
        inferred_preset, get_token_preset_label(inferred_preset)
    )


def display_oauth_access_label(access_preset: str | None) -> str:
    """Use the stored OAuth profile when it names a known preset."""
    return display_access_label(access_preset if access_preset in TOKEN_PRESET_SCOPES else None)


def _account_status_display(status: str) -> str:
    """Stage 210 (K-3): account status is prose for a clinic, not an enum dump."""
    return {
        "active": "активен",
        "blocked": "заблокирован",
        "pending": "ожидает подтверждения",
    }.get(str(status), str(status))


def _timestamp_html(iso_value: str | None, fallback_text: str, *, seconds: bool = False) -> str:
    """Render a timestamp the client can localise.

    Stage 210 (K-7): the attribute carries machine time, the element carries the
    server-rendered UTC string. Without JS the user sees exactly what they saw
    before, so the localisation is an enhancement rather than a dependency.
    """
    if not iso_value:
        return escape(str(fallback_text))
    precision = '="seconds"' if seconds else ""
    return (
        f'<time datetime="{escape(str(iso_value))}" data-local-time{precision}>'
        f"{escape(str(fallback_text))}</time>"
    )


_LOCALIZE_TIMESTAMPS = """
            if (window.Intl && typeof Intl.DateTimeFormat === 'function') {
              const timeOptions = {
                day: 'numeric', month: 'short', year: 'numeric',
                hour: '2-digit', minute: '2-digit',
              };
              const localTime = new Intl.DateTimeFormat('ru-RU', timeOptions);
              const localTimeWithSeconds = new Intl.DateTimeFormat('ru-RU', {...timeOptions, second: '2-digit'});
              for (const node of document.querySelectorAll('time[data-local-time]')) {
                const parsed = new Date(node.getAttribute('datetime'));
                if (!Number.isNaN(parsed.getTime())) {
                  node.title = node.textContent.trim();
                  const formatter = node.dataset.localTime === 'seconds' ? localTimeWithSeconds : localTime;
                  node.textContent = formatter.format(parsed);
                }
              }
            }
"""


_DEFAULT_SITE_BASE_URL = "https://vetmanager-mcp.vromanichev.ru"
_DOCTOR_PRESET_FORM_VALUE = "clinical_staff"
_CHATGPT_OAUTH_PRESET_COPY = {
    PRESET_TASKS_READ: ("Чтение задач", "список и карточки задач по питомцам"),
    PRESET_TASKS_MANAGE: ("Работа с задачами", "просмотр и создание с предпросмотром"),
    PRESET_REPORT_AI: (
        TOKEN_PRESET_DISPLAY_LABELS[PRESET_REPORT_AI],
        "чтение по сводке и работа с отчётами",
    ),
    PRESET_READ_ONLY: (
        "Только чтение",
        "можно смотреть данные, нельзя менять",
    ),
    PRESET_FRONTDESK: (
        "Регистратура",
        "записи на приём, график работы сотрудников, клиенты, питомцы и сообщения",
    ),
    PRESET_DOCTOR: (
        "Врач",
        "приёмы, медкарты, справочники и просмотр задач",
    ),
    PRESET_FULL_ACCESS: (
        "Полный доступ",
        "чтение, изменение и удаление по сводке доступа",
    ),
}


_SUPPORT_ISSUES_URL = "https://github.com/otis22/vetmanager-mcp/issues"

_SUPPORT_EMAIL_RE = re.compile(r"^[A-Za-z0-9._+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")


def _resolve_support_email() -> str:
    """Этап 284: адрес поддержки приходит из окружения, а не из кода.

    Репозиторий открытый — личная почта, вписанная в исходник, остаётся в
    истории git навсегда. Значение приходит от оператора и уезжает в `href`,
    поэтому всё, что не является одним обычным адресом, превращается в пустую
    строку: ссылки просто не будет.
    """
    raw = (os.environ.get("SUPPORT_EMAIL") or "").strip()
    if not raw or len(raw) > 254:
        return ""
    if not _SUPPORT_EMAIL_RE.fullmatch(raw):
        return ""
    return raw


def _resolve_feedback_contact_email() -> str:
    """Stage 316: optional private contact supplied only by runtime environment."""
    return env_email("FEEDBACK_CONTACT_EMAIL")


def _resolve_site_base_url() -> str:
    """Stage 100.5: same validation as landing_page._resolve_site_base_url —
    reject invalid operator input and fall back to prod default.
    """
    return get_site_base_url()


def _resolve_mcp_path() -> str:
    return get_mcp_path()


def _activation_datetime(value: object, fallback: object = None) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return _activation_datetime(None, fallback)
    elif isinstance(fallback, str):
        text = fallback.strip()
        if not text or text in {"Never", "No expiry"}:
            return None
        if text.endswith(" UTC"):
            text = text.removesuffix(" UTC")
        try:
            parsed = datetime.strptime(text, "%Y-%m-%d %H:%M")
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _activation_token_is_usable(token: dict[str, object], *, now: datetime) -> bool:
    if str(token.get("status")) != "active":
        return False
    expires_at = _activation_datetime(token.get("expires_at_raw"), token.get("expires_at"))
    return expires_at is None or expires_at > now


def _activation_token_has_client_usage(token: dict[str, object]) -> bool:
    try:
        if int(token.get("request_count") or 0) > 0:
            return True
    except (TypeError, ValueError):
        RUNTIME_LOGGER.warning(
            "activation request_count parse failed",
            extra={
                "event_name": "activation_request_count_parse_failed",
                "token_id": token.get("id"),
            },
        )
    last_used_at = _activation_datetime(token.get("last_used_at_raw"), token.get("last_used_at"))
    return last_used_at is not None


def compute_activation_state(
    *,
    active_connection: VetmanagerConnection | None,
    integration_health_status: str,
    bearer_tokens: list[dict[str, object]],
    oauth_grants: list[dict[str, object]] | None = None,
    now: datetime | None = None,
) -> str:
    """Stage 197.4: activation funnel state shared by page render and polling.

    Returns one of: needs_connection / needs_token / needs_client_use / ready.

    Stage 260: a connected agent is access too. Judging only by bearer tokens
    told a user who works through OAuth to go issue a token and make a first
    request, while their requests were already arriving.
    """
    now = now or datetime.now(timezone.utc)
    integration_ready = (
        active_connection is not None
        and integration_health_status == INTEGRATION_HEALTH_ACTIVE
    )
    if not integration_ready:
        return "needs_connection"
    grants = [
        grant for grant in (oauth_grants or [])
        if str(grant.get("status")) == OAUTH_STATUS_ACTIVE
        and grant.get("has_live_access", True)
    ]
    has_active_token = any(
        _activation_token_is_usable(token, now=now) for token in bearer_tokens
    )
    if not has_active_token and not grants:
        return "needs_token"
    has_client_usage = any(
        _activation_token_is_usable(token, now=now)
        and _activation_token_has_client_usage(token)
        for token in bearer_tokens
    ) or any(
        _activation_datetime(grant.get("last_used_at_raw"), grant.get("last_used_at")) is not None
        for grant in grants
    )
    if not has_client_usage:
        return "needs_client_use"
    return "ready"


QUICK_TOKEN_NAME = "Мой первый токен"

_ACTIVATION_STEPPER = {
    "needs_connection": "Шаг 1 из 3 — Подключение клиники",
    "needs_token": "Шаг 2 из 3 — Настройте доступ помощнику",
    "needs_client_use": "Шаг 3 из 3 — Первый запрос",
}


def hidden_csrf_input(csrf_token: str) -> str:
    return f'<input type="hidden" name="{CSRF_FIELD_NAME}" value="{escape(csrf_token)}">'


def render_shell(title: str, body: str, *, main_class: str = "card", noindex: bool = False) -> str:
    robots = '<meta name="robots" content="noindex, nofollow, noarchive">' if noindex else ""
    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  {robots}
  <title>{escape(title)}</title>
  <style>
    :root {{
      --bg: #f3efe4;
      --paper: rgba(255, 251, 244, 0.92);
      --ink: #1d2321;
      --muted: #58645f;
      --accent: #bb4d24;
      --line: rgba(29, 35, 33, 0.12);
      --danger: #9c3d1c;
      --danger-line: #d9b3a6;
      --warn-bg: #f6ecd6;
      --warn-ink: #7d5808;
      --ok-bg: #dcece0;
      --ok-ink: #2c5f3a;
      --off-bg: #e7eaec;
      --off-ink: #5f6d78;
      --font-body: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, "Helvetica Neue", Arial, sans-serif;
      --font-display: "Iowan Old Style", "Source Serif Pro", "Charter", "Cambria", Georgia, serif;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      background:
        radial-gradient(circle at top left, rgba(47, 109, 115, 0.15), transparent 34%),
        linear-gradient(180deg, #faf5ea 0%, var(--bg) 100%);
      color: var(--ink);
      font-family: var(--font-body);
      display: grid;
      place-items: center;
      padding: 24px;
    }}
    .card {{
      width: min(760px, 100%);
      border: 1px solid var(--line);
      border-radius: 30px;
      padding: 28px;
      background: var(--paper);
      box-shadow: 0 24px 72px rgba(58, 41, 22, 0.12);
      backdrop-filter: blur(14px);
    }}
    .account-card {{
      width: min(1040px, 100%);
    }}
    h1 {{
      margin: 0 0 14px;
      font: 700 clamp(2.2rem, 5vw, 3.4rem)/0.95 var(--font-display);
    }}
    p, li, label, input, select, button, a {{
      font-size: 1rem;
      line-height: 1.6;
    }}
    p, li, label {{ color: var(--muted); }}
    form {{
      display: grid;
      gap: 14px;
      margin-top: 18px;
    }}
    label {{ display: block; }}
    input, select {{
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 18px;
      padding: 14px 16px;
      background: rgba(255, 255, 255, 0.9);
      color: var(--ink);
    }}
    button, .link {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      border-radius: 999px;
      padding: 13px 18px;
      text-decoration: none;
      border: 0;
      cursor: pointer;
      font-weight: 700;
    }}
    button {{
      background: rgba(255, 255, 255, 0.72);
      color: var(--ink);
      border: 1px solid var(--line);
    }}
    button.primary {{
      background: var(--accent);
      color: #fff9f3;
      border-color: var(--accent);
    }}
    button.danger {{
      background: transparent;
      color: var(--danger);
      border: 1px solid var(--danger-line);
    }}
    button.danger:hover,
    button.danger:focus-visible {{
      background: var(--danger);
      color: #fff9f3;
      border-color: var(--danger);
    }}
    .link {{
      color: var(--ink);
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.55);
    }}
    .actions {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 12px;
      margin-top: 18px;
    }}
    .actions form {{ margin: 0; }}
    .error {{
      margin-top: 12px;
      padding: 12px 14px;
      border-radius: 16px;
      background: rgba(187, 77, 36, 0.12);
      color: #7d2d14;
    }}
    .success {{
      margin-top: 12px;
      padding: 12px 14px;
      border-radius: 16px;
      background: rgba(47, 109, 115, 0.12);
      color: #1f4b50;
    }}
    .panel-card {{
      margin-top: 18px;
      padding: 18px;
      border-radius: 22px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.68);
    }}
    .hint {{
      font-size: 0.95rem;
      color: var(--muted);
    }}
    .oauth-rights-block h2 {{
      margin: 0 0 6px;
      font-size: 1.1rem;
    }}
    .oauth-rights-block p {{ margin: 4px 0; }}
    .oauth-rights-block time {{ display: inline-block; }}
    .oauth-rights-block .metric {{ margin-top: 8px; }}
    .choice-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
      margin-top: 14px;
    }}
    .choice-option {{
      border: 1px solid var(--line);
      border-radius: 20px;
      padding: 14px;
      background: rgba(255,255,255,0.72);
    }}
    .choice-option:has(input:checked) {{
      border-color: var(--accent);
      box-shadow: 0 0 0 1px var(--accent);
      background: rgba(187, 77, 36, 0.06);
    }}
    button:disabled {{
      opacity: 0.5;
      cursor: not-allowed;
    }}
    input:disabled, select:disabled {{
      opacity: 0.6;
      cursor: not-allowed;
    }}
    .stepper {{
      display: inline-block;
      margin: 0 0 12px;
      padding: 6px 14px;
      border-radius: 999px;
      border: 1px solid var(--accent);
      color: var(--accent);
      font-weight: 700;
      font-size: 0.95rem;
    }}
    .activation-action {{ margin: 8px 0 12px; background: var(--accent); color: #fff9f3; }}
    .form-status {{
      min-height: 1.2em;
      color: var(--muted);
      font-size: 0.95rem;
      align-self: center;
    }}
    .reveal-row {{
      display: flex;
      gap: 8px;
      align-items: center;
    }}
    .reveal-row input {{
      flex: 1;
      min-width: 0;
    }}
    .reveal-toggle {{
      padding: 10px 14px;
      font-size: 0.9rem;
      flex-shrink: 0;
    }}
    .section-block {{
      margin-top: 26px;
      border-top: 1px solid var(--line);
      padding-top: 16px;
    }}
    .section-block > summary {{
      cursor: pointer;
      list-style: none;
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 4px 0;
    }}
    .section-block > summary::-webkit-details-marker {{ display: none; }}
    .section-block > summary::after {{
      content: "";
      margin-left: auto;
      width: 9px;
      height: 9px;
      border-right: 2px solid var(--muted);
      border-bottom: 2px solid var(--muted);
      transform: rotate(45deg) translate(-2px, -2px);
      transition: transform 200ms ease;
      flex-shrink: 0;
    }}
    .section-block[open] > summary::after {{
      transform: rotate(-135deg) translate(-2px, -2px);
      border-color: var(--accent);
    }}
    .section-block > summary h2 {{
      display: inline-block;
      margin: 0;
      vertical-align: middle;
    }}
    .section-block > summary .summary-hint {{
      margin-left: 10px;
      color: var(--muted);
      font-size: 0.92rem;
    }}
    .waiting-indicator {{
      display: flex;
      align-items: flex-start;
      gap: 10px;
      margin-top: 12px;
      color: #1f4b50;
      font-weight: 600;
    }}
    .waiting-indicator::before {{
      content: "";
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: var(--accent);
      animation: waiting-pulse 1.6s ease-in-out infinite;
      flex-shrink: 0;
      margin-top: 0.45em;
    }}
    .support-link {{ color: var(--accent); text-decoration-color: currentColor; }}
    @keyframes waiting-pulse {{
      0%, 100% {{ opacity: 0.25; }}
      50% {{ opacity: 1; }}
    }}
    .client-guide details {{
      margin-top: 10px;
      padding: 12px 14px;
      border: 1px solid var(--line);
      border-radius: 14px;
      background: rgba(255,255,255,0.7);
    }}
    .client-guide summary {{
      cursor: pointer;
      font-weight: 700;
      color: var(--ink);
    }}
    .client-guide pre {{
      white-space: pre-wrap;
      overflow-wrap: anywhere;
    }}
    .card {{
      min-width: 0;
    }}
    .choice-option {{ cursor: pointer; }}
    .choice-option input {{
      width: 20px;
      height: 20px;
      margin-right: 8px;
      accent-color: var(--accent);
      flex-shrink: 0;
    }}
    .choice-option strong {{
      display: block;
      color: var(--ink);
      margin-bottom: 6px;
    }}
    .choice-option p {{
      margin: 6px 0 0;
      font-size: 0.95rem;
    }}
    .field-panel[hidden], .waiting-indicator[hidden] {{
      display: none;
    }}
    .token-flash {{
      margin-top: 20px;
      padding: 24px;
      border-radius: 24px;
      border: 2px solid var(--accent);
      background: linear-gradient(180deg, rgba(187, 77, 36, 0.08), rgba(255,255,255,0.92));
      scroll-margin-top: 24px;
    }}
    .token-flash-warning {{
      display: flex;
      align-items: flex-start;
      gap: 8px;
      padding: 12px 16px;
      border-radius: 14px;
      background: rgba(187, 77, 36, 0.12);
      color: var(--accent-deep, #7d2d14);
      font-weight: 600;
      font-size: 0.95rem;
      margin-bottom: 16px;
    }}
    .token-flash-value {{
      display: block;
      width: 100%;
      padding: 14px 16px;
      border-radius: 14px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.96);
      font-family: "JetBrains Mono", Consolas, monospace;
      font-size: 0.88rem;
      line-height: 1.5;
      word-break: break-all;
      color: var(--ink);
      user-select: all;
    }}
    .copy-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      margin-top: 12px;
    }}
    .copy-button {{
      white-space: nowrap;
      flex-shrink: 0;
    }}
    .token-flash .copy-button {{ white-space: normal; max-width: 100%; text-align: left; }}
    .copy-status {{
      min-height: 1.2em;
      margin-top: 10px;
      font-size: 0.92rem;
      color: #1f4b50;
    }}
    .token-flash-example {{
      margin-top: 16px;
      padding: 14px 16px;
      border-radius: 14px;
      background: rgba(29, 35, 33, 0.04);
      font-size: 0.85rem;
    }}
    .token-flash-example summary {{
      cursor: pointer;
      font-weight: 600;
      color: var(--ink);
    }}
    .token-flash-example pre {{
      margin: 10px 0 0;
      white-space: pre-wrap;
      word-break: break-all;
      font-size: 0.82rem;
    }}
    .first-request-step {{ margin: 12px 0; font-weight: 650; color: var(--ink); }}
    .first-request-examples {{ margin-top: 14px; display: grid; gap: 10px; }}
    .first-request-pair {{ padding: 10px 12px; border: 1px solid var(--line); border-radius: 12px; background: rgba(255,255,255,0.7); }}
    .first-request-pair p {{ margin: 5px 0; }}
    .first-request-pair button {{ margin-top: 5px; }}
    .grid {{
      display: grid;
      gap: 14px;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      margin-top: 18px;
    }}
    .metric {{
      border: 1px solid var(--line);
      border-radius: 22px;
      padding: 16px;
      background: rgba(255,255,255,0.64);
    }}
    .metric > strong {{
      display: block;
      font-size: 1.8rem;
      color: var(--ink);
    }}
    .section-note {{
      margin-top: 8px;
      color: var(--muted);
    }}
    .activation-status {{
      margin-top: 18px;
      padding: 18px;
      border-radius: 22px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.76);
    }}
    .activation-status h2 {{
      margin: 0 0 8px;
      font-size: 1.25rem;
      line-height: 1.25;
    }}
    .activation-status ul {{
      margin: 12px 0 0;
      padding: 0;
      list-style: none;
    }}
    .activation-status li {{
      margin: 8px 0;
    }}
    .activation-step {{
      display: flex;
      align-items: flex-start;
      gap: 10px;
    }}
    .activation-badge {{
      display: inline-block;
      flex: 0 0 auto;
      min-width: 90px;
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--off-bg);
      color: var(--off-ink);
      text-align: center;
      font-size: 0.75rem;
      font-weight: 700;
      line-height: 1.6;
    }}
    .activation-badge.activation-done {{ background: var(--ok-bg); color: var(--ok-ink); }}
    .activation-badge.activation-next {{ background: #fce7da; color: #7d2d14; }}
    .activation-step-text {{ color: var(--ink); padding-top: 1px; line-height: 1.45; }}
    .activation-step-text small {{ display: block; color: var(--muted); font-size: 0.82rem; line-height: 1.4; }}
    .activation-optional {{ margin: 12px 0 0; font-size: 0.88rem; }}
    .ready-examples {{ margin: 18px 0 0; }}
    .ready-examples h2 {{ margin: 0 0 8px; font-size: 1.3rem; }}
    .ready-examples-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }}
    .ready-examples .first-request-pair {{ background: var(--paper); }}
    @media (max-width: 680px) {{ .ready-examples-grid {{ grid-template-columns: 1fr; }} }}
    .activation-done {{
      color: #1f4b50;
      font-weight: 700;
    }}
    .activation-next {{
      color: #7d2d14;
      font-weight: 700;
    }}
    code {{
      font-family: "JetBrains Mono", Consolas, monospace;
      font-size: 0.92rem;
    }}
    pre {{
      margin: 10px 0 0;
      padding: 14px;
      border-radius: 18px;
      overflow-x: auto;
      background: #1f2427;
      color: #f3ede4;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin-top: 18px;
      font-size: 0.95rem;
    }}
    th, td {{
      padding: 10px 8px;
      border-bottom: 1px solid var(--line);
      text-align: left;
      vertical-align: top;
    }}
    th {{
      color: var(--muted);
      font-weight: 700;
    }}
    .token-table {{
      table-layout: fixed;
    }}
    .token-table th,
    .token-table td {{
      overflow-wrap: anywhere;
    }}
    .token-cell {{
      min-width: 0;
    }}
    .token-name {{
      display: block;
      font-weight: 700;
      color: var(--ink);
      overflow-wrap: anywhere;
    }}
    .token-prefix {{
      display: block;
      margin-top: 3px;
      color: var(--muted);
      font-size: 0.86rem;
    }}
    .token-status {{
      display: inline-block;
      padding: 2px 9px;
      border-radius: 999px;
      background: var(--off-bg);
      color: var(--off-ink);
      font-size: 0.82rem;
      font-weight: 700;
      white-space: nowrap;
    }}
    .status-active {{ background: var(--ok-bg); color: var(--ok-ink); }}
    .status-expired {{ background: var(--off-bg); color: var(--off-ink); }}
    .status-revoked {{ background: rgba(156, 61, 28, 0.12); color: var(--danger); }}
    .badge-in-use {{
      display: inline-block;
      margin-left: 6px;
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--ok-bg);
      color: var(--ok-ink);
      font-size: 0.76rem;
      font-weight: 700;
      white-space: normal;
    }}
    .warning {{
      margin-top: 8px;
      padding: 10px 12px;
      border-radius: 12px;
      background: var(--warn-bg);
      color: var(--warn-ink);
      font-size: 0.92rem;
      line-height: 1.45;
    }}
    /* A record now spans up to three rows: data, details, warning. The
       separator belongs after the last of them, otherwise the details block
       reads as part of the next record. */
    .note-row td, .detail-row td {{
      padding-top: 0;
      border-bottom: 1px solid var(--line);
    }}
    .token-table tbody tr:has(+ .detail-row) > td {{ border-bottom: 0; }}
    .token-table .detail-row:has(+ .note-row) > td {{ border-bottom: 0; }}
    .token-archive {{
      margin-top: 18px;
      border-top: 1px solid var(--line);
      padding-top: 12px;
    }}
    .token-archive > summary {{
      cursor: pointer;
      font-weight: 700;
      color: var(--muted);
      list-style: none;
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 6px 0;
    }}
    .token-archive > summary::-webkit-details-marker {{ display: none; }}
    .token-archive > summary::after {{
      content: "";
      width: 8px;
      height: 8px;
      border-right: 2px solid currentColor;
      border-bottom: 2px solid currentColor;
      transform: rotate(45deg) translate(-2px, -2px);
      transition: transform 200ms ease;
    }}
    .token-archive[open] > summary::after {{
      transform: rotate(-135deg) translate(-2px, -2px);
    }}
    .sr-only {{
      position: absolute;
      width: 1px;
      height: 1px;
      padding: 0;
      margin: -1px;
      overflow: hidden;
      clip: rect(0, 0, 0, 0);
      white-space: nowrap;
      border: 0;
    }}
    .account-topbar {{
      display: flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
      margin-bottom: 22px;
      padding-bottom: 16px;
      border-bottom: 1px solid var(--line);
    }}
    .account-topbar .seal {{
      width: 38px;
      height: 38px;
      border-radius: 11px;
      background: #1e3a4d;
      color: #f5f5f0;
      display: grid;
      place-items: center;
      font-weight: 700;
      font-size: 0.86rem;
      letter-spacing: -0.02em;
      flex-shrink: 0;
    }}
    .account-topbar .who {{
      margin-left: auto;
      color: var(--muted);
      font-size: 0.9rem;
      word-break: break-word;
    }}
    .account-topbar strong {{ font-size: 0.98rem; }}
    .token-details {{
      margin-top: 8px;
      color: var(--muted);
      font-size: 0.9rem;
    }}
    .token-details summary {{
      cursor: pointer;
      font-weight: 700;
      color: var(--muted);
    }}
    .token-details dl {{
      display: grid;
      grid-template-columns: max-content minmax(0, 1fr);
      gap: 4px 10px;
      margin: 8px 0 0;
    }}
    .token-details dt {{
      color: var(--muted);
      font-weight: 700;
    }}
    .token-details dd {{
      margin: 0;
      min-width: 0;
      overflow-wrap: anywhere;
    }}
    .token-action-cell {{
      text-align: right;
    }}
    .token-action-cell form {{
      display: inline-flex;
      margin: 0;
    }}
    .token-action-cell button {{
      padding: 10px 16px;
      white-space: nowrap;
    }}
    @media (max-width: 780px) {{
      .grid {{ grid-template-columns: 1fr; }}
      .choice-grid {{ grid-template-columns: 1fr; }}
      .copy-row {{ grid-template-columns: 1fr; }}
      .token-table,
      .token-table thead,
      .token-table tbody,
      .token-table tr,
      .token-table th,
      .token-table td {{
        display: block;
      }}
      .token-table thead {{
        display: none;
      }}
      .token-table tr {{
        padding: 12px 0;
        border-bottom: 1px solid var(--line);
      }}
      .token-table td {{
        display: flex;
        justify-content: space-between;
        gap: 10px;
        padding: 8px 0;
        border-bottom: 0;
      }}
      .token-table td::before {{
        content: attr(data-label);
        flex: 0 0 50%;
        color: var(--muted);
        font-weight: 700;
        font-size: 0.83rem;
        overflow-wrap: normal;
        word-break: normal;
      }}
      .token-table td.token-cell {{
        display: block;
      }}
      .token-table td.token-cell::before {{
        display: block;
        margin-bottom: 4px;
      }}
      .token-action-cell {{
        text-align: left;
      }}
      .token-table td.grant-name-cell {{
        display: block;
      }}
      .token-table td.grant-name-cell::before {{
        display: block;
        margin-bottom: 4px;
      }}
      .token-table .detail-row td,
      .token-table .note-row td {{
        display: block;
        padding: 4px 0 10px;
      }}
      .token-table .detail-row td::before,
      .token-table .note-row td::before {{
        content: none;
      }}
      .token-action-cell form {{
        justify-content: flex-start;
      }}
    }}
  </style>
</head>
<body>
  <main class="{escape(main_class)}">{body}</main>
</body>
</html>"""


@dataclass(frozen=True)
class RegistrationHintView:
    example: str
    notice: str = ""
    target: str = ""
    target_label: str = ""


def _render_registration_hint(view: RegistrationHintView, csrf_token: str, agent_html: str) -> str:
    notice = f'<p role="status">{escape(view.notice)}</p>' if view.notice else ""
    link = (
        f'<p><a class="link" href="{escape(view.target, quote=True)}" rel="noreferrer">'
        f'Перейти к регистрации в {escape(view.target_label)}</a></p>' if view.target else ""
    )
    return f"""
        <form method="post" action="{REGISTRATION_ADDRESS_PATH}" data-testid="register-address-form">
          {hidden_csrf_input(csrf_token)}
          {agent_html}
          <label for="register-clinic-address">Веб-адрес кабинета</label>
          <div id="register-clinic-address-help">По какому веб-адресу вы входите в Ветменеджер?</div>
          <input id="register-clinic-address" name="clinic_address" type="text" inputmode="url"
                 maxlength="512" autocomplete="off" autocapitalize="off" required
                 aria-describedby="register-clinic-address-help register-clinic-address-example">
          <small id="register-clinic-address-example">Например, {escape(view.example)}.</small>
          <button type="submit" class="secondary">Проверить адрес</button>
        </form>
        {notice}
        {link}
        """


def _guest_help_link(topic: str) -> str:
    if get_guest_support_settings() is None:
        return ""
    return f'<a class="link" href="{GUEST_HELP_PATH}?topic={topic}">Помощь со входом и подключением</a>'


def render_register_page(
    *, csrf_token: str, error: str | None = None, email: str = "", selected_agent: str = "",
    hint: RegistrationHintView | None = None,
) -> str:
    error_html = f'<div class="error">{escape(error)}</div>' if error else ""
    agent_html = f'<input type="hidden" name="agent" value="{escape(selected_agent)}">' if selected_agent else ""
    hint_html = _render_registration_hint(hint, csrf_token, agent_html) if hint else ""
    selected_chatgpt = selected_agent == "chatgpt" and is_ru_public_site()
    login_url = "/login?agent=chatgpt" if selected_chatgpt else "/login"
    choice_html = (
        "<p>Вы выбрали ChatGPT. Создайте аккаунт, затем откройте инструкцию подключения в кабинете.</p>"
        if selected_chatgpt else ""
    )
    return render_shell(
        "Регистрация аккаунта",
        f"""
        <h1>Регистрация аккаунта</h1>
        <p>Аккаунт нужен, чтобы подключить клинику и выдать помощнику доступ. Занимает пару минут.</p>{choice_html}
        {error_html}
        {hint_html}
        <form method="post" action="/register" data-testid="register-form">
          {hidden_csrf_input(csrf_token)}
          {agent_html}
          <label>Email
            <input type="email" name="email" autocomplete="email" value="{escape(email)}" required data-testid="register-email">
          </label>
          <label>Пароль
            <input type="password" name="password" autocomplete="new-password" minlength="8" required data-testid="register-password">
            <small style="color: var(--muted); font-size: 0.85rem;">Минимум 8 символов</small>
          </label>
          <button type="submit" class="primary" data-testid="register-submit">Создать аккаунт</button>
        </form>
        <div class="actions">
          <a class="link" href="{login_url}">Уже есть аккаунт</a>
          <a class="link" href="/">На лендинг</a>
          {_guest_help_link("connection")}
        </div>
        """,
        noindex=True,
    )


def render_login_page(
    *,
    csrf_token: str,
    error: str | None = None,
    email: str = "",
    next_url: str = "",
    selected_chatgpt: bool = False,
) -> str:
    error_html = f'<div class="error">{escape(error)}</div>' if error else ""
    next_html = f'<input type="hidden" name="next" value="{escape(next_url)}">' if next_url else ""
    register_url = "/register?agent=chatgpt" if selected_chatgpt else "/register"
    agent_html = '<input type="hidden" name="agent" value="chatgpt">' if selected_chatgpt else ""
    choice_html = (
        "<p>Вы выбрали ChatGPT. Войдите, чтобы открыть инструкцию подключения в кабинете.</p>"
        if selected_chatgpt else ""
    )
    return render_shell(
        "Вход в аккаунт",
        f"""
        <h1>Вход в аккаунт</h1>
        <p>Войдите, чтобы управлять подключением клиники и ключами доступа.</p>{choice_html}
        {error_html}
        <form method="post" action="/login" data-testid="login-form">
          {hidden_csrf_input(csrf_token)}
          {next_html}{agent_html}
          <label>Email
            <input type="email" name="email" autocomplete="email" value="{escape(email)}" required data-testid="login-email">
          </label>
          <label>Пароль
            <input type="password" name="password" autocomplete="current-password" minlength="8" required data-testid="login-password">
          </label>
          <button type="submit" class="primary" data-testid="login-submit">Войти</button>
        </form>
        <div class="actions">
          <a class="link" href="{register_url}">Создать аккаунт</a>
          <a class="link" href="/">На лендинг</a>
          {_guest_help_link("login")}
        </div>
        """,
    )


@dataclass(frozen=True)
class OAuthGrantUsage:
    """Presentation snapshot of one previously used OAuth grant."""

    access_preset: str | None
    last_used_at: datetime
    status: str


def _oauth_grant_usage_html(usage: OAuthGrantUsage | None) -> str:
    if usage is None:
        return "<p>Этот помощник ещё не обращался к данным через выбранное подключение.</p>"
    stamp = usage.last_used_at
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    stamp = stamp.astimezone(timezone.utc)
    time_html = _timestamp_html(stamp.isoformat(), stamp.strftime("%Y-%m-%d %H:%M:%S UTC"), seconds=True)
    profile = escape(display_oauth_access_label(usage.access_preset))
    status = "" if usage.status == OAUTH_STATUS_ACTIVE else (
        f" · {escape(TOKEN_STATUS_DISPLAY.get(usage.status, usage.status))}"
    )
    return f"<p><strong>{profile}</strong>{status}</p><p>Последнее обращение {time_html}</p>"


def render_oauth_consent_page(
    *,
    csrf_token: str,
    request_state: str,
    client_name: str,
    connections: list[dict[str, str | int]],
    script_nonce: str,
    error: str | None = None,
    selected_access_preset: str = PRESET_REPORT_AI,
    selected_privacy_mode: str = "depersonalized",
    grant_usage: dict[int, OAuthGrantUsage] | None = None,
) -> str:
    client_display_name = client_name.strip() or "помощник"
    consent_title = f"Доступ для {client_display_name}" if client_name.strip() else "Доступ для помощника"
    error_html = f'<div class="error">{escape(error)}</div>' if error else ""
    access_options = "".join(
        (
            f'<option value="{escape(preset)}" {"selected" if selected_access_preset == preset else ""}>'
            f'{escape(_CHATGPT_OAUTH_PRESET_COPY[preset][0])}</option>'
        )
        for preset in CHATGPT_OAUTH_ACCESS_PRESETS
    )
    effective_preview_rows = []
    granted_scope_rows = []
    for preset in CHATGPT_OAUTH_ACCESS_PRESETS:
        title, description = _CHATGPT_OAUTH_PRESET_COPY[preset]
        effective_preview_rows.append(
            "<li>"
            f"<strong>{escape(title)}:</strong> {escape(description)}"
            f'<div style="color: var(--muted); font-size: 0.85rem;">{render_access_summary(preset)}</div>'
            "</li>"
        )
        scopes_text = " ".join(TOKEN_PRESET_SCOPES[preset])
        granted_scope_rows.append(
            "<li>"
            f"<strong>{escape(title)}:</strong> <code>{escape(scopes_text)}</code>"
            "</li>"
        )
    effective_preview_html = "".join(effective_preview_rows)
    selected_access_html = "".join(
        f'<div data-oauth-access-summary="{escape(preset)}"'
        f'{" hidden" if selected_access_preset != preset else ""}>{render_access_summary(preset)}</div>'
        for preset in CHATGPT_OAUTH_ACCESS_PRESETS
    )
    granted_scopes_html = "".join(granted_scope_rows)
    depersonalized_checked = "checked" if selected_privacy_mode != "personal_data" else ""
    personal_data_checked = "checked" if selected_privacy_mode == "personal_data" else ""
    auth_labels = {
        VETMANAGER_AUTH_MODE_DOMAIN_API_KEY: "API-ключ Vetmanager",
        VETMANAGER_AUTH_MODE_USER_TOKEN: "Токен пользователя Vetmanager",
    }
    connection_labels = {
        connection["id"]: " — ".join(filter(None, (
            str(connection.get("domain", "n/a")),
            auth_labels.get(connection.get("auth_mode")),
        )))
        for connection in connections
    }
    if len(connections) == 1:
        connection = connections[0]
        connection_input = (
            f'<input type="hidden" name="connection_id" value="{escape(str(connection["id"]))}">'
            f'<p>Подключение: <code>{escape(connection_labels[connection["id"]])}</code></p>'
        )
    else:
        options = "".join(
            f'<option value="{escape(str(connection["id"]))}">{escape(connection_labels[connection["id"]])}</option>'
            for connection in connections
        )
        connection_input = f"""
          <label>Подключение Vetmanager
            <select name="connection_id" required>
              {options}
            </select>
          </label>
        """
    usage_html = ""
    if connections:
        if grant_usage is None:
            usage_rows = "<p>Сведения о предыдущем использовании временно недоступны.</p>"
        else:
            usage_rows = "".join(
                f'<div data-oauth-grant-usage="{escape(str(connection["id"]))}"'
                f'{" hidden" if len(connections) > 1 else ""}>'
                f'{_oauth_grant_usage_html(grant_usage.get(int(connection["id"])))}</div>'
                for connection in connections
            )
        usage_html = f"""
          <section class="oauth-rights-block metric" data-testid="oauth-last-use" aria-live="polite">
            <h2>Последнее использованное подключение</h2>
            {usage_rows}
          </section>
        """
    return render_shell(
        consent_title,
        f"""
        <h1>{escape(consent_title)}</h1>
        <p><strong>{escape(client_display_name)}</strong> просит доступ к данным Vetmanager.</p>
        {error_html}
        <form method="post" action="/oauth/authorize/consent" data-testid="oauth-consent-form">
          {hidden_csrf_input(csrf_token)}
          <input type="hidden" name="request_state" value="{escape(request_state)}">
          {connection_input}
          {usage_html}
          <section class="oauth-rights-block" data-testid="oauth-new-rights">
            <h2>Права для нового подключения</h2>
            <p class="hint">Выбранный уровень будет выдан после нажатия «Разрешить».
              <span data-oauth-default-access{" hidden" if selected_access_preset != PRESET_REPORT_AI else ""}>По умолчанию выбрана «Аналитика».</span>
            </p>
            <p class="hint">Прежние подключения сохраняют свои права. Их можно отключить в кабинете.</p>
            <label>Уровень доступа
              <select name="access_preset" required data-testid="oauth-access-preset">
                {access_options}
              </select>
              <small style="display: block; color: var(--muted); font-size: 0.85rem;">То, что клиент запросил при подключении, на выданные права не влияет.</small>
            </label>
            <div class="hint" data-testid="oauth-selected-access-summary">{selected_access_html}</div>
            <details class="metric" data-testid="oauth-effective-scope-preview">
              <summary>Что означают уровни доступа</summary>
              <ul>{effective_preview_html}</ul>
            </details>
            <details class="metric" data-testid="oauth-granted-scopes-technical" style="font-size: 0.72rem; color: var(--muted);">
              <summary>Технические scopes, которые выдаёт каждый уровень</summary>
              <ul>{granted_scopes_html}</ul>
            </details>
          </section>
          <fieldset class="metric" style="border: 1px solid var(--line); margin: 16px 0;" data-testid="oauth-privacy-mode">
            <legend>Персональные данные</legend>
            <label style="display: flex; gap: 10px; align-items: start;">
              <input type="radio" name="privacy_mode" value="depersonalized" {depersonalized_checked} data-testid="oauth-privacy-depersonalized" style="width: auto; margin-top: 6px;">
              <span>
                <strong style="display: block; color: var(--ink);">С очисткой персональных данных</strong>
                <small style="color: var(--muted); font-size: 0.85rem;">Распознаваемые ФИО, телефоны, email и адреса скрываются в ответах помощника.<span data-oauth-report-warning style="display: {'none' if selected_access_preset in (PRESET_TASKS_READ, PRESET_TASKS_MANAGE) else 'inline'};"> В отчётах могут оставаться персональные данные.</span></small>
                <small data-oauth-report-privacy style="display: {'none' if selected_access_preset in (PRESET_TASKS_READ, PRESET_TASKS_MANAGE) else 'block'}; color: var(--muted); font-size: 0.85rem; margin-top: 6px; white-space: pre-line;">{escape(REPORT_PRIVACY_NOTE)}</small>
              </span>
            </label>
            <label style="display: flex; gap: 10px; align-items: start;">
              <input type="radio" name="privacy_mode" value="personal_data" {personal_data_checked} data-testid="oauth-privacy-personal-data" style="width: auto; margin-top: 6px;">
              <span>
                <strong style="display: block; color: var(--ink);">Разрешить персональные данные</strong>
                <small style="color: var(--muted); font-size: 0.85rem;">{escape(client_display_name)} сможет видеть имена клиентов, телефоны, email и похожие поля, если выбранные права разрешают такой tool call.</small>
              </span>
            </label>
          </fieldset>
          <label id="oauth-confirm-full-access-row" style="display: flex; gap: 10px; align-items: start;" hidden>
              <input type="checkbox" name="confirm_full_access" value="1" data-testid="oauth-confirm-full-access" style="width: auto; margin-top: 6px;">
            <span>
              <strong style="display: block; color: var(--ink);">Подтвердить полный доступ</strong>
              <small style="color: var(--muted); font-size: 0.85rem;">Нужно только для полного доступа.</small>
            </span>
          </label>
          <button type="submit" class="primary">Разрешить</button>
        </form>
        <script nonce="{escape(script_nonce)}">
          (() => {{
            const preset = document.querySelector('[data-testid="oauth-access-preset"]');
            const confirmation = document.querySelector('[data-testid="oauth-confirm-full-access"]');
            const confirmationRow = document.getElementById('oauth-confirm-full-access-row');
            const summaries = document.querySelectorAll('[data-oauth-access-summary]');
            const defaultAccessHint = document.querySelector('[data-oauth-default-access]');
            const connectionSelect = document.querySelector('select[name="connection_id"]');
            if (connectionSelect) {{
              const entries = document.querySelectorAll('[data-oauth-grant-usage]');
              const syncUsage = () => {{
                for (const entry of entries) {{
                  entry.hidden = entry.dataset.oauthGrantUsage !== connectionSelect.value;
                }}
              }};
              connectionSelect.addEventListener('change', syncUsage);
              syncUsage();
            }}
            const syncFullAccessConfirmation = () => {{
              const requiresConfirmation = preset.value === '{PRESET_FULL_ACCESS}';
              defaultAccessHint.hidden = preset.value !== '{PRESET_REPORT_AI}';
              confirmationRow.hidden = !requiresConfirmation;
              confirmationRow.style.display = requiresConfirmation ? 'flex' : 'none';
              const taskPreset = preset.value === '{PRESET_TASKS_READ}' || preset.value === '{PRESET_TASKS_MANAGE}';
              document.querySelector('[data-oauth-report-privacy]').style.display = taskPreset ? 'none' : 'block';
              document.querySelector('[data-oauth-report-warning]').style.display = taskPreset ? 'none' : 'inline';
              for (const summary of summaries) {{
                summary.hidden = summary.dataset.oauthAccessSummary !== preset.value;
              }}
              if (!requiresConfirmation) confirmation.checked = false;
            }};
            preset.addEventListener('change', syncFullAccessConfirmation);
            syncFullAccessConfirmation();
            {_LOCALIZE_TIMESTAMPS}
          }})();
        </script>
        """,
    )


def _render_feedback_history(items: list[dict], next_id: int | None) -> str:
    labels = {"received": "Получено", "reviewing": "На разборе", "reviewed": "Разобрано"}
    rows = []
    for item in items:
        number = escape(str(item["feedback_id"]))
        status = labels[item["status"]]
        date_text = escape(item["submitted_at"][:16].replace("T", " "))
        subject = escape(item.get("subject") or "Обращение")
        reply = ("Ответа пока нет" if item["reply"] is None
                 else escape(item["reply"]) or "Ответ сохранён без текста")
        previous = item.get("reply_history", [])[1:]
        history = ""
        if previous:
            entries = []
            for entry in previous:
                body = escape(entry["reply"]) or "Ответ сохранён без текста"
                submitted = entry["replied_at"]
                date_label = f'<time datetime="{escape(submitted)}">{escape(submitted[:10])}</time>' if submitted else ""
                entries.append(f"<li>{date_label}<p>{body}</p></li>")
            history = f"<details><summary>Предыдущие ответы</summary><ul>{''.join(entries)}</ul></details>"
        rows.append(f'<li data-feedback-id="{number}"><strong>№ {number} {subject}</strong> · {date_text} UTC · '
                    f'{status}<p>{reply}</p>{history}</li>')
    body = f"<ul>{''.join(rows)}</ul>" if rows else "<p>Здесь появятся ваши обращения и ответы на них.</p>"
    navigation = (f'<p><a href="/account?before_feedback_id={escape(str(next_id))}#feedback-history">'
                  'Более ранние обращения</a></p>' if next_id is not None else "")
    return (f'<section class="section-block" id="feedback-history" data-testid="feedback-history">'
            f'<h2>Мои обращения</h2>{body}{navigation}</section>')


def render_account_page(
    account: Account,
    *,
    csrf_token: str,
    script_nonce: str,
    active_connection_count: int,
    bearer_token_count: int,
    active_connection: VetmanagerConnection | None,
    integration_health_status: str,
    integration_health_reason: str,
    bearer_tokens: list[dict[str, object]],
    oauth_grants: list[dict[str, object]],
    integration_error: str | None = None,
    integration_success: str | None = None,
    reauth_retry_allowed: bool = False,
    form_auth_mode: str = VETMANAGER_AUTH_MODE_DOMAIN_API_KEY,
    form_domain: str = "",
    form_vm_login: str = "",
    token_error: str | None = None,
    token_success: str | None = None,
    issued_raw_token: str | None = None,
    token_name: str = "",
    token_expiry_days: str = "30",
    ip_mask: str = "",
    token_access_preset: str = PRESET_REPORT_AI,
    token_is_depersonalized: bool = False,
    issued_token_access_label: str | None = None,
    issued_token_privacy_label: str | None = None,
    activation_now: datetime | None = None,
    selected_agent: str = "",
    feedback_error: str | None = None,
    feedback_success: str | None = None,
    feedback_items: list[dict] | None = None,
    feedback_next_id: int | None = None,
) -> str:
    site_base_url = escape(_resolve_site_base_url())
    selected_auth_mode = form_auth_mode or (
        active_connection.auth_mode if active_connection else VETMANAGER_AUTH_MODE_DOMAIN_API_KEY
    )
    domain_value = form_domain or (active_connection.domain if active_connection else "")
    show_domain_api_key_panel = selected_auth_mode == VETMANAGER_AUTH_MODE_DOMAIN_API_KEY
    show_user_token_panel = selected_auth_mode == VETMANAGER_AUTH_MODE_USER_TOKEN
    show_reauth_retry = (
        reauth_retry_allowed
        and active_connection is not None
        and active_connection.auth_mode == VETMANAGER_AUTH_MODE_USER_TOKEN
    )
    domain_input_attrs = 'data-panel-input="true" data-required-when-active="true"'
    api_key_input_attrs = 'data-panel-input="true" data-required-when-active="true"'
    login_input_attrs = 'data-panel-input="true" data-required-when-active="true"'
    password_input_attrs = 'data-panel-input="true" data-required-when-active="true"'
    if show_domain_api_key_panel:
        login_input_attrs += " disabled"
        password_input_attrs += " disabled"
    else:
        domain_input_attrs += " disabled"
        api_key_input_attrs += " disabled"
    active_connection_html = """
        <p>Vetmanager ещё не подключён. После проверки подключения можно выпустить Bearer-ключ для помощника.</p>
    """
    if active_connection is not None:
        reauth_html = ""
        if integration_health_status == INTEGRATION_HEALTH_REAUTH_REQUIRED:
            reauth_html = """
        <div class="error">
          <strong>Повторная авторизация требуется</strong>
          <p>Сохранённый user token больше не работает. Обычно это происходит после смены пароля в Vetmanager. Выполните повторную авторизацию и обновите токен.</p>
        </div>
        """
        active_connection_html = f"""
        <p>Текущая активная integration:</p>
        <ul>
          <li><strong>Auth mode:</strong> <code>{escape(active_connection.auth_mode)}</code></li>
          <li><strong>Domain:</strong> <code>{escape(active_connection.domain or "n/a")}</code></li>
          <li><strong>Status:</strong> <code>{escape(active_connection.status)}</code></li>
          <li><strong>Health:</strong> <code>{escape(integration_health_status)}</code></li>
        </ul>
        <p>{escape(integration_health_reason)}</p>
        <p>Vetmanager credential хранится в зашифрованном виде и больше не показывается после сохранения.</p>
        {reauth_html}
        """
    error_html = (
        f'<div class="error" id="integration-error" role="alert" data-autoscroll="true">{escape(integration_error)}</div>'
        if integration_error
        else ""
    )
    success_html = (
        '<div class="success" id="integration-success" role="status" data-autoscroll="true">{}'
        ' <a class="link" href="#token-section" data-testid="integration-success-cta">Выпустить ключ доступа</a></div>'.format(
            escape(integration_success)
        )
        if integration_success
        else ""
    )
    token_error_html = (
        f'<div class="error" role="alert" data-autoscroll="true">{escape(token_error)}</div>'
        if token_error
        else ""
    )
    token_success_html = (
        '<div class="success" role="status">{}</div>'.format(escape(token_success))
        if token_success
        else ""
    )
    manual_presets = (
        PRESET_REPORT_AI,
        PRESET_FULL_ACCESS,
        PRESET_READ_ONLY,
        PRESET_FRONTDESK,
        PRESET_DOCTOR,
        PRESET_FINANCE,
        PRESET_INVENTORY,
        PRESET_TASKS_READ,
        PRESET_TASKS_MANAGE,
    )
    preset_forms = {
        (_DOCTOR_PRESET_FORM_VALUE if preset == PRESET_DOCTOR else preset): preset
        for preset in manual_presets
    }
    preset_options = "".join(
        f'<option value="{escape(form_value)}" '
        f'{"selected" if token_access_preset == preset else ""}>'
        f"{escape(TOKEN_PRESET_DISPLAY_LABELS[preset])}</option>"
        for form_value, preset in preset_forms.items()
    )
    access_summary_blocks = "".join(
        f'<div data-access-summary="{escape(form_value)}"'
        f'{"" if token_access_preset == preset else " hidden"}>'
        f"{render_access_summary(preset)}</div>"
        for form_value, preset in preset_forms.items()
    )
    issued_token_html = ""
    if issued_raw_token:
        issued_examples_html = "".join(
            f'<div class="first-request-pair" data-example-pair="issued">'
            f'<strong id="first-question-{index}">{escape(question)}</strong>'
            f'<p>{escape(answer)}</p>'
            f'<button type="button" class="copy-button" data-copy-source="first-question-{index}" '
            f'data-copy-kind="example" data-copy-status="first-question-status" '
            f'data-copied-text="Вопрос скопирован.">Скопировать вопрос</button></div>'
            for index, (question, answer) in enumerate(FIRST_REQUEST_EXAMPLES[:2])
        )
        issued_access_html = (
            f'<p><strong>Уровень доступа:</strong> {escape(issued_token_access_label)}</p>'
            if issued_token_access_label
            else ""
        )
        issued_privacy_html = (
            f'<p><strong>Персональные данные:</strong> {escape(issued_token_privacy_label)}</p>'
            if issued_token_privacy_label
            else ""
        )
        issued_token_html = f"""
        <section class="token-flash" id="issued-token-panel">
          <h2 style="margin: 0 0 12px;">Ключ доступа создан</h2>
          <div class="token-flash-warning">
            <span style="font-size: 1.2em;">&#9888;</span>
            <span>Токен показывается только один раз. После перезагрузки страницы он будет недоступен. Скопируйте его сейчас.</span>
          </div>
          <code class="token-flash-value" id="issued-token-value" data-testid="issued-token-value">{escape(issued_raw_token)}</code>
          <div class="copy-row">
            <button class="copy-button" id="issued-token-copy-button" type="button" data-copy-source="issued-token-value" data-copy-kind="token" data-copy-status="issued-token-copy-status" data-copied-text="Токен скопирован в буфер обмена.">Скопировать токен</button>
            <button class="copy-button link" id="issued-config-copy-button" type="button" data-copy-source="issued-token-config" data-copy-kind="config" data-copy-status="issued-token-copy-status" data-copied-text="Готовый конфиг скопирован — вставьте его в настройки MCP клиента.">Скопировать готовый конфиг</button>
            <span class="copy-status" id="issued-token-copy-status" aria-live="polite"></span>
          </div>
          <p class="first-request-step" data-motivator="issued"><strong>Остался один шаг:</strong> скопируйте конфиг, вставьте его в MCP-клиент и задайте первый вопрос.</p>
          {issued_access_html}
          {issued_privacy_html}
          <details class="token-flash-example" open data-testid="issued-token-instructions">
            <summary>Как подключить к Cursor / Claude Code</summary>
            <pre id="issued-token-config">{{
  "mcpServers": {{
    "vetmanager": {{
      "url": "{site_base_url}{escape(_resolve_mcp_path())}",
      "headers": {{
        "Authorization": "Bearer {escape(issued_raw_token)}"
      }}
    }}
  }}
}}</pre>
          </details>
          <div class="first-request-examples">{issued_examples_html}</div>
          <p class="hint">Это {escape(EXAMPLE_DISCLAIMER)}.</p>
          <span class="copy-status" id="first-question-status" aria-live="polite"></span>
        </section>
        """
    token_disabled = "disabled" if active_connection is None or integration_health_status != INTEGRATION_HEALTH_ACTIVE else ""
    chatgpt_mcp_url = f"{site_base_url}{_resolve_mcp_path()}"
    token_note = (
        "<p>Сначала подключите Vetmanager, затем можно выпустить ключ доступа.</p>"
        if active_connection is None
        else (
            "<p>Сначала восстановите подключение к Vetmanager, затем можно выпустить ключ доступа.</p>"
            if integration_health_status != INTEGRATION_HEALTH_ACTIVE
            else "<p>Новый токен показывается только один раз. Затем сохраняются только его отпечаток и короткий префикс.</p>"
        )
    )
    if issued_raw_token:
        token_note = ""
    activation_now = activation_now or datetime.now(timezone.utc)
    integration_ready = active_connection is not None and integration_health_status == INTEGRATION_HEALTH_ACTIVE
    has_active_token = any(
        _activation_token_is_usable(token, now=activation_now)
        for token in bearer_tokens
    )
    has_client_usage = any(
        _activation_token_is_usable(token, now=activation_now)
        and _activation_token_has_client_usage(token)
        for token in bearer_tokens
    ) or any(
        str(grant.get("status")) == OAUTH_STATUS_ACTIVE
        and grant.get("has_live_access", True)
        and _activation_datetime(grant.get("last_used_at_raw"), grant.get("last_used_at")) is not None
        for grant in oauth_grants
    )
    active_oauth_grants = [grant for grant in oauth_grants if
        str(grant.get("status")) == OAUTH_STATUS_ACTIVE and grant.get("has_live_access", True)]
    has_oauth = bool(active_oauth_grants)
    has_chatgpt = any(
        str(grant.get("client_name", "")).strip().casefold() == "chatgpt"
        for grant in active_oauth_grants
    )
    has_access = has_active_token or has_oauth
    selected_agent_label = {"chatgpt": "ChatGPT", "claude": "Claude", "manus": "Manus"}.get(selected_agent, "")
    selected_agent_html = (
        f"<p>Вы выбрали {escape(selected_agent_label)}. Сначала подключите клинику.</p>"
        if selected_agent_label
        else ""
    )
    if selected_agent == "chatgpt" and is_ru_public_site():
        if integration_ready:
            selected_agent_html = (
                '<p>Вы выбрали ChatGPT. <a class="link" href="#chatgpt-section">'
                'Открыть инструкцию подключения</a>.</p>'
            )
        else:
            clinic_step = "Восстановите подключение к Vetmanager" if active_connection else "Подключите клинику"
            selected_agent_html = (
                f"<p>Вы выбрали ChatGPT. {clinic_step}, затем откройте раздел «Подключения ChatGPT».</p>"
            )
    activation_state = compute_activation_state(
        active_connection=active_connection,
        integration_health_status=integration_health_status,
        bearer_tokens=bearer_tokens,
        oauth_grants=oauth_grants,
        now=activation_now,
    )
    page_intro_html = ""
    connection_step_label = "Vetmanager подключён"
    if show_reauth_retry:
        page_intro_html = "<p>Проверьте логин и пароль для повторной авторизации.</p>"
        activation_title = "Повторите авторизацию Vetmanager"
        activation_summary = "Проверьте логин и пароль и отправьте форму ещё раз."
        connection_step_label = "Повторная авторизация Vetmanager"
    elif activation_state == "needs_connection":
        page_intro_html = "<p>Свяжите кабинет с клиникой, чтобы помощник мог отвечать по её данным.</p>"
        activation_title = "Подключите Vetmanager"
        activation_summary = "Сначала сохраните рабочую интеграцию клиники."
        connection_step_label = "Подключение Vetmanager"
    elif activation_state == "needs_token":
        activation_title = "Выберите способ подключения"
        activation_summary = "Подключите ChatGPT или выпустите Bearer-ключ для Claude, Cursor и других MCP-клиентов."
    elif activation_state == "needs_client_use":
        activation_title = ("Проверьте ChatGPT" if has_chatgpt else "Откройте помощника") if has_oauth and not has_active_token else "Подключите MCP-клиент"
        activation_summary = f"Для проверки спросите: «{FIRST_REQUEST_EXAMPLES[0][0]}»"
    else:
        activation_title = "Готово к работе"
        activation_summary = f"Помощник уже получает данные клиники. Например, спросите: «{FIRST_REQUEST_EXAMPLES[0][0]}»"
    stepper_html = ""
    if activation_state in _ACTIVATION_STEPPER:
        stepper_html = (
            f'<p class="stepper" data-testid="activation-stepper">'
            f"{escape(_ACTIVATION_STEPPER[activation_state])}</p>"
        )
    waiting_html = ""
    if activation_state == "needs_client_use":
        help_url = f"mailto:{escape(_resolve_support_email())}" if _resolve_support_email() else _SUPPORT_ISSUES_URL
        update_message = (
            "Состояние подключения изменилось. Сохраните выданный ключ перед обновлением страницы."
            if issued_raw_token else
            "Состояние подключения изменилось. Обновите страницу, когда закончите работу с формой."
        )
        waiting_html = (
            '<p class="waiting-indicator" data-testid="activation-waiting" '
            f'data-poll-activation="{activation_state}" data-motivator="waiting">'
            "Осталось немного: ждём первый запрос. После ответа обновим статус, сохранив вашу работу с формами.</p>"
            '<p data-testid="activation-update-notice" role="status" hidden>'
            f"{update_message} "
            '<a class="support-link" href="/account">Обновить страницу</a></p>'
            f'<p>Не получается подключить? <a class="support-link" href="{help_url}">Напишите нам</a>.</p>'
        )

    def _activation_item(done: bool, text: str, *, current: bool = False, detail: str = "") -> str:
        marker_class = "activation-done" if done else ("activation-next" if current else "")
        marker = "Готово" if done else ("Сейчас" if current else "Позже")
        detail_html = f"<small>{escape(detail)}</small>" if detail else ""
        return (
            f'<li class="activation-step"><span class="activation-badge {marker_class}">{escape(marker)}</span>'
            f'<span class="activation-step-text">{escape(text)}{detail_html}</span></li>'
        )

    access_label = "Доступ настроен" if has_access else "Настройте доступ"
    access_detail = "Bearer-ключ выпущен" if has_active_token else "ChatGPT подключён" if has_chatgpt else "OAuth-подключение активно" if has_oauth else ""
    if has_chatgpt and has_active_token:
        optional_chatgpt = "ChatGPT уже подключён как дополнительный вариант."
    elif has_chatgpt:
        optional_chatgpt = "Других помощников можно добавить позже."
    elif has_oauth:
        optional_chatgpt = "ChatGPT — дополнительный вариант подключения. Текущий помощник уже подключён через OAuth."
    else:
        optional_chatgpt = "ChatGPT — дополнительный вариант подключения, необязательный для работы через Claude или Cursor."

    activation_action_html = ""
    if show_reauth_retry:
        activation_action_html = '<a class="link activation-action" href="#integration-section">Повторить авторизацию</a>'
    elif activation_state == "needs_connection":
        activation_action_html = '<a class="link activation-action" href="#integration-section">Перейти к подключению</a>'
    elif activation_state == "needs_token":
        activation_action_html = (
            '<a class="link" href="#token-quick">К форме выпуска ключа</a> '
            '<a class="link" href="#chatgpt-section">Подключить ChatGPT</a>'
        )
    elif activation_state == "needs_client_use" and has_active_token and not issued_raw_token:
        activation_action_html = '<a class="link activation-action" href="#client-connect-config">Настроить Cursor / Claude Code</a>'
    elif activation_state == "ready":
        activation_action_html = '<a class="link activation-action" href="#ready-examples">Посмотреть вопросы</a>'
    activation_html = f"""
        <section class="activation-status" data-testid="activation-status" data-activation-state="{activation_state}">
          <h2>{escape(activation_title)}</h2>
          <p>{escape(activation_summary)}</p>
          {activation_action_html}
          <ul>
            {_activation_item(integration_ready, connection_step_label, current=activation_state == "needs_connection")}
            {_activation_item(has_access, access_label, current=activation_state == "needs_token", detail=access_detail)}
            {_activation_item(has_client_usage, "Помощник сделал первый запрос" if has_client_usage else "Задайте первый вопрос", current=activation_state == "needs_client_use")}
          </ul>
          <p class="activation-optional" data-testid="optional-chatgpt">{escape(optional_chatgpt)}</p>
          {waiting_html}
        </section>
    """
    ready_examples_html = ""
    if activation_state == "ready":
        chosen = (FIRST_REQUEST_EXAMPLES[index] for index in (0, 1, 3, 4))
        pairs = "".join(
            f'<div class="first-request-pair" data-example-pair="ready">'
            f'<strong id="ready-question-{index}">{escape(question)}</strong>'
            f'<p>{escape(answer)}</p>'
            f'<button type="button" class="copy-button" data-copy-source="ready-question-{index}" '
            f'data-copy-kind="example" data-copy-status="ready-question-status" '
            f'data-copied-text="Вопрос скопирован.">Скопировать вопрос</button></div>'
            for index, (question, answer) in enumerate(chosen)
        )
        ready_examples_html = (
            '<section class="ready-examples" id="ready-examples" data-testid="ready-examples" data-motivator="ready">'
            '<h2>Что спросить дальше</h2><div class="ready-examples-grid">'
            f'{pairs}</div><p class="hint">Это {escape(EXAMPLE_DISCLAIMER)}.</p>'
            '<span class="copy-status" id="ready-question-status" aria-live="polite"></span></section>'
        )
    def _token_row(token: dict) -> str:
        status = str(token["status"])
        action_html = "&mdash;"
        if status == "active":
            action_html = (
                f'<form method="post" action="/account/tokens/{token["id"]}/revoke">'
                f'{hidden_csrf_input(csrf_token)}'
                '<button type="submit" class="danger" '
                f'data-confirm="Отозвать ключ «{escape(str(token["name"]))}»? '
                'Помощник, который им пользуется, потеряет доступ.">Отозвать</button>'
                "</form>"
            )
        token_name_html = f"""
                <span class="token-name">{escape(str(token['name']))}</span>
                <code class="token-prefix">{escape(str(token['token_prefix']))}</code>
                <details class="token-details">
                  <summary>Подробнее</summary>
                  <dl>
                    <dt>Данные</dt>
                    <dd>{escape(str(token.get('privacy_label', 'Обычные данные')))}</dd>
                    <dt>Разрешённые адреса</dt>
                    <dd><code>{escape(str(token.get('ip_mask', '*.*.*.*')))}</code></dd>
                    <dt>Действует до</dt>
                    <dd>{_timestamp_html(token.get('expires_at_raw'), token['expires_at'])}</dd>
                  </dl>
                </details>
            """
        return (
            "<tr>"
            f'<td class="token-cell" data-label="Ключ">{token_name_html}</td>'
            f'<td data-label="Доступ">{escape(str(token.get("access_label", "Настроен вручную")))}</td>'
            f'<td data-label="Статус"><span class="token-status status-{escape(status)}">'
            f'{escape(TOKEN_STATUS_DISPLAY.get(status, status))}</span></td>'
            f'<td data-label="Последнее использование">'
            f'{_timestamp_html(token.get("last_used_at_raw"), token["last_used_at"])}</td>'
            f'<td data-label="Запросов">{escape(str(token["request_count"]))}</td>'
            f'<td class="token-action-cell" data-label="Действия">{action_html}</td>'
            "</tr>"
        )

    def _token_table(tokens: list[dict], testid: str) -> str:
        return (
            f'<table class="token-table" data-testid="{testid}">'
            '<colgroup><col style="width: 31%;"><col style="width: 16%;"><col style="width: 11%;"><col style="width: 17%;"><col style="width: 10%;"><col style="width: 15%;"></colgroup>'
            "<thead><tr>"
            "<th>Ключ</th><th>Доступ</th><th>Статус</th><th>Последнее использование</th>"
            "<th>Запросов</th><th><span class=\"sr-only\">Действия</span></th>"
            "</tr></thead>"
            f"<tbody>{''.join(_token_row(token) for token in tokens)}</tbody>"
            "</table>"
        )

    token_list_html = "<p>Ключей пока нет.</p>"
    working_tokens = [t for t in bearer_tokens if str(t["status"]) == "active"]
    finished_tokens = [t for t in bearer_tokens if str(t["status"]) != "active"]
    if bearer_tokens:
        parts = []
        if working_tokens:
            parts.append(_token_table(working_tokens, "token-list"))
        else:
            parts.append('<p data-testid="token-list">Рабочих ключей нет.</p>')
        if finished_tokens:
            parts.append(
                '<details class="token-archive" data-testid="finished-tokens">'
                f"<summary>Завершённые ключи · {len(finished_tokens)}</summary>"
                f'{_token_table(finished_tokens, "finished-token-list")}'
                "</details>"
            )
        token_list_html = "".join(parts)
    oauth_grants_html = "<p>Подключений ChatGPT пока нет.</p>"
    if oauth_grants:
        rows = []
        for grant in oauth_grants:
            status = str(grant["status"])
            client_name = str(grant["client_name"])
            action_html = "&mdash;"
            if status == "active":
                action_html = (
                    f'<form method="post" action="/account/oauth-grants/{grant["id"]}/revoke">'
                    f'{hidden_csrf_input(csrf_token)}'
                    '<button type="submit" class="danger" '
                    f'data-confirm="Отключить {escape(client_name)}? '
                    'Доступ по этой строке будет отозван. Другие подключения помощника сохранятся.">'
                    "Отключить</button>"
                    "</form>"
                )
            in_use_html = (
                ' <span class="badge-in-use">Самое недавнее обращение</span>'
                if grant.get("is_last_used")
                else ""
            )
            notes = []
            if grant.get("legacy_full_access"):
                notes.append(
                    "У старого подключения широкие права. Отключите и подключите "
                    f"{escape(client_name)} заново, чтобы выбрать уровень доступа явно."
                )
            if grant.get("legacy_privacy"):
                notes.append(
                    "Подключение создано в старом режиме, персональные данные сейчас скрыты. "
                    f"Отключите и подключите {escape(client_name)} заново, чтобы выбрать режим явно."
                )
            rows.append(
                "<tr>"
                f'<td class="grant-name-cell" data-label="Помощник">{escape(client_name)}{in_use_html}</td>'
                f'<td data-label="Профиль доступа">{escape(str(grant.get("access_label", "Настроен вручную")))}</td>'
                f'<td data-label="Персональные данные">{escape(str(grant.get("privacy_label", "Очистка включена; остаточные данные возможны")))}</td>'
                f'<td data-label="Статус"><span class="token-status status-{escape(status)}">'
                f'{escape(TOKEN_STATUS_DISPLAY.get(status, status))}</span></td>'
                f'<td data-label="Выдано">'
                f'{_timestamp_html(grant.get("created_at_raw"), grant["created_at"])}</td>'
                f'<td data-label="Последнее использование">'
                f'{_timestamp_html(grant.get("last_used_at_raw"), grant["last_used_at"], seconds=True)}</td>'
                f'<td class="token-action-cell" data-label="Действия">{action_html}</td>'
                "</tr>"
                f'<tr class="detail-row"><td colspan="7">'
                '<details class="token-details"><summary>Подробнее</summary>'
                "<dl><dt>Разрешённые действия</dt>"
                f'<dd><code>{escape(str(grant.get("scope_summary", "нет")))}</code></dd></dl>'
                "</details></td></tr>"
                + (
                    f'<tr class="note-row"><td colspan="7">'
                    + "".join(f'<div class="warning">{note}</div>' for note in notes)
                    + "</td></tr>"
                    if notes
                    else ""
                )
            )
        oauth_grants_html = (
            '<p class="hint">После переподключения повторите действие в помощнике. Затем обновите '
            'страницу кабинета и проверьте, у какой строки изменилось «Последнее использование».</p>'
            '<table class="token-table" data-testid="oauth-grant-list">'
            "<thead><tr>"
            "<th>Помощник</th><th>Профиль доступа</th><th>Персональные данные</th><th>Статус</th>"
            "<th>Выдано</th><th>Последнее использование</th>"
            "<th><span class=\"sr-only\">Действия</span></th>"
            "</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody>"
            "</table>"
        )
    reauth_button_html = ""
    if integration_health_status == INTEGRATION_HEALTH_REAUTH_REQUIRED or show_reauth_retry:
        reauth_button_html = (
            '<button type="submit" formaction="/account/integration/reauth" '
            'data-testid="integration-reauth-submit">Переавторизоваться и обновить токен</button>'
        )
    integration_open = "open" if (
        activation_state == "needs_connection"
        or integration_error is not None
        or integration_success is not None
        or integration_health_status == INTEGRATION_HEALTH_REAUTH_REQUIRED
    ) else ""
    token_section_open = "open" if (
        activation_state == "needs_token"
        or token_error is not None
        or token_success is not None
        or issued_raw_token is not None
    ) else ""
    tokens_list_open = "open" if bearer_tokens else ""
    chatgpt_open = "open" if (activation_state == "ready" or oauth_grants) else ""
    meta_open = "open" if activation_state == "ready" else ""
    integration_summary_hint = (
        "активна" if integration_ready
        else ("требуется повторная авторизация" if integration_health_status == INTEGRATION_HEALTH_REAUTH_REQUIRED else "не настроена")
    )
    quick_issue_html = ""
    if activation_state == "needs_token":
        tasks_hint = " Доступно чтение задач." if SCOPE_TASKS_READ in TOKEN_PRESET_SCOPES[PRESET_REPORT_AI] else ""
        quick_issue_html = f"""
          <div class="panel-card" id="token-quick" data-testid="token-quick-issue">
            <strong>Быстрый старт: токен с рекомендуемыми настройками</strong>
            <p class="section-note">Срок 30 дней, имя «{escape(QUICK_TOKEN_NAME)}». Включены отчёты с очисткой распознаваемых персональных данных.{tasks_hint}</p>
            <details class="hint" data-testid="token-quick-access-summary">
              <summary>Права ключа «Аналитика»</summary>
              {render_access_summary(PRESET_REPORT_AI)}
            </details>
            <p class="section-note">В отчётах возможны остаточные персональные данные, например телефон в колонке количества. Полной гарантии скрытия нет.</p>
            <form method="post" action="/account/tokens" data-submit-lock="Выпускаем токен…" data-testid="token-quick-form">
              {hidden_csrf_input(csrf_token)}
              <input type="hidden" name="token_name" value="{escape(QUICK_TOKEN_NAME)}">
              <input type="hidden" name="expires_in_days" value="30">
              <input type="hidden" name="access_preset" value="{PRESET_REPORT_AI}">
              <div class="choice-grid">
                <label class="choice-option">
                  <span>
                    <input type="radio" name="quick_ip_choice" value="any" checked data-testid="token-quick-ip-any">
                    <strong>Работать с любого IP</strong>
                  </span>
                  <p>Подходит для Cursor, Claude Code и других клиентов, где Bearer-ключ вводится в настройках. Храните токен как пароль.</p>
                </label>
                <label class="choice-option">
                  <span>
                    <input type="radio" name="quick_ip_choice" value="current" data-testid="token-quick-ip-current">
                    <strong>Только мой текущий IP</strong>
                  </span>
                  <p>Строже, но токен перестанет работать при смене сети или IP-адреса (мобильный интернет, домашний роутер).</p>
                </label>
              </div>
              <div class="actions">
                <button type="submit" class="primary" data-testid="token-quick-submit">Выпустить ключ доступа</button>
                <span class="form-status" data-submit-status aria-live="polite"></span>
              </div>
            </form>
            <p class="hint">Нужны другие права, срок или IP-маска — раскройте «Выпустить Bearer-токен вручную» ниже.</p>
          </div>
        """
    manual_form_open = "" if (issued_raw_token or (quick_issue_html and token_error is None)) else "open"
    client_instructions_html = ""
    if activation_state == "needs_client_use" and has_active_token and not issued_raw_token:
        chatgpt_mcp_url_html = escape(chatgpt_mcp_url)
        config_placeholder = (
            "{\n"
            '  "mcpServers": {\n'
            '    "vetmanager": {\n'
            f'      "url": "{chatgpt_mcp_url_html}",\n'
            '      "headers": {\n'
            '        "Authorization": "Bearer &lt;ВАШ_ТОКЕН&gt;"\n'
            "      }\n"
            "    }\n"
            "  }\n"
            "}"
        )
        client_instructions_html = f"""
        <section class="panel-card client-guide" id="client-connect" data-testid="client-connect-instructions">
          <strong>Настройки подключения</strong>
          <p>Откройте пример конфигурации, подставьте свой токен и вставьте блок в MCP-клиент.</p>
          <details id="client-connect-config">
            <summary>Пример конфигурации для Cursor / Claude Code</summary>
            <p>Адрес подключения: <code>{chatgpt_mcp_url_html}</code>. Если токен не сохранился, выпустите новый ниже.</p>
            <p>Добавьте блок в конфигурацию MCP (Cursor: <code>mcp.json</code>; Claude Code: <code>claude mcp add</code> или <code>.mcp.json</code>) и подставьте свой токен:</p>
            <pre>{config_placeholder}</pre>
            <p class="hint">Помощь с оплатой зарубежных подписок: <a href="https://spoteeq.ru" target="_blank" rel="noopener">spoteeq.ru</a>, Telegram <a href="https://t.me/vromanichev24" target="_blank" rel="noopener">@vromanichev24</a>.</p>
          </details>
        </section>
        """
    support_email = _resolve_support_email()
    support_mail_html = (
        f' Или напишите на <a class="support-link" href="mailto:{escape(support_email)}">{escape(support_email)}</a>.'
        if support_email
        else ""
    )
    support_block_html = f"""
        <section class="panel-card" data-testid="support-block">
          <strong>Что-то не работает?</strong>
          <p><a class="support-link" href="{_SUPPORT_ISSUES_URL}" target="_blank" rel="noopener">Обсуждения на GitHub</a>
          видны всем. Не публикуйте ключи, сведения о клиентах и медкарты.
          Для личного ответа <a class="support-link" href="#agent-feedback-section">отправьте обращение в кабинете</a>.{support_mail_html}</p>
        </section>
    """
    feedback_contact_email = _resolve_feedback_contact_email()
    feedback_contact_html = (
        f'<p>Вопросы и жалобы напрямую: Владимир Романичев, '
        f'<a href="mailto:{escape(feedback_contact_email)}">{escape(feedback_contact_email)}</a>.</p>'
        if feedback_contact_email
        else ""
    )
    feedback_error_html = f'<div class="error">{escape(feedback_error)}</div>' if feedback_error else ""
    feedback_success_html = (
        f'<div class="success">{escape(feedback_success)}</div>' if feedback_success else ""
    )
    feedback_link_text = ("Мои обращения · есть ответы" if any(item.get("reply") is not None for item in feedback_items or ())
                          else "Мои обращения")
    feedback_form_html = f"""
        <details class="section-block" id="agent-feedback-section" data-testid="agent-feedback-section">
          <summary><h2>Пожаловаться на ответ агента</h2></summary>
          <p>Опишите ситуацию без ключей, паролей и лишних персональных данных.</p>
          {feedback_error_html}{feedback_success_html}
          <form method="post" action="/account/agent-feedback" data-testid="agent-feedback-form">
            {hidden_csrf_input(csrf_token)}
            <label>Что спросили
              <textarea name="asked" maxlength="2000" required data-testid="agent-feedback-asked"></textarea>
            </label>
            <label>Что получили
              <textarea name="received" maxlength="2000" required data-testid="agent-feedback-received"></textarea>
            </label>
            <label>Чего ждали
              <textarea name="expected" maxlength="2000" required data-testid="agent-feedback-expected"></textarea>
            </label>
            <div class="actions"><button type="submit" class="primary" data-testid="agent-feedback-submit">Отправить жалобу</button></div>
          </form>
          {feedback_contact_html}
        </details>
    """
    return render_shell(
        "Кабинет аккаунта",
        f"""
        <header class="account-topbar">
          <div class="seal" aria-label="Vetmanager">VM</div>
          <div>
            <strong>ИИ-помощник для Vetmanager</strong>
          </div>
          <span class="who">{escape(account.email)}</span>
        </header>
        <h1>Мой помощник</h1>
        <p><a class="link" href="#feedback-history">{feedback_link_text}</a></p>
        {stepper_html}
        {page_intro_html}
        {selected_agent_html}
        {issued_token_html}
        {activation_html}
        {client_instructions_html}
        <div class="grid" data-testid="account-summary">
          <section class="metric">
            <span>Статус аккаунта</span>
            <strong>{escape(_account_status_display(account.status))}</strong>
          </section>
          <section class="metric">
            <span>Активные подключения</span>
            <strong>{active_connection_count}</strong>
          </section>
          <section class="metric">
            <span>Bearer-ключи всего</span>
            <strong>{bearer_token_count}</strong>
          </section>
        </div>
        <details class="section-block" id="account-meta" data-testid="account-meta" {meta_open}>
          <summary><h2>Аккаунт и данные</h2></summary>
          <div class="metric">
            <span>Что мы храним</span>
            <p>Для обычных ответов сервис запрашивает данные у Vetmanager и не сохраняет записи клиники. Исключение — выгрузки отчётов: их очищенная копия временно хранится на сервере до трёх суток. Также сохраняются настройки подключения и служебные сведения о ключах доступа.</p>
            <p>Логин и пароль Vetmanager не сохраняются: они нужны только один раз, чтобы получить ключ подключения. Если вы смените пароль в Vetmanager, ключ может перестать работать — тогда потребуется подключиться заново.</p>
          </div>

        </details>
        <details class="section-block" id="integration-section" data-testid="integration-section" {integration_open}>
        <summary><h2>Интеграция Vetmanager</h2><span class="summary-hint">{escape(integration_summary_hint)}</span></summary>
        {error_html}
        {success_html}
        {active_connection_html}
        <form method="post" action="/account/integration" data-auth-wizard="true" data-submit-lock="Проверяем подключение к Vetmanager… это может занять до минуты." data-testid="integration-form">
          {hidden_csrf_input(csrf_token)}
          <div class="panel-card">
            <strong>Выберите способ авторизации Vetmanager</strong>
            <p class="section-note">Сначала выберите удобный способ подключения. Мы покажем только нужные поля для следующего шага.</p>
            <div class="choice-grid">
              <label class="choice-option" id="auth-mode-domain-api-key">
                <span>
                  <input type="radio" name="auth_mode" value="{VETMANAGER_AUTH_MODE_DOMAIN_API_KEY}" {"checked" if show_domain_api_key_panel else ""} data-testid="auth-mode-domain-api-key-radio">
                  <strong>Подключить по API key</strong>
                </span>
                <p>Подходит, если в Vetmanager уже создан ключ REST API и нужно быстро подключить клинику.</p>
              </label>
              <label class="choice-option" id="auth-mode-user-token">
                <span>
                  <input type="radio" name="auth_mode" value="{VETMANAGER_AUTH_MODE_USER_TOKEN}" {"checked" if show_user_token_panel else ""} data-testid="auth-mode-user-token-radio">
                  <strong>Подключить по логину и паролю</strong>
                </span>
                <p>Сервис получит ключ пользователя по логину и паролю, а затем сохранит только этот ключ.</p>
              </label>
            </div>
          </div>
          <div class="panel-card field-panel" data-mode-panel="{VETMANAGER_AUTH_MODE_DOMAIN_API_KEY}" data-testid="panel-domain-api-key" {"hidden" if not show_domain_api_key_panel else ""}>
            <strong>Данные клиники для API key</strong>
            <p class="hint" data-testid="vetmanager-api-key-help">В Vetmanager откройте Настройки -> Интеграция с сервисами, включите REST API, нажмите редактирование и скопируйте API KEY. Этот ключ даёт широкий доступ к программе, поэтому вставляйте его только здесь и не отправляйте в чат.</p>
            <label>Домен клиники
              <input type="text" name="domain" value="{escape(domain_value)}" placeholder="myclinic" autocapitalize="none" autocorrect="off" spellcheck="false" {domain_input_attrs} data-testid="integration-domain">
              <small style="color: var(--muted); font-size: 0.85rem;">Только поддомен: для myclinic.vetmanager.ru — myclinic. Можно вставить полный адрес, мы возьмём из него поддомен.</small>
            </label>
            <label>Ключ Vetmanager REST API
              <span class="reveal-row">
                <input type="password" id="integration-api-key-input" name="api_key" autocomplete="off" placeholder="API key" autocapitalize="none" spellcheck="false" {api_key_input_attrs} data-testid="integration-api-key">
                <button type="button" class="link reveal-toggle" data-reveal-target="integration-api-key-input" aria-pressed="false" data-testid="integration-api-key-reveal">Показать</button>
              </span>
            </label>
            <p class="hint">Этот вариант не требует логин и пароль пользователя Vetmanager. Достаточно домена клиники и REST API key.</p>
          </div>
          <div class="panel-card field-panel" data-mode-panel="{VETMANAGER_AUTH_MODE_USER_TOKEN}" data-testid="panel-user-token" {"hidden" if not show_user_token_panel else ""}>
            <strong>Данные клиники для логина и пароля</strong>
            <label>Домен клиники
              <input type="text" name="domain" value="{escape(domain_value)}" placeholder="myclinic" autocapitalize="none" autocorrect="off" spellcheck="false" {'' if show_user_token_panel else 'disabled'} data-panel-input="true" data-required-when-active="true" data-testid="integration-domain-user-token">
              <small style="color: var(--muted); font-size: 0.85rem;">Только поддомен: для myclinic.vetmanager.ru — myclinic. Можно вставить полный адрес, мы возьмём из него поддомен.</small>
            </label>
            <label>Логин Vetmanager
              <input type="text" name="vm_login" value="{escape(form_vm_login)}" autocomplete="username" placeholder="user login" autocapitalize="none" autocorrect="off" spellcheck="false" {login_input_attrs} data-testid="integration-vm-login">
            </label>
            <label>Пароль Vetmanager
              <input type="password" name="vm_password" autocomplete="current-password" placeholder="password" {password_input_attrs} data-testid="integration-vm-password">
            </label>
            <p class="hint">Логин и пароль нужны только для получения ключа пользователя. Они не сохраняются в хранилище или журнале.</p>
          </div>
          <div class="actions">
            <button type="submit" class="primary" data-testid="integration-submit">Сохранить подключение</button>
            {reauth_button_html}
            <span class="form-status" data-submit-status aria-live="polite"></span>
          </div>
        </form>
        </details>
        <details class="section-block" id="token-section" data-testid="token-section" {token_section_open}>
        <summary><h2>Выпуск ключей доступа</h2></summary>
        {token_error_html}
        {token_success_html}
        {token_note}
        {quick_issue_html}
        <details class="panel-card" data-testid="token-manual-form" {manual_form_open}>
        <summary>Выпустить Bearer-токен вручную</summary>
        <form method="post" action="/account/tokens" data-submit-lock="Выпускаем токен…" data-testid="token-form">
          {hidden_csrf_input(csrf_token)}
          <label>Название токена
            <input type="text" name="token_name" value="{escape(token_name)}" placeholder="Cursor production" required {token_disabled} data-testid="token-name">
          </label>
          <label>Срок действия, дней
            <input type="number" name="expires_in_days" value="{escape(token_expiry_days)}" min="1" placeholder="30" {token_disabled} data-testid="token-expires-in-days">
          </label>
          <label>Уровень доступа
            <select name="access_preset" {token_disabled} data-testid="token-access-preset">
              {preset_options}
            </select>
            <small style="color: var(--muted); font-size: 0.85rem;">Уровень доступа определяет, что помощник сможет видеть и менять. Настройка по отдельным действиям не требуется.</small>
          </label>
          <div data-testid="token-access-summary" style="color: var(--muted); font-size: 0.85rem; margin: -6px 0 14px;">
            {access_summary_blocks}
          </div>
          <label style="display: flex; gap: 10px; align-items: start;">
            <input type="checkbox" name="is_depersonalized" value="1" {"checked" if token_is_depersonalized else ""} {token_disabled} data-testid="token-is-depersonalized" style="width: auto; margin-top: 6px;">
            <span>
              <strong style="display: block; color: var(--ink);">Деперсонализировать ответы</strong>
              <small style="color: var(--muted); font-size: 0.85rem;">Распознаваемые ФИО, телефоны, email и адреса скрываются в ответах помощника.<span data-manual-report-warning style="display: {'none' if token_access_preset in (PRESET_TASKS_READ, PRESET_TASKS_MANAGE) else 'inline'};"> В отчётах могут оставаться персональные данные.</span></small>
              <small data-manual-report-privacy style="display: {'none' if token_access_preset in (PRESET_TASKS_READ, PRESET_TASKS_MANAGE) else 'block'}; color: var(--muted); font-size: 0.85rem; margin-top: 6px; white-space: pre-line;">{escape(REPORT_PRIVACY_NOTE)}</small>
            </span>
          </label>
          <label>Ограничение по IP
            <input type="text" name="ip_mask" value="{escape(ip_mask)}" placeholder="45.67.89.123" {token_disabled} data-testid="token-ip-mask">
            <small style="color: var(--muted); font-size: 0.85rem;">Необязательно. Оставьте пустым для любого IP; 45.67.89.123 — точный IP, 85.90.100.* — подсеть.</small>
          </label>
          <label id="token-confirm-full-access-row" style="display: {'flex' if token_access_preset == PRESET_FULL_ACCESS else 'none'}; gap: 10px; align-items: start;">
            <input type="checkbox" name="confirm_full_access" value="1" {token_disabled} data-testid="token-confirm-full-access" style="width: auto; margin-top: 6px;">
            <span>
              <strong style="display: block; color: var(--ink);">Подтвердить полный доступ</strong>
              <small style="color: var(--muted); font-size: 0.85rem;">Нужно только для полного доступа.</small>
            </span>
          </label>
          <div class="actions">
            <button type="submit" class="primary" {token_disabled} data-testid="token-submit">Выпустить ключ доступа</button>
            <span class="form-status" data-submit-status aria-live="polite"></span>
          </div>
        </form>
        </details>
        </details>
        <details class="section-block" id="tokens-list-section" data-testid="tokens-list-section" {tokens_list_open}>
        <summary><h2>Текущие ключи доступа</h2></summary>
        <p>В списке видны только безопасные сведения. Сам ключ показывается один раз — сразу после создания.</p>
        {token_list_html}
        </details>
        <details class="section-block" id="mcp-data-section" data-testid="mcp-data-section" open>
          <summary><h2>Данные MCP</h2></summary>
          <p>Это единый адрес подключения для всех помощников, поддерживающих MCP с OAuth.</p>
          <code class="token-flash-value" id="mcp-url" data-testid="mcp-url">{escape(chatgpt_mcp_url)}</code>
          <div class="copy-row">
            <button class="copy-button" id="mcp-copy-button" type="button" data-copy-source="mcp-url" data-copy-kind="mcp_url" data-copy-status="mcp-copy-status" data-copied-text="URL скопирован в буфер обмена.">Скопировать URL</button>
            <span class="copy-status" id="mcp-copy-status" aria-live="polite"></span>
          </div>
        </details>
        <details class="section-block" id="claude-section" data-testid="claude-connect-instructions" open>
          <summary><h2>Подключение Claude</h2></summary>
          <ol>
            <li>Нажмите на профиль и откройте Settings.</li>
            <li>Откройте Connectors и выберите Add custom connector.</li>
            <li>Вставьте URL ниже и нажмите Connect.</li>
            <li>Откроется вход в этот кабинет и выбор уровня доступа.</li>
          </ol>
          <code class="token-flash-value" id="claude-mcp-url" data-testid="claude-mcp-url">{escape(chatgpt_mcp_url)}</code>
          <div class="copy-row">
            <button class="copy-button" id="claude-mcp-copy-button" type="button" data-copy-source="claude-mcp-url" data-copy-kind="mcp_url" data-copy-status="claude-mcp-copy-status" data-copied-text="URL скопирован в буфер обмена.">Скопировать URL</button>
            <span class="copy-status" id="claude-mcp-copy-status" aria-live="polite"></span>
          </div>
        </details>
        <details class="section-block" id="chatgpt-section" data-testid="chatgpt-section" {chatgpt_open}>
        <summary><h2>Подключения ChatGPT</h2></summary>
        <div class="panel-card" data-testid="chatgpt-connect-instructions">
          <strong>Подключение ChatGPT</strong>
          <p>Пока сервис не опубликован в ChatGPT Plugin directory, подключение делается вручную как developer-mode plugin/app.</p>
          <ol>
            <li>Откройте ChatGPT web.</li>
            <li>Нажмите на своё имя или аватар в левом нижнем углу и откройте Settings.</li>
            <li>Включите Developer mode. Обычно он находится в Security and login; в workspace-планах админ может включать его в Apps или Connected Data settings.</li>
            <li>Откройте Settings → Plugins или перейдите на <code>chatgpt.com/plugins</code>.</li>
            <li>Нажмите + или Create и добавьте plugin/app с MCP Server URL ниже.</li>
            <li>Если ChatGPT покажет Scan Tools — запустите проверку tools, затем сохраните draft или создайте plugin.</li>
            <li>При OAuth-входе ChatGPT откроет этот кабинет; войдите и выберите уровень доступа.</li>
            <li>В новом чате нажмите + рядом с полем ввода, откройте More и выберите созданный plugin/app.</li>
          </ol>
          <p>Ключ доступа копировать не нужно: ChatGPT подключается сам, а права вы выберете на экране подтверждения.</p>
          <code class="token-flash-value" id="chatgpt-mcp-url" data-testid="chatgpt-mcp-url">{escape(chatgpt_mcp_url)}</code>
          <div class="copy-row">
            <button class="copy-button" id="chatgpt-mcp-copy-button" type="button" data-copy-source="chatgpt-mcp-url" data-copy-kind="mcp_url" data-copy-status="chatgpt-mcp-copy-status" data-copied-text="URL скопирован в буфер обмена.">Скопировать URL</button>
            <span class="copy-status" id="chatgpt-mcp-copy-status" aria-live="polite"></span>
          </div>
          <p class="hint">По умолчанию помощник получает аналитику с очисткой распознаваемых персональных данных. В отчётах возможны остаточные данные; полный доступ и режим с персональными данными выбираются отдельно.</p>
        </div>
        {oauth_grants_html}
        </details>
        {ready_examples_html}
        <details class="section-block" id="mcp-universal-section" data-testid="mcp-universal-instructions">
          <summary><h2>Другие помощники</h2></summary>
          <p>Для Manus и других клиентов используйте тот же URL: добавьте его как custom MCP connector с OAuth.</p>
        </details>
        {feedback_form_html}
        {_render_feedback_history(feedback_items or [], feedback_next_id)}
        {support_block_html}
        <div class="actions">
          <a class="link" href="/">На лендинг</a>
          <form method="post" action="/logout" data-testid="logout-form">
            {hidden_csrf_input(csrf_token)}
            <button type="submit" data-testid="logout-submit">Выйти из аккаунта</button>
          </form>
        </div>
        <script nonce="{escape(script_nonce)}">
          (() => {{
            const wizard = document.querySelector('[data-auth-wizard="true"]');
            if (wizard) {{
              const radios = Array.from(wizard.querySelectorAll('input[name="auth_mode"]'));
              const panels = Array.from(wizard.querySelectorAll('[data-mode-panel]'));
              const updatePanels = () => {{
                const selected = radios.find((radio) => radio.checked)?.value || '{VETMANAGER_AUTH_MODE_DOMAIN_API_KEY}';
                for (const panel of panels) {{
                  const isActive = panel.getAttribute('data-mode-panel') === selected;
                  panel.hidden = !isActive;
                  const inputs = panel.querySelectorAll('[data-panel-input="true"]');
                  for (const input of inputs) {{
                    const shouldRequire = input.hasAttribute('data-required-when-active');
                    input.disabled = !isActive;
                    input.required = isActive && shouldRequire;
                  }}
                }}
              }};
              for (const radio of radios) {{
                radio.addEventListener('change', updatePanels);
              }}
              updatePanels();
            }}

            // Stage 273: the summary under the access level follows the
            // selection. The server already rendered the selected one, so a
            // page without scripts still says what the level gives.
            const accessSelect = document.querySelector('[data-testid="token-access-preset"]');
            if (accessSelect) {{
              const summaries = Array.from(document.querySelectorAll('[data-access-summary]'));
              const confirmationRow = document.getElementById('token-confirm-full-access-row');
              const confirmation = document.querySelector('[data-testid="token-confirm-full-access"]');
              const syncAccessSummary = () => {{
                const requiresConfirmation = accessSelect.value === '{PRESET_FULL_ACCESS}';
                confirmationRow.style.display = requiresConfirmation ? 'flex' : 'none';
                const taskPreset = accessSelect.value === '{PRESET_TASKS_READ}' || accessSelect.value === '{PRESET_TASKS_MANAGE}';
                document.querySelector('[data-manual-report-privacy]').style.display = taskPreset ? 'none' : 'block';
                document.querySelector('[data-manual-report-warning]').style.display = taskPreset ? 'none' : 'inline';
                if (!requiresConfirmation) confirmation.checked = false;
                for (const summary of summaries) {{
                  summary.hidden = summary.getAttribute('data-access-summary') !== accessSelect.value;
                }}
              }};
              accessSelect.addEventListener('change', syncAccessSummary);
              syncAccessSummary();
            }}

            // Stage 210 (K-1): revoking a key or disconnecting an assistant is
            // irreversible and used to fire on the first click.
            for (const button of document.querySelectorAll('button[data-confirm]')) {{
              button.addEventListener('click', (event) => {{
                if (!window.confirm(button.getAttribute('data-confirm'))) {{
                  event.preventDefault();
                  event.stopPropagation();
                }}
              }});
            }}

            {_LOCALIZE_TIMESTAMPS}

            // Stage 196.5: lock submit buttons and show progress while the
            // server probes Vetmanager — prevents mobile double-submits.
            for (const form of document.querySelectorAll('form[data-submit-lock]')) {{
              form.addEventListener('submit', () => {{
                const status = form.querySelector('[data-submit-status]');
                if (status) status.textContent = form.getAttribute('data-submit-lock');
                for (const button of form.querySelectorAll('button[type="submit"]')) {{
                  button.disabled = true;
                }}
              }});
            }}

            // Stage 196.5: show/hide toggle for the pasted API key.
            for (const toggle of document.querySelectorAll('[data-reveal-target]')) {{
              toggle.addEventListener('click', () => {{
                const input = document.getElementById(toggle.getAttribute('data-reveal-target'));
                if (!input) return;
                const reveal = input.type === 'password';
                input.type = reveal ? 'text' : 'password';
                toggle.textContent = reveal ? 'Скрыть' : 'Показать';
                toggle.setAttribute('aria-pressed', reveal ? 'true' : 'false');
              }});
            }}

            // Stage 197.3: aggregate copy telemetry (no secrets in payload).
            const csrfInput = document.querySelector('input[name="{CSRF_FIELD_NAME}"]');
            const reportCopy = (kind) => {{
              if (!csrfInput) return;
              const body = new URLSearchParams();
              body.set('{CSRF_FIELD_NAME}', csrfInput.value);
              if (kind !== 'example') body.set('kind', kind);
              fetch(kind === 'example' ? '/account/telemetry/example-copied' : '/account/telemetry/token-copied', {{
                method: 'POST',
                body,
                headers: {{ 'Content-Type': 'application/x-www-form-urlencoded' }},
              }}).catch(() => {{}});
            }};
            const motivators = document.querySelectorAll('[data-motivator]');
            if (csrfInput && motivators.length) {{
              let shownReported = false;
              const reportShown = () => {{
                if (shownReported) return;
                shownReported = true;
                const body = new URLSearchParams();
                body.set('{CSRF_FIELD_NAME}', csrfInput.value);
                fetch('/account/telemetry/motivator-shown', {{
                  method: 'POST', body,
                  headers: {{ 'Content-Type': 'application/x-www-form-urlencoded' }},
                }}).catch(() => {{}});
              }};
              if ('IntersectionObserver' in window) {{
                const observer = new IntersectionObserver((entries) => {{
                  for (const entry of entries) if (entry.isIntersecting) {{
                    reportShown(entry.target);
                    observer.unobserve(entry.target);
                  }}
                }});
                motivators.forEach((node) => observer.observe(node));
              }}
            }}

            for (const button of document.querySelectorAll('[data-copy-source]')) {{
              button.addEventListener('click', async () => {{
                const source = document.getElementById(button.getAttribute('data-copy-source'));
                const status = document.getElementById(button.getAttribute('data-copy-status'));
                if (!source) return;
                let copied = false;
                try {{
                  await navigator.clipboard.writeText(source.textContent);
                  copied = true;
                  if (status) status.textContent = button.getAttribute('data-copied-text') || 'Скопировано.';
                }} catch (_error) {{
                  const range = document.createRange();
                  range.selectNodeContents(source);
                  const sel = window.getSelection();
                  sel.removeAllRanges();
                  sel.addRange(range);
                  if (status) status.textContent = 'Автокопирование недоступно. Значение выделено, скопируйте вручную.';
                }}
                const kind = button.getAttribute('data-copy-kind') || 'unknown';
                if (copied || kind !== 'example') reportCopy(kind);
              }});
            }}

            // Stage 199.2: anchor links open the target <details> section.
            const openAncestors = (el) => {{
              let node = el.tagName === 'DETAILS' ? el : el.closest('details');
              while (node) {{
                node.open = true;
                node = node.parentElement ? node.parentElement.closest('details') : null;
              }}
            }};
            const openForHash = (hash) => {{
              if (!hash || hash.length < 2) return;
              let target = null;
              try {{ target = document.querySelector(hash); }} catch (_error) {{ return; }}
              if (target) openAncestors(target);
            }};
            document.addEventListener('click', (event) => {{
              const link = event.target.closest('a[href^="#"]');
              if (link) openForHash(link.getAttribute('href'));
            }});
            openForHash(location.hash);

            // Stage 196.3: after a full-page POST re-render the browser lands
            // at the top; bring the freshest alert (or issued token) into view.
            const issuedPanel = document.getElementById('issued-token-panel');
            const scrollTarget = issuedPanel || document.querySelector('[data-autoscroll="true"]');
            if (scrollTarget) {{
              openAncestors(scrollTarget);
              scrollTarget.scrollIntoView({{ behavior: 'auto', block: 'start' }});
            }}

            // Опрос не должен стирать форму или повторно отправлять POST.
            const pollEl = document.querySelector('[data-poll-activation]');
            if (pollEl) {{
              const initialState = pollEl.getAttribute('data-poll-activation');
              let formEdited = false;
              const markEdited = (event) => {{
                if (event.target.closest('form')) formEdited = true;
              }};
              document.addEventListener('input', markEdited);
              document.addEventListener('change', markEdited);
              let pollAttempts = 0;
              const maxPollAttempts = 80;
              const timer = setInterval(async () => {{
                try {{
                  pollAttempts += 1;
                  const response = await fetch('/account/activation-status', {{
                    headers: {{ 'Accept': 'application/json' }},
                  }});
                  if (response.status === 403) {{
                    const payload = await response.json();
                    if (payload.error === 'account_inactive') {{
                      clearInterval(timer);
                      document.querySelector('main').textContent = payload.message;
                      return;
                    }}
                  }}
                  if (!response.ok) return;
                  const payload = await response.json();
                  if (payload.state && payload.state !== initialState) {{
                    clearInterval(timer);
                    const formFocused = document.activeElement?.closest('form');
                    if (formEdited || formFocused || issuedPanel) {{
                      const notice = document.querySelector('[data-testid="activation-update-notice"]');
                      pollEl.hidden = true;
                      (issuedPanel || pollEl.closest('[data-testid="activation-status"]')).before(notice);
                      notice.hidden = false;
                    }} else {{
                      location.replace('/account');
                    }}
                  }}
                }} catch (_error) {{
                  // Следующий опрос может восстановиться после сетевого сбоя.
                }} finally {{
                  if (pollAttempts >= maxPollAttempts) {{
                    clearInterval(timer);
                  }}
                }}
              }}, 15000);
            }}
          }})();
        </script>
        """,
        main_class="card account-card",
    )
