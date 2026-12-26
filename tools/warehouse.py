"""Warehouse/inventory entity tools: GoodGroup, GoodSaleParam, PartyAccount,
PartyAccountDoc, StoreDocument, Suppliers."""

import asyncio
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import hmac
import json
import time
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field
from exceptions import ToolInputError, VetmanagerError, reportable_error
from filters import JsonList, OptionalFilterList
from filters import FILTER_FIELDS_BY_ENTITY, eq as _filter_eq, in_ as _filter_in
from tools.good import read_catalog_good_group
from tools.store_stock import read_stock_by_store
from tools.crud_helpers import (
    crud_list, crud_get_by_id, crud_create, crud_update,
    extract_list_page, normalize_record_id,
)
from tool_access_registry import get_presets_allowing_tool, get_presets_granting_scope
from token_scopes import SCOPE_FINANCE_READ
from validators import LimitParam, PositiveReferenceIdParam
from vetmanager_client import VetmanagerClient
from runtime_auth import get_current_runtime_credentials

_PRICE_UPDATE_ROW_LIMIT = 50
_PRICE_UPDATE_FETCH_LIMIT = 500
_PRICE_SCOPES = ("row", "good", "group")
_MONEY = Decimal("0.01")
_SALE_STATUSES = frozenset({"active", "disabled"})
_STATUS_PREVIEW_TTL = 600
_STATUS_SNAPSHOT_FIELDS = (
    "id", "good_id", "clinic_id", "unit_sale_id", "status", "price",
    "coefficient", "min_price", "max_price", "markup", "price_formation",
    "is_partial_sale", "is_skip_marking", "barcode",
)
_STOCK_BATCH_LIMIT = 20
_STOCK_BATCH_TIMEOUT_SECONDS = 60
_STOCK_PATH = "/rest/api/stores/RestOfGoodInWarehouse/"
_GOOD_GROUP_SETTINGS = ("markup", "is_show_in_vaccines", "price_id")
GoodGroupTitle = Annotated[str, Field(min_length=1, max_length=255)]
GoodGroupType = Annotated[int, Field(strict=True, ge=0, le=1)]
MarkupPercent = Annotated[str, Field(strict=True, pattern=r"^[0-9]{1,15}(\.[0-9]{1,10})?$")]
_SALE_SETTING_FIELDS = frozenset({
    "id", "good_id", "clinic_id", "unit_sale_id", "status", "price_formation",
    "price", "coefficient", "min_price", "max_price", "markup",
})


def _created_group_id(receipt: object) -> int | None:
    if not isinstance(receipt, dict) or receipt.get("success") is not True:
        return None
    data = receipt.get("data")
    if not isinstance(data, dict) or str(data.get("totalCount", 1)) != "1":
        return None
    group = data.get("goodGroup")
    if isinstance(group, list) and len(group) == 1:
        group = group[0]
    if not isinstance(group, dict):
        return None
    try:
        return normalize_record_id(group.get("id"), label="created GoodGroup")
    except (ToolError, ValueError):
        return None


def _group_write_uncertain(client: VetmanagerClient) -> bool:
    status = client.last_response_status_code
    return client.write_dispatch_started and (status is None or status == 408 or not 400 <= status < 500)


def _confirmed_group_settings(group: dict) -> dict | None:
    if any(name not in group for name in _GOOD_GROUP_SETTINGS):
        return None
    vaccines = group["is_show_in_vaccines"]
    price_id = group["price_id"]
    markup = group["markup"]
    if type(vaccines) is not int or vaccines not in (0, 1):
        return None
    if price_id is not None and type(price_id) is not int:
        return None
    if markup is not None:
        if not isinstance(markup, str):
            return None
        try:
            if not Decimal(markup).is_finite():
                return None
        except InvalidOperation:
            return None
    return {name: group[name] for name in _GOOD_GROUP_SETTINGS}


async def _verify_group_write(
    group_id: int,
    title: str,
    is_service: int,
    *,
    acknowledged: bool,
    original_settings: dict | None = None,
) -> dict:
    unconfirmed = {
        "status": "check_failed" if acknowledged else "outcome_unknown",
        "id": group_id,
        "message": "Состояние записи ещё требует сверки. Проверьте группу по указанному ID перед повтором.",
    }
    try:
        group = await read_catalog_good_group(group_id)
    except (VetmanagerError, ToolError, ValueError):
        return unconfirmed
    fields = {"id": group_id, "title": group["title"], "is_service": group["is_service"]}
    if group["title"] != title or group["is_service"] != is_service:
        return {**unconfirmed, **fields}
    if original_settings is not None and _confirmed_group_settings(group) != original_settings:
        return {**unconfirmed, **fields, "message": "Не удалось подтвердить сохранность настроек группы."}
    return {"status": "confirmed", **fields}


async def _get_stock_balance(good_id: int, clinic_id: int) -> dict:
    result = await VetmanagerClient().get(
        _STOCK_PATH,
        params={"good_id": good_id, "clinic_id": clinic_id},
        fresh=True,
    )
    data = result.get("data") if isinstance(result, dict) else None
    stock = data.get("rest_good_in_warehouse") if isinstance(data, dict) else None
    quantity_str = stock.get("quantity") if isinstance(stock, dict) else None
    if not isinstance(result, dict) or result.get("success") is False or not isinstance(quantity_str, (str, int, float)):
        raise reportable_error("Vetmanager returned no valid stock quantity.")
    try:
        quantity = Decimal(str(quantity_str))
    except InvalidOperation as exc:
        raise reportable_error("Vetmanager returned no valid stock quantity.") from exc
    if not quantity.is_finite():
        raise reportable_error("Vetmanager returned no valid stock quantity.")
    return {
        "good_id": good_id,
        "clinic_id": clinic_id,
        "quantity": float(quantity),
        "quantity_str": str(quantity_str),
        "raw": result,
    }


