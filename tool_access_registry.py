"""Explicit token access registry for MCP tools and user-facing presets."""

from __future__ import annotations

from token_scopes import (
    FRONTDESK_SCOPE_BUNDLE,
    REPORT_AI_ANALYTICS_SCOPE_BUNDLE,
    SCOPE_ADMISSIONS_READ,
    SCOPE_ADMISSIONS_WRITE,
    SCOPE_ANALYTICS_READ,
    SCOPE_CLIENTS_READ,
    SCOPE_CLIENTS_WRITE,
    SCOPE_FINANCE_READ,
    SCOPE_FINANCE_WRITE,
    SCOPE_INVENTORY_READ,
    SCOPE_INVENTORY_WRITE,
    SCOPE_MEDICAL_CARDS_READ,
    SCOPE_MEDICAL_CARDS_WRITE,
    SCOPE_MESSAGING_WRITE,
    SCOPE_PETS_READ,
    SCOPE_PETS_WRITE,
    SCOPE_RECORDS_DELETE,
    SCOPE_REFERENCE_READ,
    SCOPE_REPORT_AI_WRITE,
    SCOPE_SCHEDULE_WRITE,
    SCOPE_TASKS_READ,
    SCOPE_TASKS_WRITE,
    SCOPE_USERS_READ,
    SCOPE_USERS_WRITE,
    SUPPORTED_TOKEN_SCOPES,
    TASK_SCOPES,
)

PRESET_FULL_ACCESS = "full_access"
PRESET_READ_ONLY = "read_only"
PRESET_FRONTDESK = "frontdesk"
PRESET_DOCTOR = "doctor"
PRESET_FINANCE = "finance"
PRESET_INVENTORY = "inventory"
PRESET_REPORT_AI = "report_ai"
PRESET_TASKS_READ = "tasks_read"
PRESET_TASKS_MANAGE = "tasks_manage"
TOKEN_PRESET_CHOICES = (
    PRESET_FULL_ACCESS,
    PRESET_READ_ONLY,
    PRESET_FRONTDESK,
    PRESET_DOCTOR,
    PRESET_FINANCE,
    PRESET_INVENTORY,
    PRESET_REPORT_AI,
    PRESET_TASKS_READ,
    PRESET_TASKS_MANAGE,
)
TOKEN_PRESET_LABELS: dict[str, str] = {
    PRESET_FULL_ACCESS: "Full access",
    PRESET_READ_ONLY: "Read only",
    PRESET_FRONTDESK: "Front desk",
    PRESET_DOCTOR: "Doctor",
    PRESET_FINANCE: "Finance",
    PRESET_INVENTORY: "Inventory",
    PRESET_REPORT_AI: "Analytics",
    PRESET_TASKS_READ: "Task read",
    PRESET_TASKS_MANAGE: "Task manage",
}

TOKEN_PRESET_SCOPES: dict[str, tuple[str, ...]] = {
    PRESET_FULL_ACCESS: tuple(sorted(SUPPORTED_TOKEN_SCOPES)),
    PRESET_TASKS_READ: (SCOPE_TASKS_READ,),
    PRESET_TASKS_MANAGE: TASK_SCOPES,
    PRESET_READ_ONLY: tuple(
        sorted(
            (
                SCOPE_ADMISSIONS_READ,
                SCOPE_ANALYTICS_READ,
                SCOPE_CLIENTS_READ,
                SCOPE_FINANCE_READ,
                SCOPE_INVENTORY_READ,
                SCOPE_MEDICAL_CARDS_READ,
                SCOPE_PETS_READ,
                SCOPE_REFERENCE_READ,
                SCOPE_USERS_READ,
            )
        )
    ),
    PRESET_FRONTDESK: tuple(sorted((*FRONTDESK_SCOPE_BUNDLE, SCOPE_TASKS_READ))),
    PRESET_DOCTOR: tuple(
        sorted(
            (
                SCOPE_ADMISSIONS_READ,
                SCOPE_ANALYTICS_READ,
                SCOPE_MEDICAL_CARDS_READ,
                SCOPE_MEDICAL_CARDS_WRITE,
                SCOPE_PETS_READ,
                SCOPE_REFERENCE_READ,
                SCOPE_TASKS_READ,
                SCOPE_USERS_READ,
            )
        )
    ),
    PRESET_FINANCE: tuple(
        sorted(
            (
                SCOPE_CLIENTS_READ,
                SCOPE_FINANCE_READ,
                SCOPE_FINANCE_WRITE,
                SCOPE_REFERENCE_READ,
            )
        )
    ),
    PRESET_INVENTORY: tuple(
        sorted(
            (
                SCOPE_INVENTORY_READ,
                SCOPE_INVENTORY_WRITE,
                SCOPE_REFERENCE_READ,
            )
        )
    ),
    PRESET_REPORT_AI: tuple(sorted((*REPORT_AI_ANALYTICS_SCOPE_BUNDLE, SCOPE_TASKS_READ))),
}

