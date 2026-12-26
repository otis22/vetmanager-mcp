"""Persist one potentially dispatched price-list write for each upstream row."""

import asyncio
from contextlib import asynccontextmanager
from decimal import Decimal
import hashlib
import json
import time
from uuid import uuid4

from sqlalchemy import delete, or_, update
from sqlalchemy.exc import IntegrityError

import storage
from storage_models import SaleSettingAttempt
from exceptions import ToolInputError
from runtime_auth import get_current_runtime_credentials
from sale_setting_receipts import terminal_receipt

STATUS_SNAPSHOT_FIELDS = (
    "id", "good_id", "clinic_id", "unit_sale_id", "status", "price",
    "coefficient", "min_price", "max_price", "markup", "price_formation",
    "is_partial_sale", "is_skip_marking", "barcode",
)

_FIELDS = {"markup": ("markup",), "range": ("min_price", "max_price"),
           "price": ("price",), "status": ("status",),
           "good_flag": ("for_combination",), "good_edit": ()}


def digest(value: object) -> str:
    """Fingerprint a normalized reservation value without retaining its contents."""
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(b"sale-setting-attempt-v1:" + raw).hexdigest()


def resource_key(sale_param_id: int, *, kind: str | None = None) -> str:
    """Share the reservation across actors and credentials of the same upstream row."""
    credentials = get_current_runtime_credentials()
    if credentials is None:
        raise ToolInputError("No active connection for sale settings.")
    if kind in ("good_flag", "good_edit"):
        return digest([credentials.domain, "good", sale_param_id])
    return digest([credentials.domain, sale_param_id])


def state_digest(snapshot: dict, kind: str, targets: dict | None = None) -> str:
    """Compare numeric target fields while preserving every other snapshot field."""
    row = {**snapshot["row"], **(targets or {})}
    if kind in ("price", "status"):
        fields = STATUS_SNAPSHOT_FIELDS if kind == "status" else ("id", "price")
        row = {field: row.get(field) for field in fields}
        if kind == "price":
            row["id"] = int(row["id"])
        snapshot = {"row": row}
    for field in _FIELDS[kind]:
        value = row[field]
        if field not in ("status", "for_combination"):
            row[field] = None if value is None else format(Decimal(str(value)).normalize(), "f")
    return digest({**snapshot, "row": row})


async def pending(sale_param_id: int, *, kind: str | None = None) -> SaleSettingAttempt | None:
    """Read an unresolved reservation without modifying its outcome."""
    key = resource_key(sale_param_id, kind=kind)
    async with storage.get_session_factory()() as session:
        return await session.get(SaleSettingAttempt, key)


async def claim(
    snapshot: dict, targets: dict, kind: str, *, catalogue_id: str | None = None,
) -> SaleSettingAttempt:
    """Commit an exclusive reservation before any potentially dispatched PUT."""
    attempt = SaleSettingAttempt(
        resource_digest=resource_key(int(snapshot["row"]["id"]), kind=kind), attempt_id=str(uuid4()),
        kind=kind, expected_digest=state_digest(snapshot, kind, targets),
        expected_catalogue_digest=None if catalogue_id is None else digest(catalogue_id),
        before_digest=(state_digest(snapshot, kind)
                       if kind != "good_edit" and all(field in snapshot["row"] for field in _FIELDS[kind]) else None),
        dispatched=False, uncertain=False, acknowledged=False, reserved_until=int(time.time()) + 600,
        terminal_status=None,
        terminal_receipt=None,
    )
    async with storage.get_session_factory()() as session:
        try:
            async with session.begin():
                session.add(attempt)
                await session.flush()
        except IntegrityError:
            raise ToolInputError("A sale setting write is pending or unconfirmed. Verify this row before a new preview.") from None
    return attempt


async def release(attempt: SaleSettingAttempt) -> None:
    """Release only this reservation after a definite refusal or verified result."""
    async with storage.get_session_factory()() as session:
        async with session.begin():
            await session.execute(delete(SaleSettingAttempt).where(
                SaleSettingAttempt.resource_digest == attempt.resource_digest,
                SaleSettingAttempt.attempt_id == attempt.attempt_id,
            ))