def _positive_id(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ToolInputError(f"{name} must be a positive integer.")


async def _sale_param_usage(param_id: int) -> dict:
    credentials = get_current_runtime_credentials()
    if credentials is None or SCOPE_FINANCE_READ not in credentials.scopes:
        lookup_presets = get_presets_allowing_tool("get_good_sale_param_by_id")
        allowed_presets = [
            preset for preset in get_presets_granting_scope(SCOPE_FINANCE_READ)
            if preset in lookup_presets
        ]
        return {
            "status": "unavailable",
            "allowed_presets": allowed_presets,
            "message": "Для проверки нужно чтение склада и финансов. Подходящие группы доступа — "
                       + ", ".join(allowed_presets) + ".",
        }

    endpoint = "/rest/api/invoiceDocument"
    unavailable = {
        "status": "unavailable",
        "message": "Ветменеджер не подтвердил результат проверки истории продаж.",
    }
    try:
        response = await crud_list(
            endpoint, limit=1, offset=0, filters=[_filter_eq("sale_param_id", param_id)], fresh=True,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["invoiceDocument"],
        )
        lines, total = extract_list_page(response, endpoint=endpoint, entity_key="invoiceDocument")
        if not lines and total == 0:
            return {
                "status": "not_found",
                "message": "В доступной истории продаж использование не найдено. "
                           "Этот результат не разрешает изменять единицу или коэффициент.",
            }
        if len(lines) != 1 or total is None or total < 1:
            return unavailable
        line = lines[0]
        normalize_record_id(line.get("id"), label="invoiceDocument")
        if normalize_record_id(line.get("sale_param_id"), label="invoiceDocument.sale_param_id") != param_id:
            return unavailable
    except (VetmanagerError, ToolError, ValueError):
        return unavailable

    return {
        "status": "used",
        "message": "Этот параметр найден в истории продаж. В интерфейсе Ветменеджера "
                   "история использования блокирует изменение единицы продажи и коэффициента.",
    }


def _status_snapshot(row: dict) -> dict:
    return {field: row.get(field) for field in _STATUS_SNAPSHOT_FIELDS}


def _sale_signature(
    snapshot: dict, target: str | dict, issued: int, *, purpose: bytes = b"good-sale-status-preview-v1",
) -> str:
    credentials = get_current_runtime_credentials()
    if credentials is None or not credentials.vetmanager_auth.credential:
        raise ToolInputError("No active connection for sale status preview.")
    auth = credentials.vetmanager_auth
    key = hmac.new(auth.credential.encode(), purpose, hashlib.sha256).digest()
    message = json.dumps({
        "snapshot": snapshot, "target": target, "issued": issued,
        "account_id": credentials.account_id, "connection_id": credentials.connection_id,
        "domain": auth.domain, "auth_mode": auth.auth_mode,
    }, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def register(mcp: FastMCP) -> None:

    @mcp.tool
    async def get_good_groups(
        limit: LimitParam = 20,
        offset: int = 0,
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List product/service groups in the clinic catalog.

        Args:
            limit: Max records to return.
            offset: Pagination offset.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        return await crud_list(
            "/rest/api/GoodGroup", limit=limit, offset=offset, sort=sort, filters=filter,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["goodGroup"],
        )

    @mcp.tool
    async def get_good_group_by_id(group_id: int) -> dict:
        """Get a product/service group by its unique ID.

        Args:
            group_id: Unique numeric ID of the group.
        """
        return await crud_get_by_id("/rest/api/GoodGroup", group_id)

    @mcp.tool
    async def create_good_group(title: GoodGroupTitle, is_service: GoodGroupType) -> dict:
        """Create a catalog group of products (0) or services (1).

        For confirmed, use the returned ID with update_good for each selected
        position. Titles can be shared by multiple groups. When the result is
        unconfirmed, establish the exact ID before moving positions or repeating creation.

        Args:
            title: Name of the group, up to 255 characters.
            is_service: Explicit group type. 0 for products, 1 for services.
        """
        if not title.strip():
            raise ToolInputError("Укажите название группы прайса.")
        client = VetmanagerClient()
        try:
            receipt = await client.post(
                "/rest/api/GoodGroup", json={"title": title, "is_service": is_service},
                retry=False, capture_response=True,
            )
        except (VetmanagerError, ValueError):
            if not _group_write_uncertain(client):
                raise
            receipt = client.captured_post_response
        if isinstance(receipt, dict) and receipt.get("success") is False:
            return receipt
        group_id = _created_group_id(receipt)
        if group_id is None:
            return {
                "status": "outcome_unknown",
                "message": "ID создания не подтверждён. Установите точный ID перед переносом или повтором.",
            }
        return await _verify_group_write(group_id, title, is_service, acknowledged=True)

    @mcp.tool
    async def rename_good_group(group_id: PositiveReferenceIdParam, title: GoodGroupTitle) -> dict:
        """Rename a catalog group by ID and confirm its saved title and type.

        Args:
            group_id: Exact ID of the catalog group, even when titles coincide.
            title: New name, up to 255 characters.
        """
        if not title.strip():
            raise ToolInputError("Укажите название группы прайса.")
        original = await read_catalog_good_group(group_id)
        settings = _confirmed_group_settings(original)
        if settings is None:
            raise ToolInputError(f"Не удалось подтвердить настройки группы прайса №{group_id}.")
        client = VetmanagerClient()
        try:
            receipt = await client.put(f"/rest/api/GoodGroup/{group_id}", json={"title": title})
        except (VetmanagerError, ValueError):
            if not _group_write_uncertain(client):
                raise
            receipt = None
        if isinstance(receipt, dict) and receipt.get("success") is False:
            return receipt
        acknowledged = isinstance(receipt, dict) and receipt.get("success") is True
        return await _verify_group_write(
            group_id, title, original["is_service"], acknowledged=acknowledged, original_settings=settings,
        )

    @mcp.tool
    async def get_good_sale_params(
        good_id: int,
        limit: LimitParam = 20,
        offset: int = 0,
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List sale parameters (pricing, units) for a specific good/service.

        Args:
            good_id: ID of the good/service.
            limit: Max records to return.
            offset: Pagination offset.
            filter/sort: Optional raw clauses. Allowed properties for both: barcode, clinic_id,
                coefficient, good_id, id, is_partial_sale, is_skip_marking,
                markup, max_price, min_price, price, price_formation, status,
                unit_sale_id.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        combined_filters: list = list(filter or [])
        if good_id:
            combined_filters.append(_filter_eq("good_id", good_id))
        return await crud_list(
            "/rest/api/goodSaleParam", limit=limit, offset=offset,
            sort=sort, filters=combined_filters if combined_filters else None,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["goodSaleParam"],
        )

    @mcp.tool
    async def get_good_sale_param_by_id(param_id: int, check_usage: bool = False) -> dict:
        """Get a good sale parameter record and optionally check its sales history.

        Args:
            param_id: Unique numeric ID of the sale parameter.
            check_usage: Read whether the parameter occurs in an invoice line.
                Requires finance.read in addition to the product lookup permission.
        """
        if not check_usage:
            return await crud_get_by_id("/rest/api/goodSaleParam", param_id)

        _positive_id(param_id, "param_id")
        try:
            payload = await crud_get_by_id("/rest/api/goodSaleParam", param_id, fresh=True)
            row = _price_row(payload)
            valid_parameter = (
                payload.get("success", True) is True
                and normalize_record_id(row.get("id"), label="goodSaleParam") == param_id
            )
        except (VetmanagerError, ToolError, ValueError):
            valid_parameter = False
        if not valid_parameter:
            return {
                "success": False,
                "sale_usage": {
                    "status": "unavailable",
                    "message": "Не удалось подтвердить карточку запрошенного параметра продажи.",
                },
            }
        return {**payload, "sale_usage": await _sale_param_usage(param_id)}

    @mcp.tool
    async def get_party_accounts(
        limit: LimitParam = 20,
        offset: int = 0,
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List inventory batch (party) accounts.

        Args:
            limit: Max records to return.
            offset: Pagination offset.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        return await crud_list(
            "/rest/api/PartyAccount", limit=limit, offset=offset, sort=sort, filters=filter,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["partyAccount"],
        )

    @mcp.tool
    async def get_party_account_by_id(party_id: int) -> dict:
        """Get an inventory batch account by its unique ID.

        Args:
            party_id: Unique numeric ID of the party account.
        """
        return await crud_get_by_id("/rest/api/PartyAccount", party_id)

    @mcp.tool
    async def get_party_account_docs(
        limit: LimitParam = 20,
        offset: int = 0,
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List documents associated with inventory batch accounts.

        Args:
            limit: Max records to return.
            offset: Pagination offset.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        return await crud_list(
            "/rest/api/PartyAccountDoc", limit=limit, offset=offset, sort=sort, filters=filter,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["partyAccountDoc"],
        )

    @mcp.tool
    async def get_party_account_doc_by_id(doc_id: int) -> dict:
        """Get a batch account document by its unique ID.

        Args:
            doc_id: Unique numeric ID of the document.
        """
        return await crud_get_by_id("/rest/api/PartyAccountDoc", doc_id)

    @mcp.tool
    async def get_store_documents(
        limit: LimitParam = 20,
        offset: int = 0,
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List warehouse/store documents (receipts, write-offs, transfers).

        Args:
            limit: Max records to return.
            offset: Pagination offset.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        return await crud_list(
            "/rest/api/StoreDocument", limit=limit, offset=offset, sort=sort, filters=filter,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["storeDocument"],
        )

    @mcp.tool
    async def get_store_document_by_id(doc_id: int) -> dict:
        """Get a store document by its unique ID.

        Args:
            doc_id: Unique numeric ID of the store document.
        """
        return await crud_get_by_id("/rest/api/StoreDocument", doc_id)

    @mcp.tool
    async def get_suppliers(
        limit: LimitParam = 20,
        offset: int = 0,
        sort: OptionalFilterList = None,
        filter: OptionalFilterList = None,
    ) -> dict:
        """List suppliers/counterparties in the clinic system.

        Args:
            limit: Max records to return.
            offset: Pagination offset.
            filter — массив объектов, не строка; JSON-строка принимается для совместимости.
        """
        return await crud_list(
            "/rest/api/Suppliers", limit=limit, offset=offset, sort=sort, filters=filter,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["suppliers"],
        )

    @mcp.tool
    async def get_supplier_by_id(supplier_id: int) -> dict:
        """Get a supplier by its unique ID.

        Args:
            supplier_id: Unique numeric ID of the supplier.
        """
        return await crud_get_by_id("/rest/api/Suppliers", supplier_id)

    @mcp.tool
    async def create_supplier(
        company_name: str,
        contact_person: str = "",
        phone: str = "",
        mail: str = "",
        address: str = "",
        note: str = "",
    ) -> dict:
        """Create a new supplier/counterparty in the clinic system.

        Args:
            company_name: Company or individual name (required).
            contact_person: Contact person name.
            phone: Contact phone number.
            mail: Email address.
            address: Postal address.
            note: Additional notes.
        """
        payload: dict = {"company_name": company_name}
        if contact_person:
            payload["contact_person"] = contact_person
        if phone:
            payload["phone"] = phone
        if mail:
            payload["mail"] = mail
        if address:
            payload["address"] = address
        if note:
            payload["note"] = note
        return await crud_create("/rest/api/Suppliers", payload)

    def _price_row(payload: dict) -> dict:
        data = payload.get("data", {}) if isinstance(payload, dict) else {}
        row = data.get("goodSaleParam") if isinstance(data, dict) else None
        if not isinstance(row, dict) or not row.get("id"):
            raise reportable_error("Vetmanager returned no sale parameter record.")
        return row

    async def _sale_setting_state(sale_param_id: int, good_id: int, clinic_id: int) -> dict:
        payload = await crud_get_by_id("/rest/api/goodSaleParam", sale_param_id, fresh=True)
        row = _price_row(payload)
        if payload.get("success") is not True or not _SALE_SETTING_FIELDS <= row.keys():
            raise reportable_error("Vetmanager returned incomplete sale parameter settings.")
        if normalize_record_id(row["id"], label="goodSaleParam") != sale_param_id:
            raise reportable_error("Vetmanager returned a different sale parameter.")
        if (normalize_record_id(row["good_id"], label="goodSaleParam.good_id") != good_id
                or normalize_record_id(row["clinic_id"], label="goodSaleParam.clinic_id") != clinic_id):
            raise ToolInputError("The sale parameter belongs to a different good or clinic.")
        if row["status"] != "active":
            raise ToolInputError("Select an active sale parameter.")
        normalize_record_id(row["coefficient"], label="goodSaleParam.coefficient")
        if not str(row["unit_sale_id"]).isascii() or not str(row["unit_sale_id"]).isdecimal():
            raise reportable_error("Vetmanager returned an invalid sale unit.")
        for field in ("price", "min_price", "max_price", "markup"):
            value = row[field]
            if value is not None and not _money(value, field=field).is_finite():
                raise reportable_error(f"Vetmanager returned an invalid {field}.")

        payload = await crud_get_by_id("/rest/api/good", good_id, fresh=True)
        data = payload.get("data") if isinstance(payload, dict) else None
        good = data.get("good") if isinstance(data, dict) else None
        if (not isinstance(good, dict) or payload.get("success") is not True
                or normalize_record_id(good.get("id"), label="good") != good_id
                or not isinstance(good.get("title"), str) or "prime_cost" not in good):
            raise reportable_error("Vetmanager returned incomplete good details.")
        if not _money(good["prime_cost"], field="prime_cost").is_finite():
            raise reportable_error("Vetmanager returned an invalid prime_cost.")
        return {"row": row, "good": {"id": good_id, "title": good["title"], "prime_cost": good["prime_cost"]}}

    @mcp.tool
    async def update_good_sale_markup(
        sale_param_id: PositiveReferenceIdParam,
        good_id: PositiveReferenceIdParam,
        clinic_id: PositiveReferenceIdParam,
        new_markup_percent: MarkupPercent,
        confirm: Annotated[bool, Field(strict=True)] = False,
        confirmation: str = "",
    ) -> dict:
        """Preview and confirm a markup percentage for one active sale parameter.

        Locate the card and choose the clinic and sale unit with get_good_sale_params.
        Present the preview to the user. Apply it only after the user explicitly confirms,
        by setting confirm=true and supplying the returned confirmation.

        Domain synonyms: наценка от закупки, процент наценки, параметры продажи.

        Args:
            sale_param_id: Exact sale parameter row ID.
            good_id: Expected card ID.
            clinic_id: Expected clinic ID.
            new_markup_percent: Nonnegative decimal percentage as a string, such as "30"
                for 30%. Zero uses the group markup in the purchase-based mode.
            confirm: False previews. True applies the confirmed preview.
            confirmation: Token from the preview, valid for 10 minutes.
        """
        if bool(confirm) != bool(confirmation):
            raise ToolInputError("Confirmation is required only with confirm=true.")
        snapshot = await _sale_setting_state(sale_param_id, good_id, clinic_id)
        row = snapshot["row"]
        target = Decimal(new_markup_percent)
        target_fields = {"markup": format(target.normalize(), "f")}
        current = row["markup"]
        mode = row["price_formation"]
        unit = row.get("unitSale")
        result = {
            "applied": False, "sale_param_id": sale_param_id, "clinic_id": clinic_id,
            "good": {"id": good_id, "title": snapshot["good"]["title"]},
            "unit_sale_id": int(row["unit_sale_id"]),
            "unit_sale_title": unit.get("title") if isinstance(unit, dict) else None,
            "price_formation": mode if mode in ("fixed", "increase") else "unknown",
            "current_markup_percent": current, "new_markup_percent": target_fields["markup"],
            "applicable": mode == "increase",
        }
        if mode != "increase":
            effect = ("The fixed pricing mode uses the saved price. Markup applies in purchase-based pricing."
                      if mode == "fixed" else "The current pricing mode is unavailable for a markup change.")
            if confirm:
                raise ToolInputError(effect)
            return {**result, "effect": effect}
        effect = (
            "The price uses the purchase cost of the selected lot in the sale unit. "
            "A zero individual markup uses the group markup."
        )
        purpose = b"good-sale-settings-preview-v1"
        now = int(time.time())
        if not confirm:
            signature = _sale_signature(snapshot, target_fields, now, purpose=purpose)
            return {**result, "effect": effect, "confirmation": f"{now}.{signature}"}

        issued_text, _, _ = confirmation.partition(".")
        if not issued_text.isascii() or not issued_text.isdecimal() or len(issued_text) > 12:
            raise ToolInputError("Invalid confirmation. Please preview again.")
        issued = int(issued_text)
        if not 0 <= now - issued <= _STATUS_PREVIEW_TTL:
            raise ToolInputError("Confirmation expired or is from the future. Please preview again.")
        signature = _sale_signature(snapshot, target_fields, issued, purpose=purpose)
        if not confirmation.isascii() or not hmac.compare_digest(confirmation, f"{issued}.{signature}"):
            raise ToolInputError("Sale parameter or proposed markup changed. Please preview again.")

        if current is not None and _money(current, field="markup") == target:
            return {**result, "verified": True, "status": "unchanged", "after": current}
        client = VetmanagerClient()
        try:
            receipt = await client.put(f"/rest/api/goodSaleParam/{sale_param_id}", json=target_fields)
        except Exception:
            if not _group_write_uncertain(client):
                raise
            receipt = None
        if isinstance(receipt, dict) and receipt.get("success") is False:
            raise reportable_error("Vetmanager rejected the markup update.")
        data = receipt.get("data") if isinstance(receipt, dict) else None
        written = data.get("goodSaleParam") if isinstance(data, dict) else None
        if isinstance(written, list) and len(written) == 1:
            written = written[0]
        acknowledged = (
            isinstance(written, dict) and receipt.get("success") is True
            and str(written.get("id")) == str(sale_param_id)
        )

        try:
            after = await _sale_setting_state(sale_param_id, good_id, clinic_id)
            after_markup = after["row"]["markup"]
            expected = dict(snapshot, row=dict(row, markup=after_markup))
            verified = (
                _money(after_markup, field="markup") == target
                and json.dumps(after, sort_keys=True) == json.dumps(expected, sort_keys=True)
            )
        except Exception:
            verified = False
        if not verified:
            return {
                **result, "verified": False, "write_acknowledged": acknowledged,
                "status": "verification_unknown",
                "next_step": "Read the sale parameter and verify its current settings before any new write.",
            }
        return {
            **result, "applied": acknowledged, "verified": True, "write_acknowledged": acknowledged,
            "status": "updated" if acknowledged else "target_verified", "after": after_markup,
        }

    @mcp.tool
    async def set_good_sale_param_status(
        sale_param_id: int,
        clinic_id: int,
        target_status: str,
        confirm: bool = False,
        confirmation: str = "",
    ) -> dict:
        """Preview or change one sale option in invoice selection.

        Call first without confirm to see the good, clinic, sale unit and current
        status. Then call separately with confirm=true and the returned
        confirmation. Disabling this row makes this particular good/clinic/unit
        combination inactive for new invoice selection; other clinics and units
        are untouched. To restore it, preview target_status='active'.

        Args:
            sale_param_id: Exact goodSaleParam row ID, not good ID.
            clinic_id: Expected clinic of that sale row; must match the row.
            target_status: 'disabled' or 'active'.
            confirm: False previews without writing; True applies the preview.
            confirmation: Opaque token from this row's fresh preview, valid 10 min.
        """
        if sale_param_id <= 0 or clinic_id <= 0:
            raise ToolInputError("sale_param_id and clinic_id must be positive.")
        if target_status not in _SALE_STATUSES:
            raise ToolInputError("target_status must be 'active' or 'disabled'.")
        if bool(confirm) != bool(confirmation):
            raise ToolInputError("Confirmation is required only with confirm=true.")

        row = _price_row(await crud_get_by_id("/rest/api/goodSaleParam", sale_param_id,
                                             fresh=True))
        if int(row.get("id") or 0) != sale_param_id:
            raise reportable_error("Vetmanager returned a different sale parameter.")
        if int(row.get("clinic_id") or 0) != clinic_id:
            raise ToolInputError("Sale parameter belongs to a different clinic.")
        current = row.get("status")
        if current not in _SALE_STATUSES:
            raise ToolInputError("Unknown sale parameter status; no write was sent.")
        good_id = int(row.get("good_id") or 0)
        unit_id = int(row.get("unit_sale_id") or 0)
        if good_id <= 0 or unit_id < 0:
            raise reportable_error("Sale parameter has invalid good or sale unit ID.")
        snapshot = _status_snapshot(row)

        if confirm:
            try:
                issued_text, signature = confirmation.split(".", 1)
                issued = int(issued_text)
                if not issued_text.isdecimal() or len(signature) != 64:
                    raise ValueError
            except (ValueError, AttributeError):
                raise ToolInputError("Invalid confirmation; preview again.") from None
            age = int(time.time()) - issued
            if age < 0 or age > _STATUS_PREVIEW_TTL:
                raise ToolInputError("Confirmation expired or is from the future; preview again.")
            expected = _sale_signature(snapshot, target_status, issued)
            if not hmac.compare_digest(signature, expected):
                raise ToolInputError("Sale option changed or confirmation does not match; preview again.")
            if current == target_status:
                return {"applied": False, "sale_param_id": sale_param_id,
                        "clinic_id": clinic_id, "before": current, "after": current}
            try:
                await crud_update("/rest/api/goodSaleParam", sale_param_id,
                                  {"status": target_status})
            except Exception as exc:
                raise reportable_error(
                    "Sale status write outcome is unknown; read the row before retrying."
                ) from exc
            try:
                after = _price_row(await crud_get_by_id("/rest/api/goodSaleParam", sale_param_id,
                                                        fresh=True))
            except Exception as exc:
                raise reportable_error(
                    "Sale status write was sent, but verification failed; read the row."
                ) from exc
            if (_status_snapshot(after) != dict(snapshot, status=target_status)):
                raise reportable_error(
                    "Sale status write was sent, but readback differs; read the row."
                )
            return {"applied": True, "sale_param_id": sale_param_id,
                    "clinic_id": clinic_id, "before": current, "after": after["status"]}

        good_payload = await crud_get_by_id("/rest/api/good", good_id)
        data = good_payload.get("data", {}) if isinstance(good_payload, dict) else {}
        good = data.get("good") if isinstance(data, dict) else None
        if not isinstance(good, dict) or int(good.get("id") or 0) != good_id:
            raise reportable_error("Vetmanager returned no matching good.")
        clinic_payload = await crud_get_by_id("/rest/api/clinics", clinic_id)
        clinic_data = clinic_payload.get("data", {}) if isinstance(clinic_payload, dict) else {}
        clinic = clinic_data.get("clinics") if isinstance(clinic_data, dict) else None
        if not isinstance(clinic, dict) or int(clinic.get("id") or 0) != clinic_id:
            raise reportable_error("Vetmanager returned no matching clinic.")
        last_active = None
        if current == "active" and target_status == "disabled":
            active = await crud_list(
                "/rest/api/goodSaleParam", limit=2, offset=0,
                filters=[_filter_eq("good_id", good_id), _filter_eq("clinic_id", clinic_id),
                         _filter_eq("status", "active")],
                allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["goodSaleParam"],
            )
            active_data = active.get("data", {}) if isinstance(active, dict) else {}
            active_rows = active_data.get("goodSaleParam") if isinstance(active_data, dict) else None
            total = active_data.get("totalCount") if isinstance(active_data, dict) else None
            if isinstance(active_rows, list) and str(total).isdecimal():
                last_active = int(total) == 1 and len(active_rows) == 1 and int(
                    active_rows[0].get("id") or 0) == sale_param_id

        issued = int(time.time())
        signature = _sale_signature(snapshot, target_status, issued)
        return {
            "applied": False, "sale_param_id": sale_param_id, "clinic_id": clinic_id,
            "clinic": {"id": clinic_id, "title": clinic.get("title")},
            "good": {"id": good_id, "title": good.get("title")},
            "unit_sale_id": unit_id,
            "unit_sale_title": (row.get("unitSale") or {}).get("title")
                if isinstance(row.get("unitSale"), dict) else None,
            "current_status": current, "target_status": target_status,
            "last_active_sale_option": last_active,
            "effect": "This exact good/clinic/sale-unit combination becomes inactive "
                "for new invoice selection." if target_status == "disabled" else
                "This exact good/clinic/sale-unit combination becomes active "
                "for new invoice selection.",
            "warning": "This may be the last active sale option for the good in this clinic."
                if last_active is True else None,
            "confirmation": f"{issued}.{signature}",
        }

    def _caller_number(value, *, field: str) -> Decimal:
        """Число от вызывающего — отказ, а не падение.

        Внешнее ревью (finding medium): `Decimal(str(float("inf")))` доходит до
        `quantize` и поднимает `InvalidOperation` — это боевой crash, а не
        контролируемый отказ.
        """
        try:
            number = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError):
            raise ToolInputError(f"{field} must be a decimal number, got {value!r}")
        if not number.is_finite():
            raise ToolInputError(f"{field} must be a finite number, got {value!r}")
        return number

    def _apply_change(current: Decimal, new_price, change_percent) -> Decimal:
        if new_price:
            target = _caller_number(new_price, field="new_price")
        else:
            percent = _caller_number(change_percent, field="change_percent")
            target = current * (Decimal("1") + percent / Decimal("100"))
        target = target.quantize(_MONEY, rounding=ROUND_HALF_UP)
        if target <= 0:
            raise ToolInputError("Resulting price must be positive.")
        return target

    def _sale_band(price: Decimal, row: dict) -> dict:
        """Коридор скидки и наценки при продаже — не ограничение на цену.

        `min_price` и `max_price` в Ветменеджере — **проценты**, а не рубли:

            $minPrice = $price - $price * $min_price / 100;
            $maxPrice = $price + $price * $max_price / 100;

        (`GoodController.php`; миграция 2014 года
        `m140311_081943_update_good_sets_max_min_to_percents` перевела старые
        абсолютные значения в проценты.) Коридор считается от текущей цены,
        то есть двигается вместе с ней — запретить им установку новой цены
        нельзя, можно только показать последствие.
        """
        min_pct = _money(row.get("min_price") or 0, field="min_price")
        max_pct = _money(row.get("max_price") or 0, field="max_price")
        return {
            "min": str((price - price * min_pct / 100).quantize(_MONEY, rounding=ROUND_HALF_UP)),
            "max": str((price + price * max_pct / 100).quantize(_MONEY, rounding=ROUND_HALF_UP)),
            "min_percent": str(min_pct),
            "max_percent": str(max_pct),
            "note": (
                "min_price и max_price — проценты отклонения от цены, "
                "а не рубли: это допустимая скидка и наценка при продаже, "
                "а не ограничение на саму цену."
            ),
        }

    def _is_writable(row: dict) -> bool:
        """Строка с `increase` берёт цену из наценки — запись туда бесследна."""
        return str(row.get("price_formation") or "") != "increase"

    def _writable_count(rows: list[dict]) -> int:
        return sum(1 for row in rows if _is_writable(row))

    def _money(value, *, field: str) -> Decimal:
        try:
            return Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError):
            raise reportable_error(f"Sale parameter carries an unusable {field}: {value!r}")

    def _fetch_limit_message(what: str, total: int) -> str:
        return (
            f"{what}: Vetmanager reports {total} records, above the "
            f"{_PRICE_UPDATE_FETCH_LIMIT} this tool will read. A repricing that "
            "wide is done from a report and by hand — a partial pass over prices "
            "is worse than none."
        )

    async def _all_rows(
        endpoint: str, key: str, filters: list, what: str, *, group_id: int | None = None,
    ) -> tuple[list[dict] | None, int]:
        """Return a complete list, or its count alone when above the read limit.

        Внешнее ревью 05.09.2026 (finding high): выборка шла одной страницей по
        100 и игнорировала `totalCount`. На большой группе превью было бы
        неполным, а обновление — частичным, причём молча. Для цен молчаливая
        неполнота хуже отказа: половина товаров переоценена, половина нет, и
        никто об этом не знает.
        """
        collected: list[dict] = []
        seen_ids: set[int] = set()
        offset = 0
        expected_total: int | None = None
        page_size = 100
        while True:
            payload = await crud_list(
                endpoint, limit=page_size, offset=offset, filters=filters,
                allowed_filter_properties=FILTER_FIELDS_BY_ENTITY[key],
            )
            data = payload.get("data", {}) if isinstance(payload, dict) else {}
            rows = data.get(key) if isinstance(data, dict) else None
            total = data.get("totalCount") if isinstance(data, dict) else None
            if isinstance(total, bool) or not isinstance(total, int) or total < 0:
                raise reportable_error(
                    f"{what}: Vetmanager list response has no trustworthy integer "
                    "totalCount; no prices were changed."
                )
            if expected_total is None:
                expected_total = total
            elif total != expected_total:
                raise reportable_error(
                    f"{what}: Vetmanager changed totalCount during pagination; "
                    "no prices were changed."
                )
            if group_id is None and total > _PRICE_UPDATE_FETCH_LIMIT:
                return None, total
            if total == 0 and rows is None:
                rows = []
            if payload.get("success") is False or not isinstance(rows, list) or not all(
                isinstance(row, dict) for row in rows
            ):
                raise reportable_error(
                    f"{what}: Vetmanager returned an invalid list; no prices were changed."
                )
            batch = rows
            if len(batch) > page_size:
                raise reportable_error(
                    f"{what}: Vetmanager returned more rows than requested; "
                    "no prices were changed."
                )
            for item in batch:
                item_id = item.get("id")
                if isinstance(item_id, bool) or not isinstance(item_id, int) or item_id <= 0:
                    raise reportable_error(
                        f"{what}: Vetmanager returned a row without a usable id; "
                        "no prices were changed."
                    )
                if item_id in seen_ids:
                    raise reportable_error(
                        f"{what}: Vetmanager repeated a row during pagination; "
                        "no prices were changed."
                    )
                seen_ids.add(item_id)
            if group_id is not None and any(
                str(item.get("group_id")) != str(group_id) for item in batch
            ):
                raise reportable_error(
                    f"{what}: Vetmanager returned a good outside the requested group; "
                    "no prices were changed."
                )
            if total > _PRICE_UPDATE_FETCH_LIMIT:
                if len(batch) != page_size:
                    raise reportable_error(
                        f"{what}: Vetmanager returned an invalid over-limit page; "
                        "no prices were changed."
                    )
                return None, total
            collected.extend(batch)
            if len(collected) > total:
                raise reportable_error(
                    f"{what}: Vetmanager returned more rows than totalCount; "
                    "no prices were changed."
                )
            offset += len(batch)
            if offset < total and len(batch) < page_size:
                raise reportable_error(
                    f"{what}: Vetmanager ended pagination before totalCount; "
                    "no prices were changed."
                )
            if offset >= total:
                return collected, total

    async def _rows_for_good(good_id: int, clinic_id: int) -> list[dict]:
        filters = [_filter_eq("good_id", good_id)]
        if clinic_id:
            filters.append(_filter_eq("clinic_id", clinic_id))
        what = f"price rows of good {good_id}"
        rows, total = await _all_rows("/rest/api/goodSaleParam", "goodSaleParam", filters, what)
        if rows is None:
            raise ToolInputError(_fetch_limit_message(what, total))
        return rows

    async def _count_rows(filters: list) -> int | None:
        """Сколько строк подходит под фильтр — без вычитывания самих строк.

        Этап 298.7. Число строк группы нужно **в превью**, где строки не
        читаются: их читает только запись. Обход по товару стоил бы запроса на
        товар — 57 запросов ради одного числа на группе 66 стенда `devtr6`.
        Апстрим принимает `IN` списком, и `totalCount` при `limit=1` отвечает
        на вопрос целиком.
        """
        payload = await crud_list(
            "/rest/api/goodSaleParam", limit=1, offset=0, filters=filters,
            allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["goodSaleParam"],
        )
        data = payload.get("data", {}) if isinstance(payload, dict) else {}
        try:
            return int(data.get("totalCount"))
        except (TypeError, ValueError):
            return None

    async def _group_row_counts(
        good_ids: list[int], clinic_id: int
    ) -> tuple[int | None, int | None]:
        """(всего строк, из них пишущихся) по товарам группы.

        Пишущиеся считаются вычитанием строк с `price_formation='increase'`, а
        не отдельным условием «не increase»: оператор `!=` по этому полю мы не
        проверяли, а вычитание опирается только на равенство. Сходимость с тем,
        как считает запись, проверена на `devtr6` 06.09.2026: 114 всего, 2
        `increase`, и запись отказала ровно на 112.

        Пустой список товаров запроса не делает: `IN []` апстрим отдаёт 500
        (проверено там же), а `filters.in_` такой список и не построит.
        """
        if not good_ids:
            return 0, 0
        filters = [_filter_in("good_id", good_ids)]
        if clinic_id:
            filters.append(_filter_eq("clinic_id", clinic_id))
        total = await _count_rows(filters)
        derived = await _count_rows(filters + [_filter_eq("price_formation", "increase")])
        if total is None or derived is None:
            return None, None
        return total, max(total - derived, 0)

    async def _goods_in_group(group_id: int) -> tuple[list[dict] | None, int]:
        return await _all_rows(
            "/rest/api/good", "good", [_filter_eq("group_id", group_id)],
            f"goods in group {group_id}", group_id=group_id,
        )

    @mcp.tool
    async def update_good_sale_price(
        sale_param_id: int,
        new_price: float = 0.0,
        change_percent: float = 0.0,
        scope: str = "row",
        clinic_id: int = 0,
        confirm: bool = False,
        expected_price: str = "",
    ) -> dict:
        """Change a sale price. Shows what would change and writes only on confirm.

        A price is visible to the clinic's own customers, so this tool does
        nothing by default: without `confirm=True` it returns a preview and
        sends no write request at all.

        A good does NOT have one price. `good_sale_param` holds a row per clinic
        and per sale unit, so the preview lists update variants with row counts
        when known. A group above the goods read limit has unknown row counts
        and cannot be selected in the preview. Rows where `price_formation` is `increase` derive
        their price from a markup: writing `price` there looks done and changes
        nothing, so such a row is refused.

        Args:
            sale_param_id: ID of the sale parameter row to start from
                (`get_good_sale_params` lists them for a good).
            new_price: Absolute new price. Not allowed for scope='group':
                one price for every good in a group is almost never meant.
            change_percent: Relative change, e.g. 10 raises by 10%, -5 lowers
                by 5%. Use this for a group. Mutually exclusive with new_price.
            scope: 'row' — this row only; 'good' — every price row of this good;
                'group' — every good in this good's group.
            clinic_id: Restrict 'good' or 'group' to a single clinic (0 = all).
            confirm: Must be true to actually write. Without it nothing changes.
            expected_price: Optional optimistic guard for a confirmed row update.
                The current price must still equal this value. Only valid with
                scope='row' and confirm=true; this is not an atomic CAS.
        """
        if scope not in _PRICE_SCOPES:
            raise ToolInputError(f"scope must be one of {list(_PRICE_SCOPES)}, got '{scope}'")
        if bool(new_price) == bool(change_percent):
            raise ToolInputError(
                "Pass exactly one of new_price or change_percent: "
                "two ways to say the same number means guessing which one was meant."
            )
        if new_price and scope == "group":
            raise ToolInputError(
                "scope='group' does not accept new_price: setting every good in a "
                "group to the same price is almost never intended. Use change_percent."
            )
        if new_price < 0 or (new_price == 0 and change_percent == 0):
            raise ToolInputError("new_price must be positive.")
        if expected_price and (scope != "row" or not confirm):
            raise ToolInputError(
                "expected_price is only valid with scope='row' and confirm=true."
            )

        row = _price_row(await crud_get_by_id(
            "/rest/api/goodSaleParam", sale_param_id,
            fresh=bool(confirm and expected_price),
        ))
        if str(row.get("price_formation") or "") == "increase":
            raise ToolInputError(
                f"Sale parameter {sale_param_id} derives its price from a markup "
                "(price_formation='increase'), so writing price would change nothing. "
                "Change the markup instead."
            )

        current = _money(row.get("price"), field="price")
        if expected_price:
            expected = _caller_number(expected_price, field="expected_price")
            if current != expected:
                raise ToolInputError(
                    f"expected_price does not match the current price of sale parameter "
                    f"{sale_param_id}; current price is {current}. No price was changed. "
                    "Read the row again before retrying."
                )
        target = _apply_change(current, new_price, change_percent)

        good_id = int(row.get("good_id") or 0)
        good = {}
        if good_id:
            good_payload = await crud_get_by_id("/rest/api/good", good_id)
            good_data = good_payload.get("data", {}) if isinstance(good_payload, dict) else {}
            good = good_data.get("good") if isinstance(good_data, dict) else {}
            good = good if isinstance(good, dict) else {}
        good_rows = await _rows_for_good(good_id, clinic_id) if good_id else [row]
        group_id = int(good.get("group_id") or 0)
        needs_group = not confirm or scope == "group"
        group_goods, group_goods_count = (
            await _goods_in_group(group_id) if group_id and needs_group else ([], 0)
        )
        group_limit_note = ""
        if group_goods is None:
            group_limit_note = _fetch_limit_message(f"goods in group {group_id}", group_goods_count)
            if confirm or scope == "group":
                raise ToolInputError(group_limit_note)
            group_goods = []

        clinic_args = {"clinic_id": clinic_id} if clinic_id else {}
        if not confirm:
            _change_args = (
                {"new_price": new_price} if new_price else {"change_percent": change_percent}
            )
            group_ids = [int(member.get("id") or 0) for member in group_goods if member.get("id")]
            group_rows_total, group_rows_writable = (
                (None, None) if group_limit_note else await _group_row_counts(group_ids, clinic_id)
            )
            good_writable = _writable_count(good_rows)

            def _variant(
                variant_scope: str, *, rows: int | None, writable: int | None,
                note: str, call, limit_note: str = "", **extra
            ) -> dict:
                exceeds = writable is None or writable > _PRICE_UPDATE_ROW_LIMIT
                if limit_note:
                    note = limit_note
                elif writable is None:
                    note = (
                        f"{note} Не предлагается: апстрим не вернул totalCount, "
                        "и число строк неизвестно."
                    )
                elif exceeds:
                    note = (
                        f"{note} Не выполнится: {writable} строк при пределе "
                        f"{_PRICE_UPDATE_ROW_LIMIT} за вызов. Сузьте до клиники "
                        "(`clinic_id`) или делайте такую переоценку отчётом и руками."
                    )
                return {
                    "scope": variant_scope,
                    "rows": rows,
                    "writable_rows": writable,
                    "exceeds_limit": exceeds,
                    "note": note,
                    "call": None if exceeds else call,
                    **extra,
                }

            variants = [
                _variant(
                    "row", rows=1, writable=_writable_count([row]),
                    note=(
                        f"Только эта строка: клиника {row.get('clinic_id')}, "
                        f"единица продажи {row.get('unit_sale_id')}."
                    ),
                    call=dict(
                        _change_args, sale_param_id=sale_param_id, scope="row", confirm=True,
                        expected_price=str(current), **clinic_args,
                    ),
                ),
                _variant(
                    "good", rows=len(good_rows), writable=good_writable,
                    note=(
                        f"Все строки цены товара {good_id}"
                        + (f" в клинике {clinic_id}." if clinic_id else " во всех клиниках.")
                    ),
                    call=dict(
                        _change_args, sale_param_id=sale_param_id, scope="good", confirm=True,
                        **clinic_args,
                    ),
                ),
                _variant(
                    "group", rows=group_rows_total, writable=group_rows_writable,
                    goods=group_goods_count,
                    limit_note=group_limit_note,
                    note=(
                        (
                            f"Все товары группы {group_id} — только процентом."
                            if change_percent
                            else f"Все товары группы {group_id} — только процентом: "
                                 "повторите вызов с `change_percent`."
                        )
                        if group_id else "Группа у товара не указана."
                    ),
                    call=(
                        {
                            "sale_param_id": sale_param_id, "scope": "group",
                            "change_percent": change_percent, "confirm": True,
                            **clinic_args,
                        }
                        if group_ids and change_percent else None
                    ),
                ),
            ]

            preview = {
                "applied": False,
                "sale_param_id": sale_param_id,
                "good_id": good_id,
                "good_title": good.get("title"),
                "clinic_id": row.get("clinic_id"),
                "unit_sale_id": row.get("unit_sale_id"),
                "status": row.get("status"),
                "price_formation": row.get("price_formation"),
                "current_price": row.get("price"),
                "new_price": str(target),
                "sale_band": _sale_band(target, row),
                "scope": scope,
                "variants": variants,
                "next_step": (
                    "Ничего не изменено. Для подтверждения используйте аргументы "
                    "из поля call выбранного варианта. При call=null смотрите note."
                ),
            }
            return preview


        if scope == "row":
            targets = [row]
        elif scope == "good":
            targets = good_rows
        else:
            targets = []
            for member in group_goods:
                member_id = int(member.get("id") or 0)
                if member_id:
                    targets.extend(await _rows_for_good(member_id, clinic_id))

        writable = [item for item in targets if _is_writable(item)]
        skipped_derived = [item.get("id") for item in targets if not _is_writable(item)]
        if len(writable) > _PRICE_UPDATE_ROW_LIMIT:
            raise ToolInputError(
                f"This variant touches {len(writable)} price rows, above the "
                f"{_PRICE_UPDATE_ROW_LIMIT}-row limit for a single call. A repricing "
                "that large is done from a report and by hand, not by one agent call."
            )

        plan: list[dict] = []
        for item in writable:
            item_id = int(item.get("id") or 0)
            if not item_id:
                continue
            before = _money(item.get("price"), field="price")
            item_target = target if new_price else _apply_change(before, 0, change_percent)
            plan.append({
                "sale_param_id": item_id,
                "clinic_id": item.get("clinic_id"),
                "before": item.get("price"),
                "target": str(item_target),
            })

        updated: list[dict] = []
        acknowledged_writes = 0

        def _reason(exc: Exception) -> dict:
            status_code = getattr(exc, "status_code", None)
            if isinstance(status_code, int):
                return {
                    "code": f"http_{status_code}",
                    "message": "Vetmanager rejected the price update.",
                }
            name = type(exc).__name__.lower()
            if "timeout" in name:
                return {"code": "timeout", "message": "Vetmanager did not answer in time."}
            if any(word in name for word in ("connect", "resolution", "tls")):
                return {"code": "connection", "message": "Vetmanager could not be reached."}
            if name == "toolerror":
                return {
                    "code": "malformed_response",
                    "message": "Vetmanager returned an unusable verification response.",
                }
            return {"code": "upstream_error", "message": "Vetmanager update failed."}

        def _incomplete(index: int, *, phase: str, reason: dict, acknowledged: bool,
                        write_state: str) -> dict:
            failed = {
                **plan[index],
                "phase": phase,
                "reason": reason,
                "write_acknowledged": acknowledged,
                "write_state": write_state,
            }
            untouched = plan[index + 1:]
            resume_calls = [
                {
                    "sale_param_id": item["sale_param_id"],
                    "scope": "row",
                    "new_price": item["target"],
                    "expected_price": item["before"],
                    "confirm": True,
                    **clinic_args,
                }
                for item in untouched
            ]
            first = updated[0] if updated else {}
            return {
                "applied": False,
                "complete": False,
                "partially_applied": acknowledged_writes > 0,
                "status": "partial" if acknowledged_writes > 0 else "failed",
                "scope": scope,
                "updated_rows": len(updated),
                "acknowledged_writes": acknowledged_writes,
                "sale_param_id": sale_param_id,
                "before": first.get("before"),
                "after": first.get("after"),
                "updated": updated,
                "failed": failed,
                "untouched": untouched,
                "resume_calls": resume_calls,
                "retry_policy": {
                    "repeat_same_percentage_call": False,
                    "safe_completion": "read_failed_then_apply_absolute_targets",
                },
                "next_step": (
                    "Do not repeat the original percentage repricing. Read the failed row, "
                    "apply its absolute target only if still needed, then run resume_calls."
                ),
                "skipped_derived_price_rows": skipped_derived,
            }

        for index, item in enumerate(plan):
            item_id = item["sale_param_id"]
            try:
                await crud_update(
                    "/rest/api/goodSaleParam", item_id, {"price": item["target"]}
                )
                acknowledged_writes += 1
            except Exception as exc:
                status_code = getattr(exc, "status_code", None)
                return _incomplete(
                    index,
                    phase="put",
                    reason=_reason(exc),
                    acknowledged=False,
                    write_state="not_written" if status_code == 404 else "unknown",
                )

            try:
                after = _price_row(await crud_get_by_id("/rest/api/goodSaleParam", item_id))
                after_price = _money(after.get("price"), field="price")
            except Exception as exc:
                return _incomplete(
                    index, phase="verify", reason=_reason(exc),
                    acknowledged=True, write_state="unknown",
                )
            if after_price != Decimal(item["target"]):
                return _incomplete(
                    index,
                    phase="verify",
                    reason={
                        "code": "verification_mismatch",
                        "message": "The read-back price did not match the requested target.",
                    },
                    acknowledged=True,
                    write_state="unknown",
                )
            updated.append({
                "sale_param_id": item_id,
                "clinic_id": item["clinic_id"],
                "before": item["before"],
                "target": item["target"],
                "after": after.get("price"),
            })

        first = updated[0] if updated else {}
        return {
            "applied": True,
            "complete": True,
            "partially_applied": False,
            "status": "completed",
            "scope": scope,
            "updated_rows": len(updated),
            "acknowledged_writes": acknowledged_writes,
            "sale_param_id": sale_param_id,
            "before": first.get("before"),
            "after": first.get("after"),
            "updated": updated,
            "skipped_derived_price_rows": skipped_derived,
        }

    @mcp.tool
    async def update_supplier(
        supplier_id: int,
        company_name: str = "",
        contact_person: str = "",
        phone: str = "",
        mail: str = "",
        address: str = "",
        note: str = "",
        status: str = "",
    ) -> dict:
        """Update an existing supplier/counterparty.

        Note: Vetmanager API does not allow deleting suppliers via REST.

        Args:
            supplier_id: ID of the supplier to update.
            company_name: Updated company name (leave empty to keep current).
            contact_person: Updated contact person name.
            phone: Updated phone number.
            mail: Updated email address.
            address: Updated postal address.
            note: Updated notes.
            status: Updated status.
        """
        payload: dict = {}
        if company_name:
            payload["company_name"] = company_name
        if contact_person:
            payload["contact_person"] = contact_person
        if phone:
            payload["phone"] = phone
        if mail:
            payload["mail"] = mail
        if address:
            payload["address"] = address
        if note:
            payload["note"] = note
        if status:
            payload["status"] = status
        return await crud_update("/rest/api/Suppliers", supplier_id, payload)

    @mcp.tool
    async def get_good_stock_balance(
        good_id: int,
        clinic_id: int,
    ) -> dict:
        """Get the current stock balance (remaining quantity) for a specific good in the warehouse.

        Uses the dedicated RestOfGoodInWarehouse endpoint which returns the actual
        remaining quantity accounting for all receipts and write-offs.
        Both good_id and clinic_id are required by the API.

        Args:
            good_id: ID of the good/product to check stock for.
            clinic_id: Required clinic/branch ID; choose the intended clinic explicitly.
        """
        _positive_id(good_id, "good_id")
        _positive_id(clinic_id, "clinic_id")
        return await _get_stock_balance(good_id, clinic_id)

    @mcp.tool
    async def get_good_stock_balance_by_store(good_id: int, clinic_id: int, store_id: int) -> dict:
        """Get a tracked good's balance in one active sale or storage warehouse.

        Uses fresh inventory pages and verifies the counts and store links.
        Parties and quantities can change between requests. Read quantity_str
        for the exact result rounded to three decimal places in unit_storage_id.

        Domain synonyms: остаток по складу, остаток товара на конкретном складе,
        остаток в единице хранения, warehouse stock balance.

        Args:
            good_id: Tracked good ID.
            clinic_id: Branch that owns the warehouse.
            store_id: ID of the intended active warehouse.
        """
        _positive_id(good_id, "good_id")
        _positive_id(clinic_id, "clinic_id")
        _positive_id(store_id, "store_id")
        return await read_stock_by_store(good_id, clinic_id, store_id)

    @mcp.tool
    async def get_goods_stock_balances(good_ids: JsonList[int], clinic_id: int) -> dict:
        """Get fresh stock balances for 1–20 goods in one explicit clinic.

        Makes one warehouse REST request per good, in input order. An upstream
        error or invalid quantity fails the whole batch; no partial list is returned.
        Services without warehouse accounting can return zero: use catalog
        is_warehouse_account to distinguish them from out-of-stock goods.

        Args:
            good_ids: Unique positive good IDs (1–20).
            clinic_id: Required clinic/branch ID; never inferred from a default.
        """
        _positive_id(clinic_id, "clinic_id")
        if not 1 <= len(good_ids) <= _STOCK_BATCH_LIMIT:
            raise ToolInputError("good_ids must contain 1 to 20 IDs.")
        if len(good_ids) != len(set(good_ids)):
            raise ToolInputError("good_ids must be unique.")
        for good_id in good_ids:
            _positive_id(good_id, "good_id")
        balances = []
        try:
            async with asyncio.timeout(_STOCK_BATCH_TIMEOUT_SECONDS):
                for good_id in good_ids:
                    item = await _get_stock_balance(good_id, clinic_id)
                    balances.append({key: item[key] for key in ("good_id", "quantity", "quantity_str")})
        except TimeoutError as exc:
            raise reportable_error("Stock balance batch timed out; no partial results returned.") from exc
        return {"clinic_id": clinic_id, "balances": balances}
