"""Scope registry and helpers for bearer-token access policies."""

from __future__ import annotations

import json
from collections.abc import Iterable
from urllib.parse import unquote

TOKEN_ACCESS_POLICY_VERSION = 1

SCOPE_CLIENTS_READ = "clients.read"
SCOPE_CLIENTS_WRITE = "clients.write"
SCOPE_PETS_READ = "pets.read"
SCOPE_PETS_WRITE = "pets.write"
SCOPE_ADMISSIONS_READ = "admissions.read"
SCOPE_ADMISSIONS_WRITE = "admissions.write"
SCOPE_MEDICAL_CARDS_READ = "medical_cards.read"
SCOPE_MEDICAL_CARDS_WRITE = "medical_cards.write"
SCOPE_FINANCE_READ = "finance.read"
SCOPE_FINANCE_WRITE = "finance.write"
SCOPE_INVENTORY_READ = "inventory.read"
SCOPE_INVENTORY_WRITE = "inventory.write"
SCOPE_USERS_READ = "users.read"
SCOPE_USERS_WRITE = "users.write"
SCOPE_MESSAGING_READ = "messaging.read"
SCOPE_MESSAGING_WRITE = "messaging.write"
SCOPE_RECORDS_DELETE = "records.delete"
SCOPE_REFERENCE_READ = "reference.read"
SCOPE_ANALYTICS_READ = "analytics.read"
SCOPE_ANALYTICS_WRITE = "analytics.write"
SCOPE_REPORT_AI_WRITE = "report_ai.write"
# Stage 310: the staff work schedule. It used to ride on `analytics.write`,
# which carried nothing else and lived only inside Full access — so adding a
# shift meant taking a key that deletes clients.
SCOPE_SCHEDULE_WRITE = "schedule.write"

# Stage 274: what the second layer answers when it does not recognise the
# request at all. Deliberately not a scope: no token can hold it, and no
# refusal message should offer it as something to ask an administrator for.
REQUEST_NOT_MAPPED = "__request_not_mapped__"

SUPPORTED_TOKEN_SCOPES = (
    SCOPE_ADMISSIONS_READ,
    SCOPE_ADMISSIONS_WRITE,
    SCOPE_ANALYTICS_READ,
    SCOPE_ANALYTICS_WRITE,
    SCOPE_CLIENTS_READ,
    SCOPE_CLIENTS_WRITE,
    SCOPE_FINANCE_READ,
    SCOPE_FINANCE_WRITE,
    SCOPE_INVENTORY_READ,
    SCOPE_INVENTORY_WRITE,
    SCOPE_MEDICAL_CARDS_READ,
    SCOPE_MEDICAL_CARDS_WRITE,
    SCOPE_MESSAGING_READ,
    SCOPE_MESSAGING_WRITE,
    SCOPE_PETS_READ,
    SCOPE_PETS_WRITE,
    SCOPE_RECORDS_DELETE,
    SCOPE_REFERENCE_READ,
    SCOPE_REPORT_AI_WRITE,
    SCOPE_SCHEDULE_WRITE,
    SCOPE_USERS_READ,
    SCOPE_USERS_WRITE,
)

