from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
import inspect
from functools import wraps
import re
from identifier_aliases import canonical_tool
from list_projection import selected_fields, selected_include
from report_row_types import normalize_report_rows

import depersonalization
from report_catalog_titles import load_report_catalog_titles
from depersonalization import contains_addressed_placeholder
from agent_feedback_service import augment_tool_error, should_skip_report_hint
from error_tracking import set_affected_account
from exceptions import (
    AuthError,
    NotFoundError,
    RateLimitError,
    ToolInputError,
    VetmanagerError,
    invariant_error,
    reportable_error,
)
from filters import FilterPropertyValidationError, SortPropertyValidationError
from privacy_utils import redact_sensitive_output_fields, redact_tool_error
from runtime_auth import use_runtime_credentials
from token_expiry_notice import set_notice_subject
from service_metrics import (
    record_placeholder_argument_rejection,
    record_sanitizer_failure,
)
from tool_scope_security import (
    BASELINE_ALLOWED_TOOLS,
    AuthChallengeToolError,
    _ensure_tool_scopes_allowed,
)
from tool_access_registry import (
    TOOL_REQUIRED_SCOPES,
)
from tools.medical_card_attachments import add_card_attachments

# Этап 306: до этой правки обёртка ловила только `ToolError`, и механизм
# известных проблем видел 0.2% отказов. Инструменты в массе бросают
# `VetmanagerError` и наследников; в `ToolError` их превращал FastMCP уровнем
# выше, уже после обёртки, — поэтому в Sentry всё выглядело как `ToolError`.
REPORTABLE_UPSTREAM_ERRORS = (
    VetmanagerError,
    FilterPropertyValidationError,
    SortPropertyValidationError,
)
# Отказы, которые не являются дефектом продукта: приглашать сообщить о них как
# о баге значит учить агента заводить баги на нормальную работу системы.
# `NotFoundError` — 404 от десятков `get_*_by_id`, то есть устаревший
# идентификатор. `AuthError` — отказ доступа. `RateLimitError` — наш
# собственный ограничитель частоты, апстрим его не бросает вовсе, и вместе с
# подписью он потерял бы `retry_after_seconds`.
NOT_A_DEFECT_ERRORS = (AuthError, NotFoundError, RateLimitError)


# Stage 275: what a report returns is shaped by generated SQL, so its columns
# cannot be recognised by name. These tools get value-level cleaning on top;
# ordinary tools must not, or predictable fields start losing real data.
REPORT_TOOLS = frozenset({
    "create_report_ai_job",
    "confirm_report_ai_job_candidate",
    "get_report_ai_job",
    "get_report_ai_job_data",
    "get_report_ai_job_export",
    "save_report_ai_job_as_report",
    "start_report_export",
    "reject_report_ai_job_candidate",
})
REPORT_COLUMN_TOOLS = REPORT_TOOLS | {
    "get_report_export_download",
}
from vetmanager_client import resolve_runtime_credentials


_PROFILE_TOOLS = frozenset({"get_client_profile", "get_pet_profile"})
_SAFE_SECTION_MESSAGE = "Section request failed; see error_type and retryable."
_SAFE_ERROR_CODE = re.compile(r"[A-Za-z][A-Za-z0-9_-]*\Z")


def _safe_profile_section_errors(result: dict) -> dict:
    """Remove exception prose at the depersonalized MCP boundary.

    Pet invoice-document errors occur in both the nested section map and
    last_invoices. Build known fields afresh so extra upstream text cannot pass.
    """
    def safe_error(value: dict) -> dict:
        if not isinstance(value, dict) or not isinstance(value.get("error_type"), str) or not isinstance(value.get("retryable"), bool):
            raise invariant_error("Invalid section error")
        if not _SAFE_ERROR_CODE.fullmatch(value["error_type"]):
            raise invariant_error("Invalid section error type")
        clean = {"error_type": value["error_type"], "retryable": value["retryable"],
                 "message": _SAFE_SECTION_MESSAGE}
        if "error_code" in value:
            if not isinstance(value["error_code"], str) or not _SAFE_ERROR_CODE.fullmatch(value["error_code"]):
                raise invariant_error("Invalid section error code")
            clean["error_code"] = value["error_code"]
        return clean

    if not isinstance(result, dict):
        raise invariant_error("Invalid profile result")
    cleaned = dict(result)
    if "section_errors" in cleaned:
        errors = cleaned["section_errors"]
        if not isinstance(errors, dict):
            raise invariant_error("Invalid section errors")
        clean_errors = {}
        for section, error in errors.items():
            if not isinstance(section, str) or not _SAFE_ERROR_CODE.fullmatch(section):
                raise invariant_error("Invalid section name")
            if section == "invoice_documents":
                if not isinstance(error, dict):
                    raise invariant_error("Invalid invoice document errors")
                clean_errors[section] = {
                    invoice_id: safe_error(item) for invoice_id, item in error.items()
                    if isinstance(invoice_id, str) and invoice_id.isdecimal()
                }
                if len(clean_errors[section]) != len(error):
                    raise invariant_error("Invalid invoice id")
            else:
                clean_errors[section] = safe_error(error)
        cleaned["section_errors"] = clean_errors
    if "last_invoices" in cleaned:
        invoices = cleaned["last_invoices"]
        if not isinstance(invoices, list) or any(not isinstance(invoice, dict) for invoice in invoices):
            raise invariant_error("Invalid invoices")
        cleaned["last_invoices"] = [
            {**invoice, "invoice_documents_error": safe_error(invoice["invoice_documents_error"])}
            if isinstance(invoice, dict) and "invoice_documents_error" in invoice else invoice
            for invoice in invoices
        ]
    return cleaned


