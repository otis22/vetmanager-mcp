import asyncio
import json
from typing import Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import StrictBool

import sale_setting_attempts as attempts
from filters import OptionalFilterList, build_list_query_params, in_ as _filter_in
from filters import FILTER_FIELDS_BY_ENTITY, eq as _filter_eq, like as _filter_like
from pet_status_confirmation import consume, issue
from tools.crud_helpers import (
    crud_create, crud_get_by_id, crud_list, crud_update, extract_list_page,
    normalize_record_id, unwrap_single_record,
)
from validators import LimitParam, PositiveReferenceIdParam, validate_list_params
from exceptions import VetmanagerError, ToolInputError, reportable_error
from vetmanager_client import VetmanagerClient


INVOICE_GOODS_PAGE_SIZE = 100
INVOICE_GOODS_MAX_PAGES = 5
INVOICE_GOODS_MAX_INSPECTED = 500
INVOICE_GOODS_MAX_TAG_IDS = 50
INVOICE_GOODS_MAX_OFFSET = 10_000
_GOOD_PATH = "/rest/api/good"
_FLAG_PURPOSE = "good-for-combination"
_CARD_FIELDS = frozenset({"id", "title", "group_id", "unit_storage_id", "is_active", "is_for_sale", "for_combination"})
_CARD_RELATIONS = frozenset({"goodSaleParams", "group", "unitStorage"})


def _data_rows(payload: dict, key: str) -> list[dict]:
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return []
    rows = data.get(key)
    return rows if isinstance(rows, list) else []


