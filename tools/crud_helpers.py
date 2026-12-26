"""Thin CRUD helpers that eliminate boilerplate in tool modules.

Each helper encapsulates VetmanagerClient instantiation and the HTTP call.
Tool functions keep their own @mcp.tool decorators, docstrings, signatures,
and payload-building logic — only the final HTTP invocation is delegated here.

All CRUD calls are instrumented — endpoint+method serve as a per-tool
proxy label for `vetmanager_tool_call_latency_seconds` and
`vetmanager_tool_calls_total{outcome=success|error}`.
"""

import json
from functools import cmp_to_key
from typing import Any, Callable, TypeVar

from exceptions import ToolInputError, invariant_error, reportable_error
from filters import (
    as_dict_list, build_list_query_params, validate_filter_properties,
    validate_sort_properties,
)
from service_metrics import instrument_call as _instrumented_call
from vetmanager_client import VetmanagerClient

T = TypeVar("T")



def total_order_sort(
    sort: list[dict] | None,
    allowed_properties: frozenset[str] | None = None,
) -> list[dict]:
    """Validate a sort and append a unique id tie-breaker when absent."""
    if allowed_properties is not None:
        validate_sort_properties(sort, allowed_properties)
    normalized: list[dict] = []
    for item in sort or []:
        if not isinstance(item, dict) or not isinstance(item.get("property"), str):
            raise ToolInputError("Each sort item must contain a property")
        direction = str(item.get("direction", "ASC")).upper()
        if direction not in {"ASC", "DESC"}:
            raise ToolInputError("Sort direction must be ASC or DESC")
        normalized.append({"property": item["property"], "direction": direction})
    if not any(item["property"] == "id" for item in normalized):
        normalized.append({"property": "id", "direction": "ASC"})
    return normalized


def _sortable_value(value: object) -> tuple:
    if isinstance(value, bool):
        return (0, int(value))
    if isinstance(value, (int, float)):
        return (1, float(value))
    if isinstance(value, str):
        return (2, value.casefold(), value)
    return (3, type(value).__name__, str(value))


def sort_records(records: list[dict], sort: list[dict]) -> list[dict]:
    """Sort merged API rows deterministically, keeping null values last."""
    def compare(left: dict, right: dict) -> int:
        for item in sort:
            left_value = left.get(item["property"])
            right_value = right.get(item["property"])
            if left_value is None or right_value is None:
                result = (left_value is None) - (right_value is None)
            else:
                left_key = _sortable_value(left_value)
                right_key = _sortable_value(right_value)
                result = (left_key > right_key) - (left_key < right_key)
                if item["direction"] == "DESC":
                    result = -result
            if result:
                return result
        return 0

    return sorted(records, key=cmp_to_key(compare))


def normalize_record_id(value: object, *, label: str) -> int:
    """Return an upstream integer-like record id or fail closed."""
    if isinstance(value, bool):
        raise reportable_error(f"invalid record id in {label} response")
    if isinstance(value, int) and value > 0:
        return value
    if isinstance(value, str) and value.isdecimal() and int(value) > 0:
        return int(value)
    raise reportable_error(f"invalid record id in {label} response")


def _page_fingerprint(records: list[dict]) -> str:
    """Prefer stable integer-like ids; fall back for non-standard entities."""
    record_ids: list[int] = []
    for record in records:
        value = record.get("id")
        if isinstance(value, bool):
            break
        if isinstance(value, int) and value > 0:
            record_ids.append(value)
            continue
        if isinstance(value, str) and value.isdecimal() and int(value) > 0:
            record_ids.append(int(value))
            continue
        break
    else:
        return "ids:" + json.dumps(sorted(record_ids), separators=(",", ":"))
    return "rows:" + json.dumps(
        records, sort_keys=True, default=str, separators=(",", ":"),
    )


def extract_list_page(
    response: object,
    *,
    endpoint: str,
    entity_key: str,
) -> tuple[list[dict], int | None]:
    """Validate one successful list envelope without leaking its message."""
    if not isinstance(response, dict) or response.get("success") is not True:
        raise reportable_error(f"upstream list request failed for {endpoint}")
    data = response.get("data")
    if not isinstance(data, dict):
        raise reportable_error(f"malformed upstream list response for {endpoint}")
    records = data.get(entity_key)
    if not isinstance(records, list) or any(not isinstance(row, dict) for row in records):
        raise reportable_error(f"malformed {entity_key} rows from {endpoint}")
    raw_total = data.get("totalCount")
    total = (
        raw_total
        if isinstance(raw_total, int) and not isinstance(raw_total, bool) and raw_total >= 0
        else None
    )
    return records, total