TOOL_REQUIRED_SCOPES: dict[str, tuple[str, ...]] = {
    "get_report_ai_prompt_helper": (),
    "create_admission": (SCOPE_ADMISSIONS_WRITE,),
    "create_client": (SCOPE_CLIENTS_WRITE,),
    "create_good": (SCOPE_INVENTORY_WRITE,),
    "create_good_group": (SCOPE_INVENTORY_WRITE, SCOPE_INVENTORY_READ),
    "create_hospitalization": (SCOPE_MEDICAL_CARDS_WRITE,),
    "create_medical_card": (SCOPE_MEDICAL_CARDS_WRITE,),
    "create_pet": (SCOPE_PETS_WRITE,),
    "create_supplier": (SCOPE_INVENTORY_WRITE,),
    "create_task": (SCOPE_TASKS_WRITE,),
    "create_timesheet": (SCOPE_SCHEDULE_WRITE,),
    "delete_client": (SCOPE_RECORDS_DELETE,),
    "delete_timesheet": (SCOPE_SCHEDULE_WRITE,),
    "delete_pet": (SCOPE_RECORDS_DELETE,),
    "report_problem": (),
    "get_my_feedback": (),
    "whoami": (),
    "get_admission_by_id": (SCOPE_ADMISSIONS_READ,),
    "get_admissions": (SCOPE_ADMISSIONS_READ,),
    "get_admissions_daily_summary": (SCOPE_ADMISSIONS_READ,),
    "get_anonymous_clients": (SCOPE_USERS_READ,),
    "get_average_invoice": (SCOPE_FINANCE_READ,),
    "get_breed_by_id": (SCOPE_REFERENCE_READ,),
    "get_breeds": (SCOPE_REFERENCE_READ,),
    "get_cassa_by_id": (SCOPE_FINANCE_READ,),
    "get_cassa_close_by_id": (SCOPE_FINANCE_READ,),
    "get_cassa_closes": (SCOPE_FINANCE_READ,),
    "get_cash_expense_orders": (SCOPE_FINANCE_READ,),
    "get_cassas": (SCOPE_FINANCE_READ,),
    "get_cities": (SCOPE_REFERENCE_READ,),
    "get_city_by_id": (SCOPE_REFERENCE_READ,),
    "get_city_types": (SCOPE_REFERENCE_READ,),
    "get_client_by_id": (SCOPE_CLIENTS_READ,),
    "get_client_profile": (
        SCOPE_ADMISSIONS_READ,
        SCOPE_CLIENTS_READ,
        SCOPE_FINANCE_READ,
    ),
    "get_client_upcoming_visits": (SCOPE_ADMISSIONS_READ,),
    "get_clients": (SCOPE_CLIENTS_READ,),
    "get_personal_account_link_by_phone": (SCOPE_CLIENTS_READ,),
    "get_clinic_by_id": (SCOPE_REFERENCE_READ,),
    "get_clinics": (SCOPE_REFERENCE_READ,),
    "get_closing_of_invoice_by_id": (SCOPE_FINANCE_READ,),
    "get_closing_of_invoices": (SCOPE_FINANCE_READ,),
    "get_combo_manual_item_by_id": (SCOPE_REFERENCE_READ,),
    "get_combo_manual_items": (SCOPE_REFERENCE_READ,),
    "get_combo_manual_name_by_id": (SCOPE_REFERENCE_READ,),
    "get_combo_manual_names": (SCOPE_REFERENCE_READ,),
    "get_daily_schedule": (SCOPE_ADMISSIONS_READ,),
    "get_debtors": (SCOPE_CLIENTS_READ,),
    "get_diagnoses": (SCOPE_MEDICAL_CARDS_READ,),
    "get_diagnosis_catalog_by_id": (SCOPE_MEDICAL_CARDS_READ,),
    "get_doctor_free_slots": (SCOPE_ADMISSIONS_READ, SCOPE_ANALYTICS_READ),
    "get_good_by_id": (SCOPE_INVENTORY_READ,),
    "get_good_combination": (SCOPE_INVENTORY_READ,),
    "create_good_combination": (SCOPE_INVENTORY_WRITE, SCOPE_INVENTORY_READ, SCOPE_REFERENCE_READ),
    "get_good_group_by_id": (SCOPE_INVENTORY_READ,),
    "get_good_groups": (SCOPE_INVENTORY_READ,),
    "get_good_sale_param_by_id": (SCOPE_INVENTORY_READ,),
    "get_good_sale_params": (SCOPE_INVENTORY_READ,),
    "get_good_stock_balance": (SCOPE_INVENTORY_READ,),
    "get_good_stock_balance_by_store": (SCOPE_INVENTORY_READ,),
    "get_goods_stock_balances": (SCOPE_INVENTORY_READ,),
    "get_goods": (SCOPE_INVENTORY_READ,),
    "get_hospital_block_by_id": (SCOPE_MEDICAL_CARDS_READ,),
    "get_hospital_blocks": (SCOPE_MEDICAL_CARDS_READ,),
    "get_hospitalization_by_id": (SCOPE_MEDICAL_CARDS_READ,),
    "get_hospitalizations": (SCOPE_MEDICAL_CARDS_READ,),
    "get_inactive_clients": (SCOPE_CLIENTS_READ,),
    "get_inactive_pets": (
        SCOPE_CLIENTS_READ,
        SCOPE_FINANCE_READ,
        SCOPE_MEDICAL_CARDS_READ,
        SCOPE_PETS_READ,
    ),
    "get_invoice_by_id": (SCOPE_FINANCE_READ,),
    "get_invoice_document_by_id": (SCOPE_FINANCE_READ,),
    "get_invoice_documents": (SCOPE_FINANCE_READ,),
    "get_invoice_documents_by_period": (SCOPE_FINANCE_READ,),
    "get_invoices": (SCOPE_FINANCE_READ,),
    "get_medical_card_by_id": (SCOPE_MEDICAL_CARDS_READ,),
    "open_medical_card_image": (SCOPE_MEDICAL_CARDS_READ,),
    "get_medical_cards": (SCOPE_MEDICAL_CARDS_READ,),
    "get_medical_cards_by_date": (SCOPE_MEDICAL_CARDS_READ,),
    "get_laboratory_results": (SCOPE_MEDICAL_CARDS_READ,),
    "get_medical_cards_by_client_id": (SCOPE_MEDICAL_CARDS_READ, SCOPE_PETS_READ),
    "get_message_reports": (SCOPE_ANALYTICS_READ,),
    "get_party_account_by_id": (SCOPE_INVENTORY_READ,),
    "get_party_account_doc_by_id": (SCOPE_INVENTORY_READ,),
    "get_party_account_docs": (SCOPE_INVENTORY_READ,),
    "get_party_accounts": (SCOPE_INVENTORY_READ,),
    "get_payment_by_id": (SCOPE_FINANCE_READ,),
    "get_client_payment_applications": (SCOPE_FINANCE_READ,),
    "get_payments": (SCOPE_FINANCE_READ,),
    "get_revenue_summary": (SCOPE_FINANCE_READ,),
    "create_report_ai_job": (SCOPE_REPORT_AI_WRITE,),
    "rate_report_ai_job": (SCOPE_REPORT_AI_WRITE,),
    "confirm_report_ai_job_candidate": (SCOPE_REPORT_AI_WRITE,),
    "reject_report_ai_job_candidate": (SCOPE_REPORT_AI_WRITE,),
    "get_report_ai_job": (SCOPE_ANALYTICS_READ,),
    "get_report_ai_job_data": (SCOPE_ANALYTICS_READ,),
    "start_report_export": (SCOPE_REPORT_AI_WRITE,),
    "get_report_export_download": (SCOPE_ANALYTICS_READ,),
    "get_report_ai_job_export": (SCOPE_REPORT_AI_WRITE,),
    "get_pet_by_id": (SCOPE_PETS_READ,),
    "get_pet_discharge_history": (
        SCOPE_ADMISSIONS_READ, SCOPE_MEDICAL_CARDS_READ, SCOPE_PETS_READ,
    ),
    "find_pets_by_alias": (SCOPE_CLIENTS_READ, SCOPE_PETS_READ),
    "get_pet_profile": (SCOPE_MEDICAL_CARDS_READ, SCOPE_PETS_READ),
    "get_pet_type_by_id": (SCOPE_REFERENCE_READ,),
    "get_pet_types": (SCOPE_REFERENCE_READ,),
    "get_pets": (SCOPE_PETS_READ,),
    "get_properties": (SCOPE_REFERENCE_READ,),
    "get_role_by_id": (SCOPE_REFERENCE_READ,),
    "get_roles": (SCOPE_REFERENCE_READ,),
    "get_store_document_by_id": (SCOPE_INVENTORY_READ,),
    "get_store_documents": (SCOPE_INVENTORY_READ,),
    "get_street_by_id": (SCOPE_REFERENCE_READ,),
    "get_streets": (SCOPE_REFERENCE_READ,),
    "get_supplier_by_id": (SCOPE_INVENTORY_READ,),
    "get_suppliers": (SCOPE_INVENTORY_READ,),
    "get_task_by_id": (SCOPE_TASKS_READ,),
    "get_tasks": (SCOPE_TASKS_READ,),
    "get_timesheet_by_id": (SCOPE_ANALYTICS_READ,),
    "get_timesheet_types": (SCOPE_REFERENCE_READ,),
    "get_timesheets": (SCOPE_ANALYTICS_READ,),
    "get_unit_by_id": (SCOPE_REFERENCE_READ,),
    "get_units": (SCOPE_REFERENCE_READ,),
    "get_user_by_id": (SCOPE_USERS_READ,),
    "get_user_position_by_id": (SCOPE_REFERENCE_READ,),
    "get_user_positions": (SCOPE_REFERENCE_READ,),
    "get_users": (SCOPE_USERS_READ,),
    "get_vaccinations": (SCOPE_MEDICAL_CARDS_READ,),
    "list_diagnosis_catalog": (SCOPE_MEDICAL_CARDS_READ,),
    "rename_good_group": (SCOPE_INVENTORY_WRITE, SCOPE_INVENTORY_READ),
    "send_message_to_all": (SCOPE_MESSAGING_WRITE,),
    "send_message_to_roles": (SCOPE_MESSAGING_WRITE,),
    "send_message_to_users": (SCOPE_MESSAGING_WRITE,),
    "save_report_ai_job_as_report": (SCOPE_REPORT_AI_WRITE,),
    "search_invoice_goods": (SCOPE_INVENTORY_READ,),
    "calculate_good_combination_price": (SCOPE_INVENTORY_READ,),
    "update_admission": (SCOPE_ADMISSIONS_WRITE,),
    "update_timesheet": (SCOPE_SCHEDULE_WRITE,),
    "update_client": (SCOPE_CLIENTS_WRITE,),
    "update_good": (SCOPE_INVENTORY_WRITE,),
    "set_good_for_combination": (SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE),
    "update_good_sale_price": (SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE),
    "update_good_sale_markup": (SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE),
    "update_good_sale_price_range": (SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE),
    "set_good_sale_param_status": (SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE),
    "update_hospitalization": (SCOPE_MEDICAL_CARDS_WRITE,),
    "update_invoice": (SCOPE_FINANCE_WRITE,),
    "update_medical_card": (SCOPE_MEDICAL_CARDS_WRITE,),
    "update_pet": (SCOPE_PETS_WRITE,),
    "change_pet_status": (SCOPE_PETS_WRITE,),
    "update_supplier": (SCOPE_INVENTORY_WRITE,),
    "update_user": (SCOPE_USERS_WRITE,),
}

