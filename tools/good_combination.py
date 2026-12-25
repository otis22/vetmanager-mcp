"""Preview, create and verify one ordinary GoodTag combination."""

import asyncio
import json
import unicodedata
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from typing import Annotated, TypedDict
from uuid import uuid4
from weakref import WeakValueDictionary

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field, StrictBool
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

import storage
from exceptions import AuthError, ToolInputError, VetmanagerError, reportable_error
from filters import JsonList, build_list_query_params, eq
from observability_logging import RUNTIME_LOGGER
from pet_status_confirmation import TTL, consume, issue
from request_cache import REQUEST_CACHE
from runtime_auth import RuntimeCredentials, get_current_runtime_credentials
from storage_models import GoodCombinationAttempt
from tools.crud_helpers import extract_list_page, normalize_record_id, unwrap_single_record
from tools.good import _normalize_is_template, combination_price_query
from validators import PositiveReferenceIdParam
from vetmanager_auth import VETMANAGER_AUTH_MODE_DOMAIN_API_KEY, VETMANAGER_AUTH_MODE_USER_TOKEN
from vetmanager_client import VetmanagerClient


_CLINICS = "/rest/api/clinics"
_TAGS = "/rest/api/goodTag"
_SALE_PARAMS = "/rest/api/goodSaleParam"
_TYPE_CATALOGUE = "/rest/api/ComboManualName"
_TYPES = "/rest/api/ComboManualItem"
_PURPOSE = "good-combination"
_CLINIC_TTL = 3600
_CLINIC_LOOKUPS: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


class CombinationGood(TypedDict):
    good_id: PositiveReferenceIdParam
    quantity: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]


def _decimal(value: object) -> Decimal:
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise reportable_error("Ветменеджер вернул некорректное числовое значение.") from None
    if not number.is_finite():
        raise reportable_error("Ветменеджер вернул некорректное числовое значение.")
    return number


def _id(record: dict, key: str = "id") -> int:
    return normalize_record_id(record.get(key), label=key)


def _flag(record: dict, key: str) -> bool | None:
    return _normalize_is_template(record.get(key))


def _credentials() -> RuntimeCredentials:
    credentials = get_current_runtime_credentials()
    if credentials is None or credentials.vetmanager_auth.auth_mode not in {
        VETMANAGER_AUTH_MODE_DOMAIN_API_KEY, VETMANAGER_AUTH_MODE_USER_TOKEN,
    }:
        raise ToolInputError("Не подтверждён режим подключения для проверки списка филиалов.")
    return credentials


async def _single_clinic(client: VetmanagerClient, credentials: RuntimeCredentials, *, fresh: bool) -> int:
    auth = credentials.vetmanager_auth
    cache_key = (f"good-combination-clinics:{auth.domain}:{credentials.account_id}:"
                 f"{credentials.connection_id}:{auth.auth_mode}:{auth.credential_fingerprint()}")
    cacheable = credentials.connection_id is not None
    async with _CLINIC_LOOKUPS.setdefault(cache_key, asyncio.Lock()):
        if cacheable and not fresh:
            cached = await REQUEST_CACHE.get(cache_key)
            if cached is not None:
                return cached
        try:
            payload = await client.get(_CLINICS, params={"limit": 2, "offset": 0}, cache=False, retry=False)
            if client.last_response_status_code != 200:
                raise reportable_error("Ветменеджер не подтвердил полный список филиалов ответом HTTP 200.")
            rows, total = extract_list_page(payload, endpoint=_CLINICS, entity_key="clinics")
            if total is None or len(rows) != min(2, total):
                raise reportable_error("Ответ Ветменеджера не подтверждает полноту списка филиалов.")
            if total != 1 or rows[0].get("status") != "ACTIVE":
                raise ToolInputError("Для создания комбинации нужен ровно один филиал в кабинете, и он должен действовать.")
            clinic_id = _id(rows[0])
        except (VetmanagerError, ToolError, ValueError):
            if cacheable:
                await REQUEST_CACHE.invalidate_tag(cache_key)
            raise
        if cacheable:
            await REQUEST_CACHE.set(cache_key, clinic_id, _CLINIC_TTL, (cache_key,))
        return clinic_id