def unwrap_single_record(response: dict, *entity_keys: str) -> dict | None:
    """Return one entity record from a Vetmanager GET-by-id response.

    Controllers do not consistently case their singleton container keys
    (for example, ``medicalCards`` versus ``admission``).  Callers provide
    the API-confirmed key(s), avoiding an unsafe fallback to response metadata.
    """
    data = response.get("data") if isinstance(response, dict) else None
    if not isinstance(data, dict):
        return None
    for entity_key in entity_keys:
        record = data.get(entity_key)
        if isinstance(record, dict):
            return record
    return None


async def crud_list(
    endpoint: str,
    *,
    limit: int,
    offset: int,
    sort: list[dict] | None = None,
    filters: list[dict] | None = None,
    extra: dict[str, Any] | None = None,
    allowed_filter_properties: frozenset[str] | None = None,
    max_offset: int = 10_000,
    fresh: bool = False,
) -> dict:
    """Build query params and GET a list endpoint."""
    if allowed_filter_properties is not None:
        validate_filter_properties(filters, allowed_filter_properties)
        validate_sort_properties(sort, allowed_filter_properties)
    params = build_list_query_params(
        limit=limit,
        offset=offset,
        sort=sort,
        filters=filters,
        extra=extra,
        max_offset=max_offset,
    )
    async def request() -> dict:
        if fresh:
            return await VetmanagerClient().get(endpoint, params=params, fresh=True)
        return await VetmanagerClient().get(endpoint, params=params)

    return await _instrumented_call(
        endpoint,
        "GET",
        request,
        operation="list",
    )


async def crud_get_by_id(endpoint: str, entity_id: int, *, fresh: bool = False) -> dict:
    """GET a single entity by ID."""
    return await _instrumented_call(
        endpoint,
        "GET",
        lambda: VetmanagerClient().get(f"{endpoint}/{entity_id}", fresh=fresh),
        operation="get_by_id",
    )


async def crud_create(endpoint: str, payload: dict) -> dict:
    """POST a new entity."""
    return await _instrumented_call(
        endpoint,
        "POST",
        lambda: VetmanagerClient().post(endpoint, json=payload),
        operation="create",
    )


async def crud_update(
    endpoint: str, entity_id: int, payload: dict, *, client: VetmanagerClient | None = None,
) -> dict:
    """PUT an updated entity."""
    return await _instrumented_call(
        endpoint,
        "PUT",
        lambda: (client or VetmanagerClient()).put(f"{endpoint}/{entity_id}", json=payload),
        operation="update",
    )


async def crud_delete(endpoint: str, entity_id: int) -> dict:
    """DELETE an entity by ID."""
    return await _instrumented_call(
        endpoint,
        "DELETE",
        lambda: VetmanagerClient().delete(f"{endpoint}/{entity_id}"),
        operation="delete",
    )


