from datetime import date as _date, datetime as _datetime, timedelta as _td

from fastmcp import FastMCP

from exceptions import ToolInputError, reportable_error
from depersonalization import build_addressed_placeholder
from filters import OptionalFilterList
from filters import FILTER_FIELDS_BY_ENTITY, eq as _filter_eq, gte as _filter_gte, in_ as _filter_in, lt as _filter_lt
from resources.admission_status import ACTIVE_ADMISSION_STATUSES  # noqa: F401
from tools.crud_helpers import (
    crud_list, crud_get_by_id, crud_create, crud_update, total_order_sort,
    unwrap_single_record,
)
from validators import (
    LimitParam,
    VETMANAGER_MAX_OFFSET,
    is_relative_date_param,
    parse_date_param,
    validate_list_params,
)
from vm_datetime import next_day_start, normalize_vm_datetime
from clinic_timezone import clinic_local_today


_VALID_ADMISSION_STATUSES = {
    "save",
    "directed",
    "accepted",
    "deleted",
    "delayed",
    "not_approved",
    "in_treatment",
    "not_confirmed",
}


def _admission_exclusive_day_end(day: str, parameter: str) -> str:
    try:
        return next_day_start(day)
    except OverflowError:
        raise ToolInputError(f"{parameter} must be on or before 9999-12-30") from None


def _unwrap_admission_list_response(resp: dict | list | None) -> tuple[list[dict], int]:
    """Normalize `/rest/api/admission` list response into `(rows, totalCount)`.

    The upcoming visits tool accepts the legacy list without a count.
    The API can return either `{"data": {"admission": [...], "totalCount": N}}` or
    `{"data": [...]}` depending on query shape, plus the `admissions`
    plural key on some endpoints.
    """
    data = resp.get("data", {}) if isinstance(resp, dict) else {}
    if isinstance(data, list):
        return data, len(data)
    if isinstance(data, dict):
        rows = data.get("admission") or data.get("admissions") or []
        return rows, int(data.get("totalCount", len(rows)))
    return [], 0



