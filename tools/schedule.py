"""Schedule / availability tools.

Stage 80: get_doctor_free_slots — computes free appointment windows for
a doctor by subtracting active admissions from timesheet work intervals.
"""

import asyncio
import json
from collections import Counter
from datetime import date, datetime, timedelta

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from exceptions import ToolInputError, reportable_error
from filters import (
    eq as _filter_eq,
    gt as _filter_gt,
    gte as _filter_gte,
    in_ as _filter_in,
    lt as _filter_lt,
)
from tools._slots_helpers import (
    admission_duration,
    chunk_into_slots,
    merge_intervals,
    parse_vm_datetime,
    subtract_intervals,
)
from tools.admission import ACTIVE_ADMISSION_STATUSES
from tools.crud_helpers import normalize_record_id, paginate_all
from validators import is_relative_date_param, parse_date_param
from clinic_timezone import clinic_local_today

_ADMISSION_BACK_SLACK = timedelta(hours=24)

_MAX_ROWS_PER_ENTITY = 3000

_SAFE_TIMESHEET_TITLES = frozenset({
    "Рабочее время", "Выходной", "Нерабочее время", "Дежурство",
    "Отпуск", "Больничный",
})


class _PageOverlap:
    def __init__(self) -> None:
        self.seen_ids: set[int] = set()
        self.overlap = False

    def observe(self, rows: list[dict]) -> None:
        page_ids: set[int] = set()
        for row in rows:
            try:
                page_ids.add(normalize_record_id(row.get("id"), label="schedule"))
            except (ToolError, ValueError):
                continue
        self.overlap = self.overlap or not self.seen_ids.isdisjoint(page_ids)
        self.seen_ids.update(page_ids)


def _unknown_timesheet_summary(rows: list[dict]) -> str:
    groups: Counter[tuple[str, str]] = Counter()
    for row in rows:
        raw_type = row.get("type")
        row_type = str(raw_type) if (
            isinstance(raw_type, int) and not isinstance(raw_type, bool)
        ) or (isinstance(raw_type, str) and raw_type.isascii() and raw_type.isdigit() and len(raw_type) <= 9) else "неизвестен"
        title = row.get("title")
        safe_title = (
            title if isinstance(title, str) and title in _SAFE_TIMESHEET_TITLES
            else "[скрытое название]"
        )
        groups[(row_type, safe_title)] += 1
    details = "; ".join(
        f"type={row_type}, title={json.dumps(title, ensure_ascii=False)} ({count})"
        for (row_type, title), count in sorted(groups.items())[:8]
    )
    if len(groups) > 8:
        details += f"; ещё {len(groups) - 8} групп"
    return details


def _clinic_id(raw: object) -> int:
    if raw is None or raw == "":
        return 0
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        raise ValueError
    if isinstance(raw, str) and not (raw.isascii() and raw.isdecimal()):
        raise ValueError
    clinic_id = int(raw)
    if clinic_id < 0:
        raise ValueError
    return clinic_id