async def mark_dispatched(attempt: SaleSettingAttempt) -> None:
    """Promote only an owned, unexpired reservation before calling the transport."""
    async with storage.get_session_factory()() as session:
        async with session.begin():
            result = await session.execute(update(SaleSettingAttempt).where(
                SaleSettingAttempt.resource_digest == attempt.resource_digest,
                SaleSettingAttempt.attempt_id == attempt.attempt_id,
                SaleSettingAttempt.dispatched.is_(False),
                or_(SaleSettingAttempt.kind == "good_edit", SaleSettingAttempt.before_digest.is_not(None)),
                SaleSettingAttempt.reserved_until >= int(time.time()),
            ).values(dispatched=True))
            if result.rowcount != 1:
                raise ToolInputError("The sale setting reservation expired or changed. Please preview again.")


async def abandon_expired(attempt: SaleSettingAttempt) -> bool:
    """Reclaim a stale pre-dispatch reservation while fencing its former owner."""
    async with storage.get_session_factory()() as session:
        async with session.begin():
            result = await session.execute(delete(SaleSettingAttempt).where(
                SaleSettingAttempt.resource_digest == attempt.resource_digest,
                SaleSettingAttempt.attempt_id == attempt.attempt_id,
                SaleSettingAttempt.dispatched.is_(False),
                SaleSettingAttempt.reserved_until < int(time.time()),
            ))
            return result.rowcount == 1


def can_reconcile(attempt: SaleSettingAttempt, *, sale_param_id: int | None = None) -> bool:
    """Keep a live owner fenced and require evidence of a change for an unknown PUT."""
    if not attempt.dispatched:
        return False
    if not attempt.uncertain:
        return False
    if attempt.kind in ("markup", "range"):
        if not attempt.acknowledged or attempt.terminal_status != 201 or sale_param_id is None:
            return False
        try:
            terminal_receipt(attempt.terminal_receipt, sale_param_id)
        except (ValueError, TypeError):
            return False
        return True
    if attempt.terminal_status is not None and attempt.terminal_status not in (200, 201):
        return False
    return attempt.acknowledged or (
        attempt.before_digest is not None and attempt.before_digest != attempt.expected_digest
    )


async def capture_before(attempt: SaleSettingAttempt, snapshot: dict) -> None:
    """Save the actual row state under the exclusive pre-dispatch reservation."""
    before = state_digest(snapshot, attempt.kind)
    async with storage.get_session_factory()() as session:
        async with session.begin():
            result = await session.execute(update(SaleSettingAttempt).where(
                SaleSettingAttempt.resource_digest == attempt.resource_digest,
                SaleSettingAttempt.attempt_id == attempt.attempt_id,
                SaleSettingAttempt.dispatched.is_(False),
                SaleSettingAttempt.reserved_until >= int(time.time()),
            ).values(before_digest=before))
            if result.rowcount != 1:
                raise ToolInputError("The sale setting reservation expired or changed. Please preview again.")
    attempt.before_digest = before


async def record_outcome(attempt: SaleSettingAttempt, *, uncertain: bool, acknowledged: bool) -> None:
    """Remember whether the owner finished its response and verification work."""
    async with storage.get_session_factory()() as session:
        async with session.begin():
            await session.execute(update(SaleSettingAttempt).where(
                SaleSettingAttempt.resource_digest == attempt.resource_digest,
                SaleSettingAttempt.attempt_id == attempt.attempt_id,
            ).values(uncertain=uncertain, acknowledged=acknowledged,
                     terminal_status=attempt.terminal_status,
                     terminal_receipt=attempt.terminal_receipt))
    attempt.uncertain = uncertain
    attempt.acknowledged = acknowledged


@asynccontextmanager
async def verification_owner():
    """Keep this caller's reservations reconcilable if verification is cancelled."""
    attempts = []
    try:
        yield attempts
    except asyncio.CancelledError:
        for attempt in attempts:
            await asyncio.shield(record_outcome(
                attempt, uncertain=True, acknowledged=attempt.acknowledged,
            ))
        raise