async def _candidate_rows(client: VetmanagerClient, endpoint: str, entity: str, filters: list,
                          *, fresh: bool, extra: dict | None = None) -> list[dict]:
    params = build_list_query_params(limit=2, offset=0, filters=filters, extra=extra)
    payload = await client.get(endpoint, params=params, cache=not fresh)
    if fresh and client.last_response_status_code != 200:
        raise reportable_error(f"Ветменеджер не подтвердил результат для {entity} ответом HTTP 200.")
    rows, total = extract_list_page(payload, endpoint=endpoint, entity_key=entity)
    if total is None or len(rows) != min(2, total):
        raise reportable_error(f"Ветменеджер вернул неполный результат для {entity}.")
    return rows


async def _one_row(client: VetmanagerClient, endpoint: str, entity: str, filters: list, *, fresh: bool) -> dict | None:
    rows = await _candidate_rows(client, endpoint, entity, filters, fresh=fresh)
    if len(rows) > 1:
        raise reportable_error(f"Ветменеджер не вернул однозначный результат для {entity}.")
    return rows[0] if rows else None


async def _check_type(client: VetmanagerClient, type_id: int, *, fresh: bool) -> None:
    catalogue = await _one_row(client, _TYPE_CATALOGUE, "comboManualName", [eq("name", "combination_type")], fresh=fresh)
    if not catalogue or catalogue.get("name") != "combination_type":
        raise reportable_error("Ветменеджер не подтвердил справочник типов комбинаций.")
    catalogue_id = _id(catalogue)
    kind = await _one_row(client, _TYPES, "comboManualItem", [
        eq("combo_manual_id", catalogue_id), eq("value", type_id), eq("is_active", 1),
    ], fresh=fresh)
    if kind is None:
        raise ToolInputError("Укажите действующий тип комбинации.")
    if (_id(kind, "combo_manual_id") != catalogue_id or _id(kind, "value") != type_id
            or _flag(kind, "is_active") is not True):
        raise reportable_error("Ветменеджер вернул противоречивые данные о типе комбинации.")


async def _check_good(client: VetmanagerClient, good_id: int, clinic_id: int, *, fresh: bool) -> int:
    payload = await client.get(f"/rest/api/good/{good_id}", fresh=fresh)
    data = payload.get("data") if isinstance(payload, dict) and payload.get("success") is True else None
    card = unwrap_single_record(payload, "good")
    if (fresh and client.last_response_status_code != 200
            or not isinstance(data, dict) or str(data.get("totalCount", 1)) != "1"
            or card is None or _id(card) != good_id):
        raise reportable_error("Ветменеджер не подтвердил карточку позиции.")
    if any(str(card.get(flag)) != "1" for flag in ("is_active", "is_for_sale")):
        raise ToolInputError(f"Позиция {good_id} должна действовать и быть доступной для продажи.")
    option = await _one_row(client, _SALE_PARAMS, "goodSaleParam", [
        eq("good_id", good_id), eq("clinic_id", clinic_id), eq("status", "active"),
    ], fresh=fresh)
    if option is None:
        raise ToolInputError(f"Для позиции {good_id} нужен действующий параметр продажи в филиале.")
    sale_id = _id(option)
    if not _sale_option_matches(option, good_id, clinic_id, sale_id):
        raise reportable_error("Ветменеджер вернул противоречивый параметр продажи.")
    return sale_id


def _sale_option_matches(option: dict, good_id: int, clinic_id: int, sale_id: int) -> bool:
    return (_id(option) == sale_id and _id(option, "good_id") == good_id
            and _id(option, "clinic_id") == clinic_id and option.get("status") == "active")


def _tag_matches(record: dict, tag_id: int, plan: dict) -> bool:
    if (_id(record) != tag_id or record.get("title") != plan["title"]
            or _id(record, "type_id") != plan["type_id"] or _flag(record, "is_active") is not True
            or _flag(record, "is_template") is not False):
        return False
    positions = record.get("positions")
    expected = {item["good_id"]: item for item in plan["goods"]}
    if not isinstance(positions, list) or len(positions) != len(expected):
        return False
    for row in positions:
        if not isinstance(row, dict) or not isinstance(row.get("good"), dict):
            return False
        good_id = _id(row["good"])
        wanted = expected.pop(good_id, None)
        if (wanted is None or _id(row, "tag_id") != tag_id
                or _decimal(row.get("quantity")) != _decimal(wanted["quantity"])
                or _id(row, "sale_param_id") != wanted["sale_param_id"]
                or not isinstance(row.get("good_sale_param"), dict)
                or not _sale_option_matches(row["good_sale_param"], good_id, plan["clinic_id"], wanted["sale_param_id"])):
            return False
    return True


