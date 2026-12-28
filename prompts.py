"""MCP Prompts for Vetmanager — ready-made templates for typical clinic workflows."""

from datetime import date as _date, timedelta
from pathlib import Path

from fastmcp import FastMCP
from fastmcp.prompts import Message
from placeholder_resolution_guidance import AGENT_RESOLUTION_GUIDANCE
from tool_access_registry import get_presets_granting_scope

PROMPT_SCOPE_GUIDANCE = (
    "If a tool is denied because of token scopes, use a service token or access "
    "preset that includes the scopes listed in the denial message. "
)


def _bearer_runtime_prefix() -> str:
    return (
        "Credentials are already available from the MCP Bearer token. "
        "Do not ask for a clinic domain or API key and do not pass them as tool arguments. "
        + PROMPT_SCOPE_GUIDANCE + AGENT_RESOLUTION_GUIDANCE + " "
    )


def _report_ai_prompt_helper_path() -> Path:
    return (
        Path(__file__).resolve().parent
        / "artifacts"
        / "report-ai-prompt-helper-short-mcp-2026-06-15.md"
    )


def get_report_ai_prompt_helper_text() -> str:
    """Return the rendered Report AI helper shared by prompt and tool."""
    guide = _report_ai_prompt_helper_path().read_text(encoding="utf-8")
    return guide + "\n\n## Приложение: доступ и плейсхолдеры\n\n" + _bearer_runtime_prefix()