# Every historical shape of "full access". A key stores the list it was issued
# with, so adding a scope would quietly shrink every key already out there:
# a snapshot here is how such a key is recognised and brought up to date.
LEGACY_FULL_ACCESS_SCOPE_SNAPSHOTS = (
    (
        SCOPE_ADMISSIONS_READ,
        SCOPE_ADMISSIONS_WRITE,
        SCOPE_ANALYTICS_READ,
        SCOPE_ANALYTICS_WRITE,
        SCOPE_CLIENTS_READ,
        SCOPE_CLIENTS_WRITE,
        SCOPE_FINANCE_READ,
        SCOPE_FINANCE_WRITE,
        SCOPE_INVENTORY_READ,
        SCOPE_INVENTORY_WRITE,
        SCOPE_MEDICAL_CARDS_READ,
        SCOPE_MEDICAL_CARDS_WRITE,
        SCOPE_MESSAGING_READ,
        SCOPE_MESSAGING_WRITE,
        SCOPE_PETS_READ,
        SCOPE_PETS_WRITE,
        SCOPE_REFERENCE_READ,
        SCOPE_USERS_READ,
        SCOPE_USERS_WRITE,
    ),
    # Before stage 270 gave deletion its own right.
    (
        SCOPE_ADMISSIONS_READ,
        SCOPE_ADMISSIONS_WRITE,
        SCOPE_ANALYTICS_READ,
        SCOPE_ANALYTICS_WRITE,
        SCOPE_CLIENTS_READ,
        SCOPE_CLIENTS_WRITE,
        SCOPE_FINANCE_READ,
        SCOPE_FINANCE_WRITE,
        SCOPE_INVENTORY_READ,
        SCOPE_INVENTORY_WRITE,
        SCOPE_MEDICAL_CARDS_READ,
        SCOPE_MEDICAL_CARDS_WRITE,
        SCOPE_MESSAGING_READ,
        SCOPE_MESSAGING_WRITE,
        SCOPE_PETS_READ,
        SCOPE_PETS_WRITE,
        SCOPE_REFERENCE_READ,
        SCOPE_REPORT_AI_WRITE,
        SCOPE_USERS_READ,
        SCOPE_USERS_WRITE,
    ),
    # Before stage 310 gave the work schedule its own right.
    (
        SCOPE_ADMISSIONS_READ,
        SCOPE_ADMISSIONS_WRITE,
        SCOPE_ANALYTICS_READ,
        SCOPE_ANALYTICS_WRITE,
        SCOPE_CLIENTS_READ,
        SCOPE_CLIENTS_WRITE,
        SCOPE_FINANCE_READ,
        SCOPE_FINANCE_WRITE,
        SCOPE_INVENTORY_READ,
        SCOPE_INVENTORY_WRITE,
        SCOPE_MEDICAL_CARDS_READ,
        SCOPE_MEDICAL_CARDS_WRITE,
        SCOPE_MESSAGING_READ,
        SCOPE_MESSAGING_WRITE,
        SCOPE_PETS_READ,
        SCOPE_PETS_WRITE,
        SCOPE_RECORDS_DELETE,
        SCOPE_REFERENCE_READ,
        SCOPE_REPORT_AI_WRITE,
        SCOPE_USERS_READ,
        SCOPE_USERS_WRITE,
    ),
)

LEGACY_REPORT_AI_PRESET_SCOPE_SNAPSHOTS = (
    (
        SCOPE_ANALYTICS_READ,
        SCOPE_REPORT_AI_WRITE,
    ),
)

# Stage 310: front desk as it was issued before the schedule became its own
# right. A key carries the manifest stored the day it was made, so without this
# the right would reach only keys issued from now on. Matching is exact: a
# manifest edited by hand is not this composition and is left alone.
LEGACY_FRONTDESK_PRESET_SCOPE_SNAPSHOTS = (
    (
        SCOPE_ADMISSIONS_READ,
        SCOPE_ADMISSIONS_WRITE,
        SCOPE_ANALYTICS_READ,
        SCOPE_CLIENTS_READ,
        SCOPE_CLIENTS_WRITE,
        SCOPE_FINANCE_READ,
        SCOPE_MESSAGING_WRITE,
        SCOPE_PETS_READ,
        SCOPE_PETS_WRITE,
        SCOPE_REFERENCE_READ,
        SCOPE_USERS_READ,
    ),
)

FRONTDESK_SCOPE_BUNDLE = (
    SCOPE_ADMISSIONS_READ,
    SCOPE_ADMISSIONS_WRITE,
    SCOPE_ANALYTICS_READ,
    SCOPE_CLIENTS_READ,
    SCOPE_CLIENTS_WRITE,
    SCOPE_FINANCE_READ,
    SCOPE_MESSAGING_WRITE,
    SCOPE_PETS_READ,
    SCOPE_PETS_WRITE,
    SCOPE_REFERENCE_READ,
    SCOPE_SCHEDULE_WRITE,
    SCOPE_USERS_READ,
)

REPORT_AI_ANALYTICS_SCOPE_BUNDLE = (
    SCOPE_ADMISSIONS_READ,
    SCOPE_ANALYTICS_READ,
    SCOPE_CLIENTS_READ,
    SCOPE_FINANCE_READ,
    SCOPE_INVENTORY_READ,
    SCOPE_MEDICAL_CARDS_READ,
    SCOPE_PETS_READ,
    SCOPE_REFERENCE_READ,
    SCOPE_REPORT_AI_WRITE,
    SCOPE_USERS_READ,
)