BASELINE_ALLOWED_TOOLS = frozenset({"get_report_ai_prompt_helper", "get_my_feedback", "report_problem", "whoami"})


def normalize_token_preset(preset: str | None) -> str:
    """Return validated token preset, defaulting to full access."""
    value = (preset or PRESET_FULL_ACCESS).strip()
    if value not in TOKEN_PRESET_CHOICES:
        raise ValueError("Unknown token access preset.")
    return value


def get_token_preset_scopes(preset: str | None) -> tuple[str, ...]:
    """Return stable scope bundle for a validated token preset."""
    normalized = normalize_token_preset(preset)
    return TOKEN_PRESET_SCOPES[normalized]


def get_token_preset_label(preset: str | None) -> str:
    """Return user-facing label for a validated token preset."""
    normalized = normalize_token_preset(preset)
    return TOKEN_PRESET_LABELS[normalized]


def _presets_narrowest_first() -> tuple[str, ...]:
    """Presets ordered by how much they grant, full access last.

    Stage 273: this order is read by an agent that just got refused, and it
    decides what that agent asks its owner for. With full access first, the
    widest key was always the first answer offered.
    """
    return tuple(
        sorted(
            TOKEN_PRESET_CHOICES,
            key=lambda preset: (
                preset == PRESET_FULL_ACCESS,
                len(TOKEN_PRESET_SCOPES[preset]),
                TOKEN_PRESET_CHOICES.index(preset),
            ),
        )
    )