def register_prompts(mcp: FastMCP) -> None:

    @mcp.prompt
    def report_ai_prompt_helper() -> list[Message]:
        """Return the short Report AI helper for building safe report intents."""
        return [Message(get_report_ai_prompt_helper_text())]

    @mcp.prompt
    def welcome_first_session() -> list[Message]:
        """Guide a clinic's first read and one approved Report AI report."""
        report_presets = ", ".join(get_presets_granting_scope("report_ai.write"))
        return [Message(
            _bearer_runtime_prefix()
            + "Welcome the person and use this first-session route as a guide, not a 15-minute guarantee. "
            + "0. Check the available tools/list catalogue first; it is filtered by this token's rights. "
            + "Use the full report route only when the catalogue contains create_report_ai_job, "
            + "get_report_ai_job, save_report_ai_job_as_report, and get_report_ai_job_data. "
            + "If a candidate is offered, confirm_report_ai_job_candidate must also be available before confirming it. "
            + "If any required tool is missing, use the read route below immediately; never try create_report_ai_job to test access. "
            + "If tools/list is empty, fails, or cannot be trusted, do not infer access or start a report. "
            + "If a later call returns scope denial despite a visible tool, stop and relay the denial's access guidance without retrying. "
            + "Do not work around access rights. "
            + "Even if the report chain is visible, if get_clinics or get_timesheets is missing, use the read route and do not start Report AI. "
            + "Read route: choose a safe read tool actually present in tools/list for the person's question and call it. "
            + "Prefer get_clinics plus get_timesheets if both are present: ask for the branch and date, "
            + "then follow steps 1 and 2, including the clinic_id row check and pagination, and stop after the human check. "
            + "If the pair is unavailable, choose another visible safe read tool, make one real data read, "
            + "and explain what that result can and cannot establish. Never substitute a write tool or invent an API path. "
            + "Show only returned data and check with the person whether it matches their expectation. "
            + "If the read is denied or empty, no safe read tool is available, or the person cannot confirm the context, "
            + "stop honestly without claiming real clinic data was shown. Recognition examples do not establish clinical facts. "
            + "For a report, ask the account owner for a suitable token with report_ai.write. "
            + "Access presets granting report_ai.write, narrowest first (from the access registry): "
            + report_presets + ". Never ask the person to paste a token into chat or promise a report already exists. "
            + "If create_report_ai_job is visible but another chain tool is missing, name that missing tool, "
            + "not a presumed lack of report_ai.write. Stop before create_report_ai_job on the read route. "
            + "Full report route (only after the catalogue check and a successful human-checked read): "
            + "1. Call get_clinics to find available branches. If there are several, ask the person to choose their branch. "
            + "If the branch is unknown or access is denied, do not present a mixed schedule as their clinic's. "
            + "For today's date (YYYY-MM-DD), call get_timesheets(date=today, limit=100, "
            + "filter=[{'property':'clinic_id','operator':'=','value':selected_clinic_id}]). "
            + "Check clinic_id on each returned row against selected_clinic_id; account for pagination and partial results. "
            + "A shift is a schedule entry, not proof of actual attendance. Do not invent rows when empty. "
            + "2. Show the permitted schedule for the selected clinic and ask the person whether it matches their expectation. "
            + "Clarify discrepancies or stop if the read is denied or the person declines. "
            + "3. Offer one useful first report for the person's chosen question, with its purpose and period. "
            + "Ask explicit consent before calling create_report_ai_job(intent_text=..., wait_seconds=0..30) once. "
            + "If report_ai.write or suitable data is unavailable, explain the obstacle; do not bypass it. "
            + "4. For the same job_id, call get_report_ai_job(job_id, wait_seconds=0..30) with bounded waits "
            + "and follow job.next_action. At stop_access_denied, explain the access limitation and stop without rating. Never automatically repeat the create POST, including after mcp_wait_diagnostics. "
            + "If waiting takes too long, give the job_id for later continuation without claiming success. "
            + "If an existing report is offered, let the person choose; never confirm it silently. "
            + "After approval, use its candidate report_id with confirm_report_ai_job_candidate(job_id, report_id) "
            + "and verify existing_report_matched before reading rows. "
            + "5. Check readiness and preview with the person. preview_summary and preview_example_row check structure; "
            + "they are not live clinic data and cannot answer the person's question. Check column meaning. "
            + "At ready_to_save call get_report_ai_job_data(job_id). Even with limited=false, "
            + "is_preview=true means preliminary clinic rows. Verify their meaning, filters and period "
            + "against the person's request. Pass user_intent='save' for an explicit request to save, "
            + "or user_intent='analysis' to answer from the data. "
            + "For empty rows, follow mcp_empty_preview_guidance when present and verify source records by direct read. "
            + "If preliminary reading is refused, check the same job status and stop without "
            + "automatically saving, recreating the job, or seeking broader access. "
            + "Show the preliminary result and its limits. For an analytical question, finish with that answer. "
            + "Follow the continuation for an explicit request to save. If it says access_required, "
            + "explain the missing permission and stop. If it says confirm_save, "
            + "Ask explicit consent to save this specific report once. With consent and report_ai.write, call "
            + "save_report_ai_job_as_report(job_id, title) with a meaningful title naming its purpose and period. "
            + "If consent is absent or declined, finish with the available result. "
            + "6. After successful save or human-approved confirmation of an existing report, "
            + "call get_report_ai_job_data(job_id) and show only a permitted summary "
            + "of real rows plus the saved report link or ID if present in the safe response. "
            + "Only one confirmed saved and checked report counts as this session's success. "
            + "If the person chose an existing report, explain that no new report was saved. "
            + "At every stop, error, refusal, or unverified preview, state the real status and next step."
        )]

    @mcp.prompt
    def daily_schedule(date: str, doctor_id: int = 0) -> list[Message]:
        """Show the admission schedule for a given day.

        Args:
            date: Date in YYYY-MM-DD format.
            doctor_id: Vet doctor ID to focus on (0 = all doctors).
        """
        doctor_note = (
            f"After fetching admissions, focus on doctor ID {doctor_id}. "
            if doctor_id
            else ""
        )
        return [Message(
            _bearer_runtime_prefix()
            + f"Show the clinic admission schedule for {date}. "
            + "Call get_admissions(date=date, limit=100). "
            + doctor_note
            + "Format the result as a readable timetable grouped by doctor."
        )]

    @mcp.prompt
    def find_client(query: str) -> list[Message]:
        """Find a client by name, phone number or partial match.

        Args:
            query: Search query for the client.
        """
        search = (
            "If query has fewer than 4 digits, ask for at least 4 digits before calling the tool. "
            "Call get_clients(phone=query, limit=20). "
            if query.isascii() and query.isdigit()
            else "Call get_clients(name=query, limit=20). "
        )
        return [Message(
            _bearer_runtime_prefix()
            + f"Find the clinic client matching '{query}'. "
            + "For a query made only of digits use phone search; otherwise use name search. "
            + search
            + "Display full name, phone, email and client ID."
        )]

    @mcp.prompt
    def client_balance(client_id: int) -> list[Message]:
        """Show the financial balance for a client.

        Args:
            client_id: ID of the client.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"Show the financial summary for client ID {client_id}. "
            + "1. Call get_clients(status='', filter=[{'property':'id','operator':'=','value':client_id}]). "
            + "Use the returned client's balance field as the server balance. "
            + "If no client is returned, report that the balance is unavailable; do not invent it. "
            + "2. Call get_invoices(client_id=client_id, limit=100, sort=[{'property':'create_date','direction':'DESC'}]). "
            + "3. Call get_client_payment_applications(client_id=client_id, limit=100, sort=[{'property':'create_date','direction':'DESC'}]). "
            + "Show the server balance and label invoices and payment applications as the last 100 at most in each list. "
            + "These are details only; do not derive a total debt from them or claim the lists are complete."
        )]

    @mcp.prompt
    def book_appointment(
        client_name: str,
        pet_name: str,
        doctor_id: int,
        clinic_id: int,
        date: str,
    ) -> list[Message]:
        """Book a new admission appointment for a pet.

        Args:
            client_name: Client name to look up.
            pet_name: Pet name or alias.
            doctor_id: ID of the veterinarian.
            clinic_id: ID of the clinic branch.
            date: Appointment date/time in ISO 8601 format.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"Book an appointment for client '{client_name}', pet '{pet_name}', "
            + f"doctor ID {doctor_id}, clinic ID {clinic_id}, date {date}. "
            + "1. Call get_clients(name=client_name, limit=20). "
            + "2. From the chosen client, call get_pets(client_id=client_id, limit=100) and find the pet by alias/name. "
            + "3. Call create_admission(pet_id=pet_id, client_id=client_id, doctor_id=doctor_id, clinic_id=clinic_id, date=date). "
            + "Confirm the created admission ID."
        )]

    @mcp.prompt
    def doctor_workload(doctor_id: int, date_from: str, date_to: str) -> list[Message]:
        """Analyse a doctor's workload over a date range.

        Args:
            doctor_id: ID of the veterinarian.
            date_from: Start date in YYYY-MM-DD format.
            date_to: End date in YYYY-MM-DD format.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"Analyse the workload for doctor ID {doctor_id} from {date_from} to {date_to}. "
            + "Fetch admissions for the date range using get_admissions and pagination as needed. "
            + "Filter the returned records by doctor ID and count visits by day. "
            + "Return totals and the busiest days."
        )]

    @mcp.prompt
    def unconfirmed_appointments(date: str, days_ahead: int = 2) -> list[Message]:
        """List unconfirmed admissions for the next N days (default 2).

        Args:
            date: Start date in YYYY-MM-DD format.
            days_ahead: How many days to look ahead (default 2).
        """
        try:
            start = _date.fromisoformat(date)
            end_date = (start + timedelta(days=max(0, days_ahead))).isoformat()
            start_iso = start.isoformat()
        except (ValueError, TypeError):
            start_iso = date
            end_date = date
        return [Message(
            _bearer_runtime_prefix()
            + f"List unconfirmed appointments starting from {start_iso} for the next {days_ahead} days. "
            + f"Call get_admissions(date_from='{start_iso}', date_to='{end_date}', status='not_confirmed', limit=100). "
            + "Show client name, pet name, time, and doctor."
        )]

    @mcp.prompt
    def pet_history(pet_id: int, limit: int = 10) -> list[Message]:
        """Show the medical history of a pet.

        Args:
            pet_id: ID of the pet.
            limit: Number of most recent records to show.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"Show the medical history for pet ID {pet_id}, last {limit} records. "
            + "Call get_medical_cards(pet_id=pet_id, limit=limit, "
            + "sort=[{'property':'id','direction':'DESC'}]). "
            + "Format each record with date, doctor, description, diagnosis, and treatment."
        )]

    @mcp.prompt
    def last_vaccinations(pet_id: int) -> list[Message]:
        """Show vaccination history and status for a pet.

        Args:
            pet_id: ID of the pet.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"Show vaccination history for pet ID {pet_id}. "
            + "Call get_vaccinations(pet_id=pet_id). "
            + "List vaccine name, date administered, and next due date."
        )]

    @mcp.prompt
    def add_medical_note(
        pet_id: int,
        doctor_id: int,
        clinic_id: int,
        note: str,
        diagnosis: str = "",
    ) -> list[Message]:
        """Add a new medical record note to a pet's card.

        Args:
            pet_id: ID of the pet.
            doctor_id: ID of the veterinarian writing the note.
            clinic_id: Required ID of the clinic branch; choose it before rendering this prompt.
            note: Clinical description or observation text.
            diagnosis: Optional free-text diagnosis note.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"Add a medical note for pet ID {pet_id} by doctor ID {doctor_id} at clinic ID {clinic_id}. "
            + f"Description: '{note}'. Diagnosis: '{diagnosis}'. "
            + "Set today to the clinic-local date in YYYY-MM-DD format; if that date is unknown, ask before creating the card. "
            + "Call create_medical_card(patient_id=pet_id, doctor_id=doctor_id, clinic_id=clinic_id, "
            + "date_create=today, description=note). "
            + "Read the created card ID from the actual successful response; do not assume a response key. "
            + "If the create result is uncertain or has no card ID, stop and report that uncertainty; never repeat create automatically. "
            + "If diagnosis is nonempty, only after successful creation call "
            + "update_medical_card(card_id=created_card_id, diagnosis_text=diagnosis). "
            + "If that update fails or is uncertain, report the created card ID and partial result. "
            + "Read get_medical_card_by_id(created_card_id) to check the stored diagnos_text field before retrying only update; never repeat create. "
            + "Confirm the card ID and diagnosis text only after the relevant writes succeed."
        )]

    @mcp.prompt
    def current_inpatients() -> list[Message]:
        """List all currently hospitalised patients in the clinic."""
        return [Message(
            _bearer_runtime_prefix()
            + "List all current inpatients. "
            + "Call get_hospitalizations(limit=100). "
            + "Keep records where discharge/dateOut is empty or the patient is still admitted. "
            + "Show pet name, owner, doctor, ward/block, and admission date."
        )]

    @mcp.prompt
    def pet_invoices(pet_id: int) -> list[Message]:
        """Show recent invoices associated with a pet.

        Args:
            pet_id: ID of the pet.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"Build the invoice history for pet ID {pet_id}. "
            + "1. Call get_pet_by_id(pet_id) to determine the owning client_id. "
            + "2. Call get_invoices(client_id=client_id, limit=100, "
            + "sort=[{'property':'create_date','direction':'DESC'}]). "
            + "3. Keep only invoices related to the target pet when the response includes pet linkage. "
            + "4. For each invoice, call get_invoice_documents(invoice_id=invoice_id, limit=100). "
            + "Show date, total amount, payment status, and line items."
        )]

    @mcp.prompt
    def pet_full_profile(pet_id: int) -> list[Message]:
        """Get the complete profile of a pet.

        Args:
            pet_id: ID of the pet.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"Build a full profile for pet ID {pet_id}. "
            + "Prefer get_pet_profile(pet_id) as the primary aggregated tool. "
            + "It returns pet details, owner context when permitted, recent medical cards, "
            + "vaccination status, and recent invoices with line items when permitted. "
            + "Summarise pet details, owner, vaccination status, recent medical history, "
            + "and recent invoices; mention partial section_errors if some sections are unavailable."
        )]

    @mcp.prompt
    def daily_revenue(date: str) -> list[Message]:
        """Show clinic revenue for a specific day.

        Args:
            date: Date in YYYY-MM-DD format.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"Calculate the clinic revenue for {date}. "
            + 'Call get_revenue_summary(date_from=date, date_to=date, mode="invoiced"). '
            + "Clinic revenue is invoice.amount over invoices with status='exec' — that is "
            + "the invoiced mode. Use mode=\"received\" only if the user asked about the "
            + "cash register or money actually received, and say which one you answered. "
            + "If the result has truncated=true, state that the total is partial and ask to narrow the range. "
            + "Summarise the total and any breakdown available in the data."
        )]

    @mcp.prompt
    def unpaid_invoices(limit: int = 50) -> list[Message]:
        """Inspect recent invoices for unpaid or partially paid amounts.

        Args:
            limit: Max number of recent invoices to inspect; older debts may be omitted.
        """
        return [Message(
            _bearer_runtime_prefix()
            + "Inspect invoices for unpaid or partially paid amounts. "
            + f"Call get_invoices(limit={limit}, sort=[{{'property':'create_date','direction':'DESC'}}]) without a payment_status filter. "
            + "For each returned invoice, parse amount and paid_amount as decimal numbers. "
            + "Include it only when paid_amount < amount; amount due = amount - paid_amount. "
            + "This includes completely unpaid and partially paid invoices, but excludes zero-amount invoices with no debt. "
            + "If either amount is missing, null, invalid or non-finite, skip that row and report how many rows could not be checked; never assume zero. "
            + "The limit is the number of invoices inspected, not the number of debtors. "
            + "Use data.totalCount to check completeness. If totalCount is missing or invalid, "
            + "exceeds the number of rows fetched, or any row could not be checked, clearly label the result partial. "
            + "Offer to inspect more pages with offset and the same sort, or ask the user to narrow the date range; do not claim a complete list from a truncated page. "
            + "Pagination can repeat or miss rows when new invoices arrive or create_date ties, so do not promise a stable snapshot. "
            + "Show client name, pet name, invoice date, total amount, paid amount, and amount due for each debtor."
        )]

    @mcp.prompt
    def popular_services(date_from: str, date_to: str, top_n: int = 10) -> list[Message]:
        """Show top goods/services by count and revenue over a date range.

        Args:
            date_from: Start date in YYYY-MM-DD format.
            date_to: End date in YYYY-MM-DD format.
            top_n: Number of top positions to show.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"Show the top {top_n} services and goods from {date_from} to {date_to}. "
            + "Paginate get_invoices(invoice_date_from=date_from, invoice_date_to=date_to, status='exec', "
            + "limit=100, offset=offset) until all returned totalCount rows are fetched or no more rows return. "
            + "For each invoice, paginate get_invoice_documents(invoice_id=invoice_id, limit=100, offset=offset) "
            + "until all returned totalCount rows are fetched or no more rows return. "
            + "Group by good_id, count occurrences, sum invoiced revenue, and return a ranked table."
        )]

    @mcp.prompt
    def search_good(query: str) -> list[Message]:
        """Search for a good or service in the clinic catalog.

        Args:
            query: Name or partial name of the good/service.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"Search for goods or services matching '{query}'. "
            + "Call get_goods(title=query, limit=20). "
            + "Show good ID, name, group, price, and unit when available."
        )]

    @mcp.prompt
    def low_stock(clinic_id: int, threshold: int = 5) -> list[Message]:
        """List goods with stock quantity below a threshold.

        There is no all-goods low-stock endpoint in VM REST API. The batch
        tool reads at most 20 known goods per call; narrow the catalog first.

        Args:
            threshold: Quantity below which stock is considered low.
            clinic_id: Required clinic branch ID, chosen explicitly.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"Find goods with stock quantity below {threshold} for clinic {clinic_id}. "
            + "Ask for the intended clinic if its ID is unknown; never assume clinic 1. "
            + "Narrow a large catalog by group or category first. "
            + "Use get_goods(limit=100, offset=...) to identify candidate goods; "
            + "advance offset by the number of returned rows until totalCount "
            + "is reached, or state that the "
            + "answer covers only the checked subset. Exclude services "
            + "where is_warehouse_account is 0 or false. Then call "
            + f"get_goods_stock_balances(good_ids=[...], clinic_id={clinic_id}) "
            + "in batches of at most 20 IDs. "
            + "Catalog rows may be cached for up to 15 minutes; describe this "
            + "as a scan of the checked catalog snapshot, not a guaranteed "
            + "complete list of all current goods. Return only checked goods "
            + "whose quantity is below the threshold."
        )]

    @mcp.prompt
    def new_clients(since_date: str) -> list[Message]:
        """List clients registered since a given date.

        Args:
            since_date: Start date in YYYY-MM-DD format.
        """
        return [Message(
            _bearer_runtime_prefix()
            + f"List clients registered since {since_date}. "
            + "Call get_clients(limit=100, sort=[{'property':'id','direction':'DESC'}]) "
            + "and keep records whose registration/create date is on or after the requested date. "
            + "Show client name, phone, email, registration date, and number of pets when available."
        )]

    @mcp.prompt
    def client_no_visit(days_without_visit: int = 365) -> list[Message]:
        """List clients who have not visited the clinic for a specified number of days.

        Args:
            days_without_visit: Number of days without a visit.
        """
        months_min = max(1, (days_without_visit + 29) // 30)
        return [Message(
            _bearer_runtime_prefix()
            + f"Find clients who have not visited in {days_without_visit}+ days. "
            + f"Call get_inactive_clients(months_min={months_min}, months_max=9999, limit=100). "
            + "Show client name, phone, last visit date, and pets."
        )]