async def _with_known_issue_hint(
    tool_name: str, credentials, exc, *, incident_source=None, blame_product: bool = True
):
    """Подсказка про известную проблему поверх отказа, с редактированием на выходе.

    Общая для обеих веток обёртки: собственного `ToolError` и отказа апстрима
    (этап 306). Держится одной функцией намеренно — пока это были два
    одинаковых блока рядом, любая правка одного молча расходилась со вторым.
    """
    # Параметр передаётся только когда он есть: путь собственного `ToolError`
    # вызывает `augment_tool_error` ровно так же, как до этапа 306, и подмены
    # этой функции в тестах не обязаны знать про новый аргумент.
    extra = {"incident_source": incident_source} if incident_source is not None else {}
    if not blame_product:
        extra["blame_product"] = False
    augmented = await augment_tool_error(tool_name, credentials, exc, **extra)
    return redact_tool_error(augmented) if type(augmented) is ToolError else augmented


def _reject_placeholder_arguments(tool_name: str, args: tuple, kwargs: dict) -> None:
    """Адресный плейсхолдер — конечное значение для человека, а не для записи.

    Этап 308 сделал маску похожей на значение, и модель, честно выполнившая
    инструкцию «переноси дословно», записывала её в базу клиники вместо
    фамилии. Подставлять настоящее значение здесь нельзя: контур записи и
    контур чтения моделью не разделены, и подставленное вернулось бы ей через
    чтение той же записи.

    Проверка одинакова для любого токена: плейсхолдер живёт в истории диалога,
    и один и тот же аргумент не может то отклоняться, то портить данные.
    """
    if tool_name in BASELINE_ALLOWED_TOOLS:
        # `report_problem` и помощник промпта ничего не пишут в базу клиники и
        # наверх не ходят. Больше того, отчёт о проблеме — единственное место,
        # где плейсхолдер уместен: этап 299 закрепил, что в отчёте он признак
        # соблюдения контракта, а не риска. Запрет здесь сломал бы обратную
        # связь ровно про тот инцидент, который чинит этот этап.
        return
    if not contains_addressed_placeholder(list(args)) and not contains_addressed_placeholder(kwargs):
        return
    record_placeholder_argument_rejection(tool_name)
    raise ToolInputError(
        "A tool argument contains an addressed placeholder such as "
        "[client:123:last_name]. A placeholder is the final value shown to the "
        "person, not a value to store or send: the application substitutes it "
        "on its side. Pass the real value, omit the field, or let the "
        "application resolve the placeholder before calling this tool."
    )