def tools_for_preset(preset: str | None) -> tuple[str, ...]:
    """Tools this preset gives, computed from its rights.

    Stage 272: the registry used to carry a second, hand-written answer to this
    question, and the two drifted by tens of tools. The rule below is the one
    `_ensure_tool_scopes_allowed` applies, repeated deliberately in full — a
    plain subset test would also let through a tool whose rights were never
    filled in, and that tool would be advertised everywhere and refused
    everywhere.
    """
    granted = set(get_token_preset_scopes(preset))
    names = []
    for tool_name, required_scopes in TOOL_REQUIRED_SCOPES.items():
        if tool_name in BASELINE_ALLOWED_TOOLS:
            names.append(tool_name)
            continue
        if required_scopes and set(required_scopes).issubset(granted):
            names.append(tool_name)
    return tuple(sorted(names))


def get_presets_allowing_tool(tool_name: str) -> tuple[str, ...]:
    """Labels of every preset that gives this tool."""
    return tuple(
        TOKEN_PRESET_LABELS[preset]
        for preset in _presets_narrowest_first()
        if tool_name in tools_for_preset(preset)
    )


SCOPE_DENIED_ERROR_CODE = "scope_denied"


def get_presets_granting_scope(scope: str) -> tuple[str, ...]:
    """User-facing labels of the access presets that include one scope.

    Stage 264: lives here rather than in the client because the shape of a
    preset is this registry's business — the caller only needs the words the
    account page shows, so that a denial can name what to ask for.
    """
    return tuple(
        TOKEN_PRESET_LABELS[preset]
        for preset in _presets_narrowest_first()
        if scope in TOKEN_PRESET_SCOPES[preset]
    )


def infer_token_preset(scopes: tuple[str, ...] | list[str]) -> str | None:
    """Infer preset from an exact current or pre-Task scope bundle match."""
    normalized = tuple(sorted(scopes))
    for preset, preset_scopes in TOKEN_PRESET_SCOPES.items():
        if normalized == preset_scopes:
            return preset
    if normalized and not set(normalized).intersection(TASK_SCOPES):
        for preset, preset_scopes in TOKEN_PRESET_SCOPES.items():
            previous_scopes = tuple(scope for scope in preset_scopes if scope not in TASK_SCOPES)
            if normalized == previous_scopes:
                return preset
    return None
