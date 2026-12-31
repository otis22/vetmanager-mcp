"""Financial entity tools: Payment, ClosingOfInvoices, InvoiceDocument, Cassa, CassaClose."""

import asyncio
import re
from datetime import date, datetime, timedelta, timezone
from time import monotonic
from typing import Annotated
from urllib.parse import urlencode

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from exceptions import ToolInputError, reportable_error
from filters import JsonList, OptionalFilterList
from filters import (
    FILTER_FIELDS_BY_ENTITY,
    Filter,
    build_list_query_params,
    eq as _filter_eq,
    gt as _filter_gt,
    gte as _filter_gte,
    in_ as _filter_in,
    lt as _filter_lt,
)
from tools.crud_helpers import (
    crud_get_by_id,
    crud_list,
    extract_list_page,
    normalize_record_id,
    paginate_all,
    sort_records,
    total_order_sort,
)
from validators import LimitParam, PositiveReferenceIdParam, is_relative_date_param, parse_date_param
from clinic_timezone import clinic_local_today


def _with_invoice_title_guidance(payload: dict) -> dict:
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict) or payload.get("success") is False:
        return payload
    if not isinstance(data.get("invoiceDocument"), (dict, list)):
        return payload
    return {**payload, "data": {**data, "mcp_invoice_title_guidance": (
        "good.title is the current catalog name. If good or its title is missing, "
        "the name is unknown. Use the original invoice and its medical record to "
        "reconcile the item as recorded at the time."
    )}}


_INVOICE_DOCUMENT_PERIOD_CALL_BUDGET = 1000
_PeriodGoodIds = Annotated[JsonList[PositiveReferenceIdParam], Field(min_length=1, max_length=20)]


_CASH_EXPENSE_PATH = "/rest/api/cassarashod"
_EXPENSE_PERIOD_INSTANT = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)
_EXPENSE_REST_INSTANT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}:[0-9]{2}")
_EXPENSE_AMOUNT = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")


def _cash_expense_period_bound(value: str) -> str:
    if _EXPENSE_PERIOD_INSTANT.fullmatch(value):
        try:
            bound = datetime.fromisoformat(value).astimezone(timezone.utc)
            return bound.replace(tzinfo=None).isoformat(sep=" ")
        except (ValueError, OverflowError):
            pass
    raise ToolInputError("Use RFC 3339 period bounds with seconds and an explicit time zone offset.")


def _cash_expense_page_error() -> ToolError:
    return reportable_error("Cannot confirm the cash expense order page. Retry with the same period and cursor.")


def _cash_expense_rest_date(value: object) -> str:
    if isinstance(value, str) and _EXPENSE_REST_INSTANT.fullmatch(value):
        try:
            return datetime.fromisoformat(value).isoformat() + "Z"
        except ValueError:
            pass
    raise _cash_expense_page_error()


def _cash_expense_amount(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, str) and _EXPENSE_AMOUNT.fullmatch(value):
        return value
    raise _cash_expense_page_error()