def _wrap_tool_with_depersonalization(tool_func, *, tool_name: str | None = None):
    resolved_tool_name = tool_name or tool_func.__name__

    @wraps(tool_func)
    async def _wrapped(*args, **kwargs):
        try:
            credentials = await resolve_runtime_credentials()
        except AuthError as exc:
            raise AuthChallengeToolError(
                "Runtime authentication failed.",
                required_scopes=TOOL_REQUIRED_SCOPES.get(resolved_tool_name),
                error=exc.error_code or "invalid_token",
                error_description="OAuth authorization is required for this tool.",
            ) from None
        _ensure_tool_scopes_allowed(resolved_tool_name, credentials)
        set_notice_subject(
            getattr(credentials, "account_id", None),
            getattr(credentials, "bearer_token_id", None) if credentials.source == "bearer" else None,
        )
        set_affected_account(getattr(credentials, "account_id", None))

        with use_runtime_credentials(credentials):
            try:
                # Этап 309. Проверка стоит внутри этого `try` намеренно: этап
                # 307 обрабатывает ошибку вызывающего только здесь. Снаружи
                # ошибка была бы того же типа, но без playbook.
                _reject_placeholder_arguments(resolved_tool_name, args, kwargs)
                projection_options = kwargs.pop("_mcp_projection_options", None)
                if projection_options is not None:
                    selected_fields(resolved_tool_name, *projection_options[:2])
                    selected_include(resolved_tool_name, projection_options[2])
                result = await tool_func(*args, **kwargs)
            except ToolError as exc:
                if resolved_tool_name in BASELINE_ALLOWED_TOOLS:
                    raise
                if should_skip_report_hint(exc):
                    # Этап 307. Ошибка вызывающего не получает ни приглашения
                    # сообщить о дефекте, ни авто-отчёта — но playbook ей
                    # полезнее всего: он говорит, что сделать вместо.
                    #
                    # Граница по точному типу, а не по `isinstance`:
                    # произвольный подкласс со своей сигнатурой `__init__`
                    # пересобрать нельзя, и augmentation вернула бы другой
                    # объект, потеряв его атрибуты.
                    if type(exc) is not ToolInputError:
                        raise
                    raise await _with_known_issue_hint(
                        resolved_tool_name, credentials, exc, blame_product=False
                    ) from exc
                raise await _with_known_issue_hint(
                    resolved_tool_name,
                    credentials,
                    redact_tool_error(exc) if type(exc) is ToolError else exc,
                ) from exc
            except NOT_A_DEFECT_ERRORS:
                raise
            except REPORTABLE_UPSTREAM_ERRORS as exc:
                # Этап 306: тот же путь, что у собственного ToolError. Наружу
                # уходит ToolError — до этой правки его строил FastMCP уровнем
                # выше, дописывая префикс `Error calling tool 'X':` и оставляя
                # текст апстрима без редактирования приватности.
                if resolved_tool_name in BASELINE_ALLOWED_TOOLS:
                    raise
                # Редактирование идёт до подписи: `redact_tool_error` разбирает
                # аргументы как JSON, а после склейки с подсказкой текст
                # перестаёт быть разбираемым и ушёл бы к клиенту как есть.
                raise await _with_known_issue_hint(
                    resolved_tool_name,
                    credentials,
                    # Пустые args превратили бы отказ в пустую строку — тогда
                    # вызывающий не узнаёт даже, что именно отказало.
                    redact_tool_error(
                        reportable_error(str(exc) or exc.__class__.__name__)
                    ),
                    incident_source=exc,
                ) from exc
            result = redact_sensitive_output_fields(result)
            if credentials.is_depersonalized:
                try:
                    trusted_titles = (
                        await load_report_catalog_titles()
                        if resolved_tool_name == "get_report_ai_job_data" else frozenset()
                    )
                    result = depersonalization.sanitize_tool_result(
                        result,
                        report_mode=resolved_tool_name in REPORT_TOOLS,
                        tool_name=resolved_tool_name,
                        trusted_titles=trusted_titles,
                    )
                    if resolved_tool_name in _PROFILE_TOOLS:
                        result = _safe_profile_section_errors(result)
                    if resolved_tool_name == "get_report_ai_job_data":
                        return normalize_report_rows(result)
                except Exception:
                    record_sanitizer_failure()
                    raise reportable_error("Depersonalization failed.") from None
            if resolved_tool_name == "get_report_ai_job_data":
                return normalize_report_rows(result)
            return add_card_attachments(resolved_tool_name, result, getattr(credentials, "domain", ""))

    _wrapped.__signature__ = inspect.signature(tool_func)
    return _wrapped


class _ToolRegistrationProxy:
    def __init__(self, mcp: FastMCP) -> None:
        self._mcp = mcp

    def tool(self, func=None, **kwargs):
        if func is None:
            def _decorator(actual_func):
                tool_name = kwargs.get("name") or actual_func.__name__
                return self._mcp.tool(
                    canonical_tool(_wrap_tool_with_depersonalization(actual_func, tool_name=tool_name), tool_name=tool_name, report_mode=tool_name in REPORT_COLUMN_TOOLS),
                    **kwargs,
                )

            return _decorator
        tool_name = kwargs.get("name") or func.__name__
        return self._mcp.tool(canonical_tool(_wrap_tool_with_depersonalization(func, tool_name=tool_name), tool_name=tool_name, report_mode=tool_name in REPORT_COLUMN_TOOLS), **kwargs)

    def __getattr__(self, name: str):
        return getattr(self._mcp, name)


def register_all(mcp: FastMCP) -> None:
    """Register all entity tool modules with the MCP server."""
    tool_mcp = _ToolRegistrationProxy(mcp)
    from tools.client import register as register_client
    from tools.pet import register as register_pet
    from tools.admission import register as register_admission
    from tools.medical_card import register as register_medical_card
    from tools.discharge_history import register as register_discharge_history
    from tools.invoice import register as register_invoice
    from tools.good import register as register_good
    from tools.user import register as register_user
    from tools.reference import register as register_reference
    from tools.finance import register as register_finance
    from tools.warehouse import register as register_warehouse
    from tools.clinical import register as register_clinical
    from tools.operations import register as register_operations
    from tools.schedule import register as register_schedule
    from tools.feedback import register as register_feedback
    from tools.report_ai import register as register_report_ai
    from tools.whoami import register as register_whoami

    register_whoami(tool_mcp)
    register_feedback(tool_mcp)
    register_report_ai(tool_mcp)
    register_client(tool_mcp)
    register_pet(tool_mcp)
    register_admission(tool_mcp)
    register_medical_card(tool_mcp)
    register_discharge_history(tool_mcp)
    register_invoice(tool_mcp)
    register_good(tool_mcp)
    register_user(tool_mcp)
    register_reference(tool_mcp)
    register_finance(tool_mcp)
    register_warehouse(tool_mcp)
    register_clinical(tool_mcp)
    register_operations(tool_mcp)
    register_schedule(tool_mcp)