_READ_SCOPE_BY_ENTITY = {
    "admission": SCOPE_ADMISSIONS_READ,
    "breed": SCOPE_REFERENCE_READ,
    "cassa": SCOPE_FINANCE_READ,
    "cassaclose": SCOPE_FINANCE_READ,
    "city": SCOPE_REFERENCE_READ,
    "citytype": SCOPE_REFERENCE_READ,
    "client": SCOPE_CLIENTS_READ,
    "clientphone": SCOPE_CLIENTS_READ,
    "clinics": SCOPE_REFERENCE_READ,
    "closingofinvoices": SCOPE_FINANCE_READ,
    "combomanualitem": SCOPE_REFERENCE_READ,
    "combomanualname": SCOPE_REFERENCE_READ,
    "diagnoses": SCOPE_MEDICAL_CARDS_READ,
    "good": SCOPE_INVENTORY_READ,
    "goodgroup": SCOPE_INVENTORY_READ,
    "goodsaleparam": SCOPE_INVENTORY_READ,
    "goodtag": SCOPE_INVENTORY_READ,
    "hospital": SCOPE_MEDICAL_CARDS_READ,
    "hospitalblock": SCOPE_MEDICAL_CARDS_READ,
    "invoicedocument": SCOPE_FINANCE_READ,
    "invoice": SCOPE_FINANCE_READ,
    "medicalcards": SCOPE_MEDICAL_CARDS_READ,
    "messages": SCOPE_ANALYTICS_READ,
    "partyaccount": SCOPE_INVENTORY_READ,
    "partyaccountdoc": SCOPE_INVENTORY_READ,
    "payment": SCOPE_FINANCE_READ,
    "pet": SCOPE_PETS_READ,
    "pettype": SCOPE_REFERENCE_READ,
    "properties": SCOPE_REFERENCE_READ,
    "role": SCOPE_REFERENCE_READ,
    "storedocument": SCOPE_INVENTORY_READ,
    "stores": SCOPE_INVENTORY_READ,
    "street": SCOPE_REFERENCE_READ,
    "suppliers": SCOPE_INVENTORY_READ,
    "timesheet": SCOPE_ANALYTICS_READ,
    "timesheettypes": SCOPE_REFERENCE_READ,
    "unit": SCOPE_REFERENCE_READ,
    "user": SCOPE_USERS_READ,
    "userposition": SCOPE_REFERENCE_READ,
    "vmlink": SCOPE_CLIENTS_READ,
}

_WRITE_SCOPE_BY_ENTITY = {
    "admission": SCOPE_ADMISSIONS_WRITE,
    "client": SCOPE_CLIENTS_WRITE,
    "good": SCOPE_INVENTORY_WRITE,
    # Этап 298: цена продажи живёт в отдельной сущности, и её запись — то же
    # право на номенклатуру. Без этой строки второй слой fail-closed (этап 274)
    # отказывает записи как незамапленной — что он и сделал, когда инструмент
    # появился раньше сопоставления.
    "goodsaleparam": SCOPE_INVENTORY_WRITE,
    "hospital": SCOPE_MEDICAL_CARDS_WRITE,
    "invoicedocument": SCOPE_FINANCE_WRITE,
    "invoice": SCOPE_FINANCE_WRITE,
    "medicalcards": SCOPE_MEDICAL_CARDS_WRITE,
    "messages": SCOPE_MESSAGING_WRITE,
    "payment": SCOPE_FINANCE_WRITE,
    "pet": SCOPE_PETS_WRITE,
    "suppliers": SCOPE_INVENTORY_WRITE,
    "timesheet": SCOPE_SCHEDULE_WRITE,
    "user": SCOPE_USERS_WRITE,
}


def normalize_token_scopes(scopes: Iterable[str] | None) -> list[str]:
    """Return stable validated scopes list for storage and comparisons."""
    if scopes is None:
        scopes = SUPPORTED_TOKEN_SCOPES

    normalized: list[str] = []
    unknown: list[str] = []
    seen: set[str] = set()
    for scope in scopes:
        value = scope.strip()
        if not value:
            continue
        if value not in SUPPORTED_TOKEN_SCOPES:
            unknown.append(value)
            continue
        if value in seen:
            continue
        seen.add(value)
        normalized.append(value)

    if unknown:
        raise ValueError(f"Unknown token scopes: {', '.join(sorted(unknown))}")

    return sorted(normalized)


def serialize_token_scopes(scopes: Iterable[str] | None) -> str:
    """Serialize validated scopes to stable JSON."""
    return json.dumps(normalize_token_scopes(scopes), ensure_ascii=True, sort_keys=False)