def register(mcp: FastMCP) -> None:

    _PAYMENT_STATUSES = {"exec", "save", "deleted"}
    _INVOICE_DOCUMENT_FILTER_FIELDS = {"invoice_id", "invoiceId", "documentId", "document_id"}
    _CLIENT_PAYMENT_INVOICE_ID_CAP = 100
    _INVOICE_DOCUMENT_PERIOD_BATCH_SIZE = 500
    _INVOICE_DOCUMENT_PERIOD_QUERY_BYTES = 7000
    _INVOICE_DOCUMENT_PERIOD_TIME_BUDGET_SECONDS = 1800
    _INVOICE_DOCUMENT_PERIOD_PAGE_SIZE = 100
    _INVOICE_STATUSES = {"exec", "save", "deleted", "closed", "archived"}

    async def _parse_date_range(
        date_from: str, date_to: str, *, label: str, clinic_id: int = 0
    ) -> tuple[str, str]:
        today = await clinic_local_today(
            clinic_id,
            relative=is_relative_date_param(date_from) or is_relative_date_param(date_to),
        )
        resolved_from = parse_date_param(date_from, today=today)
        resolved_to = parse_date_param(date_to, today=today)
        if resolved_from and resolved_to and resolved_from > resolved_to:
            raise ToolInputError(f"{label}_from must be on or before {label}_to")
        return resolved_from, resolved_to

    def _day_start(date_value: str) -> str:
        return f"{date_value} 00:00:00"

    def _next_day_start(date_value: str) -> str:
        next_day = date.fromisoformat(date_value) + timedelta(days=1)
        return f"{next_day.isoformat()} 00:00:00"

    def _reject_payment_create_date_filter_conflict(filters: list[dict] | None) -> None:
        for item in filters or []:
            if not isinstance(item, dict):
                continue
            if item.get("property") == "create_date":
                raise ToolInputError(
                    "Do not pass create_date in filter together with date_from/date_to. "
                    "Use date_from/date_to for payment date range, or omit them and pass "
                    "a raw create_date filter explicitly."
                )

    def _reject_payment_client_filter(filters: list[dict] | None) -> None:
        for item in filters or []:
            if not isinstance(item, dict):
                continue
            if item.get("property") in {"client_id", "clientId"}:
                raise ToolInputError(
                    "Vetmanager Payment REST does not support client_id filter. "
                    "Use get_client_payment_applications(client_id=...) for "
                    "client-scoped payment applications."
                )

    def _reject_invoice_document_parent_filters(filters: list[dict] | None) -> None:
        for item in filters or []:
            if not isinstance(item, dict):
                continue
            if item.get("property") in _INVOICE_DOCUMENT_FILTER_FIELDS:
                raise ToolInputError(
                    "Use the invoice_id argument for get_invoice_documents; "
                    "it is converted to document_id internally. Do not also pass "
                    "invoice_id/invoiceId/documentId/document_id in filter."
                )

    def _reject_closing_invoice_filter_conflict(filters: list[dict] | None) -> None:
        for item in filters or []:
            if not isinstance(item, dict):
                continue
            if item.get("property") in {"minus_document_id", "plus_document_id"}:
                raise ToolInputError(
                    "Do not pass minus_document_id or plus_document_id together with "
                    "invoice_id; invoice_id searches both sides."
                )

    def _extract_entity_rows(resp: dict, entity_key: str) -> tuple[list[dict], int | None]:
        data = resp.get("data", {}) if isinstance(resp, dict) else {}
        if isinstance(data, list):
            return [row for row in data if isinstance(row, dict)], None
        if not isinstance(data, dict):
            return [], None
        rows = data.get(entity_key) or []
        total = data.get("totalCount")
        try:
            parsed_total = int(total) if total is not None else None
        except (TypeError, ValueError):
            parsed_total = None
        return [row for row in rows if isinstance(row, dict)], parsed_total

    def _extract_period_rows(
        response: object, entity_key: str, endpoint: str,
    ) -> tuple[list[dict], int | None]:
        rows, total = extract_list_page(
            response, endpoint=endpoint, entity_key=entity_key,
        )
        normalized: list[dict] = []
        for row in rows:
            item = dict(row)
            item["id"] = normalize_record_id(row.get("id"), label=entity_key)
            if entity_key == "invoiceDocument":
                item["document_id"] = normalize_record_id(
                    row.get("document_id"), label="invoiceDocument.document_id",
                )
            normalized.append(item)
        return normalized, total

    def _reject_repeated_full_period_page(
        rows: list[dict], seen: set[tuple[int, ...]], entity_key: str,
    ) -> None:
        if len(rows) < _INVOICE_DOCUMENT_PERIOD_PAGE_SIZE:
            return
        fingerprint = tuple(row["id"] for row in rows)
        if fingerprint in seen:
            raise reportable_error(
                f"pagination made no progress for {entity_key}"
            )
        seen.add(fingerprint)

    def _result_metadata(
        *,
        rows: list[dict],
        total: int | None,
        limit: int,
        offset: int,
        client_id: int,
        pet_id: int,
        date_from: str,
        date_to: str,
    ) -> dict:
        truncated = None if total is None else offset + len(rows) < total
        return {
            "client_id": client_id,
            "pet_id": pet_id or None,
            "date_from": date_from or None,
            "date_to": date_to or None,
            "limit": limit,
            "offset": offset,
            "count": len(rows),
            "total": total,
            "truncated": truncated,
            "closingOfInvoices": rows,
        }

    def _coerce_invoice_id(value) -> int | None:
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
        return None

    def _period_invoice_id_batches(
        invoice_ids: list[int], document_sort: list[dict], good_filters: list[Filter],
    ) -> list[list[int]]:
        """Split IDs before either the proven count or conservative URL bound."""
        max_offset = _INVOICE_DOCUMENT_PERIOD_CALL_BUDGET * _INVOICE_DOCUMENT_PERIOD_PAGE_SIZE

        def encoded_size(ids: list[int]) -> int:
            params = build_list_query_params(
                limit=_INVOICE_DOCUMENT_PERIOD_PAGE_SIZE,
                offset=max_offset,
                sort=document_sort,
                filters=[_filter_in("document_id", ids), *good_filters],
                max_offset=max_offset,
            )
            return len(urlencode(params))

        batches: list[list[int]] = []
        current: list[int] = []
        for invoice_id in invoice_ids:
            candidate = current + [invoice_id]
            if (len(candidate) > _INVOICE_DOCUMENT_PERIOD_BATCH_SIZE
                    or encoded_size(candidate) > _INVOICE_DOCUMENT_PERIOD_QUERY_BYTES):
                if not current or encoded_size([invoice_id]) > _INVOICE_DOCUMENT_PERIOD_QUERY_BYTES:
                    raise ToolInputError("The invoice document query is too large; use fewer or shorter good IDs.")
                batches.append(current)
                current = [invoice_id]
            else:
                current = candidate
        if current:
            batches.append(current)
        return batches

    def _period_limited_result(*, calls: int, reason: str) -> dict:
        return _with_invoice_title_guidance({
            "data": {
                "invoiceDocument": [],
                "totalCount": None,
                "limited": True,
                "limited_reason": reason,
                "upstream_calls": calls,
                "next_offset": None,
                "advice": "Narrow date_from/date_to before retrying; offset cannot continue an incomplete scan.",
            }
        })

    async def _invoice_ids_for_client_pet(client_id: int, pet_id: int) -> list[int]:
        invoice_resp = await crud_list(
            "/rest/api/invoice",
            limit=_CLIENT_PAYMENT_INVOICE_ID_CAP,
            offset=0,
            filters=[_filter_eq("client_id", client_id), _filter_eq("pet_id", pet_id)],
        )
        if isinstance(invoice_resp, dict) and invoice_resp.get("success") is False:
            message = invoice_resp.get("message") or "Invoice lookup failed"
            raise reportable_error(
                "Invoice lookup failed for get_client_payment_applications "
                f"pet filter: {message}"
            )
        manual_check = "Check the pet invoices and payment applications manually."
        incomplete = f"Cannot confirm completeness of the pet invoice list. {manual_check}"
        data = invoice_resp.get("data") if isinstance(invoice_resp, dict) else None
        if isinstance(data, dict):
            rows, total = data.get("invoice"), data.get("totalCount")
        else:
            rows, total = data, None
        if isinstance(total, str) and total.isdecimal():
            try:
                total = int(total)
            except ValueError:
                raise reportable_error(incomplete) from None
        if not isinstance(rows, list) or (
            total is not None and (type(total) is not int or total < 0)
        ):
            raise reportable_error(incomplete)
        if total is not None and total > _CLIENT_PAYMENT_INVOICE_ID_CAP:
            raise ToolInputError(
                "pet filter matched too many invoices for get_client_payment_applications "
                f"({total} > {_CLIENT_PAYMENT_INVOICE_ID_CAP}). Use the client-level "
                "call without pet_id and filter returned invoice.pet_id, or query a "
                "narrower pet context separately."
            )
        if total is None and len(rows) >= _CLIENT_PAYMENT_INVOICE_ID_CAP:
            raise ToolInputError(
                "pet filter may have more invoices than get_client_payment_applications "
                f"can safely query ({_CLIENT_PAYMENT_INVOICE_ID_CAP} rows with unknown total). "
                "Use the client-level call without pet_id and filter returned invoice.pet_id, "
                f"or query a narrower pet context separately. {manual_check}"
            )
        if (
            len(rows) > _CLIENT_PAYMENT_INVOICE_ID_CAP
            or (total is None and not rows)
            or (total is not None and total != len(rows))
            or any(not isinstance(row, dict) for row in rows)
        ):
            raise reportable_error(incomplete)
        try:
            invoice_ids = [normalize_record_id(row.get("id"), label="invoice") for row in rows]
        except (ToolError, ValueError):
            raise reportable_error(incomplete) from None
        if len(set(invoice_ids)) != len(invoice_ids):
            raise reportable_error(incomplete)
        return invoice_ids

    @mcp.tool
    async def get_payments(
        limit: LimitParam = 20,
        offset: int = 0,
        client_id: int = 0,
        status: str = "",
        date_from: str = "",
        date_to: str = "",
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List client payments in the clinic.

        Args:
            limit: Max records to return.
            offset: Pagination offset.
            client_id: Deprecated unsupported filter. Vetmanager Payment REST
                has no client_id field; use get_client_payment_applications
                for client-scoped payment applications.
            status: Filter by payment workflow status. Valid values:
                'exec' (posted), 'save' (draft), 'deleted'.
            date_from: Filter payments created on or after this date.
                Accepts YYYY-MM-DD or relative: today, yesterday, tomorrow,
                +Nd/-Nd, +Nw/-Nw, +Nm/-Nm.
            date_to: Filter payments through this local clinic date (inclusive);
                implemented as create_date < next day's 00:00:00. Same accepted
                formats as `date_from`.
            filter/sort: Optional raw clauses. Allowed properties for both: amount, cassa_id,
                cassaclose_id, create_date, description, id, invoice_id,
                parent_id, payed_user, payment_type, status. `client_id` is
                deliberately unsupported; use get_client_payment_applications.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        if status and status not in _PAYMENT_STATUSES:
            raise ToolInputError(
                f"status must be one of {sorted(_PAYMENT_STATUSES)}, got '{status}'"
            )
        if client_id:
            raise ToolInputError(
                "Vetmanager Payment REST does not support client_id filter. "
                "Use get_client_payment_applications(client_id=...) for "
                "client-scoped payment applications."
            )
        _reject_payment_client_filter(filter)
        resolved_date_from, resolved_date_to = await _parse_date_range(
            date_from, date_to, label="date"
        )
        if resolved_date_from or resolved_date_to:
            _reject_payment_create_date_filter_conflict(filter)

        combined_filters: list = list(filter or [])
        if resolved_date_from:
            combined_filters.append(
                _filter_gte("create_date", _day_start(resolved_date_from))
            )
        if resolved_date_to:
            combined_filters.append(_filter_lt("create_date", _next_day_start(resolved_date_to)))
        if status:
            combined_filters.append(_filter_eq("status", status))
        return await crud_list(
            "/rest/api/payment", limit=limit, offset=offset,
            sort=sort, filters=combined_filters if combined_filters else None,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["payment"],
        )

    @mcp.tool
    async def get_client_payment_applications(
        client_id: int,
        limit: LimitParam = 20,
        offset: int = 0,
        pet_id: int = 0,
        date_from: str = "",
        date_to: str = "",
        sort: OptionalFilterList = None,
    ) -> dict:
        """List payment applications for a client via closingOfInvoices.

        This is the correct client-scoped finance path: Payment rows do not
        have client_id or pet_id directly. Vetmanager links client/invoice and
        payment through closingOfInvoices rows. The result is not a complete
        list of unapplied/advance payments; it returns payment applications
        represented by closingOfInvoices with plus_type_document='payment'.

        Args:
            client_id: Required client ID.
            limit: Max records to return.
            offset: Pagination offset.
            pet_id: Optional pet/patient filter via client invoices.
            date_from: Filter application create_date on or after this date.
            date_to: Filter application create_date through this local clinic
                date (inclusive), implemented as < next day 00:00:00.
        """
        if client_id <= 0:
            raise ToolInputError("client_id is required")
        if pet_id < 0:
            raise ToolInputError("pet_id must be positive or 0")
        resolved_date_from, resolved_date_to = await _parse_date_range(
            date_from, date_to, label="date"
        )

        filters: list = [
            _filter_eq("client_id", client_id),
            _filter_eq("plus_type_document", "payment"),
        ]
        if resolved_date_from:
            filters.append(_filter_gte("create_date", _day_start(resolved_date_from)))
        if resolved_date_to:
            filters.append(_filter_lt("create_date", _next_day_start(resolved_date_to)))
        if pet_id:
            invoice_ids = await _invoice_ids_for_client_pet(client_id, pet_id)
            if not invoice_ids:
                return {
                    "success": True,
                    "data": _result_metadata(
                        rows=[],
                        total=0,
                        limit=limit,
                        offset=offset,
                        client_id=client_id,
                        pet_id=pet_id,
                        date_from=resolved_date_from,
                        date_to=resolved_date_to,
                    ),
                }
            filters.extend([
                _filter_eq("minus_type_document", "invoice"),
                _filter_in("minus_document_id", invoice_ids),
            ])

        response = await crud_list(
            "/rest/api/closingOfInvoices",
            limit=limit,
            offset=offset,
            sort=sort,
            filters=filters,
        )
        rows, total = _extract_entity_rows(response, "closingOfInvoices")
        success = response.get("success", True) if isinstance(response, dict) else True
        if success is False:
            return {
                "success": False,
                "message": response.get("message") or "closingOfInvoices lookup failed",
                "data": _result_metadata(
                    rows=rows,
                    total=total,
                    limit=limit,
                    offset=offset,
                    client_id=client_id,
                    pet_id=pet_id,
                    date_from=resolved_date_from,
                    date_to=resolved_date_to,
                ),
            }
        return {
            "success": success,
            "data": _result_metadata(
                rows=rows,
                total=total,
                limit=limit,
                offset=offset,
                client_id=client_id,
                pet_id=pet_id,
                date_from=resolved_date_from,
                date_to=resolved_date_to,
            ),
        }

    @mcp.tool
    async def get_payment_by_id(payment_id: int) -> dict:
        """Get a payment record by its unique ID.

        Args:
            payment_id: Unique numeric ID of the payment.
        """
        return await crud_get_by_id("/rest/api/payment", payment_id)

    @mcp.tool
    async def get_closing_of_invoices(
        limit: LimitParam = 20,
        offset: int = 0,
        invoice_id: int = 0,
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List invoice closing records (payments applied to invoices).

        An invoice can occur on either document side; use `invoice_id` rather
        than guessing from minus/plus fields.

        Args:
            limit: Max records to return.
            offset: Pagination offset. With invoice_id it is applied after both
                document sides are merged.
            invoice_id: Optional invoice ID. Searches both plus and minus
                document sides, merges results, and removes duplicate IDs.
            filter/sort: Optional raw clauses. Allowed properties for both: client_id,
                create_date, id, minus_amount, minus_document_id,
                minus_type_document, plus_amount, plus_document_id,
                plus_type_document.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        if not invoice_id:
            return await crud_list(
                "/rest/api/closingOfInvoices", limit=limit, offset=offset, sort=sort, filters=filter,
                allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["closingOfInvoices"],
            )
        _reject_closing_invoice_filter_conflict(filter)
        base_filters = list(filter or [])
        effective_sort = total_order_sort(
            sort, FILTER_FIELDS_BY_ENTITY["closingOfInvoices"],
        )
        minus, plus = await asyncio.gather(
            paginate_all(
                "/rest/api/closingOfInvoices", page_size=100,
                entity_key="closingOfInvoices", sort=effective_sort,
                filters=base_filters + [_filter_eq("minus_document_id", invoice_id)],
                allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["closingOfInvoices"],
            ),
            paginate_all(
                "/rest/api/closingOfInvoices", page_size=100,
                entity_key="closingOfInvoices", sort=effective_sort,
                filters=base_filters + [_filter_eq("plus_document_id", invoice_id)],
                allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["closingOfInvoices"],
            ),
        )
        seen_ids: set[int] = set()
        merged: list[dict] = []
        for row in minus[0] + plus[0]:
            row_id = normalize_record_id(row.get("id"), label="closingOfInvoices")
            if row_id not in seen_ids:
                seen_ids.add(row_id)
                normalized_row = dict(row)
                normalized_row["id"] = row_id
                merged.append(normalized_row)
        merged = sort_records(merged, effective_sort)
        return {
            "success": True,
            "data": {
                "closingOfInvoices": merged[offset:offset + limit],
                "totalCount": len(merged),
                "limited": False,
            }
        }

    @mcp.tool
    async def get_closing_of_invoice_by_id(closing_id: int) -> dict:
        """Get an invoice closing record by its unique ID.

        Args:
            closing_id: Unique numeric ID of the closing record.
        """
        return await crud_get_by_id("/rest/api/closingOfInvoices", closing_id)

    @mcp.tool
    async def get_invoice_documents(
        invoice_id: int,
        limit: LimitParam = 50,
        offset: int = 0,
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List line items (goods/services) within a specific invoice.

        For positions across a date period, use get_invoice_documents_by_period
        instead of making one call per invoice.

        Args:
            invoice_id: ID of the parent invoice.
            limit: Max records to return.
            offset: Pagination offset.
            filter: Extra filters; do not pass invoice_id/invoiceId/documentId/document_id.
                Use the invoice_id argument for parent invoice filtering.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        _reject_invoice_document_parent_filters(filter)
        combined_filters: list = list(filter or [])
        combined_filters.append(_filter_eq("document_id", invoice_id))
        payload = await crud_list(
            "/rest/api/invoiceDocument", limit=limit, offset=offset,
            sort=sort, filters=combined_filters,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["invoiceDocument"],
        )
        return _with_invoice_title_guidance(payload)

    @mcp.tool
    async def get_invoice_documents_by_period(
        date_from: str,
        date_to: str,
        clinic_id: int = 0,
        status: str = "",
        doctor_id: int = 0,
        limit: LimitParam = 50,
        offset: int = 0,
        good_id: PositiveReferenceIdParam | None = None,
        good_ids: _PeriodGoodIds | None = None,
    ) -> dict:
        """List invoice line items for an inclusive clinic-date period.

        Domain synonyms: invoice = счёт; invoice document = позиция счёта,
        товар или услуга; period = период.

        This bounded alternative to per-invoice calls reads invoices first and
        then fetches their positions in safe document_id IN batches. It makes
        at most 1000 upstream GETs over up to 1800 seconds; if insufficient, it returns
        limited=true and asks to narrow the period rather than pretending an
        incomplete scan is pageable.

        Args:
            good_id: Filter positions by one Vetmanager good or service ID.
            good_ids: Filter positions by any of 1–20 good or service IDs.
                Use either good_id or good_ids. Omit both to list all positions.
        """
        if good_id is not None and good_ids is not None:
            raise ToolInputError("Provide either good_id or good_ids, not both.")
        if good_id is not None:
            requested_goods = {good_id}
            good_filters = [_filter_eq("good_id", good_id)]
        elif good_ids is not None:
            requested_goods = set(good_ids)
            good_filters = [_filter_in("good_id", list(dict.fromkeys(good_ids)))]
        else:
            requested_goods = set()
            good_filters = []

        resolved_from, resolved_to = await _parse_date_range(
            date_from, date_to, label="date", clinic_id=clinic_id
        )
        if not resolved_from or not resolved_to:
            raise ToolInputError("date_from and date_to are required")
        if offset < 0:
            raise ToolInputError("offset must be 0 or greater")
        if status and status not in _INVOICE_STATUSES:
            raise ToolInputError(
                f"status must be one of {sorted(_INVOICE_STATUSES)}, got '{status}'"
            )

        invoice_filters = [
            _filter_gte("invoice_date", _day_start(resolved_from)),
            _filter_lt("invoice_date", _next_day_start(resolved_to)),
        ]
        if clinic_id:
            invoice_filters.append(_filter_eq("clinic_id", clinic_id))
        if status:
            invoice_filters.append(_filter_eq("status", status))
        if doctor_id:
            invoice_filters.append(_filter_eq("doctor_id", doctor_id))

        calls = 0
        deadline = monotonic() + _INVOICE_DOCUMENT_PERIOD_TIME_BUDGET_SECONDS

        async def period_page(path: str, **kwargs) -> dict | None:
            nonlocal calls
            remaining = deadline - monotonic()
            if remaining <= 0:
                return None
            calls += 1
            try:
                return await asyncio.wait_for(crud_list(
                    path, max_offset=_INVOICE_DOCUMENT_PERIOD_CALL_BUDGET * _INVOICE_DOCUMENT_PERIOD_PAGE_SIZE,
                    **kwargs,
                ), timeout=remaining)
            except asyncio.TimeoutError:
                return None

        invoice_offset = 0
        invoices: list[dict] = []
        seen_invoice_pages: set[tuple[int, ...]] = set()
        invoice_sort = [
            {"property": "invoice_date", "direction": "ASC"},
            {"property": "id", "direction": "ASC"},
        ]
        while True:
            if calls >= _INVOICE_DOCUMENT_PERIOD_CALL_BUDGET:
                return _period_limited_result(calls=calls, reason="upstream_call_budget")
            response = await period_page(
                "/rest/api/invoice", limit=_INVOICE_DOCUMENT_PERIOD_PAGE_SIZE,
                offset=invoice_offset, sort=invoice_sort, filters=invoice_filters,
                allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["invoice"],
            )
            if response is None:
                return _period_limited_result(calls=calls, reason="time_budget")
            rows, total = _extract_period_rows(response, "invoice", "/rest/api/invoice")
            _reject_repeated_full_period_page(rows, seen_invoice_pages, "invoice")
            invoices.extend(rows)
            if not rows:
                if total is not None and len(invoices) < total:
                    raise reportable_error("invoice pagination ended before totalCount")
                break
            invoice_offset += len(rows)
            if (total is not None and invoice_offset >= total) or (
                total is None and len(rows) < _INVOICE_DOCUMENT_PERIOD_PAGE_SIZE
            ):
                break

        invoice_dates = {
            invoice_id: row.get("invoice_date")
            for row in invoices
            if (invoice_id := _coerce_invoice_id(row.get("id"))) is not None
        }
        positions: list[dict] = []
        seen_document_pages: set[tuple[int, ...]] = set()
        seen_document_ids: set[int] = set()
        document_sort = [
            {"property": "document_id", "direction": "ASC"},
            {"property": "id", "direction": "ASC"},
        ]
        for batch in _period_invoice_id_batches(list(invoice_dates), document_sort, good_filters):
            batch_ids = set(batch)
            document_filters = [_filter_in("document_id", batch), *good_filters]
            document_offset = 0
            while True:
                if calls >= _INVOICE_DOCUMENT_PERIOD_CALL_BUDGET:
                    return _period_limited_result(calls=calls, reason="upstream_call_budget")
                response = await period_page(
                    "/rest/api/invoiceDocument", limit=_INVOICE_DOCUMENT_PERIOD_PAGE_SIZE,
                    offset=document_offset, sort=document_sort,
                    filters=document_filters,
                )
                if response is None:
                    return _period_limited_result(calls=calls, reason="time_budget")
                rows, total = _extract_period_rows(
                    response, "invoiceDocument", "/rest/api/invoiceDocument",
                )
                _reject_repeated_full_period_page(
                    rows, seen_document_pages, "invoiceDocument",
                )
                if requested_goods:
                    for row in rows:
                        if (
                            row["document_id"] not in batch_ids
                            or normalize_record_id(row.get("good_id"), label="invoiceDocument.good_id")
                            not in requested_goods
                        ):
                            raise reportable_error(
                                "invoiceDocument response does not match the requested invoice and goods filters"
                            )
                for row in rows:
                    position_id = row["id"]
                    if position_id in seen_document_ids:
                        raise reportable_error(
                            "Cannot confirm invoice positions: repeated invoiceDocument id. "
                            "Check the invoice positions before calculating totals."
                        )
                    seen_document_ids.add(position_id)
                for row in rows:
                    invoice_id = row["document_id"]
                    if invoice_id in invoice_dates:
                        positions.append({
                            **row,
                            "invoice_id": invoice_id,
                            "invoice_date": invoice_dates[invoice_id],
                        })
                if not rows:
                    if total is not None and document_offset < total:
                        raise reportable_error(
                            "invoiceDocument pagination ended before totalCount"
                        )
                    break
                document_offset += len(rows)
                if (total is not None and document_offset >= total) or (
                    total is None and len(rows) < _INVOICE_DOCUMENT_PERIOD_PAGE_SIZE
                ):
                    break

        positions = sort_records(positions, [
            {"property": "invoice_date", "direction": "ASC"},
            {"property": "invoice_id", "direction": "ASC"},
            {"property": "id", "direction": "ASC"},
        ])
        page = positions[offset:offset + limit]
        next_offset = offset + len(page) if offset + len(page) < len(positions) else None
        return _with_invoice_title_guidance({
            "data": {
                "invoiceDocument": page,
                "totalCount": len(positions),
                "limited": False,
                "upstream_calls": calls,
                "next_offset": next_offset,
            }
        })

    @mcp.tool
    async def get_invoice_document_by_id(doc_id: int) -> dict:
        """Get a single invoice line item by its unique ID.

        Args:
            doc_id: Unique numeric ID of the invoice document.
        """
        payload = await crud_get_by_id("/rest/api/invoiceDocument", doc_id)
        return _with_invoice_title_guidance(payload)

    @mcp.tool
    async def get_cash_expense_orders(
        start_at: str,
        end_before: str,
        operation_type_id: PositiveReferenceIdParam,
        limit: LimitParam = 20,
        after_id: PositiveReferenceIdParam | None = None,
    ) -> dict:
        """List cash expense orders (расходные кассовые ордера) by operation ID and order date.

        Use RFC 3339 bounds with an explicit offset and seconds. The start is included
        and the end is excluded. Returned dates are in UTC. For the next page, keep
        the filters and use next_after_id. An empty page leaves the operation ID
        unverified. Orders describe documents and their status, not proof of payment.
        """
        start = _cash_expense_period_bound(start_at)
        end = _cash_expense_period_bound(end_before)
        if start >= end:
            raise ToolInputError("The start of the period must precede its end.")
        filters = [
            _filter_eq("operation_type_id", operation_type_id),
            _filter_gte("date", start),
            _filter_lt("date", end),
        ]
        if after_id is not None:
            filters.append(_filter_gt("id", after_id))
        response = await crud_list(
            _CASH_EXPENSE_PATH, limit=limit, offset=0, filters=filters,
            sort=[{"property": "id", "direction": "ASC"}],
        )
        rows, total = extract_list_page(response, endpoint=_CASH_EXPENSE_PATH, entity_key="cassarashod")
        if total is None or len(rows) != min(limit, total):
            raise _cash_expense_page_error()

        lower = start.replace(" ", "T") + "Z"
        upper = end.replace(" ", "T") + "Z"
        orders = []
        last_id = after_id or 0
        for row in rows:
            order_id = normalize_record_id(row.get("id"), label="cash expense order")
            operation_id = normalize_record_id(row.get("operation_type_id"), label="cash expense operation")
            date_value = _cash_expense_rest_date(row.get("date"))
            status = row.get("status")
            if (
                order_id <= last_id or operation_id != operation_type_id
                or not lower <= date_value < upper
                or not isinstance(status, str) or status not in _PAYMENT_STATUSES
            ):
                raise _cash_expense_page_error()
            if "summa" not in row or "summa_cashless" not in row:
                raise _cash_expense_page_error()
            document_date = row.get("document_date")
            orders.append({
                "id": order_id,
                "date": date_value,
                "document_date": _cash_expense_rest_date(document_date) if document_date is not None else None,
                "status": status,
                "operation_type_id": operation_id,
                "summa": _cash_expense_amount(row["summa"]),
                "summa_cashless": _cash_expense_amount(row["summa_cashless"]),
            })
            last_id = order_id
        complete = len(orders) == total
        return {
            "orders": orders,
            "complete": complete,
            "next_after_id": None if complete else last_id,
            "operation_type_status": "observed" if orders else "unverified",
        }

    @mcp.tool
    async def get_cassas(
        limit: LimitParam = 20,
        offset: int = 0,
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List cash registers (cassas) in the clinic.

        Args:
            limit: Max records to return.
            offset: Pagination offset.
            filter/sort: Optional raw clauses. Allowed properties for both: assigned_user_id,
                cashless_to_cassa_id, client_cass, clinic_id,
                has_unfinished_docs, id, inventarization_date, is_blocked,
                is_system, main_cassa, operating_cassa_id, show_in_cashflow,
                status, summa_cash, summa_cashless, title, type.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        return await crud_list(
            "/rest/api/cassa", limit=limit, offset=offset, sort=sort, filters=filter,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["cassa"],
        )

    @mcp.tool
    async def get_cassa_by_id(cassa_id: int) -> dict:
        """Get a cash register by its unique ID.

        Args:
            cassa_id: Unique numeric ID of the cash register.
        """
        return await crud_get_by_id("/rest/api/cassa", cassa_id)

    @mcp.tool
    async def get_cassa_closes(
        limit: LimitParam = 20,
        offset: int = 0,
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List cash register closing records.

        Args:
            limit: Max records to return.
            offset: Pagination offset.
            filter/sort: Optional raw clauses. Allowed properties for both: amount,
                amount_cashless, closed_user_id, date, id, id_cassa, status.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        return await crud_list(
            "/rest/api/cassaclose", limit=limit, offset=offset, sort=sort, filters=filter,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["cassaclose"],
        )

    @mcp.tool
    async def get_cassa_close_by_id(close_id: int) -> dict:
        """Get a cash register closing record by its unique ID.

        Args:
            close_id: Unique numeric ID of the closing record.
        """
        return await crud_get_by_id("/rest/api/cassaclose", close_id)