def register(mcp: FastMCP) -> None:

    @mcp.tool
    async def get_doctor_free_slots(
        doctor_id: int,
        date_from: str = "today",
        date_to: str = "+7d",
        slot_minutes: int = 30,
        min_slot_minutes: int = 15,
        clinic_id: int = 0,
        work_title: str | None = None,
    ) -> dict:
        """Return free appointment windows for a doctor over a date range.

        Domain synonyms: свободные окна, свободное время, расписание врача,
        доступное время записи, свободные слоты, free slots, availability.

        Computed as (doctor's timesheet work intervals) MINUS (active
        admissions on the same doctor). Breaks and lunches are represented
        implicitly as gaps between adjacent timesheet rows for the same
        day — the algorithm handles them natively.

        Usage chain: first resolve the doctor via get_users(name="Иванова")
        to obtain doctor_id, then call this tool.

        Args:
            doctor_id: Required. Numeric user id of the doctor.
            date_from: Range start (YYYY-MM-DD or relative: today, +7d,
                -1w, +1m, ...). Default: today.
            date_to: Range end, inclusive (same accepted formats).
                Default: +7d (one week from today). Max range: 31 days.
            slot_minutes: Size of each returned slot in minutes (5–240,
                default 30). Used both to chunk free gaps and as the
                fallback duration for admissions whose admission_length
                is not set (stored as "00:00:00").
            min_slot_minutes: Drop gaps shorter than this (5–slot_minutes,
                default 15).
            clinic_id: Optional clinic filter. 0 = all clinics where the
                doctor works.
            work_title: Explicit fallback for rows whose attached timesheet
                type has no valid is_working_hours value. Only an exact,
                case-sensitive title match counts as work; other unknown rows
                block overlapping slots. Inspect titles via get_timesheets.

        Returns:
            {success, doctor_id, date_from, date_to, slot_minutes,
             total_slots, slots: [{start, end, duration_min, clinic_id}, ...]}
            Diagnostics are aggregate counts. An empty list includes empty_reason:
            no_working_shift, fully_booked, gaps_too_short, or insufficient_data.
            The calculation uses current statuses. Duration and title fallbacks
            make availability approximate.
        """
        if doctor_id <= 0:
            raise ToolInputError(
                "doctor_id is required. Resolve the doctor first via "
                "get_users(name=...)."
            )
        if not (5 <= slot_minutes <= 240):
            raise ToolInputError("slot_minutes must be between 5 and 240")
        if not (5 <= min_slot_minutes <= slot_minutes):
            raise ToolInputError(
                "min_slot_minutes must be between 5 and slot_minutes"
            )
        if work_title is not None and (not work_title or not work_title.strip()):
            raise ToolInputError("work_title must be a nonempty exact title")

        clinic_today = await clinic_local_today(
            clinic_id,
            relative=is_relative_date_param(date_from) or is_relative_date_param(date_to),
        )
        resolved_from = parse_date_param(date_from, today=clinic_today)
        resolved_to = parse_date_param(date_to, today=clinic_today)
        if not resolved_from or not resolved_to:
            raise ToolInputError("date_from and date_to are required")

        start_date = date.fromisoformat(resolved_from)
        end_date = date.fromisoformat(resolved_to)
        if end_date < start_date:
            raise ToolInputError("date_to must be >= date_from")
        if (end_date - start_date).days > 31:
            raise ToolInputError("date range cannot exceed 31 days")

        window_start = datetime.combine(start_date, datetime.min.time())
        window_end = datetime.combine(
            end_date + timedelta(days=1), datetime.min.time()
        )
        fetch_end_str = window_end.strftime("%Y-%m-%d %H:%M:%S")
        fetch_start_str = window_start.strftime("%Y-%m-%d %H:%M:%S")

        ts_filters: list = [
            _filter_eq("doctor_id", doctor_id),
            _filter_lt("begin_datetime", fetch_end_str),
            _filter_gt("end_datetime", fetch_start_str),
        ]

        adm_fetch_lower = window_start - _ADMISSION_BACK_SLACK
        adm_fetch_lower_str = adm_fetch_lower.strftime("%Y-%m-%d %H:%M:%S")

        adm_filters: list = [
            _filter_eq("user_id", doctor_id),
            _filter_gte("admission_date", adm_fetch_lower_str),
            _filter_lt("admission_date", fetch_end_str),
        ]

        if clinic_id:
            ts_filters.append(_filter_in("clinic_id", [0, clinic_id]))
            adm_filters.append(_filter_in("clinic_id", [0, clinic_id]))

        timesheet_pages = _PageOverlap()
        admission_pages = _PageOverlap()
        timesheet_result, admission_result = await asyncio.gather(
            paginate_all(
                "/rest/api/timesheet",
                filters=ts_filters,
                extra={
                    "parameters": json.dumps(
                        {"attach_timesheet_type": 1}, separators=(",", ":")
                    )
                },
                page_size=100,
                entity_key="timesheet",
                max_rows=_MAX_ROWS_PER_ENTITY,
                on_page=timesheet_pages.observe,
            ),
            paginate_all(
                "/rest/api/admission",
                filters=adm_filters,
                page_size=100,
                entity_key="admission",
                max_rows=_MAX_ROWS_PER_ENTITY,
                on_page=admission_pages.observe,
            ),
        )
        timesheet_rows, _ = timesheet_result
        admission_rows, _ = admission_result

        diagnostics = dict.fromkeys((
            "working_timesheet_rows", "nonworking_timesheet_rows",
            "unknown_timesheet_rows", "working_intervals", "skipped_timesheets",
            "excluded_admissions_by_status",
            "skipped_admissions", "admission_duration_fallbacks",
        ), 0)
        clinics_seen: dict[int, list[tuple[datetime, datetime]]] = {}
        unknown_rows: list[dict] = []
        unknown_busy_by_clinic: dict[int, list[tuple[datetime, datetime]]] = {}
        unknown_shared_busy: list[tuple[datetime, datetime]] = []
        fallback_used = False
        for row in timesheet_rows:
            timesheet_type = row.get("ttype")
            is_working_hours = (
                timesheet_type.get("is_working_hours")
                if isinstance(timesheet_type, dict) else None
            )
            unknown = is_working_hours not in (0, 1, "0", "1", False, True)
            try:
                cid = _clinic_id(row.get("clinic_id"))
            except (TypeError, ValueError):
                cid = None
            if clinic_id and cid is not None and cid not in (0, clinic_id):
                continue
            if unknown:
                unknown_rows.append(row)
                selected_work = (
                    (not clinic_id or cid == clinic_id)
                    and work_title is not None and row.get("title") == work_title
                )
            elif int(is_working_hours) != 1:
                diagnostics["nonworking_timesheet_rows"] += 1
                continue
            else:
                diagnostics["working_timesheet_rows"] += 1
            if cid is None:
                diagnostics["skipped_timesheets"] += 1
                continue
            if clinic_id and cid == 0 and not unknown:
                continue
            try:
                begin = parse_vm_datetime(row["begin_datetime"])
                end = parse_vm_datetime(row["end_datetime"])
                if end <= begin:
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                diagnostics["skipped_timesheets"] += 1
                continue
            if begin >= window_end or end <= window_start:
                continue
            if unknown and not selected_work:
                if cid:
                    unknown_busy_by_clinic.setdefault(cid, []).append((begin, end))
                else:
                    unknown_shared_busy.append((begin, end))
            else:
                fallback_used = fallback_used or unknown
                clinics_seen.setdefault(cid, []).append((begin, end))

        diagnostics["unknown_timesheet_rows"] = len(unknown_rows)
        if unknown_rows and not fallback_used:
            raise reportable_error(
                f"У {len(unknown_rows)} строк расписания нет "
                "достоверного working-hours discriminator: "
                f"{_unknown_timesheet_summary(unknown_rows)}. "
                "Соответствующий type отсутствует в присоединённом справочнике "
                "timesheet_types либо is_working_hours невалиден. Проверьте "
                "timesheet_types и полные названия через get_timesheets; если "
                "подтверждено рабочее название, повторите запрос с work_title."
            )

        busy_by_clinic: dict[int, list[tuple[datetime, datetime]]] = {}
        shared_busy: list[tuple[datetime, datetime]] = []
        for row in admission_rows:
            status = row.get("status")
            try:
                cid = _clinic_id(row.get("clinic_id"))
            except (TypeError, ValueError):
                cid = None
            if clinic_id and cid is not None and cid not in (0, clinic_id):
                continue
            if status in ("deleted", "not_approved"):
                if cid is not None:
                    diagnostics["excluded_admissions_by_status"] += 1
                continue
            try:
                adm_start = parse_vm_datetime(row["admission_date"])
                length = admission_duration(row.get("admission_length"))
                adm_end = adm_start + (length or timedelta(minutes=slot_minutes))
            except (KeyError, TypeError, ValueError, OverflowError):
                diagnostics["skipped_admissions"] += 1
                continue
            if adm_end <= window_start or adm_start >= window_end:
                continue
            if cid is None or status not in ACTIVE_ADMISSION_STATUSES:
                diagnostics["skipped_admissions"] += 1
                continue
            if length is None:
                diagnostics["admission_duration_fallbacks"] += 1
            if cid:
                busy_by_clinic.setdefault(cid, []).append((adm_start, adm_end))
            else:
                shared_busy.append((adm_start, adm_end))

        all_slots: list[dict] = []
        has_free_gap = False
        min_duration = timedelta(minutes=min_slot_minutes)
        for cid, work in sorted(clinics_seen.items()):
            merged_work = merge_intervals(work)
            diagnostics["working_intervals"] += len(merged_work)
            gaps = subtract_intervals(
                merged_work,
                busy_by_clinic.get(cid, []) + shared_busy
                + unknown_busy_by_clinic.get(cid, []) + unknown_shared_busy,
            )
            for gap in gaps:
                if not (gap[0] < window_end and gap[1] > window_start):
                    continue
                has_free_gap = True
                for slot_start, slot_end in chunk_into_slots(gap, slot_minutes, min_slot_minutes):
                    clipped_start = max(slot_start, window_start)
                    clipped_end = min(slot_end, window_end)
                    if clipped_end - clipped_start < min_duration:
                        continue
                    duration = (clipped_end - clipped_start).total_seconds() / 60
                    all_slots.append({
                        "start": clipped_start.isoformat(),
                        "end": clipped_end.isoformat(),
                        "duration_min": int(duration),
                        "clinic_id": cid,
                    })

        insufficient_data = diagnostics["skipped_timesheets"] or diagnostics["skipped_admissions"]
        if insufficient_data:
            all_slots.clear()
        elif timesheet_pages.overlap or admission_pages.overlap:
            sources = [
                source for pages, source in (
                    (timesheet_pages, "табеля"), (admission_pages, "списка приёмов"),
                )
                if pages.overlap
            ]
            raise reportable_error(
                f"Записи повторились на разных страницах {' и '.join(sources)}. "
                "Сверьте расписание в Ветменеджере или сузьте период запроса."
            )
        all_slots.sort(key=lambda s: s["start"])

        result = {
            "success": True,
            "doctor_id": doctor_id,
            "date_from": resolved_from,
            "date_to": resolved_to,
            "slot_minutes": slot_minutes,
            "total_slots": len(all_slots),
            "slots": all_slots,
            "diagnostics": diagnostics,
            "calculation_basis": (
                "Расчёт использует записи, возвращённые API за выбранный период, "
                "и текущие статусы приёмов. Начало приёма учитывается также "
                "за 24 часа до начала периода. "
                "Историческая доступность по этим данным не восстанавливается."
            ),
        }
        if not all_slots:
            if insufficient_data:
                result["empty_reason"] = "insufficient_data"
            elif not diagnostics["working_intervals"]:
                result["empty_reason"] = "no_working_shift"
            elif has_free_gap:
                result["empty_reason"] = "gaps_too_short"
            else:
                result["empty_reason"] = "fully_booked"
        if diagnostics["admission_duration_fallbacks"]:
            result["duration_warning"] = (
                f"Для приёмов без корректной длительности принято {slot_minutes} мин. "
                "Расчётные окна могут отличаться от фактических."
            )
        if fallback_used:
            result["warning"] = (
                "Запасной режим work_title: выбранные строки считаются рабочими "
                "без подтверждения timesheet_types. Число слотов может быть "
                "завышено; остальные неизвестные строки перекрывают доступность."
            )
        return result