def deserialize_token_scopes(raw_value: str | None) -> list[str]:
    """Return stored scopes or legacy full-access defaults when absent."""
    if not raw_value:
        return normalize_token_scopes(None)
    loaded = json.loads(raw_value)
    if not isinstance(loaded, list):
        raise ValueError("Token scopes payload must be a JSON list.")
    normalized = normalize_token_scopes(
        [value for value in loaded if isinstance(value, str)]
    )
    if tuple(normalized) in LEGACY_FULL_ACCESS_SCOPE_SNAPSHOTS:
        return normalize_token_scopes(None)
    if tuple(normalized) in LEGACY_REPORT_AI_PRESET_SCOPE_SNAPSHOTS:
        return normalize_token_scopes(REPORT_AI_ANALYTICS_SCOPE_BUNDLE)
    if tuple(normalized) in LEGACY_FRONTDESK_PRESET_SCOPE_SNAPSHOTS:
        return normalize_token_scopes(FRONTDESK_SCOPE_BUNDLE)
    return normalized


def required_scope_for_request(method: str, path: str) -> str | None:
    """Return required coarse-grained scope for one REST request, if known."""
    normalized_method = method.strip().upper()
    if normalized_method not in {"GET", "POST", "PUT", "DELETE"}:
        # `_request` can send any verb. Without this line a future PATCH would
        # walk past a door this stage just closed. Checked before the path is
        # parsed: an unsupported verb is refused whatever it points at.
        return REQUEST_NOT_MAPPED
    normalized_path = path.split("?", 1)[0].strip("/")
    parts = [part.lower() for part in normalized_path.split("/") if part]
    # Decoded once before the check: we never decode the path ourselves, but a
    # proxy or web server between us and the clinic may, and then `%2e%2e`
    # becomes the same way out as a plain `..`.
    if any(unquote(part) in {".", ".."} for part in parts):
        # Stage 310: this function reads the path as written, while the HTTP
        # client resolves dot segments before sending it. So a path can be
        # classified as one entity and delivered as another. While every
        # deletion needed the same right that bought nothing; now that the
        # schedule deletes on a cheaper right, it would. A path whose meaning
        # changes on the way out is not one this layer can vouch for.
        return REQUEST_NOT_MAPPED
    if len(parts) < 3 or parts[0] != "rest" or parts[1] != "api":
        # A path this function cannot read is not a read it can vouch for.
        # Writing on it is refused; reading keeps the watched-for-now path.
        return None if normalized_method == "GET" else REQUEST_NOT_MAPPED

    entity = parts[2]
    if entity == "report-ai-job":
        if normalized_method == "GET":
            return SCOPE_ANALYTICS_READ
        if normalized_method == "POST":
            # Stage 269: every POST here makes Vetmanager do something — create
            # the job, confirm a candidate, save the report. Reading a job that
            # already exists is the GET above.
            return SCOPE_REPORT_AI_WRITE
        # Report AI has no contracted PUT/DELETE operation. `None` means an
        # unmapped read to the client and would let either write reach upstream.
        return REQUEST_NOT_MAPPED
    if entity == "report" and normalized_method == "GET":
        # Stage 269: `StartReport` is a GET that starts an export, so it needs
        # the same right as creating a job; `reportFile` only hands back a file
        # that is already built.
        if len(parts) >= 4 and parts[3] == "startreport":
            return SCOPE_REPORT_AI_WRITE
        return SCOPE_ANALYTICS_READ
    if normalized_method == "GET":
        return _READ_SCOPE_BY_ENTITY.get(entity)
    if normalized_method == "DELETE":
        # Stage 310: a shift is not a clinic record. It has no deleted status
        # to fall back on, so correcting a loaded schedule means removing rows
        # — and that must not cost the right to erase clients and pets.
        if entity == "timesheet":
            return SCOPE_SCHEDULE_WRITE
        # Stage 270: deletion is its own right, and it is required for every
        # entity — including ones no tool deletes today. An unmapped deleting
        # path should be refused by default, not waved through.
        return SCOPE_RECORDS_DELETE
    if normalized_method in {"POST", "PUT"}:
        # Stage 274: writing is closed. Every writing path this service uses is
        # mapped, and a test over the sources keeps it that way, so an unmapped
        # write is a mistake rather than a case to allow.
        return _WRITE_SCOPE_BY_ENTITY.get(entity, REQUEST_NOT_MAPPED)
    # Stage 274: an unmapped read is still allowed, and watched. Refusing a read
    # by mistake breaks every listing at once, so it gets one release of being
    # counted before the same door closes on it.
    return None
