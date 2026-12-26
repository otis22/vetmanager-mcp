"""Read-only evidence for a host operator; this module never releases attempts."""

import sale_setting_attempts
from sale_setting_receipts import ATTEMPT_FIELDS, terminal_receipt
from tools.warehouse import _invoice_price_range, _sale_setting_state
from vetmanager_client import VetmanagerClient


class RecoveryBlocked(ValueError):
    """The operator must retain the sale row's existing protection."""


def attempt_fields(attempt) -> dict:
    """Copy the exact durable fields used by the host's conditional completion."""
    return {field: getattr(attempt, field) for field in ATTEMPT_FIELDS}


async def show_attempt(sale_param_id: int) -> dict:
    """Discover one row's pending attempt without making an upstream request."""
    if type(sale_param_id) is not int or sale_param_id <= 0:
        raise RecoveryBlocked("invalid_sale_identity")
    attempt = await sale_setting_attempts.pending(sale_param_id)
    if attempt is None:
        raise RecoveryBlocked("attempt_missing")
    return {"status": "pending", "sale_param_id": sale_param_id, "attempt": attempt_fields(attempt)}


async def verify_attempt(
    sale_param_id: int, good_id: int, clinic_id: int, attempt_id: str, *, refresh_cache: bool = False,
) -> dict:
    """Read the exact saved target; only the separately fenced host can complete it."""
    if any(type(value) is not int or value <= 0 for value in (sale_param_id, good_id, clinic_id)):
        raise RecoveryBlocked("invalid_row_identity")
    attempt = await sale_setting_attempts.pending(sale_param_id)
    if attempt is None or attempt.attempt_id != attempt_id:
        raise RecoveryBlocked("attempt_missing_or_changed")
    if (attempt.kind not in {"markup", "range"} or not attempt.dispatched
            or not attempt.acknowledged or attempt.terminal_status != 201):
        raise RecoveryBlocked("terminal_receipt_required_unknown_result")
    try:
        terminal_receipt(attempt.terminal_receipt, sale_param_id)
    except (ValueError, TypeError):
        raise RecoveryBlocked("terminal_receipt_unconfirmed") from None
    before = attempt_fields(attempt)
    try:
        snapshot = await _sale_setting_state(sale_param_id, good_id, clinic_id)
        observed = sale_setting_attempts.state_digest(snapshot, attempt.kind)
        if observed != attempt.expected_digest:
            raise RecoveryBlocked("saved_target_or_unchanged_fields_mismatch")
        catalogue_digest = None
        if attempt.kind == "range":
            catalogue = await _invoice_price_range(snapshot, sale_param_id=sale_param_id, clinic_id=clinic_id)
            catalogue_digest = sale_setting_attempts.digest(catalogue["id"])
            if catalogue_digest != attempt.expected_catalogue_digest:
                raise RecoveryBlocked("invoice_catalogue_identity_mismatch")
        if refresh_cache and not await VetmanagerClient().invalidate_cached_reads("/rest/api/goodSaleParam"):
            raise RecoveryBlocked("cache_refresh_unconfirmed")
    except RecoveryBlocked:
        raise
    except Exception:
        raise RecoveryBlocked("upstream_read_unconfirmed") from None
    current = await sale_setting_attempts.pending(sale_param_id)
    if current is None or attempt_fields(current) != before:
        raise RecoveryBlocked("attempt_changed_during_verification")
    return {"status": "verified", "sale_param_id": sale_param_id, "good_id": good_id,
            "clinic_id": clinic_id, "attempt": before, "observed_digest": observed,
            "observed_catalogue_digest": catalogue_digest, "cache_refreshed": refresh_cache}
