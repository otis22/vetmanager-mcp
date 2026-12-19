"""Read a warehouse balance from validated party account documents."""

from decimal import Decimal, ROUND_HALF_UP, localcontext
import re

from exceptions import reportable_error
from filters import FILTER_FIELDS_BY_ENTITY, eq
from tools.crud_helpers import crud_get_by_id, paginate_all, unwrap_single_record

_STORE_TYPES = frozenset({"sale", "storage"})
_ROW_STATES = frozenset({"active", "disabled", "disabled_by_inventar"})
_POSTED_PARTY_STATES = frozenset({"exec", "temporary"})
_PARTY_STATES = _POSTED_PARTY_STATES | {"save", "deleted"}
_MAX_STORES = 100
_QUANTITY_STEP = Decimal("0.001")
_QUANTITY_FORMAT = re.compile(r"[+-]?[0-9]{1,15}(?:\.[0-9]{1,10})?")


def _stock_id(value: object) -> int:
    if isinstance(value, str) and value.isdecimal() and len(value) <= 20:
        value = int(value)
    if type(value) is not int or value <= 0:
        raise reportable_error("Vetmanager returned an invalid stock record identifier.")
    return value


async def _stock_record(endpoint: str, entity: str, record_id: int) -> dict:
    response = await crud_get_by_id(endpoint, record_id, fresh=True)
    record = unwrap_single_record(response, entity)
    if record is None or response.get("success") is not True:
        raise reportable_error(f"Vetmanager returned no valid stock record for {entity}.")
    if _stock_id(record.get("id")) != record_id:
        raise reportable_error(f"Vetmanager returned a different stock record for {entity}.")
    return record


def _stock_quantity(value: object) -> Decimal:
    if type(value) is int and -(10**15) < value < 10**15:
        return Decimal(value)
    if isinstance(value, str) and _QUANTITY_FORMAT.fullmatch(value):
        return Decimal(value)
    raise reportable_error("Vetmanager returned an invalid stock quantity.")


def _party_location(row: dict, good_id: int) -> tuple[int, int, str]:
    _stock_id(row.get("id"))
    if _stock_id(row.get("good_id")) != good_id:
        raise reportable_error("Vetmanager returned a stock party row for another good.")
    party = row.get("document")
    party_id = _stock_id(row.get("document_id"))
    if not isinstance(party, dict) or _stock_id(party.get("id")) != party_id:
        raise reportable_error("Vetmanager returned an inconsistent stock party link.")
    row_state = row.get("status")
    party_state = party.get("status")
    if not isinstance(row_state, str) or row_state not in _ROW_STATES:
        raise reportable_error("Vetmanager returned an unknown stock party row status.")
    if not isinstance(party_state, str) or party_state not in _PARTY_STATES:
        raise reportable_error("Vetmanager returned an unknown stock party status.")
    return party_id, _stock_id(party.get("store_id")), party_state


async def read_stock_by_store(good_id: int, clinic_id: int, store_id: int) -> dict:
    """Return rounded stock for one verified active store and tracked product."""
    store = await _stock_record("/rest/api/stores", "stores", store_id)
    if _stock_id(store.get("clinic_id")) != clinic_id:
        raise reportable_error("The requested store does not belong to this clinic.")
    if store.get("status") != "active":
        raise reportable_error("The requested store is inactive.")
    store_type = store.get("type")
    if not isinstance(store_type, str) or store_type not in _STORE_TYPES:
        raise reportable_error("The requested store has an unsupported type.")

    good = await _stock_record("/rest/api/Good", "good", good_id)
    if good.get("is_warehouse_account") not in (True, 1, "1"):
        raise reportable_error("The requested good does not use stock tracking.")
    unit_storage_id = _stock_id(good.get("unit_storage_id"))
    rows, _ = await paginate_all(
        "/rest/api/PartyAccountDoc",
        filters=[eq("good_id", good_id)],
        allowed_filter_properties=FILTER_FIELDS_BY_ENTITY["partyAccountDoc"],
        entity_key="partyAccountDoc",
        max_rows=10_000,
        max_calls=101,
        keyset_id=True,
        require_complete_count=True,
        fresh=True,
    )
    verified_stores = {store_id}
    party_links: dict[int, tuple[int, str]] = {}
    quantities = []
    for row in rows:
        party_id, party_store_id, party_state = _party_location(row, good_id)
        link = (party_store_id, party_state)
        if party_links.setdefault(party_id, link) != link:
            raise reportable_error("Vetmanager returned an inconsistent stock party link.")
        if party_store_id not in verified_stores:
            if len(verified_stores) >= _MAX_STORES:
                raise reportable_error("The stock scan exceeded its store lookup budget.")
            await _stock_record("/rest/api/stores", "stores", party_store_id)
            verified_stores.add(party_store_id)
        if party_store_id == store_id and row["status"] == "active" and party_state in _POSTED_PARTY_STATES:
            quantities.append((_stock_quantity(row.get("quantity")), _stock_quantity(row.get("written_of_quantity"))))

    with localcontext(prec=32):
        total = sum((received - written for received, written in quantities), Decimal(0))
        quantity = total.quantize(_QUANTITY_STEP, rounding=ROUND_HALF_UP)
    return {
        "good_id": good_id,
        "clinic_id": clinic_id,
        "store_id": store_id,
        "store_type": store_type,
        "unit_storage_id": unit_storage_id,
        "quantity": float(quantity),
        "quantity_str": str(quantity),
    }