async def paginate_all(
    endpoint: str,
    *,
    filters: list | None = None,
    extra: dict[str, Any] | None = None,
    sort: list[dict] | None = None,
    allowed_filter_properties: frozenset[str] | None = None,
    page_size: int = 100,
    entity_key: str,
    max_rows: int | None = 10_000,
    max_calls: int = 1_000,
    call_budget_error: str | None = None,
    on_page: Callable[[list[dict]], None] | None = None,
    collect: bool = True,
    keyset_id: bool = False,
    require_complete_count: bool = False,
    on_initial_total_count: Callable[[int], None] | None = None,
    fresh: bool = False,
) -> tuple[list[dict], int]:
    """Fetch all pages of a list endpoint.

    Args:
        extra: Query parameters repeated unchanged on every page.
        max_rows: Hard cap on total rows fetched (default 10_000). Raises
            ToolError if totalCount (or collected rows) exceeds the cap —
            prevents runaway memory use on pathologically large result sets.
            Pass `None` to disable the cap (only for operationally-bounded
            callers that know the result set is limited by other constraints).
        on_page: Optional synchronous consumer of each validated page.
        collect: False keeps only the current page in memory; requires on_page.
        call_budget_error: Caller-specific safe message on max_calls exhaustion.
        keyset_id: Scan by ascending id with offset=0 on every request. Only
            internal bounded callers should enable this mode.
        require_complete_count: In keyset mode, require each page's totalCount
            to equal the initial count minus already scanned rows. Opt in for
            aggregates that must not present an unverifiable partial result.
        on_initial_total_count: Receive the verified count from the first page.
        fresh: Bypass cached responses on every page.

    Returns:
        Tuple of (all_records, total_count).
    """
    if not collect and on_page is None:
        raise invariant_error("on_page is required when collect=False")
    if require_complete_count and not keyset_id:
        raise invariant_error("complete count requires keyset_id")
    vc = VetmanagerClient()
    all_records: list[dict] = []
    offset = 0
    calls = 0
    seen_pages: set[str] = set()
    if keyset_id and sort:
        raise invariant_error("keyset_id owns the id sort")
    effective_sort = total_order_sort(sort, allowed_filter_properties)

    normalized_filters = as_dict_list(filters) if filters else None
    if allowed_filter_properties is not None:
        validate_filter_properties(filters, allowed_filter_properties)
    get_options = {"fresh": True} if fresh else {}
    last_id: int | None = None
    initial_total_count: int | None = None

    while True:
        if calls >= max_calls:
            raise reportable_error(
                call_budget_error
                or f"pagination call budget exceeded for {endpoint}; narrow filters"
            )
        page_filters = normalized_filters
        if keyset_id and last_id is not None:
            page_filters = [*(normalized_filters or []),
                            {"property": "id", "operator": ">", "value": last_id}]
        params = build_list_query_params(
            limit=page_size,
            offset=0 if keyset_id else offset,
            sort=effective_sort,
            filters=page_filters,
            extra=extra,
        )

        resp = await vc.get(endpoint, params=params, **get_options)
        calls += 1
        records, page_total_count = extract_list_page(
            resp, endpoint=endpoint, entity_key=entity_key,
        )

        if require_complete_count:
            if page_total_count is None:
                raise reportable_error(
                    f"incomplete upstream totalCount for {endpoint}"
                )
            if initial_total_count is None:
                initial_total_count = page_total_count
                if on_initial_total_count is not None:
                    on_initial_total_count(initial_total_count)
            if page_total_count != initial_total_count - offset:
                raise reportable_error(
                    f"inconsistent upstream totalCount for {endpoint}"
                )

        if max_rows is not None and page_total_count is not None and page_total_count > max_rows:
            raise reportable_error(
                f"result set too large for {endpoint}: totalCount={page_total_count} "
                f"exceeds max_rows={max_rows}. Narrow your date range or filters."
            )

        if not records:
            if page_total_count is not None and (
                (keyset_id and page_total_count > 0)
                or (not keyset_id and offset < page_total_count)
            ):
                raise reportable_error(
                    f"pagination ended before totalCount for {endpoint}"
                )
            break

        fingerprint = _page_fingerprint(records)
        if fingerprint in seen_pages:
            raise reportable_error(
                f"pagination made no progress for {endpoint}"
            )
        seen_pages.add(fingerprint)

        if keyset_id:
            for record in records:
                raw_id = record.get("id")
                try:
                    current_id = int(raw_id) if not isinstance(raw_id, bool) else 0
                except (TypeError, ValueError):
                    current_id = 0
                if current_id <= (last_id or 0):
                    raise reportable_error(f"pagination id order invalid for {endpoint}")
                last_id = current_id

        if on_page is not None:
            on_page(records)
        if collect:
            all_records.extend(records)
        offset += len(records)

        if require_complete_count and initial_total_count is not None and offset > initial_total_count:
            raise reportable_error(f"incomplete upstream totalCount for {endpoint}")

        if max_rows is not None and offset > max_rows:
            raise reportable_error(
                f"result set too large for {endpoint}: accumulated "
                f"{offset} rows exceeds max_rows={max_rows}. "
                "Narrow your date range or filters."
            )

        if (
            len(records) < page_size
            and (page_total_count is None or (
                page_total_count <= len(records) if keyset_id
                else offset >= page_total_count
            ))
        ):
            break

    if require_complete_count and offset != initial_total_count:
        raise reportable_error(f"incomplete upstream totalCount for {endpoint}")
    return all_records, offset