def register(mcp: FastMCP) -> None:

    @mcp.tool
    async def get_admissions(
        limit: LimitParam = 20,
        offset: int = 0,
        date: str = "",
        date_from: str = "",
        date_to: str = "",
        doctor_id: int = 0,
        pet_id: int = 0,
        client_id: int = 0,
        status: str = "",
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List clinic admissions (appointments/visits).

        For a date range use date_from/date_to (preferred). For a single day
        use either date="YYYY-MM-DD" or date_from=date_to="YYYY-MM-DD". Do not
        combine `date` with `date_from`/`date_to` — it is rejected.

        Args:
            limit: Max records to return (1–100, default 20).
            offset: Pagination offset (0–10000).
            date: Filter by a single day. Accepts YYYY-MM-DD or relative
                forms: today, yesterday, tomorrow, +Nd/-Nd, +Nw/-Nw, +Nm/-Nm.
                Back-compat alias for date_from=date_to=<date>.
            date_from: Start of admission_date range (inclusive). Same
                accepted formats as `date`.
            date_to: End of admission_date range (inclusive). Same
                accepted formats as `date`.
            doctor_id: Filter by the responsible doctor's ID.
            pet_id: Filter by the pet's ID.
            client_id: Filter by owner/client ID.
            status: Filter by admission status. Known enum values:
                save, directed, accepted, deleted, delayed, not_approved,
                in_treatment, not_confirmed.
            sort: Sort specification, e.g. [{"property": "admission_date",
                "direction": "ASC"}]. Adds id ASC unless id is already present.
                With named date filters the default is admission_date ASC,
                then id ASC. Otherwise the default is id ASC.
            filter/sort: Additional raw clauses; allowed properties for both are admission_date, admission_length, client_id, clinic_id, confirmation, create_date, creator_id, description, direct_direction, escorter_id, id, invoices_sum, is_auto_create, patient_id, reception_write_channel, status, type_id, user_id.
                Allowed properties: admission_date, admission_length, client_id,
                clinic_id, confirmation, create_date, creator_id, description,
                direct_direction, escorter_id, id, invoices_sum, is_auto_create,
                patient_id, reception_write_channel, status, type_id, user_id.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        if date and (date_from or date_to):
            raise ToolInputError(
                "use either `date` or `date_from`/`date_to`, not both"
            )

        clinic_today = await clinic_local_today(None, relative=is_relative_date_param(date_from) or is_relative_date_param(date_to))
        effective_from = parse_date_param(date_from or date, today=clinic_today)
        effective_to = parse_date_param(date_to or date, today=clinic_today)

        combined_filters: list = list(filter or [])
        if effective_from:
            combined_filters.append(
                _filter_gte("admission_date", f"{effective_from} 00:00:00")
            )
        if effective_to:
            upper_bound = _admission_exclusive_day_end(effective_to, "date" if date else "date_to")
            combined_filters.append(_filter_lt("admission_date", upper_bound))
        if doctor_id:
            combined_filters.append(_filter_eq("user_id", doctor_id))
        if pet_id:
            combined_filters.append(_filter_eq("patient_id", pet_id))
        if client_id:
            combined_filters.append(_filter_eq("client_id", client_id))
        if status:
            combined_filters.append(_filter_eq("status", status))

        if sort is None and (effective_from or effective_to):
            sort = [{"property": "admission_date", "direction": "ASC"}]

        return await crud_list(
            "/rest/api/admission", limit=limit, offset=offset,
            sort=total_order_sort(sort, FILTER_FIELDS_BY_ENTITY["admission"]),
            filters=combined_filters or None,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["admission"],
        )

    @mcp.tool
    async def get_admissions_daily_summary(
        date: str = "today", clinic_id: int = 0,
    ) -> dict:
        """Count admissions and statuses for one day without returning records.

        Reads at most 500 admissions. `complete` means the observed end of
        pagination was reached. Otherwise `truncated` is true and `limitations`
        includes `page_limit`. Counts cover the records read (`processed_count`).
        `no_consistent_snapshot` in `limitations` means the counts combine
        separate page responses and may reflect changes during pagination,
        even when `complete` is true. Relative dates use the selected clinic's
        timezone when clinic_id is positive, otherwise the process-local date.
        No client, pet, or free-text data is returned.

        Domain synonyms: сводка приёмов за день, сколько приёмов сегодня,
        приёмы по статусам, daily brief, daily admissions summary.

        Args:
            date: YYYY-MM-DD or relative day such as today or yesterday.
            clinic_id: Optional clinic branch; also selects its timezone.
        """
        if clinic_id < 0:
            raise ToolInputError("clinic_id must be non-negative")
        resolved = parse_date_param(
            date, today=await clinic_local_today(
                clinic_id, relative=is_relative_date_param(date)
            ),
        )
        if not resolved:
            raise ToolInputError("date is required")
        filters = [
            _filter_gte("admission_date", f"{resolved} 00:00:00"),
            _filter_lt("admission_date", _admission_exclusive_day_end(resolved, "date")),
        ]
        if clinic_id:
            filters.append(_filter_eq("clinic_id", clinic_id))
        counts: dict[str, int] = {}
        seen_ids: set[int] = set()
        known_total: int | None = None
        page_shape: tuple[type, str] | None = None
        processed = 0
        complete = False
        previous_page_has_more = False
        for page in range(5):
            response = await crud_list(
                "/rest/api/admission", limit=100, offset=page * 100,
                sort=[{"property": "admission_date", "direction": "ASC"},
                      {"property": "id", "direction": "ASC"}],
                filters=filters,
                allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["admission"],
            )
            if not isinstance(response, dict) or response.get("success") is not True:
                raise reportable_error("Daily summary received an invalid response.")
            data = response.get("data")
            if isinstance(data, list):
                rows, total = data, None
            elif isinstance(data, dict) and isinstance(data.get("admission"), list):
                rows, total = data["admission"], data.get("totalCount")
            else:
                raise reportable_error("Daily summary received an invalid list shape.")
            total_state = (
                "absent" if not isinstance(data, dict) or "totalCount" not in data
                else "null" if total is None else "value"
            )
            shape = (type(data), total_state)
            if page_shape is not None and shape != page_shape:
                raise reportable_error("Daily summary page shape changed during pagination.")
            page_shape = shape
            if len(rows) > 100:
                raise reportable_error("Daily summary received an oversized page.")
            more_flag = response.get("has_more") is True or response.get("truncated") is True
            if isinstance(data, dict):
                more_flag = more_flag or data.get("has_more") is True or data.get("truncated") is True
            if total is not None:
                if isinstance(total, bool) or not (
                    isinstance(total, int) or isinstance(total, str) and total.isdecimal()
                ) or int(total) < 0:
                    raise reportable_error("Daily summary received an invalid total.")
                total = int(total)
                if known_total is not None and known_total != total:
                    raise reportable_error("Daily summary total changed during pagination.")
                known_total = total
            if not rows and (
                previous_page_has_more or (known_total is not None and processed < known_total)
            ):
                raise reportable_error("Daily summary pagination stalled.")
            for row in rows:
                if not isinstance(row, dict):
                    raise reportable_error("Daily summary received an invalid record.")
                record_id = row.get("id")
                if isinstance(record_id, bool) or not (
                    isinstance(record_id, int) and record_id > 0
                    or isinstance(record_id, str) and record_id.isdecimal() and int(record_id) > 0
                ):
                    raise reportable_error("Daily summary received an invalid record id.")
                record_id = int(record_id)
                if record_id in seen_ids:
                    raise reportable_error("Daily summary repeated a record.")
                seen_ids.add(record_id)
                status = row.get("status")
                bucket = status if isinstance(status, str) and status in _VALID_ADMISSION_STATUSES else "other"
                counts[bucket] = counts.get(bucket, 0) + 1
            processed += len(rows)
            if known_total is not None and processed > known_total:
                raise reportable_error("Daily summary total is inconsistent.")
            if len(rows) < 100 and known_total is not None and processed != known_total:
                raise reportable_error("Daily summary ended before its total.")
            if more_flag and (len(rows) < 100 or known_total == processed):
                raise reportable_error("Daily summary completeness flags conflict.")
            if known_total == processed or len(rows) < 100:
                complete = True
                break
            previous_page_has_more = more_flag
        limitations = []
        if not complete:
            limitations.append("page_limit")
        if page > 0:
            limitations.append("no_consistent_snapshot")
        return {
            "success": True, "date": resolved, "processed_count": processed,
            "total_count": known_total, "status_counts": counts,
            "truncated": not complete, "complete": complete, "limitations": limitations,
        }

    def _validate_admission_status(status: str) -> None:
        if status and status not in _VALID_ADMISSION_STATUSES:
            allowed = ", ".join(sorted(_VALID_ADMISSION_STATUSES))
            raise ToolInputError(
                f"invalid admission status: {status!r}. Expected one of: {allowed}"
            )

    @mcp.tool
    async def get_admission_by_id(
        admission_id: int,
    ) -> dict:
        """Get an admission (visit/appointment) by its unique ID.

        Args:
            admission_id: Unique numeric ID of the admission.
        """
        return await crud_get_by_id("/rest/api/admission", admission_id)

    @mcp.tool
    async def get_client_upcoming_visits(
        client_id: int,
        pet_id: int = 0,
        date_from: str = "today",
        days: int = 90,
        limit: LimitParam = 20,
    ) -> dict:
        """List upcoming visits (appointments) for a client or a specific pet.

        Domain synonyms: будущие визиты, предстоящие приёмы, следующий визит,
        upcoming appointments, next visit.

        Returns active admissions (excluding deleted/not_approved) sorted
        by date ascending within the window [date_from, date_from + days].

        Args:
            client_id: Required. The client whose visits to list.
            pet_id: Optional. If > 0, limit to admissions for this pet only.
            date_from: Window start (YYYY-MM-DD or relative: today, +1w,
                -7d, ...). Default: today.
            days: Window length in days from date_from (default 90).
            limit: Max records to return (1–100, default 20).
        """
        if client_id <= 0:
            raise ToolInputError("client_id is required")
        if days <= 0 or days > 366:
            raise ToolInputError("days must be between 1 and 366")

        resolved_from = parse_date_param(
            date_from,
            today=await clinic_local_today(None, relative=is_relative_date_param(date_from)),
        )
        if not resolved_from:
            raise ToolInputError("date_from is required")

        start_d = _date.fromisoformat(resolved_from)
        end_d = start_d + _td(days=days)

        filters: list = [
            _filter_eq("client_id", client_id),
            _filter_gte("admission_date", f"{start_d.isoformat()} 00:00:00"),
            _filter_lt("admission_date", f"{end_d.isoformat()} 00:00:00"),
            _filter_in("status", list(ACTIVE_ADMISSION_STATUSES)),
        ]
        if pet_id > 0:
            filters.append(_filter_eq("patient_id", pet_id))

        resp = await crud_list(
            "/rest/api/admission",
            limit=limit,
            offset=0,
            sort=[{"property": "admission_date", "direction": "ASC"}],
            filters=filters,
        )
        rows, total = _unwrap_admission_list_response(resp)
        return {
            "success": True,
            "data": {"admission": rows, "totalCount": total},
        }

    @mcp.tool
    async def get_daily_schedule(
        date: str = "today",
        doctor_id: int = 0,
        clinic_id: int = 0,
        limit: LimitParam = 100,
        offset: int = 0,
    ) -> dict:
        """List active appointments scheduled for a given day.

        Domain synonyms: расписание на день, приёмы сегодня, график на завтра,
        daily schedule, appointments today.

        Returns active admissions sorted by time ascending, then by ascending
        admission ID for equal times. The schedule excludes deleted and
        not_approved statuses. Each admission with `user_id` includes
        `doctor_name` as `[user:<user_id>:first_name]` in every access mode:
        this is the final display value, so copy it verbatim rather than calling
        `get_user_by_id`. Этот плейсхолдер обозначает только first_name,
        не полное ФИО врача. Подстановку выполняет сотрудник клиники вне
        сессии агента с отдельным REST-ключом; см. инструкции сервера.

        Args:
            date: Target day (YYYY-MM-DD or relative: today, tomorrow, +1d,
                ...). Default: today.
            doctor_id: Optional. Filter to a specific doctor (maps to
                user_id on the admission entity).
            clinic_id: Optional. Filter to a specific clinic.
            limit: Max records to return (1–100, default 100).
            offset: Pagination offset (0–10000). When has_more is true, use
                next_offset, the absolute date from the first response, and
                the original doctor_id and clinic_id filters to fetch the next
                page. Restart at offset 0 after a sorting change or rollback.
                Changes to the schedule between calls can shift page contents.
        """
        validate_list_params(limit, offset)
        resolved = parse_date_param(
            date,
            today=await clinic_local_today(
                clinic_id, relative=is_relative_date_param(date)
            ),
        )
        if not resolved:
            raise ToolInputError("date is required")

        d = _date.fromisoformat(resolved)
        next_day = (d + _td(days=1)).isoformat()

        filters: list = [
            _filter_gte("admission_date", f"{resolved} 00:00:00"),
            _filter_lt("admission_date", f"{next_day} 00:00:00"),
            _filter_in("status", list(ACTIVE_ADMISSION_STATUSES)),
        ]
        if doctor_id > 0:
            filters.append(_filter_eq("user_id", doctor_id))
        if clinic_id > 0:
            filters.append(_filter_eq("clinic_id", clinic_id))

        resp = await crud_list(
            "/rest/api/admission",
            limit=limit,
            offset=offset,
            sort=[
                {"property": "admission_date", "direction": "ASC"},
                {"property": "id", "direction": "ASC"},
            ],
            filters=filters,
        )
        unconfirmed = (
            "Не удалось подтвердить полноту страницы расписания. "
            "Сверьте день в расписании клиники по тем же врачу и филиалу."
        )
        data = resp.get("data") if isinstance(resp, dict) and resp.get("success") is not False else None
        if not isinstance(data, dict):
            raise reportable_error(unconfirmed)

        rows = data.get("admission")
        plural = data.get("admissions")
        if isinstance(plural, list) and not (isinstance(rows, list) and rows):
            rows = plural
        if not isinstance(rows, list):
            raise reportable_error(unconfirmed)

        total_count = data.get("totalCount")
        if isinstance(total_count, str) and total_count.isascii() and total_count.isdecimal():
            try:
                total_count = int(total_count)
            except ValueError:
                total_count = None
        returned_count = len(rows)
        next_offset_candidate = offset + returned_count
        if type(total_count) is not int or total_count < 0 or (rows and total_count < next_offset_candidate):
            raise reportable_error(unconfirmed)

        schedule_rows = []
        for row in rows:
            scheduled = dict(row)
            try:
                user_id = int(scheduled.get("user_id"))
            except (TypeError, ValueError):
                user_id = 0
            if user_id > 0:
                scheduled["doctor_name"] = build_addressed_placeholder(
                    "user", user_id, "first_name"
                )
            schedule_rows.append(scheduled)
        truncated = total_count > next_offset_candidate
        pagination_limit_reached = (
            truncated and next_offset_candidate > VETMANAGER_MAX_OFFSET
        )
        pagination_stalled = truncated and returned_count == 0
        has_more = truncated and not pagination_limit_reached and not pagination_stalled
        return {
            "success": True,
            "date": resolved,
            "limit": limit,
            "offset": offset,
            "returnedCount": returned_count,
            "totalCount": total_count,
            "has_more": has_more,
            "next_offset": next_offset_candidate if has_more else None,
            "pagination_limit_reached": pagination_limit_reached,
            "pagination_stalled": pagination_stalled,
            "truncated": truncated,
            "data": {"admission": schedule_rows, "totalCount": total_count},
        }

    @mcp.tool
    async def create_admission(
        pet_id: int,
        client_id: int,
        doctor_id: int,
        clinic_id: int,
        date: str,
        reason: str = "",
    ) -> dict:
        """Schedule a new admission (appointment) for a pet.

        External param names follow MCP conventions (pet_id / doctor_id / date);
        this tool translates them to the Vetmanager API field names
        (patient_id / user_id / clinic_id / admission_date / description) at
        the boundary. Vetmanager creates REST admissions as `not_confirmed`;
        callers cannot choose the initial status.

        Args:
            pet_id: ID of the pet being admitted.
            client_id: ID of the pet's owner.
            doctor_id: ID of the attending veterinarian.
            clinic_id: ID of the clinic where the admission is scheduled.
            date: Appointment date/time. Accepts VM datetime
                (YYYY-MM-DD HH:MM:SS) or local ISO datetime without timezone;
                sends VM format to the API.
            reason: Reason for the visit (optional).
        """
        payload: dict = {
            "patient_id": pet_id,
            "client_id": client_id,
            "user_id": doctor_id,
            "clinic_id": clinic_id,
            "admission_date": normalize_vm_datetime(date, field_name="admission_date"),
        }
        if reason:
            payload["description"] = reason
        return await crud_create("/rest/api/admission", payload)

    @mcp.tool
    async def update_admission(
        admission_id: int,
        date: str = "",
        doctor_id: int = 0,
        client_id: int = 0,
        pet_id: int = 0,
        reason: str = "",
        status: str = "",
        clinic_id: int = 0,
        admission_type: int = 0,
    ) -> dict:
        """Update an existing admission (appointment) record.

        External param names follow MCP conventions; payload fields are mapped
        to Vetmanager API names (user_id / admission_date / patient_id) at the
        boundary. Same pattern as create_admission (stage 86).

        Editing an admission requires the clinic it belongs to and the time
        window of the appointment: without them Vetmanager answers
        `400 No clinic selected` or `400 Start time or End time parameter is
        not specified.`, whatever else the body carries. This tool reads the
        stored admission and sends them back itself, keeping the current
        duration when only the date changes, so pass only what you want to
        change.

        An admission already accepted is not editable at all — Vetmanager
        answers `400 Editing can not be accepted reception.` That is a state,
        not a missing field: nothing in the body will make the edit go through.

        Note: Vetmanager API does not allow deleting admissions via REST.

        Args:
            admission_id: ID of the admission to update.
            date: New date/time. Accepts VM datetime
                (YYYY-MM-DD HH:MM:SS) or local ISO datetime without timezone;
                sends VM format to the API. Leave empty to keep current.
            doctor_id: New doctor ID (0 = no change).
            client_id: New client ID (0 = no change).
            pet_id: New pet ID (0 = no change).
            reason: Updated reason for the visit.
            status: New status (one of: save, directed, accepted, delayed,
                in_treatment, not_approved, not_confirmed, deleted).
            clinic_id: New clinic ID (0 = no change).
            admission_type: Numeric Vetmanager admission type id (0 = keep current).
        """
        current_response = await crud_get_by_id("/rest/api/admission", admission_id)
        current = unwrap_single_record(current_response, "admission")
        if current is None:
            raise reportable_error("Admission read returned no record; update was not sent.")
        required_context = ("clinic_id", "admission_date", "admission_length")
        missing_context = [field for field in required_context if current.get(field) is None]
        if missing_context:
            raise reportable_error("Admission lacks required update context: " + ", ".join(missing_context))
        try:
            start = _datetime.strptime(current["admission_date"], "%Y-%m-%d %H:%M:%S")
            hours, minutes, seconds = (int(part) for part in current["admission_length"].split(":"))
        except (TypeError, ValueError):
            raise reportable_error("Admission has invalid admission_date or admission_length; update was not sent.") from None
        duration = _td(hours=hours, minutes=minutes, seconds=seconds)
        payload: dict = {
            "clinic_id": current["clinic_id"],
            "start": start.strftime("%Y-%m-%d %H:%M:%S"),
            "end": (start + duration).strftime("%Y-%m-%d %H:%M:%S"),
        }
        _validate_admission_status(status)
        if date:
            payload["start"] = normalize_vm_datetime(date, field_name="admission_date")
            new_start = _datetime.strptime(payload["start"], "%Y-%m-%d %H:%M:%S")
            payload["end"] = (new_start + duration).strftime("%Y-%m-%d %H:%M:%S")
        if doctor_id:
            payload["user_id"] = doctor_id
        if client_id:
            payload["client_id"] = client_id
        if pet_id:
            payload["patient_id"] = pet_id
        if reason:
            payload["description"] = reason
        if status:
            payload["status"] = status
        if clinic_id:
            payload["clinic_id"] = clinic_id
        if admission_type:
            payload["type_id"] = admission_type
        return await crud_update("/rest/api/admission", admission_id, payload)