async def _read_tags(client: VetmanagerClient, plan: dict, *, tag_id: int | None = None) -> list[dict]:
    filters = [eq("id", tag_id)] if tag_id is not None else [eq("title", plan["title"])]
    return await _candidate_rows(client, _TAGS, "goodTag", filters, fresh=True, extra={"clinic_id": plan["clinic_id"]})


def _creation_id(payload: object, status_code: int | None) -> int | None:
    if status_code not in (200, 201) or not isinstance(payload, dict) or payload.get("success") is not True:
        return None
    data = payload.get("data")
    if not isinstance(data, dict):
        return None
    count = data.get("totalCount", 1)
    if type(count) is not int or count != 1:
        return None
    record = unwrap_single_record(payload, "goodTag")
    if record is None:
        return None
    try:
        tag_id = _id(record)
    except (ToolError, ValueError):
        return None
    return tag_id if tag_id <= 2**31 - 1 else None


async def _calculate(client: VetmanagerClient, tag_id: int, clinic_id: int) -> dict:
    payload = await client.get("/rest/api/good/checkProductData", params=combination_price_query(tag_id, 1.0, clinic_id), fresh=True)
    data = payload.get("data") if isinstance(payload, dict) and payload.get("success") is True else None
    good = data.get("good") if isinstance(data, dict) else None
    if (client.last_response_status_code != 200
            or not isinstance(good, dict) or str(good.get("id")) != f"-{tag_id}"
            or _id(good, "tag_id") != tag_id or _decimal(good.get("qty")) != 1
            or _decimal(good.get("amount")) < 0 or _decimal(good.get("price")) < 0):
        raise reportable_error("Ветменеджер не подтвердил расчёт созданной комбинации.")
    can_add = _flag(data, "action_is_possible")
    if can_add is None:
        raise reportable_error("Ветменеджер не подтвердил возможность добавления в счёт.")
    return {
        "status": "verified" if can_add else "not_available",
        "calculation": {"good": {key: good[key] for key in ("id", "tag_id", "qty", "amount", "price")},
                        "action_is_possible": can_add, "allowed_quantity": data.get("allowed_quantity")},
    }


async def _verify_calculation(client: VetmanagerClient, tag_id: int, clinic_id: int) -> dict:
    try:
        return await _calculate(client, tag_id, clinic_id)
    except (VetmanagerError, ToolError, ValueError):
        return {"status": "check_failed", "message": "Не удалось подтвердить расчёт созданной комбинации."}


def _outcome(plan: dict, status: str, tag_id: int | None, verification: dict) -> dict:
    return {"creation_status": status, "tag_id": tag_id, "clinic_id": plan["clinic_id"], "verification": verification}


async def _reconcile(client: VetmanagerClient, plan: dict, *, owner_digest: str, same_plan: bool = True,
                     pending: GoodCombinationAttempt | None = None) -> dict:
    original_id = pending.tag_id if same_plan and pending is not None else None
    known_id = original_id if pending is not None and pending.owner_digest == owner_digest else None
    status = "created" if known_id is not None else "unknown"
    try:
        records = await _read_tags(client, plan)
        if len(records) > 1:
            return _outcome(plan, status, known_id, {"status": "conflict"})
        if records:
            record = records[0]
            tag_id = _id(record)
            if same_plan and original_id in (None, tag_id) and _tag_matches(record, tag_id, plan):
                if not await client.invalidate_cached_reads(_TAGS):
                    return _outcome(plan, status, known_id, {
                        "status": "check_failed" if known_id is not None else "unconfirmed",
                        "message": "Состав совпал. Не удалось обновить кэш подбора. Повторите проверку чтением.",
                    })
                if known_id is not None:
                    verification = await _verify_calculation(client, known_id, plan["clinic_id"])
                    if verification["status"] != "check_failed":
                        await _record_outcome(pending, confirmed=True)
                    return _outcome(plan, "created", known_id, verification)
                return _outcome(plan, "reconciled", tag_id, {"status": "matched"})
            return _outcome(plan, status, known_id, {
                "status": "conflict", "conflicting_tag_id": tag_id,
            })
    except AuthError:
        return _outcome(plan, "unknown", None, {"status": "unconfirmed"})
    except (VetmanagerError, ToolError, ValueError):
        pass
    return _outcome(plan, status, known_id, {
        "status": "check_failed" if known_id is not None else "unconfirmed",
        "message": "Исход нельзя подтвердить чтением. Повторная отправка закрыта.",
    })