def _positive_int(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _negative_id_tag_id(value: Any) -> int | None:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return abs(number) if number < 0 else None


def _combination_tag_id(row: dict) -> int | None:
    return _positive_int(row.get("tag_id")) or _negative_id_tag_id(row.get("id"))


def _is_combination_row(row: dict) -> bool:
    if _combination_tag_id(row) is not None:
        return True
    return str(row.get("good_group") or "").strip() == "GoodsSets"


def _normalize_is_template(value: Any) -> bool | None:
    if value is True:
        return True
    if value is False:
        return False
    normalized = str(value).strip()
    if normalized == "1":
        return True
    if normalized == "0":
        return False
    return None


def _normalize_invoice_good_row(row: dict, *, tag: dict | None) -> dict:
    tag_id = _combination_tag_id(row)
    is_combination = tag_id is not None or _is_combination_row(row)
    normalized = dict(row)
    normalized["invoice_good_id"] = row.get("id")
    normalized["title"] = row.get("title") or row.get("name") or ""
    normalized["is_combination"] = is_combination
    normalized["combination_tag_id"] = tag_id
    normalized["is_template"] = (
        _normalize_is_template(tag.get("is_template")) if tag is not None else None
    ) if is_combination else False
    if tag is not None:
        normalized["combination"] = tag
    return normalized


def _invoice_card_id(invoice_good_id: object) -> int | None:
    parts = str(invoice_good_id).split("_")
    if len(parts) not in (1, 3) or any(not part.isascii() or not part.isdecimal() for part in parts):
        return None
    return _positive_int(parts[0])


async def _add_invoice_card_flags(items: list[dict]) -> None:
    standalone = [(row, _invoice_card_id(row["invoice_good_id"])) for row in items if not row["is_combination"]]
    for row, _ in standalone:
        row["for_combination"] = None
    ids = {card_id for _, card_id in standalone if card_id is not None}
    if not ids:
        return

    client = VetmanagerClient()
    params = build_list_query_params(len(ids), 0, filters=[_filter_in("id", sorted(ids))])
    flags: dict[int, bool | None] = {}
    try:
        payload = await client.get(_GOOD_PATH, params=params, cache=False, retry=False)
        if client.last_response_status_code != 200:
            return
        cards, total = extract_list_page(payload, endpoint=_GOOD_PATH, entity_key="good")
        if len(cards) > len(ids) or (total is not None and total != len(cards)):
            return
        for card in cards:
            card_id = normalize_record_id(card.get("id"), label="good")
            if card_id not in ids or card_id in flags:
                return
            flag = str(card.get("for_combination"))
            flags[card_id] = (flag == "1") if flag in ("0", "1") else None
    except (VetmanagerError, ToolError, json.JSONDecodeError, UnicodeDecodeError):
        return

    for row, card_id in standalone:
        if card_id is not None:
            row["for_combination"] = flags.get(card_id)


async def _vm_get(path: str, *, params: dict[str, Any] | None = None) -> dict:
    try:
        return await VetmanagerClient().get(path, params=params)
    except VetmanagerError as exc:
        raise reportable_error(str(exc)) from None


def combination_price_query(tag_id: int, qty: float, clinic_id: int) -> dict:
    return {"good_id": f"-{tag_id}", "tag_id": tag_id, "qty": qty, "clinic_id": clinic_id}


async def _fetch_good_tags(
    tag_ids: list[int],
    *,
    clinic_id: int,
    warnings: list[str],
) -> dict[int, dict]:
    if not tag_ids:
        return {}
    limited_ids = tag_ids[:INVOICE_GOODS_MAX_TAG_IDS]
    if len(tag_ids) > INVOICE_GOODS_MAX_TAG_IDS:
        warnings.append(
            f"goodTag enrichment capped at {INVOICE_GOODS_MAX_TAG_IDS} tag IDs; "
            "extra combination rows are treated as ambiguous."
        )
    filters = [{"property": "id", "value": limited_ids, "operator": "IN"}]
    try:
        payload = await _vm_get(
            "/rest/api/goodTag",
            params={
                "limit": len(limited_ids),
                "offset": 0,
                "clinic_id": clinic_id,
                "filter": json.dumps(filters, separators=(",", ":"), ensure_ascii=False),
            },
        )
    except ToolError as exc:
        warnings.append(f"goodTag enrichment failed: {exc}")
        return {}
    result: dict[int, dict] = {}
    for tag in _data_rows(payload, "goodTag"):
        tag_id = _positive_int(tag.get("id"))
        if tag_id is None:
            continue
        normalized = dict(tag)
        normalized["is_template"] = _normalize_is_template(tag.get("is_template"))
        result[tag_id] = normalized
    return result


async def _check_sale_readiness(creation: dict, clinic_id: int | None) -> dict:
    data = creation.get("data")
    good = None
    if isinstance(data, dict) and ("totalCount" not in data or str(data["totalCount"]) == "1"):
        good = data.get("good")
    if isinstance(good, list) and len(good) == 1:
        good = good[0]
    readiness: dict[str, Any] = {"status": "check_failed", "good_id": None, "clinic_id": clinic_id}
    try:
        good_id = normalize_record_id(good.get("id") if isinstance(good, dict) else None, label="good")
    except (ToolError, ValueError):
        return {
            **readiness,
            "message": "Creation succeeded without a usable card ID. Find the existing card before taking further action.",
        }
    readiness["good_id"] = good_id
    readiness["message"] = (
        "Card created. Check its sale parameters with get_good_sale_params for the intended branch."
    )
    try:
        clinics_path = "/rest/api/clinics"
        branch_filters = [_filter_eq("status", "ACTIVE")]
        if clinic_id is not None:
            branch_filters.append(_filter_eq("id", clinic_id))
        branch_payload = await crud_list(
            clinics_path, limit=2, offset=0, filters=branch_filters, fresh=True,
        )
        branches, count = extract_list_page(branch_payload, endpoint=clinics_path, entity_key="clinics")
        if count != 1 or len(branches) != 1 or branches[0].get("status") != "ACTIVE":
            return readiness
        branch_id = normalize_record_id(branches[0].get("id"), label="clinics")
        if clinic_id is not None and branch_id != clinic_id:
            return readiness
        readiness["clinic_id"] = branch_id

        sale_path = "/rest/api/goodSaleParam"
        sale_payload = await crud_list(
            sale_path, limit=1, offset=0, fresh=True, filters=[
                _filter_eq("good_id", good_id), _filter_eq("clinic_id", branch_id),
                _filter_eq("status", "active"),
            ],
        )
        options, total = extract_list_page(sale_payload, endpoint=sale_path, entity_key="goodSaleParam")
        if total is None or len(options) != min(total, 1):
            return readiness
        if not options:
            return {
                **readiness, "status": "missing",
                "message": "An active sale parameter in this branch is required to add this card to an invoice.",
            }
        option = options[0]
        if (normalize_record_id(option.get("good_id"), label="goodSaleParam.good_id") != good_id
                or normalize_record_id(option.get("clinic_id"), label="goodSaleParam.clinic_id") != branch_id
                or option.get("status") != "active"):
            return readiness
        sale_param_id = normalize_record_id(option.get("id"), label="goodSaleParam")
        flag_fields = ("is_active", "is_for_sale")
        flags = tuple(str(good.get(field)) for field in flag_fields)
        if any(flag not in ("0", "1") for flag in flags):
            card_payload = await crud_get_by_id("/rest/api/good", good_id, fresh=True)
            if not isinstance(card_payload, dict) or card_payload.get("success") is not True:
                return readiness
            card_data = card_payload.get("data")
            if not isinstance(card_data, dict) or str(card_data.get("totalCount", 1)) != "1":
                return readiness
            good = unwrap_single_record(card_payload, "good")
            if good is None or normalize_record_id(good.get("id"), label="good") != good_id:
                return readiness
            flags = tuple(str(good.get(field)) for field in flag_fields)
            if any(flag not in ("0", "1") for flag in flags):
                return readiness
        if "0" in flags:
            return {
                **readiness, "status": "missing",
                "message": "The card must be active and enabled for sale before it can be added to an invoice.",
            }
        return {
            **readiness, "status": "ready", "sale_param_id": sale_param_id,
            "message": "An active sale option was verified in this branch.",
        }
    except (VetmanagerError, ToolError, ValueError):
        return readiness


async def read_catalog_good_group(group_id: int) -> dict:
    """Read an identified catalog group and confirm its title and type."""
    result = await crud_get_by_id("/rest/api/GoodGroup", group_id, fresh=True)
    group = unwrap_single_record(result, "goodGroup")
    if group is None or result.get("success") is not True:
        raise ToolInputError(f"Не удалось подтвердить группу прайса №{group_id}.")
    if normalize_record_id(group.get("id"), label="GoodGroup") != group_id:
        raise ToolInputError(f"Ветменеджер вернул другую группу вместо группы №{group_id}.")
    title = group.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ToolInputError(f"Не удалось подтвердить название группы прайса №{group_id}.")
    kind = group.get("is_service")
    if type(kind) is not int or kind not in (0, 1):
        raise ToolInputError(f"Не удалось подтвердить тип группы «{title}» (№{group_id}).")
    return group


async def _should_transfer_good(good_id: int, target_group_id: int) -> bool:
    if target_group_id < 0:
        raise ToolInputError("Укажите положительный ID группы прайса.")
    result = await crud_get_by_id("/rest/api/good", good_id, fresh=True)
    good = unwrap_single_record(result, "good")
    if good is None or result.get("success") is not True:
        raise ToolInputError(f"Не удалось подтвердить карточку позиции №{good_id}.")
    if normalize_record_id(good.get("id"), label="good") != good_id:
        raise ToolInputError(f"Ветменеджер вернул другую карточку вместо позиции №{good_id}.")
    if good.get("group_id") in (None, 0, "0"):
        raise ToolInputError(f"Не удалось подтвердить текущую группу позиции №{good_id}.")
    source_group_id = normalize_record_id(good["group_id"], label="current group")
    if target_group_id == source_group_id:
        return False
    source = await read_catalog_good_group(source_group_id)
    target = await read_catalog_good_group(target_group_id)
    if source["is_service"] != target["is_service"]:
        labels = ("товары", "услуги")
        raise ToolInputError(
            f"Нельзя перенести позицию из группы «{source['title']}» ({labels[source['is_service']]}) "
            f"в группу «{target['title']}» ({labels[target['is_service']]}). Выберите группу того же типа."
        )
    return True


async def _flag_snapshot(good_id: int) -> dict:
    client = VetmanagerClient()
    result = await client.get(f"{_GOOD_PATH}/{good_id}", cache=False)
    card = unwrap_single_record(result, "good")
    if (client.last_response_status_code != 200 or card is None or result.get("success") is not True
            or str(card.get("id")) != str(good_id) or not _CARD_FIELDS <= card.keys()
            or not isinstance(card["title"], str) or not card["title"].strip()):
        raise reportable_error(f"Ветменеджер вернул неполную или другую карточку вместо позиции №{good_id}.")
    flag = str(card["for_combination"])
    if flag not in ("0", "1"):
        raise reportable_error(f"Ветменеджер не подтвердил признак «Для комбинаций» у позиции №{good_id}.")
    return {key: int(flag) if key == "for_combination" else value
            for key, value in card.items() if key not in _CARD_RELATIONS}


async def _check_card_attempt(good_id: int, *, reconcile_flag: bool = False) -> None:
    pending = await attempts.pending(good_id, kind="good_flag")
    if pending is None or (not pending.dispatched and await attempts.abandon_expired(pending)):
        return
    if (reconcile_flag and pending.kind == "good_flag" and pending.dispatched and pending.uncertain
            and pending.acknowledged and pending.terminal_status == 201):
        card = await _flag_snapshot(good_id)
        if (pending.terminal_receipt == _flag_receipt(good_id, card["for_combination"])
                and attempts.state_digest({"row": card}, pending.kind) == pending.expected_digest
                and await VetmanagerClient().invalidate_cached_reads(_GOOD_PATH)):
            await attempts.release(pending)
            return
    raise ToolInputError("Исход записи карточки ещё не подтверждён. Сначала сверьте предыдущую попытку.")


def _flag_receipt(good_id: int, flag: int) -> str:
    return json.dumps({"good_id": good_id, "for_combination": flag})


def _card_write_record(receipt: object, good_id: int, *, allow_flat: bool = False) -> dict | None:
    data = receipt.get("data") if isinstance(receipt, dict) else None
    if not isinstance(data, dict):
        return None
    expected_id = str(good_id)
    for envelope in (receipt, data):
        if str(envelope.get("id", good_id)) != expected_id or str(envelope.get("totalCount", 1)) != "1":
            return None
    record = data.get("good", data if allow_flat else None)
    if not isinstance(record, dict) or str(record.get("id")) != expected_id:
        return None
    return record


def _card_write_uncertain(client: VetmanagerClient) -> bool:
    status = client.last_response_status_code
    return client.write_dispatch_started and (status is None or status == 408 or not 400 <= status < 500)


async def _reserve_good_card(good_id: int, card: dict, target: dict, kind: str) -> attempts.SaleSettingAttempt:
    attempt = await attempts.claim({"row": card}, target, kind)
    try:
        if kind == "good_flag":
            current = await _flag_snapshot(good_id)
            if attempts.state_digest({"row": current}, kind) != attempt.before_digest:
                raise ToolInputError("Карточка изменилась. Выполните предпросмотр заново.")
        await attempts.mark_dispatched(attempt)
    except BaseException:
        await asyncio.shield(attempts.release(attempt))
        raise
    return attempt


async def _write_reserved_card(
    good_id: int, target: dict, attempt: attempts.SaleSettingAttempt, client: VetmanagerClient,
) -> dict:
    try:
        return await crud_update(_GOOD_PATH, good_id, target, client=client)
    except BaseException:
        if not _card_write_uncertain(client):
            await asyncio.shield(attempts.release(attempt))
        elif attempt.kind == "good_flag":
            await asyncio.shield(client.invalidate_cached_reads(_GOOD_PATH))
        raise


def register(mcp: FastMCP) -> None:

    @mcp.tool
    async def search_invoice_goods(
        query: str = "",
        clinic_id: int = 1,
        limit: LimitParam = 20,
        offset: int = 0,
        category_id: int = 0,
        include_template_combinations: bool = False,
    ) -> dict:
        """Search goods, services, and ordinary combinations for an invoice.

        Args:
            query: Text search mapped to Vetmanager search_query.
            clinic_id: Clinic ID for prices and availability context.
            limit: Max accepted rows to return (1-100).
            offset: Upstream offset for invoice-ready catalog pagination.
            category_id: Optional service/category ID.
            include_template_combinations: Include template combinations too.
                False by default so ordinary invoice combinations are shown
                while templates are filtered after goodTag enrichment.
        """
        validate_list_params(limit, offset)
        if clinic_id <= 0:
            raise ToolInputError("clinic_id must be a positive integer.")

        accepted: list[dict] = []
        warnings: list[str] = []
        inspected_count = 0
        upstream_pages_fetched = 0
        overfetch_cap_reached = False
        next_offset = offset
        requested_tag_ids: set[int] = set()
        tags: dict[int, dict] = {}
        tag_cap_warning_added = False

        while len(accepted) < limit and upstream_pages_fetched < INVOICE_GOODS_MAX_PAGES:
            if next_offset > INVOICE_GOODS_MAX_OFFSET:
                overfetch_cap_reached = True
                warnings.append(
                    f"invoice goods overfetch stopped before offset {next_offset}; "
                    f"maximum offset is {INVOICE_GOODS_MAX_OFFSET}."
                )
                break
            params: dict[str, Any] = {
                "clinic_id": clinic_id,
                "limit": INVOICE_GOODS_PAGE_SIZE,
                "offset": next_offset,
            }
            if query:
                params["search_query"] = query
            if category_id:
                params["category_id"] = category_id

            payload = await _vm_get("/rest/api/good/productsDataForInvoice", params=params)
            rows = _data_rows(payload, "good")
            upstream_pages_fetched += 1
            inspected_count += len(rows)
            if inspected_count >= INVOICE_GOODS_MAX_INSPECTED:
                overfetch_cap_reached = True

            tag_ids = sorted(
                {
                    tag_id
                    for row in rows
                    if _is_combination_row(row)
                    for tag_id in [_combination_tag_id(row)]
                    if tag_id is not None
                }
            )
            new_tag_ids = [tag_id for tag_id in tag_ids if tag_id not in requested_tag_ids]
            remaining_tag_budget = INVOICE_GOODS_MAX_TAG_IDS - len(requested_tag_ids)
            if new_tag_ids and remaining_tag_budget <= 0:
                if not tag_cap_warning_added:
                    warnings.append(
                        f"goodTag enrichment capped at {INVOICE_GOODS_MAX_TAG_IDS} tag IDs; "
                        "extra combination rows are treated as ambiguous."
                    )
                    tag_cap_warning_added = True
            elif new_tag_ids:
                tag_ids_to_fetch = new_tag_ids[:remaining_tag_budget]
                requested_tag_ids.update(tag_ids_to_fetch)
                if len(new_tag_ids) > remaining_tag_budget and not tag_cap_warning_added:
                    warnings.append(
                        f"goodTag enrichment capped at {INVOICE_GOODS_MAX_TAG_IDS} tag IDs; "
                        "extra combination rows are treated as ambiguous."
                    )
                    tag_cap_warning_added = True
                tags.update(
                    await _fetch_good_tags(
                        tag_ids_to_fetch,
                        clinic_id=clinic_id,
                        warnings=warnings,
                    )
                )

            for row in rows:
                if len(accepted) >= limit:
                    break
                if not _is_combination_row(row):
                    accepted.append(_normalize_invoice_good_row(row, tag=None))
                    continue

                tag_id = _combination_tag_id(row)
                tag = tags.get(tag_id) if tag_id is not None else None
                normalized = _normalize_invoice_good_row(row, tag=tag)
                if tag is None:
                    warnings.append(
                        f"missing goodTag metadata for combination tag_id={tag_id}; "
                        "default mode excludes ambiguous rows."
                    )
                    if include_template_combinations:
                        accepted.append(normalized)
                    continue
                if normalized["is_template"] is True and not include_template_combinations:
                    continue
                if normalized["is_template"] is None and not include_template_combinations:
                    warnings.append(
                        f"ambiguous template status for combination tag_id={tag_id}; "
                        "default mode excludes ambiguous rows."
                    )
                    continue
                accepted.append(normalized)

            if (
                len(accepted) >= limit
                or not rows
                or len(rows) < INVOICE_GOODS_PAGE_SIZE
                or inspected_count >= INVOICE_GOODS_MAX_INSPECTED
            ):
                break
            next_offset += INVOICE_GOODS_PAGE_SIZE

        if upstream_pages_fetched >= INVOICE_GOODS_MAX_PAGES and len(accepted) < limit:
            overfetch_cap_reached = True

        await _add_invoice_card_flags(accepted)
        return {
            "success": True,
            "message": "",
            "data": {
                "items": accepted,
                "metadata": {
                    "requested_limit": limit,
                    "accepted_count": len(accepted),
                    "inspected_count": inspected_count,
                    "upstream_pages_fetched": upstream_pages_fetched,
                    "overfetch_cap_reached": overfetch_cap_reached,
                    "warnings": warnings,
                },
            },
        }

    @mcp.tool
    async def get_good_combination(tag_id: int, clinic_id: int = 1) -> dict:
        """Get one good/service combination with positions from goodTag.

        Args:
            tag_id: Positive combination tag ID.
            clinic_id: Clinic ID used to filter sale parameters in positions.
        """
        if tag_id <= 0:
            raise ToolInputError("tag_id must be a positive integer.")
        if clinic_id <= 0:
            raise ToolInputError("clinic_id must be a positive integer.")
        filters = [{"property": "id", "value": tag_id, "operator": "="}]
        payload = await _vm_get(
            "/rest/api/goodTag",
            params={
                "limit": 1,
                "offset": 0,
                "clinic_id": clinic_id,
                "filter": json.dumps(filters, separators=(",", ":"), ensure_ascii=False),
            },
        )
        rows = _data_rows(payload, "goodTag")
        if not rows:
            raise ToolInputError(f"good combination tag_id={tag_id} not found.")
        combination = dict(rows[0])
        combination["is_template"] = _normalize_is_template(combination.get("is_template"))
        return {"success": True, "message": "", "data": {"combination": combination}}

    @mcp.tool
    async def calculate_good_combination_price(
        tag_id: int,
        quantity: float = 1,
        clinic_id: int = 1,
    ) -> dict:
        """Calculate combination price through Vetmanager server logic.

        Args:
            tag_id: Positive combination tag ID.
            quantity: Quantity to calculate.
            clinic_id: Clinic ID for store, price, and availability context.
        """
        if tag_id <= 0:
            raise ToolInputError("tag_id must be a positive integer.")
        if quantity <= 0:
            raise ToolInputError("quantity must be greater than 0.")
        if clinic_id <= 0:
            raise ToolInputError("clinic_id must be a positive integer.")
        return await _vm_get(
            "/rest/api/good/checkProductData",
            params=combination_price_query(tag_id, float(quantity), clinic_id),
        )

    @mcp.tool
    async def get_goods(
        limit: LimitParam = 20,
        offset: int = 0,
        name: str = "",
        title: str = "",
        group_id: int = 0,
        is_active: bool | None = None,
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List goods (products/services) in the clinic catalog.

        Args:
            limit: Max records to return (1–100, default 20).
            offset: Pagination offset (0–10000).
            name: [DEPRECATED — use title=] Legacy server-side name query
                param. Kept for backward compatibility; will be removed.
            title: Filter by good title (LIKE match on the `title` field).
                Prefer this over `name` — it uses the standard filter API.
            group_id: Filter by product group ID.
            is_active: Filter by active status. None = no filter (default),
                True = only active, False = only inactive.
            sort: Optional sort spec.
            filter: Optional extra filter spec. Allowed properties: barcode,
                category_id, code, create_date, description, for_combination,
                group_id, id, is_active, is_call, is_for_sale, is_marking,
                is_recipe, is_warehouse_account, prime_cost, title,
                unit_storage_id. The legacy `name` query parameter is separate.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        combined_filters: list = list(filter or [])
        if title:
            combined_filters.append(_filter_like("title", title))
        if group_id:
            combined_filters.append(_filter_eq("group_id", group_id))
        if is_active is not None:
            combined_filters.append(_filter_eq("is_active", 1 if is_active else 0))
        return await crud_list(
            "/rest/api/good", limit=limit, offset=offset,
            sort=sort,
            filters=combined_filters if combined_filters else None,
            extra={"name": name},
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["good"],
        )

    @mcp.tool
    async def get_good_by_id(
        good_id: int,
    ) -> dict:
        """Get a good (product or service) by its unique ID.

        The card includes for_combination (1 = Для комбинаций, 0 = off).

        Args:
            good_id: Unique numeric ID of the good.
        """
        return await crud_get_by_id("/rest/api/good", good_id)

    @mcp.tool
    async def create_good(
        title: str,
        group_id: int = 0,
        unit_storage_id: int = 0,
        is_active: int = 1,
        code: str = "",
        is_for_sale: int = 1,
        prime_cost: float = 0.0,
        description: str = "",
        clinic_id: PositiveReferenceIdParam | None = None,
    ) -> dict:
        """Create a new good (product or service) in the clinic catalog.

        Returns the creation result with sale_readiness for the existing card.
        For check_failed, use its ID to check sale options for the intended branch.

        Args:
            title: Name of the good or service (required).
            group_id: Product group ID (0 = no group).
            unit_storage_id: Unit of measurement ID (0 = default).
            is_active: Active status: 1 = active (default), 0 = inactive.
            code: Internal product code (optional).
            is_for_sale: Available for sale: 1 = yes (default), 0 = no.
            prime_cost: Cost price (0 = not set).
            description: Product description (optional).
            clinic_id: Branch for checking sale readiness after creation. If
                omitted, readiness is checked only when one branch is confirmed.
        """
        payload: dict = {"title": title, "is_active": is_active, "is_for_sale": is_for_sale}
        if group_id:
            payload["group_id"] = group_id
        if unit_storage_id:
            payload["unit_storage_id"] = unit_storage_id
        if code:
            payload["code"] = code
        if prime_cost:
            payload["prime_cost"] = prime_cost
        if description:
            payload["description"] = description
        creation = await crud_create("/rest/api/good", payload)
        if not isinstance(creation, dict) or creation.get("success") is not True:
            return creation
        return {**creation, "sale_readiness": await _check_sale_readiness(creation, clinic_id)}

    @mcp.tool
    async def update_good(
        good_id: int,
        title: str = "",
        group_id: int = 0,
        unit_storage_id: int = 0,
        is_active: int = -1,
        code: str = "",
        is_for_sale: int = -1,
        prime_cost: float = 0.0,
        description: str = "",
    ) -> dict:
        """Update an existing good (product or service).

        Args:
            good_id: ID of the good to update.
            title: Updated name (leave empty to keep current).
            group_id: Target catalog group ID (0 = no change). A move requires
                confirmed source and target groups of the same type.
            unit_storage_id: Updated unit ID (0 = no change).
            is_active: Updated active status: 1 = active, 0 = inactive, -1 = no change.
            code: Updated product code.
            is_for_sale: Updated sale status: 1 = yes, 0 = no, -1 = no change.
            prime_cost: Updated cost price (0 = no change).
            description: Updated description.
        """
        payload: dict = {}
        if title:
            payload["title"] = title
        if group_id and await _should_transfer_good(good_id, group_id):
            payload["group_id"] = group_id
        if unit_storage_id:
            payload["unit_storage_id"] = unit_storage_id
        if is_active != -1:
            payload["is_active"] = is_active
        if code:
            payload["code"] = code
        if is_for_sale != -1:
            payload["is_for_sale"] = is_for_sale
        if prime_cost:
            payload["prime_cost"] = prime_cost
        if description:
            payload["description"] = description
        await _check_card_attempt(good_id)
        client = VetmanagerClient()
        attempt = await _reserve_good_card(good_id, {"id": good_id}, payload, "good_edit")
        receipt = await _write_reserved_card(good_id, payload, attempt, client)
        if isinstance(receipt, dict) and client.last_response_status_code in (200, 201):
            if (receipt.get("success") is False
                    or (receipt.get("success", True) is True
                        and _card_write_record(receipt, good_id, allow_flat=True) is not None)):
                await attempts.release(attempt)
        return receipt

    @mcp.tool
    async def set_good_for_combination(
        good_id: PositiveReferenceIdParam,
        for_combination: StrictBool,
        confirm: StrictBool = False,
        confirmation: str = "",
    ) -> dict:
        """Preview or confirm the «Для комбинаций» flag of one existing product or service.

        Preview explains standalone invoice selection. Present it to the user before
        asking them to approve. Run again with confirm=true and the preview token.

        Domain synonyms: для комбинаций, отдельный подбор, позиция прайса.

        Args:
            good_id: Exact catalog card ID, as returned by get_good_by_id.
            for_combination: True enables «Для комбинаций». False clears it.
            confirm: False previews the change. True applies the approved preview.
            confirmation: Single-use token from the preview, valid for 10 minutes.
        """
        if confirm != bool(confirmation):
            raise ToolInputError("Confirmation is required only with confirm=true.")
        await _check_card_attempt(good_id, reconcile_flag=True)
        card = await _flag_snapshot(good_id)
        await _check_card_attempt(good_id)
        current = bool(card["for_combination"])
        target = {"for_combination": int(for_combination)}
        context = {"snapshot": card, "target": target}
        effect = (
            "Позиция скрывается при самостоятельном подборе в обычном и быстром счёте Ветменеджера."
            if for_combination else
            "Ограничение самостоятельного подбора снимается. Действуют остальные условия продажи."
        )
        result = {
            "good": {"id": good_id, "title": card["title"]},
            "current_for_combination": current, "new_for_combination": for_combination,
            "standalone_invoice_selection": "hidden" if for_combination else "subject_to_sale_conditions",
            "effect": f"{effect} Признак действует на карточку во всех филиалах. "
                      "Подбор MCP search_invoice_goods сохраняет строку и показывает значение признака.",
            "applied": False,
        }
        if confirm:
            consume(confirmation, context, purpose=_FLAG_PURPOSE)
        if current == for_combination:
            return {**result, "status": "unchanged", "verified": True, "after": current}
        if not confirm:
            return {**result, "status": "preview", "confirmation": issue(context, purpose=_FLAG_PURPOSE)}

        client = VetmanagerClient()
        attempt = await _reserve_good_card(good_id, card, target, "good_flag")
        try:
            receipt = await _write_reserved_card(good_id, target, attempt, client)
        except (VetmanagerError, json.JSONDecodeError, UnicodeDecodeError):
            if not _card_write_uncertain(client):
                raise
            receipt = None
        status = client.last_response_status_code
        if isinstance(receipt, dict) and receipt.get("success") is False and status in (200, 201):
            await attempts.release(attempt)
            raise reportable_error("Ветменеджер отклонил изменение признака «Для комбинаций».")
        updated = _card_write_record(receipt, good_id)
        acknowledged = (status == 201 and updated is not None and receipt.get("success") is True
                        and str(updated.get("for_combination")) == str(target["for_combination"]))
        attempt.terminal_status = 201 if acknowledged else None
        attempt.terminal_receipt = _flag_receipt(good_id, target["for_combination"]) if acknowledged else None
        verified = False
        try:
            observed = await _flag_snapshot(good_id)
            verified = acknowledged and attempts.state_digest({"row": observed}, "good_flag") == attempt.expected_digest
        except (VetmanagerError, ToolError, json.JSONDecodeError, UnicodeDecodeError):
            pass
        finally:
            if not verified:
                await asyncio.shield(attempts.record_outcome(attempt, uncertain=True, acknowledged=acknowledged))
        if verified:
            await asyncio.shield(attempts.release(attempt))
            return {**result, "status": "updated", "applied": True, "verified": True,
                    "write_acknowledged": True, "after": for_combination}
        return {**result, "status": "verification_unknown", "verified": False,
                "write_acknowledged": acknowledged,
                "next_step": "Перечитайте карточку и сверьте исход предыдущей попытки перед записью."}
