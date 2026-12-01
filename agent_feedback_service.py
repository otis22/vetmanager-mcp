"""DB-backed agent feedback and verified known-issue helpers."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
import re
from typing import Any

from fastmcp.exceptions import ToolError
from sqlalchemy import delete, false, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from exceptions import ToolInputError
from phone_redaction import redact_phone_numbers
from observability_logging import RUNTIME_LOGGER
from service_metrics import record_known_issue_lookup
from storage import get_session_factory
from storage_models import (
    AgentFeedbackReport,
    FEEDBACK_CATEGORIES,
    FEEDBACK_CATEGORY_BUG,
    FEEDBACK_CATEGORY_OTHER,
    FEEDBACK_SEVERITIES,
    FEEDBACK_SEVERITY_LOW,
    FEEDBACK_SEVERITY_MEDIUM,
    FEEDBACK_SOURCE_AUTO,
    FEEDBACK_SOURCE_HUMAN,
    FEEDBACK_SOURCE_MODEL,
    FEEDBACK_STATUS_LINKED,
    FEEDBACK_STATUS_NEW,
    KNOWN_ISSUE_STATUS_ACKNOWLEDGED,
    KNOWN_ISSUE_STATUS_OPEN,
    KNOWN_ISSUE_STATUS_WORKAROUND_AVAILABLE,
    KNOWN_ISSUE_MATCH_SOURCES,
    KnownIssue,
    KnownIssueMatchEvent,
    KnownIssueNoMatchTrace,
)
from tool_access_registry import TOOL_REQUIRED_SCOPES

_OWN_FEEDBACK_PAGE_SIZE = 50
_PUBLIC_FEEDBACK_STATUS = {
    "grouped": "reviewing",
    "triaged": "reviewing",
    "linked": "reviewed",
    "ignored": "reviewed",
}


def _own_feedback(account_id: int):
    report = AgentFeedbackReport
    owner = report.account_id == account_id if type(account_id) is int and account_id > 0 else false()
    return select(report.id, report.created_at, report.status, report.summary,
                  report.is_human_web_submission, report.reply).where(
        owner,
    )


def _public_feedback(row) -> dict:
    submitted = row.created_at
    if submitted.tzinfo is None:
        submitted = submitted.replace(tzinfo=timezone.utc)
    subject = ("Жалоба из кабинета" if row.is_human_web_submission else
               sanitize_text(row.summary, limit=120))
    return {
        "feedback_id": row.id,
        "submitted_at": submitted.astimezone(timezone.utc).isoformat(),
        "subject": subject,
        "status": _PUBLIC_FEEDBACK_STATUS.get(row.status, "received"),
        "reply": row.reply,
    }


async def list_owned_feedback(account_id: int, before_id: int | None = None) -> tuple[list[dict], int | None]:
    statement = _own_feedback(account_id)
    if before_id is not None:
        statement = statement.where(AgentFeedbackReport.id < before_id)
    statement = statement.order_by(AgentFeedbackReport.id.desc()).limit(_OWN_FEEDBACK_PAGE_SIZE + 1)
    async with get_session_factory()() as session:
        rows = (await session.execute(statement)).all()
    visible = rows[:_OWN_FEEDBACK_PAGE_SIZE]
    next_id = visible[-1].id if len(rows) > _OWN_FEEDBACK_PAGE_SIZE else None
    return [_public_feedback(row) for row in visible], next_id


async def read_owned_feedback(account_id: int, feedback_id: int) -> dict | None:
    statement = _own_feedback(account_id).where(AgentFeedbackReport.id == feedback_id)
    async with get_session_factory()() as session:
        row = (await session.execute(statement)).one_or_none()
    return _public_feedback(row) if row is not None else None


REPORT_HINT = (
    'If this error is unclear or you suspect a Vetmanager MCP bug, call '
    'report_problem with related_tool="{tool_name}".'
)
REDACTION_VERSION = 3
MAX_AUTO_EVENTS_PER_MINUTE = 60
AUTO_EVENT_DEDUP_WINDOW = timedelta(minutes=15)
REPORT_ACCOUNT_LIMIT_PER_HOUR = 60
REPORT_TOKEN_LIMIT_PER_HOUR = 30
REPORT_RATE_WINDOW = timedelta(hours=1)
KNOWN_ISSUE_LOOKUP_TIMEOUT_SECONDS = 0.2
AUTO_EVENT_WRITE_TIMEOUT_SECONDS = 0.5
NO_MATCH_TRACE_RETENTION_DAYS = 180
NO_MATCH_TRACE_PER_TOOL_CAP = 1000
AUTO_EVENT_STATUSES = (
    KNOWN_ISSUE_STATUS_OPEN,
    KNOWN_ISSUE_STATUS_ACKNOWLEDGED,
    KNOWN_ISSUE_STATUS_WORKAROUND_AVAILABLE,
)
# Stage 261: what makes an issue answerable is a written playbook, not the
# triage status. Delivering only `workaround_available` while recording
# auto-events for all three active statuses meant four issues sat in
# `acknowledged` holding an answer nobody was allowed to hand over.
# `fixed` and `wontfix` stay out: there is nothing to work around.
KB_AGENT_STATUSES = AUTO_EVENT_STATUSES
# Этап 299. `placeholder_seen` отсюда убран. Из 61 отчёта 12 были помечены
# `possible_pii`, и у всех двенадцати это была **единственная** причина: агент
# написал `<client>` или `<phone>` — ровно как велит описание `report_problem`.
# Флаг «возможны персональные данные» поднимался там, где агент их убрал, и
# показывал разбирающему самые чистые отчёты, а на дашборде читался как утечка.
#
# Сам признак остаётся в наборе `redactions`: он свидетельство того, что
# контракт соблюдён, и выбрасывать его незачем — он просто перестаёт означать
# риск.
PRIVACY_REDACTIONS = frozenset({
    "email",
    "phone",
    "contextual_name",
    "contextual_address",
    "sanitizer_error",
})

_SECRET_PATTERNS = (
    re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\b[A-Fa-f0-9]{32,}\b"),
    re.compile(r"\b[A-Za-z0-9+/]{40,}={0,2}\b"),
    re.compile(r"(X-REST-API-KEY|authorization|cookie)\s*[:=]\s*\S+", re.IGNORECASE),
    re.compile(r"(api[_-]?key|password|token|secret)\s*[:=]\s*\S+", re.IGNORECASE),
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PLACEHOLDER_RE = re.compile(r"<(?:client|owner|patient|phone|address)>", re.IGNORECASE)
_NAME_VALUE = (
    r"(?:[A-ZА-ЯЁ][a-zа-яё]{2,})(?:\s+[A-ZА-ЯЁ][a-zа-яё]{2,}){0,2}"
    r"(?:\s+[A-ZА-ЯЁ]\.[A-ZА-ЯЁ]\.)?|[A-ZА-ЯЁ]\.[A-ZА-ЯЁ]\."
)
_CONTEXT_NAME_RE = re.compile(
    rf"\b(?P<label>(?i:client|owner|клиент|владелец))\s*(?P<sep>[:=])?\s+"
    rf"(?P<value>{_NAME_VALUE})\b"
)
# Этап 290: кличка питомца больше не чистится — решение Владимира 03.09.2026.
# «Рекс» никого не опознаёт, а отчёт «поиск не находит [REDACTED]» невозможно
# ни воспроизвести, ни понять: ради защиты, которая ничего не защищала,
# терялось содержание жалобы.

# Значение после метки `client:` / `owner:` чистится целиком, в том числе
# одиночное слово. Попытка отличить там имя от фамилии по списку суффиксов
# была отклонена внешним ревью и проверкой: список пропускал Толстой, Горький,
# Белая, Кац, Смит, Ivanov, Smith — то есть обычные фамилии, а не экзотику.
# Указание владельца «имя без фамилии оставляем» и без того выполняется:
# санитайзер трогает только размеченные конструкции, а имя в свободном тексте
# («Иван просит выгрузку») он не видел никогда.
_CONTEXT_ADDRESS_RE = re.compile(
    r"\b(?P<label>address|адрес)\s*(?P<sep>[:=])\s*(?P<value>[^.;\n]{1,120})",
    re.IGNORECASE,
)
_VOLATILE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T\s]\d{2}:\d{2}:\d{2}(?:\.\d+)?)?\b|\b\d{6,}\b")
_SAFE_PARAM_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_MATCH_FIELDS = {
    "related_tool",
    "error_fingerprint_hash",
    "http_status",
    "error_code",
    "normalized_error_text",
    "params_shape",
}
_MATCH_OPS = {
    "eq", "in", "contains_any", "contains_all", "not_contains_any",
    "has_keys", "missing_keys",
}
_auto_event_stamps: deque[datetime] = deque()


@dataclass(slots=True)
class FeedbackIncident:
    related_tool: str | None = None
    http_status: int | None = None
    error_code: str | None = None
    error_excerpt: str | None = None
    params_shape: list[str] | None = None


@dataclass(frozen=True, slots=True)
class SanitizeResult:
    text: str | None
    redactions: frozenset[str]


@dataclass(slots=True)
class KnownIssueMatch:
    id: int
    status: str
    title: str
    playbook: dict[str, Any]
    # Stage 151 review: cache fingerprint computed by lookup so callers (e.g.,
    # augment_tool_error → match-event write) do not recompute it.
    fingerprint_hash: str | None = None

    def as_response(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "status": self.status,
            "title": self.title,
            "playbook": self.playbook,
        }


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _truncate(value: str, limit: int) -> str:
    return value[:limit]


def _is_phone_like(value: str) -> bool:
    compact = value.strip()
    digits = re.sub(r"\D", "", value)
    if len(digits) < 10:
        return False
    if compact.startswith("+"):
        return True
    if not re.search(r"[\s().-]", compact):
        return False
    if digits.startswith(("7", "8")):
        return bool(re.match(
            r"^(?:7|8)[\s().-]*\(?\d{3}\)?[\s.-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2}$",
            compact,
        ))
    return bool(re.match(r"^\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}$", compact))


def _redact_context(pattern: re.Pattern[str], text: str, category: str, redactions: set[str]) -> str:
    def _replace(match: re.Match[str]) -> str:
        redactions.add(category)
        sep = match.groupdict().get("sep") or ""
        separator = sep if sep else " "
        if separator in {":", "="}:
            separator = f"{separator} "
        return f"{match.group('label')}{separator}[REDACTED]"

    return pattern.sub(_replace, text)


def sanitize_text_with_metadata(value: str | None, *, limit: int, required: bool = False) -> SanitizeResult:
    try:
        text = (value or "").strip()
        if required and not text:
            raise ToolInputError("Feedback field is required.")
        redactions: set[str] = set()
        if _PLACEHOLDER_RE.search(text):
            redactions.add("placeholder_seen")
        for pattern in _SECRET_PATTERNS:
            text = pattern.sub("[REDACTED]", text)
        if "[REDACTED]" in text:
            redactions.add("secret")
        if _EMAIL_RE.search(text):
            redactions.add("email")
            text = _EMAIL_RE.sub("[REDACTED]", text)

        phone_redacted = redact_phone_numbers(text, "[REDACTED]")
        if phone_redacted != text:
            redactions.add("phone")
        text = phone_redacted
        text = _redact_context(_CONTEXT_ADDRESS_RE, text, "contextual_address", redactions)
        text = _redact_context(_CONTEXT_NAME_RE, text, "contextual_name", redactions)
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        if required and not text:
            raise ToolInputError("Feedback field is empty after sanitization.")
        if not text:
            return SanitizeResult(None, frozenset(redactions))
        return SanitizeResult(_truncate(text, limit), frozenset(redactions))
    except ToolError:
        raise
    except Exception:
        return SanitizeResult("[REDACTED]", frozenset({"sanitizer_error"}))


def sanitize_text(value: str | None, *, limit: int, required: bool = False) -> str | None:
    return sanitize_text_with_metadata(value, limit=limit, required=required).text


def sanitize_params_shape(params_shape: list[str] | None) -> list[str] | None:
    if params_shape is None:
        return None
    if not isinstance(params_shape, list):
        raise ToolInputError("params_shape must be a list of safe parameter names.")
    cleaned: list[str] = []
    for item in params_shape:
        if not isinstance(item, str) or not _SAFE_PARAM_RE.match(item):
            raise ToolInputError("params_shape contains an unsafe parameter name.")
        if item not in cleaned:
            cleaned.append(item)
    return sorted(cleaned)[:32]


def normalize_error_text(value: str | None) -> str:
    text = sanitize_text(value, limit=1000) or ""
    text = text.lower()
    text = _VOLATILE_RE.sub("{volatile}", text)
    return re.sub(r"\s+", " ", text).strip()


_TRACE_URL_RE = re.compile(r"(?:https?://|www\.|\b[\w-]+(?:\.[\w-]+)+)[^\s'\"<>]*", re.IGNORECASE)
_TRACE_IDENTIFIER_RE = re.compile(r"\b\d{1,}\b")


def normalize_no_match_trace_text(value: str | None) -> SanitizeResult:
    """Make a rule-authoring excerpt safe even when upstream included a locator/id."""
    sanitized = sanitize_text_with_metadata(value, limit=1000)
    text = sanitized.text or ""
    text = _TRACE_URL_RE.sub("{url}", text)
    text = _TRACE_IDENTIFIER_RE.sub("{id}", text)
    text = re.sub(r"\s+", " ", text.lower()).strip()
    redactions = set(sanitized.redactions)
    if len((value or "")) > 1000:
        redactions.add("sanitizer_error")
    return SanitizeResult(text, frozenset(redactions))


def _fingerprint_pepper() -> str:
    pepper = os.environ.get("FEEDBACK_FINGERPRINT_PEPPER", "").strip()
    if not pepper:
        raise RuntimeError("FEEDBACK_FINGERPRINT_PEPPER is required for feedback fingerprints.")
    return pepper


def _fingerprint_pepper_or_none() -> str | None:
    pepper = os.environ.get("FEEDBACK_FINGERPRINT_PEPPER", "").strip()
    return pepper or None


def validate_feedback_runtime_config(*, database_url: str) -> None:
    """Fail production startup when feedback fingerprints cannot be generated."""
    if database_url.startswith("postgresql") and not os.environ.get("FEEDBACK_FINGERPRINT_PEPPER", "").strip():
        raise RuntimeError("FEEDBACK_FINGERPRINT_PEPPER is required for production feedback matching.")


def should_skip_report_hint(exc: BaseException) -> bool:
    """Stage 265.5: the caller's own mistake, recognised by type.

    This used to match the message against prefixes like "invalid " and
    "missing ". Rewording any of those messages would have flipped the
    behaviour silently — pestering a user about their own typo, or swallowing
    a real defect — and nothing would have failed.
    """
    return isinstance(exc, ToolInputError)


def build_error_fingerprint_hash(incident: FeedbackIncident) -> str | None:
    normalized_text = normalize_error_text(incident.error_excerpt)
    # Stage 153 (F14): explicit `is not None` for http_status so http_status=0
    # (connection reset etc.) still produces a fingerprint instead of None.
    if not (
        incident.http_status is not None
        or incident.error_code
        or normalized_text
        or incident.params_shape
    ):
        return None
    payload = {
        "tool": incident.related_tool or "",
        "http_status": incident.http_status,
        "error_code": (incident.error_code or "").strip().lower(),
        "error_text": normalized_text,
        "params_shape": sorted(incident.params_shape or []),
    }
    pepper = _fingerprint_pepper_or_none()
    if pepper is None:
        return None
    digest = hmac.new(
        pepper.encode("utf-8"),
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"hmac-sha256:{digest}"


def _validate_string_list(value: Any, *, max_items: int, max_chars: int) -> list[str] | None:
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > max_items:
        return None
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or len(item) > max_chars:
            return None
        result.append(item)
    return result


def _reject_playbook(reason: str, detail: str = "") -> None:
    """Этап 294. Отказ валидации был немым, и знание пропадало беззвучно.

    Проблема #11 выпала из выдачи агенту 01.09.2026, когда этап 276 переименовал
    инструмент, названный в её playbook: одно неизвестное имя отвергает playbook
    целиком. Ни лога, ни счётчика — два дня спустя пришёл отчёт ровно про то, что
    в этой проблеме описано.
    """
    RUNTIME_LOGGER.warning(
        "agent_playbook_rejected",
        extra={
            "event_name": "agent_playbook_rejected",
            "reason": reason,
            "detail": detail,
        },
    )


def validate_agent_playbook(raw_json: str | None) -> dict[str, Any] | None:
    # Отсутствие playbook — не отказ: у большинства проблем он просто не написан.
    if not raw_json:
        return None
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError:
        _reject_playbook("malformed_json")
        return None
    if not isinstance(data, dict):
        _reject_playbook("not_an_object")
        return None
    if data.get("version") != 1:
        _reject_playbook("unsupported_version", str(data.get("version")))
        return None
    summary = data.get("summary")
    if not isinstance(summary, str) or len(summary) > 500:
        _reject_playbook("invalid_summary")
        return None
    playbook: dict[str, Any] = {"version": 1, "summary": summary}
    for key in ("steps", "do_not_do", "recommended_tool_sequence"):
        max_chars = 128 if key == "recommended_tool_sequence" else 500
        value = _validate_string_list(data.get(key, []), max_items=8, max_chars=max_chars)
        if value is None:
            _reject_playbook("invalid_string_list", key)
            return None
        if key == "recommended_tool_sequence":
            unknown = [tool for tool in value if tool not in TOOL_REQUIRED_SCOPES]
            if unknown:
                # Имя инструмента — единственная часть playbook, которая может
                # устареть без правки самого playbook: инструмент переименовали.
                _reject_playbook("unknown_tool", ", ".join(unknown))
                return None
        playbook[key] = value
    user_template = data.get("user_message_template")
    if user_template is not None:
        if not isinstance(user_template, str) or len(user_template) > 800:
            _reject_playbook("invalid_user_message_template")
            return None
        playbook["user_message_template"] = user_template
    safe_to_retry = data.get("safe_to_retry", False)
    if not isinstance(safe_to_retry, bool):
        _reject_playbook("invalid_safe_to_retry")
        return None
    playbook["safe_to_retry"] = safe_to_retry
    return playbook


def validate_match_rules_json(
    raw_json: str | None,
    *,
    strict_tool_names: bool = False,
) -> dict[str, Any] | None:
    if not raw_json:
        return None
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or data.get("version") != 1:
        return None
    conditions = data.get("all")
    # Этап 305.3: пустой список условий проходил валидацию и совпадал с любым
    # инцидентом. У проблемы с `related_tool = None` такая запись становится
    # кандидатом почти на каждый отказ и затеняет остальные — выбирается первый
    # по `priority`. Пока правила задавались только при создании проблемы, дыра
    # была теоретической; команда правки делает её достижимой одним файлом.
    if not isinstance(conditions, list) or not conditions or len(conditions) > 16:
        return None
    for condition in conditions:
        if not isinstance(condition, dict):
            return None
        field = condition.get("field")
        op = condition.get("op")
        expected = condition.get("value")
        if field not in _MATCH_FIELDS or op not in _MATCH_OPS:
            return None
        if op in {
            "in", "contains_any", "contains_all", "not_contains_any",
            "has_keys", "missing_keys",
        }:
            if not isinstance(expected, list) or len(expected) > 32:
                return None
            if any(not isinstance(item, str) or len(item) > 500 for item in expected):
                return None
        elif isinstance(expected, str) and len(expected) > 500:
            return None
        if strict_tool_names and field == "related_tool":
            if op == "eq":
                if not isinstance(expected, str) or expected not in TOOL_REQUIRED_SCOPES:
                    return None
            elif op == "in":
                if not isinstance(expected, list) or any(
                    item not in TOOL_REQUIRED_SCOPES for item in expected
                ):
                    return None
    return data


def _incident_value(incident: FeedbackIncident, field: str) -> Any:
    if field == "related_tool":
        return incident.related_tool
    if field == "error_fingerprint_hash":
        return build_error_fingerprint_hash(incident)
    if field == "http_status":
        return incident.http_status
    if field == "error_code":
        return incident.error_code
    if field == "normalized_error_text":
        return normalize_error_text(incident.error_excerpt)
    if field == "params_shape":
        return set(incident.params_shape or [])
    return None


def _contains_any_member(actual: Any, expected: list[Any]) -> bool:
    """Stage 153 (F13): membership check for collections (set/frozenset/list/tuple)
    + legacy substring match for strings. None / dict / other types → False.
    """
    if isinstance(actual, (set, frozenset, list, tuple)):
        return any(item in actual for item in expected)
    if isinstance(actual, str):
        return any(str(item) in actual for item in expected)
    return False


def _contains_all_members(actual: Any, expected: list[Any]) -> bool:
    """Stage 153 (F13): all-members variant of `_contains_any_member`."""
    if isinstance(actual, (set, frozenset, list, tuple)):
        return all(item in actual for item in expected)
    if isinstance(actual, str):
        return all(str(item) in actual for item in expected)
    # Empty `expected` with non-collection actual: preserve `all([]) == True`
    # semantics for backwards compatibility with rules using contains_all on
    # absent fields with empty expected list.
    return not expected


def match_rules(raw_json: str | None, incident: FeedbackIncident) -> bool:
    data = validate_match_rules_json(raw_json)
    if data is None:
        return False
    conditions = data.get("all")
    for condition in conditions:
        field = condition.get("field")
        op = condition.get("op")
        expected = condition.get("value")
        actual = _incident_value(incident, field)
        if op == "eq":
            if actual != expected:
                return False
        elif op == "in":
            if not isinstance(expected, list) or actual not in expected:
                return False
        elif op == "contains_any":
            if not isinstance(expected, list) or not _contains_any_member(actual, expected):
                return False
        elif op == "contains_all":
            if not isinstance(expected, list) or not _contains_all_members(actual, expected):
                return False
        elif op == "not_contains_any":
            if not isinstance(expected, list) or _contains_any_member(actual, expected):
                return False
        elif op == "has_keys":
            if not isinstance(expected, list) or not set(expected).issubset(actual or set()):
                return False
        elif op == "missing_keys":
            if not isinstance(expected, list) or set(expected).intersection(actual or set()):
                return False
        else:
            return False
    return True


# Заглушки, которыми агент заполняет «кода ошибки нет». `-` не выдумка: именно
# так отсутствующий код печатает `triage_agent_feedback.py recent`, и агент,
# видевший вывод разбора, повторит эту строку. Внешнее ревью 04.09.2026.
_ERROR_CODE_PLACEHOLDERS = frozenset(
    {"-", "--", "—", "none", "null", "nil", "n/a", "na", "undefined", "unknown"}
)


def _is_failure_http_status(status: int | None) -> bool:
    """Говорит ли HTTP-статус об отказе.

    `0` — обрыв соединения: этап 153 (F14) специально сохранил его как признак,
    поэтому проверка идёт на `is not None`, а не на истинность значения.
    Успешные и перенаправляющие статусы признаком не являются: `report_problem`
    принимает `http_status` от агента, а его описание прямо зовёт сообщать и про
    **успешные** вызовы с неверными данными. Считать `200` признаком — значит
    вернуть тот же слабый отпечаток, только с добавленной константой.
    """
    if status is None:
        return False
    return status == 0 or status >= 400


def _has_error_signal(incident: FeedbackIncident) -> bool:
    """Есть ли у инцидента хоть один признак отказа.

    Этап 295. Отпечаток считается по пяти полям, но у отчёта про **успешный**
    вызов с неверными данными четыре из них пусты, и хеш схлопывается до
    инструмента и формы параметров. Такой отпечаток одинаков у всех отчётов про
    этот инструмент — про что бы они ни были, — и потому не является основанием
    считать два отчёта одним дефектом.

    Оба поля, по которым здесь принимается решение, заполняет сам агент, а не
    рантайм. Поэтому граница проверяет смысл значения, а не его непустоту:
    иначе запрет обходится любой заглушкой.
    """
    error_code = (incident.error_code or "").strip().lower()
    return (
        _is_failure_http_status(incident.http_status)
        or (bool(error_code) and error_code not in _ERROR_CODE_PLACEHOLDERS)
        or bool(normalize_error_text(incident.error_excerpt))
    )


async def _ordered_known_issue_candidates(
    session: AsyncSession,
    incident: FeedbackIncident,
    statuses: tuple[str, ...],
) -> AsyncIterator[KnownIssue]:
    fingerprint_hash = build_error_fingerprint_hash(incident)
    # Отпечаток остаётся записанным в отчёте — он нужен для склейки повторов и
    # для ручной привязки. Правом быть основанием для автоматического матча он
    # пользуется только тогда, когда собран из признаков отказа.
    matchable_fingerprint = fingerprint_hash if _has_error_signal(incident) else None
    fingerprint_matches = (
        KnownIssue.error_fingerprint_hash == matchable_fingerprint
        if matchable_fingerprint
        else false()
    )
    candidates = (
        await session.execute(
            select(KnownIssue)
            .where(KnownIssue.status.in_(statuses))
            .where(
                (KnownIssue.related_tool == incident.related_tool)
                | (KnownIssue.related_tool.is_(None))
                | fingerprint_matches
            )
            .order_by(KnownIssue.priority.asc(), KnownIssue.updated_at.desc(), KnownIssue.id.asc())
        )
    ).scalars().all()

    exact_matches: list[KnownIssue] = []
    rule_matches: list[KnownIssue] = []
    suppressed: list[int] = []
    for issue in candidates:
        if matchable_fingerprint and issue.error_fingerprint_hash == matchable_fingerprint:
            exact_matches.append(issue)
            continue
        if (
            matchable_fingerprint is None
            and fingerprint_hash
            and issue.error_fingerprint_hash == fingerprint_hash
        ):
            suppressed.append(issue.id)
        if match_rules(issue.match_rules_json, incident):
            rule_matches.append(issue)

    if suppressed and not rule_matches:
        # Отказ должен быть виден разбору: отчёт остался неразобранным не
        # потому, что подходящей проблемы нет, а потому что основания не было.
        # Счётчик считает только тех кандидатов, что и так были выбраны по
        # инструменту: отдельного запроса ради диагностики здесь не делается,
        # поэтому число — нижняя оценка, а не точный подсчёт.
        RUNTIME_LOGGER.info(
            "known_issue_match_skipped_no_error_signal",
            extra={
                "event_name": "known_issue_match_skipped_no_error_signal",
                "related_tool": incident.related_tool,
                "suppressed_candidates": len(suppressed),
            },
        )

    for issue in [*exact_matches, *rule_matches]:
        yield issue


async def find_known_issue_match(
    session: AsyncSession,
    incident: FeedbackIncident,
) -> KnownIssueMatch | None:
    async for issue in _ordered_known_issue_candidates(session, incident, KB_AGENT_STATUSES):
        playbook = validate_agent_playbook(issue.agent_playbook_json)
        if playbook is None:
            continue
        return KnownIssueMatch(
            id=issue.id,
            status=issue.status,
            title=issue.title,
            playbook=playbook,
            fingerprint_hash=build_error_fingerprint_hash(incident),
        )
    return None


async def find_known_issue_for_auto_event(
    session: AsyncSession,
    incident: FeedbackIncident,
) -> KnownIssue | None:
    async for issue in _ordered_known_issue_candidates(session, incident, AUTO_EVENT_STATUSES):
        return issue
    return None


async def _enforce_report_rate_limit(
    session: AsyncSession,
    *,
    account_id: int | None,
    bearer_token_id: int | None,
    human_web_bucket: bool = False,
) -> None:
    cutoff = _now() - REPORT_RATE_WINDOW
    if bearer_token_id is not None:
        token_count = await session.scalar(
            select(func.count())
            .select_from(AgentFeedbackReport)
            .where(AgentFeedbackReport.bearer_token_id == bearer_token_id)
            .where(AgentFeedbackReport.created_at >= cutoff)
        )
        if int(token_count or 0) >= REPORT_TOKEN_LIMIT_PER_HOUR:
            raise ToolError("Feedback rate limit exceeded for this token.")
    if account_id is not None:
        account_query = (
            select(func.count())
            .select_from(AgentFeedbackReport)
            .where(AgentFeedbackReport.account_id == account_id)
            .where(AgentFeedbackReport.created_at >= cutoff)
        )
        # Stage 316: this is deliberately a channel bucket, not a source
        # bucket. An MCP/OAuth call may also truthfully use source=human, but
        # it must not be able to exhaust the dashboard form.
        if human_web_bucket:
            account_query = account_query.where(AgentFeedbackReport.is_human_web_submission.is_(True))
        account_count = await session.scalar(account_query)
        if int(account_count or 0) >= REPORT_ACCOUNT_LIMIT_PER_HOUR:
            raise ToolError("Feedback rate limit exceeded for this account.")


async def create_feedback_report(
    *,
    credentials,
    category: str,
    severity: str,
    summary: str,
    details: str,
    related_tool: str | None = None,
    related_call_id: str | None = None,
    request_id: str | None = None,
    http_status: int | None = None,
    error_code: str | None = None,
    error_excerpt: str | None = None,
    params_shape: list[str] | None = None,
    suggested_fix: str | None = None,
    reproduce: str | None = None,
    source: str = FEEDBACK_SOURCE_MODEL,
) -> dict[str, Any]:
    if category not in FEEDBACK_CATEGORIES:
        raise ToolInputError("Invalid feedback category.")
    if severity not in FEEDBACK_SEVERITIES:
        raise ToolInputError("Invalid feedback severity.")
    if source == "agent":
        source = FEEDBACK_SOURCE_MODEL
    if source not in {FEEDBACK_SOURCE_MODEL, FEEDBACK_SOURCE_HUMAN}:
        raise ToolInputError("Invalid feedback source. Use model or human.")
    safe_params_shape = sanitize_params_shape(params_shape)
    privacy_redactions: set[str] = set()

    def _free_text(value: str | None, *, limit: int, required: bool = False) -> str | None:
        result = sanitize_text_with_metadata(value, limit=limit, required=required)
        privacy_redactions.update(result.redactions)
        return result.text

    safe_error_excerpt = _free_text(error_excerpt, limit=1000)
    incident = FeedbackIncident(
        related_tool=sanitize_text(related_tool, limit=128),
        http_status=http_status,
        error_code=sanitize_text(error_code, limit=128),
        error_excerpt=safe_error_excerpt,
        params_shape=safe_params_shape,
    )
    fingerprint_hash = build_error_fingerprint_hash(incident)
    async with get_session_factory()() as session:
        await _enforce_report_rate_limit(
            session,
            account_id=getattr(credentials, "account_id", None),
            bearer_token_id=getattr(credentials, "bearer_token_id", None),
        )
        known_issue = await find_known_issue_match(session, incident)
        now = _now()
        if known_issue is not None:
            # Stage 153 (F4): atomic UPDATE avoids lost-update under concurrent
            # feedback reports. Row-level serialization is provided by the SQL
            # engine; no explicit `with_for_update` needed.
            await session.execute(
                update(KnownIssue)
                .where(KnownIssue.id == known_issue.id)
                .values(
                    report_count=KnownIssue.report_count + 1,
                    first_seen_at=func.coalesce(KnownIssue.first_seen_at, now),
                    last_seen_at=now,
                )
                .execution_options(synchronize_session=False)
            )
            # Stage 151: persist match event atomically with report insert.
            await write_known_issue_match_event(
                session,
                known_issue_id=known_issue.id,
                related_tool=incident.related_tool,
                error_fingerprint_hash=fingerprint_hash,
                account_id=getattr(credentials, "account_id", None),
                bearer_token_id=getattr(credentials, "bearer_token_id", None),
                source="report",
            )
        report = AgentFeedbackReport(
            source=source,
            category=category,
            severity=severity,
            status=FEEDBACK_STATUS_NEW,
            account_id=getattr(credentials, "account_id", None),
            bearer_token_id=getattr(credentials, "bearer_token_id", None),
            related_tool=incident.related_tool,
            related_call_id=sanitize_text(related_call_id, limit=128),
            request_id=sanitize_text(request_id, limit=128),
            http_status=http_status,
            error_code=incident.error_code,
            params_shape_json=json.dumps(safe_params_shape, ensure_ascii=True) if safe_params_shape else None,
            summary=_free_text(summary, limit=240, required=True) or "",
            details=_free_text(details, limit=8000, required=True) or "",
            suggested_fix=_free_text(suggested_fix, limit=4000),
            reproduce=_free_text(reproduce, limit=4000),
            error_fingerprint_hash=fingerprint_hash,
            known_issue_id=known_issue.id if known_issue else None,
            redaction_version=REDACTION_VERSION,
            possible_pii=bool(PRIVACY_REDACTIONS.intersection(privacy_redactions)),
        )
        session.add(report)
        await session.commit()
        await session.refresh(report)
    return {
        "ok": True,
        "feedback_id": report.id,
        "known_issue": known_issue.as_response() if known_issue else None,
        "message": "feedback_saved",
    }


async def create_account_human_feedback_report(
    *,
    account_id: int,
    asked: str,
    received: str,
    expected: str,
) -> dict[str, Any]:
    """Persist the account form exactly as authored, without sending it elsewhere."""
    fields = {
        "Что спросили": asked,
        "Что получили": received,
        "Чего ждали": expected,
    }
    if not isinstance(account_id, int) or isinstance(account_id, bool) or account_id <= 0:
        raise ToolInputError("Invalid account.")
    if any(not isinstance(value, str) or not value.strip() for value in fields.values()):
        raise ToolInputError("All feedback fields are required.")
    if any(len(value) > 2000 for value in fields.values()):
        raise ToolInputError("Feedback field is too long.")
    details = "\n\n".join(f"{label}:\n{value.strip()}" for label, value in fields.items())
    async with get_session_factory()() as session:
        await _enforce_report_rate_limit(
            session,
            account_id=account_id,
            bearer_token_id=None,
            human_web_bucket=True,
        )
        report = AgentFeedbackReport(
            source=FEEDBACK_SOURCE_HUMAN,
            category=FEEDBACK_CATEGORY_OTHER,
            severity=FEEDBACK_SEVERITY_MEDIUM,
            status=FEEDBACK_STATUS_NEW,
            account_id=account_id,
            summary="Account dashboard feedback",
            details=details,
            # 0 is an explicit marker for text stored as the person entered
            # it; triage masks it at read time. It must not masquerade as a
            # writer-sanitized report of the current redaction version.
            redaction_version=0,
            possible_pii=True,
            is_human_web_submission=True,
        )
        session.add(report)
        await session.commit()
        await session.refresh(report)
    return {"ok": True, "feedback_id": report.id, "message": "feedback_saved"}


async def write_known_issue_match_event(
    session: AsyncSession,
    *,
    known_issue_id: int,
    related_tool: str | None,
    error_fingerprint_hash: str | None,
    account_id: int | None,
    bearer_token_id: int | None,
    source: str,
) -> None:
    """Stage 151: stage a privacy-safe match-event row.

    Caller MUST commit the session (or roll back) — this helper only stages
    the row via session.add. It applies sanitize_text(related_tool, limit=128)
    so the schema invariant cannot be violated by any caller. It does not
    raise on normal inputs; commit/timeout failures are the caller's problem.
    """
    if source not in KNOWN_ISSUE_MATCH_SOURCES:
        raise ValueError(f"Invalid known_issue match source: {source!r}")
    session.add(KnownIssueMatchEvent(
        known_issue_id=known_issue_id,
        related_tool=sanitize_text(related_tool, limit=128),
        error_fingerprint_hash=error_fingerprint_hash,
        account_id=account_id,
        bearer_token_id=bearer_token_id,
        source=source,
    ))


def build_incident_from_exception(tool_name: str, exc: BaseException) -> FeedbackIncident:
    """Инцидент из живого исключения — со всем, что оно о себе знает.

    Этап 306: у отказа апстрима есть HTTP-код и собственный код ошибки
    (`VetmanagerError.status_code` / `.error_code`), и правило, написанное на
    них, куда точнее подстроки в тексте. Пока такие отказы не доходили до
    механизма, поля оставались пустыми и никто этого не замечал; найдено ревью
    дифа. У нашего `ToolError` этих атрибутов нет — для него ничего не
    меняется, и отпечатки прежних проблем остаются прежними.
    """
    status = getattr(exc, "status_code", None)
    upstream_code = getattr(exc, "error_code", None)
    return FeedbackIncident(
        related_tool=tool_name,
        http_status=status if isinstance(status, int) else None,
        error_code=upstream_code if isinstance(upstream_code, str) and upstream_code
        else exc.__class__.__name__,
        error_excerpt=(getattr(exc, "feedback_safe_excerpt", None)
                       or str(exc) or exc.__class__.__name__),
        params_shape=None,
    )


async def lookup_known_issue_for_error(tool_name: str, exc: BaseException) -> KnownIssueMatch | None:
    incident = build_incident_from_exception(tool_name, exc)
    async with get_session_factory()() as session:
        return await find_known_issue_match(session, incident)


def _auto_event_global_allowed(now: datetime) -> bool:
    cutoff = now - timedelta(minutes=1)
    while _auto_event_stamps and _auto_event_stamps[0] < cutoff:
        _auto_event_stamps.popleft()
    if len(_auto_event_stamps) >= MAX_AUTO_EVENTS_PER_MINUTE:
        return False
    _auto_event_stamps.append(now)
    return True


async def write_auto_feedback_event(*, credentials, tool_name: str, exc: BaseException) -> None:
    now = _now()
    incident = build_incident_from_exception(tool_name, exc)
    fingerprint_hash = build_error_fingerprint_hash(incident)
    if not fingerprint_hash:
        return
    account_id = getattr(credentials, "account_id", None)
    bearer_token_id = getattr(credentials, "bearer_token_id", None)
    if account_id is None and bearer_token_id is None:
        return
    # Stage 151: lookup happens in its own short-lived session so we don't
    # hold two pool connections at once (avoids pool exhaustion under load).
    async with get_session_factory()() as lookup_session:
        known_issue = await find_known_issue_for_auto_event(lookup_session, incident)
    if known_issue is None:
        return
    known_issue_id = known_issue.id
    # Stage 151: persist match event BEFORE dedup query so the event survives
    # even when the report is later skipped by dedup window or per-minute cap.
    async with get_session_factory()() as event_session:
        await write_known_issue_match_event(
            event_session,
            known_issue_id=known_issue_id,
            related_tool=tool_name,
            error_fingerprint_hash=fingerprint_hash,
            account_id=account_id,
            bearer_token_id=bearer_token_id,
            source="auto",
        )
        await event_session.commit()
    async with get_session_factory()() as session:
        cutoff = now - AUTO_EVENT_DEDUP_WINDOW
        query = (
            select(func.count())
            .select_from(AgentFeedbackReport)
            .where(AgentFeedbackReport.source == FEEDBACK_SOURCE_AUTO)
            .where(AgentFeedbackReport.error_fingerprint_hash == fingerprint_hash)
            .where(AgentFeedbackReport.created_at >= cutoff)
        )
        if bearer_token_id is not None:
            query = query.where(AgentFeedbackReport.bearer_token_id == bearer_token_id)
        else:
            query = query.where(AgentFeedbackReport.account_id == account_id)
        existing = int((await session.scalar(query)) or 0)
        if existing:
            return
        if not _auto_event_global_allowed(now):
            RUNTIME_LOGGER.warning(
                "Dropped feedback auto-event by global cap",
                extra={"event_name": "feedback_auto_cap"},
            )
            return
        # Stage 153 (F5): atomic UPDATE for auto-event report_count too.
        await session.execute(
            update(KnownIssue)
            .where(KnownIssue.id == known_issue_id)
            .values(
                report_count=KnownIssue.report_count + 1,
                first_seen_at=func.coalesce(KnownIssue.first_seen_at, now),
                last_seen_at=now,
            )
            .execution_options(synchronize_session=False)
        )
        session.add(AgentFeedbackReport(
            source=FEEDBACK_SOURCE_AUTO,
            category=FEEDBACK_CATEGORY_BUG,
            severity=FEEDBACK_SEVERITY_LOW,
            status=FEEDBACK_STATUS_LINKED,
            account_id=account_id,
            bearer_token_id=bearer_token_id,
            related_tool=tool_name,
            summary=f"Matched known issue during {tool_name} failure",
            details="Auto-event created for a tool failure matching a verified known issue.",
            # Этап 306: тот же код, по которому проблема и нашлась. Отпечаток
            # считается из инцидента, а в отчёт ложилось имя python-класса —
            # разбирающий видел один код, а сработал другой.
            error_code=incident.error_code,
            error_fingerprint_hash=fingerprint_hash,
            known_issue_id=known_issue_id,
            redaction_version=REDACTION_VERSION,
            possible_pii=False,
        ))
        await session.commit()


async def write_no_match_trace(*, credentials, tool_name: str, exc: BaseException) -> None:
    """Persist only a sanitized unmatched failure; never affect the tool response."""
    incident = build_incident_from_exception(tool_name, exc)
    normalized = normalize_no_match_trace_text(incident.error_excerpt)
    if not normalized.text:
        return
    account_id = getattr(credentials, "account_id", None)
    possible_pii = bool(normalized.redactions.intersection(PRIVACY_REDACTIONS))
    async with get_session_factory()() as session:
        session.add(KnownIssueNoMatchTrace(
            account_id=account_id,
            related_tool=tool_name,
            http_status=incident.http_status,
            error_code=sanitize_text(incident.error_code, limit=128),
            normalized_error_text=normalized.text,
            possible_pii=possible_pii,
        ))
        await session.flush()
        old_ids = (await session.execute(
            select(KnownIssueNoMatchTrace.id)
            .where(KnownIssueNoMatchTrace.related_tool == tool_name)
            .order_by(KnownIssueNoMatchTrace.created_at.desc(), KnownIssueNoMatchTrace.id.desc())
            .offset(NO_MATCH_TRACE_PER_TOOL_CAP)
        )).scalars().all()
        if old_ids:
            await session.execute(delete(KnownIssueNoMatchTrace).where(KnownIssueNoMatchTrace.id.in_(old_ids)))
        await session.commit()


async def _persist_injection_match_event(
    *, tool_name: str, credentials, known_issue_id: int, fingerprint_hash: str | None,
) -> None:
    async with get_session_factory()() as session:
        await write_known_issue_match_event(
            session,
            known_issue_id=known_issue_id,
            related_tool=tool_name,
            error_fingerprint_hash=fingerprint_hash,
            account_id=getattr(credentials, "account_id", None),
            bearer_token_id=getattr(credentials, "bearer_token_id", None),
            source="injection",
        )
        await session.commit()


async def augment_tool_error(
    tool_name: str,
    credentials,
    exc: ToolError,
    *,
    incident_source: BaseException | None = None,
    blame_product: bool = True,
) -> ToolError:
    """Подсказка про известную проблему поверх отказа.

    `exc` — то, что увидит вызывающий; `incident_source` — то, по чему ищется
    проблема. Обычно это одно и то же. Расходятся они на пути отказа апстрима
    (этап 306): наружу уходит переупакованный `ToolError`, а искать надо по
    исходному исключению, у которого есть HTTP-код и код ошибки апстрима.

    `blame_product=False` — этап 307, ошибка вызывающего. Из пяти действий
    остаются три: поиск проблемы, событие `injection` и сам playbook. Уходят
    те два, что утверждают вину продукта, — приглашение сообщить о проблеме и
    авто-отчёт о дефекте. Тип ошибки при этом обязан сохраниться: плоский
    `ToolError` перестал бы быть `ToolInputError`, и `tool_error_tracking`
    завёл бы на опечатку issue в Sentry, отменив этап 265.6.
    """
    source = incident_source if incident_source is not None else exc
    hint = REPORT_HINT.format(tool_name=tool_name)
    known_issue: KnownIssueMatch | None = None
    lookup_failed = False
    try:
        known_issue = await asyncio.wait_for(
            lookup_known_issue_for_error(tool_name, source),
            timeout=KNOWN_ISSUE_LOOKUP_TIMEOUT_SECONDS,
        )
        record_known_issue_lookup(
            tool_name=tool_name,
            outcome="matched" if known_issue is not None else "no_match",
            kind="failure" if blame_product else "caller_mistake",
        )
    except Exception:
        lookup_failed = True
        record_known_issue_lookup(
            tool_name=tool_name,
            outcome="lookup_failed",
            kind="failure" if blame_product else "caller_mistake",
        )
        RUNTIME_LOGGER.warning(
            "Known issue lookup failed",
            extra={"event_name": "known_issue_lookup_failed", "tool_name": tool_name},
            exc_info=True,
        )
    if blame_product and not lookup_failed and known_issue is None:
        try:
            await asyncio.wait_for(
                write_no_match_trace(credentials=credentials, tool_name=tool_name, exc=source),
                timeout=AUTO_EVENT_WRITE_TIMEOUT_SECONDS,
            )
        except Exception:
            RUNTIME_LOGGER.warning(
                "Known issue no-match trace write failed",
                extra={"event_name": "known_issue_no_match_trace_write_failed", "tool_name": tool_name},
                exc_info=True,
            )
    if known_issue is not None:
        # Stage 151: best-effort write of injection match event in own session.
        # Failure must NOT block the ToolError flow — log and continue.
        # Reuse fingerprint already computed by lookup (no double HMAC).
        try:
            await asyncio.wait_for(
                _persist_injection_match_event(
                    tool_name=tool_name,
                    credentials=credentials,
                    known_issue_id=known_issue.id,
                    fingerprint_hash=known_issue.fingerprint_hash,
                ),
                timeout=AUTO_EVENT_WRITE_TIMEOUT_SECONDS,
            )
        except Exception:
            RUNTIME_LOGGER.warning(
                "known_issue_match_event_write_failed",
                extra={"event_name": "known_issue_match_event_write_failed", "tool_name": tool_name},
                exc_info=True,
            )
    # Этап 306: если поиск уже не смог — второй заход в ту же базу не делаем.
    # Найдено ревью дифа: отказ платил 0.2 с за упавший поиск и ещё до 0.5 с за
    # авто-событие, которое пошло бы в ту же недоступную базу. Открытый
    # предохранитель существует ради быстрого отказа, и это ровно тот случай,
    # когда лишнее ожидание вреднее пропущенной записи.
    if lookup_failed:
        return ToolError(f"{exc}\n\n{hint}") if blame_product else exc
    if not blame_product:
        # Авто-отчёт — заявка «в продукте дефект». Для чужой опечатки это
        # ложь, и ровно её этап 265.5 и убирал. Заодно журнал платит одну
        # строку вместо двух: у потока отказов совпадение стоит `injection`
        # и `auto`, здесь остаётся только `injection`.
        return exc if known_issue is None else type(exc)(
            f"{exc}\n\nKnown issue playbook: "
            + json.dumps(known_issue.as_response(), ensure_ascii=True, sort_keys=True)
        )
    try:
        await asyncio.wait_for(
            write_auto_feedback_event(credentials=credentials, tool_name=tool_name, exc=source),
            timeout=AUTO_EVENT_WRITE_TIMEOUT_SECONDS,
        )
    except Exception:
        RUNTIME_LOGGER.warning(
            "Feedback auto-event write failed",
            extra={"event_name": "feedback_auto_event_failed", "tool_name": tool_name},
            exc_info=True,
        )

    message = f"{exc}\n\n{hint}"
    if known_issue is not None:
        message += "\n\nKnown issue playbook: " + json.dumps(
            known_issue.as_response(),
            ensure_ascii=True,
            sort_keys=True,
        )
    return ToolError(message)