def _name_digest(domain: str, title: str) -> str:
    normalized = unicodedata.normalize("NFKD", title.casefold())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return _attempt_digest(domain, "name", normalized)


def _attempt_digest(domain: str, context: str, value: str | dict) -> str:
    identity = json.dumps([_PURPOSE, context, domain, value], sort_keys=True, ensure_ascii=False,
                          separators=(",", ":")).encode()
    return sha256(identity).hexdigest()


async def _record_outcome(attempt: GoodCombinationAttempt, *, confirmed: bool, tag_id: int | None = None) -> bool:
    filters = (GoodCombinationAttempt.name_digest == attempt.name_digest,
               GoodCombinationAttempt.attempt_id == attempt.attempt_id)
    statement = (delete(GoodCombinationAttempt).where(*filters) if confirmed
                 else update(GoodCombinationAttempt).where(*filters).values(tag_id=tag_id))
    try:
        async with storage.get_session_factory()() as session, session.begin():
            await session.execute(statement)
    except (SQLAlchemyError, RuntimeError, OSError) as exc:
        RUNTIME_LOGGER.warning("Good combination attempt retained", extra={
            "event_name": "good_combination_attempt_retained", "error_class": type(exc).__name__,
        })
        return False
    return True


async def _save_post_id(attempt: GoodCombinationAttempt, tag_id: int) -> bool:
    save = asyncio.create_task(_record_outcome(attempt, confirmed=False, tag_id=tag_id))
    try:
        return await asyncio.shield(save)
    except asyncio.CancelledError:
        await asyncio.shield(save)
        raise


async def _create(client: VetmanagerClient, credentials: RuntimeCredentials, plan: dict) -> dict:
    name_digest = _name_digest(credentials.domain, plan["title"])
    context_digest = _attempt_digest(credentials.domain, "plan", plan)
    owner_digest = _attempt_digest(credentials.domain, "owner", {
        "account_id": credentials.account_id, "connection_id": credentials.connection_id,
        "bearer_token_id": credentials.bearer_token_id, "subject_type": credentials.auth_subject_type,
        "subject_id": credentials.auth_subject_id, "mode": credentials.vetmanager_auth.auth_mode,
        "credential_fingerprint": credentials.vetmanager_auth.credential_fingerprint(),
    })
    attempt = GoodCombinationAttempt(name_digest=name_digest, attempt_id=str(uuid4()),
                                     context_digest=context_digest, owner_digest=owner_digest)
    collision = False
    pending = None
    async with storage.get_session_factory()() as session:
        try:
            async with session.begin():
                session.add(attempt)
                await session.flush()
                records = await _read_tags(client, plan)
                if len(records) > 1:
                    await session.delete(attempt)
                    return _outcome(plan, "conflict", None, {"status": "conflict"})
                if records:
                    existing = records[0]
                    tag_id = _id(existing)
                    if not _tag_matches(existing, tag_id, plan):
                        raise ToolInputError(f"Комбинация с этим именем отличается от предпросмотра (ID {tag_id}).")
                    await session.delete(attempt)
                    return _outcome(plan, "existing", tag_id, {"status": "matched"})
                if await _single_clinic(client, credentials, fresh=True) != plan["clinic_id"]:
                    raise ToolInputError("Филиал изменился. Получите новый предпросмотр комбинации.")
        except IntegrityError:
            collision = True
            pending = await session.get(GoodCombinationAttempt, name_digest)

    if collision:
        return await _reconcile(client, plan, owner_digest=owner_digest, pending=pending,
                                same_plan=pending is None or pending.context_digest == context_digest)

    payload = {
        "title": plan["title"], "type_id": plan["type_id"], "is_template": 0,
        "department_id": 0, "forAllClinics": 1,
        "goods": [{"good_id": row["good_id"], "quantity": row["quantity"]} for row in plan["goods"]],
    }
    try:
        response = await client.post(_TAGS, json=payload, retry=False, capture_response=True)
    except (VetmanagerError, ValueError, asyncio.CancelledError) as exc:
        if not client.write_dispatch_started:
            await _record_outcome(attempt, confirmed=True)
            raise
        await REQUEST_CACHE.invalidate_tag(f"{credentials.domain}:goodtag")
        if isinstance(exc, asyncio.CancelledError):
            known_id = _creation_id(client.captured_post_response, client.last_response_status_code)
            if known_id is not None:
                await _save_post_id(attempt, known_id)
            raise
        return await _reconcile(client, plan, owner_digest=owner_digest)
    tag_id = _creation_id(response, client.last_response_status_code)
    if tag_id is None:
        return await _reconcile(client, plan, owner_digest=owner_digest)

    if not await _save_post_id(attempt, tag_id):
        return _outcome(plan, "created", tag_id, {
            "status": "check_failed",
            "message": "Ветменеджер вернул ID нового набора. Хранилище MCP недоступно для сохранения результата проверки.",
        })
    matched = False
    verification = {"status": "check_failed", "message": "Набор создан, сверка состава или расчёта не завершена."}
    try:
        records = await _read_tags(client, plan, tag_id=tag_id)
        matched = len(records) == 1 and _tag_matches(records[0], tag_id, plan)
        if matched:
            verification = await _verify_calculation(client, tag_id, plan["clinic_id"])
    except (VetmanagerError, ToolError, ValueError):
        pass
    if matched and verification["status"] != "check_failed":
        await _record_outcome(attempt, confirmed=True)
    return _outcome(plan, "created", tag_id, verification)


def register(mcp: FastMCP) -> None:
    @mcp.tool
    async def create_good_combination(
        title: str,
        type_id: PositiveReferenceIdParam,
        goods: Annotated[JsonList[CombinationGood], Field(min_length=1)],
        confirm: StrictBool = False,
        confirmation: str = "",
        preview_clinic_id: PositiveReferenceIdParam | None = None,
    ) -> dict:
        """Preview or create an ordinary Vetmanager combination for a cabinet with one active branch.

        Domain synonyms: создать комбинацию, сохранить набор товаров и услуг.

        Show the user the preview before confirming. Reuse its exact inputs,
        opaque confirmation and returned clinic ID. The tool selects the branch.
        A created ID and its subsequent verification are reported separately.

        Args:
            title: Name of the combination.
            type_id: Active type value from the combination_type catalogue.
            goods: Goods or services with unique good_id and positive quantity.
            confirm: True only after the user approves the preview.
            confirmation: Single-use token returned by the preview.
            preview_clinic_id: Copy the clinic_id from the preview when confirming.
        """
        title = title.strip()
        if not title or title == "0" or len(title) > 100:
            raise ToolInputError("Укажите имя комбинации длиной до 100 символов.")
        if len({item["good_id"] for item in goods}) != len(goods):
            raise ToolInputError("Каждую позицию можно включить в комбинацию только один раз.")
        if bool(confirm) != bool(confirmation) or bool(confirm) != bool(preview_clinic_id):
            raise ToolInputError("Для подтверждения используйте токен и филиал из предпросмотра.")

        credentials = _credentials()
        client = VetmanagerClient()
        clinic_id = preview_clinic_id or await _single_clinic(client, credentials, fresh=False)
        await _check_type(client, type_id, fresh=confirm)
        positions = []
        for item in goods:
            sale_id = await _check_good(client, item["good_id"], clinic_id, fresh=confirm)
            positions.append({**item, "sale_param_id": sale_id})
        plan = {"title": title, "type_id": type_id, "clinic_id": clinic_id, "goods": positions}
        if not confirm:
            return {**plan, "expires_in_seconds": TTL, "confirmation": issue(plan, purpose=_PURPOSE)}
        consume(confirmation, plan, purpose=_PURPOSE)
        return await _create(client, credentials, plan)
