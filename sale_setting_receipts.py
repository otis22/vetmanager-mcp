"""Validate bounded terminal evidence without importing the application runtime."""

import json
import re
from uuid import UUID

ATTEMPT_FIELDS = (
    "resource_digest", "attempt_id", "kind", "expected_digest", "expected_catalogue_digest",
    "before_digest", "uncertain", "acknowledged", "dispatched", "reserved_until",
    "terminal_status", "terminal_receipt",
)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate receipt field")
        result[key] = value
    return result


def terminal_receipt(raw: str | None, sale_param_id: int) -> dict:
    """Require a stored terminal response for exactly this upstream row."""
    if not isinstance(raw, str) or len(raw) > 1024:
        raise ValueError("A terminal receipt is required")
    value = json.loads(raw, object_pairs_hook=_unique_pairs)
    if (not isinstance(value, dict)
            or set(value) != {"status", "success", "sale_param_id", "response_sha256"}
            or type(value["status"]) is not int or value["status"] != 201
            or value["success"] is not True
            or type(value["sale_param_id"]) is not int or value["sale_param_id"] != sale_param_id
            or not isinstance(value["response_sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", value["response_sha256"])):
        raise ValueError("The terminal receipt is unconfirmed or belongs to another row")
    return value


def completion_sql(verdict: dict) -> str:
    """Build a single exact compare-and-delete from a verified reader response."""
    attempt = verdict.get("attempt")
    if (verdict.get("status") != "verified" or verdict.get("cache_refreshed") is not True
            or not isinstance(attempt, dict)
            or set(attempt) != set(ATTEMPT_FIELDS)
            or attempt["kind"] not in {"markup", "range"}
            or attempt["dispatched"] is not True or attempt["acknowledged"] is not True
            or type(attempt["terminal_status"]) is not int or attempt["terminal_status"] != 201
            or verdict.get("observed_digest") != attempt["expected_digest"]):
        raise ValueError("The sale attempt verdict is not confirmed")
    sale_param_id = verdict.get("sale_param_id")
    if type(sale_param_id) is not int or sale_param_id <= 0:
        raise ValueError("Invalid sale parameter identity")
    terminal_receipt(attempt["terminal_receipt"], sale_param_id)
    if str(UUID(attempt["attempt_id"])) != attempt["attempt_id"]:
        raise ValueError("Invalid attempt identity")
    for field in ("resource_digest", "expected_digest", "before_digest", "expected_catalogue_digest"):
        value = attempt[field]
        if value is None and field in {"before_digest", "expected_catalogue_digest"}:
            continue
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise ValueError("Invalid attempt fingerprint")
    if attempt["kind"] == "range" and (
        not attempt["expected_catalogue_digest"]
        or verdict.get("observed_catalogue_digest") != attempt["expected_catalogue_digest"]
    ):
        raise ValueError("The invoice catalogue is unconfirmed")
    if type(attempt["uncertain"]) is not bool or type(attempt["reserved_until"]) is not int:
        raise ValueError("Invalid attempt state")
    clauses = []
    for field in ATTEMPT_FIELDS:
        value = attempt[field]
        if value is None:
            clauses.append(f"{field} IS NULL")
        elif isinstance(value, bool):
            clauses.append(f"{field} = {'TRUE' if value else 'FALSE'}")
        elif isinstance(value, int):
            clauses.append(f"{field} = {value}")
        elif isinstance(value, str):
            clauses.append(f"{field} = '" + value.replace("'", "''") + "'")
        else:
            raise ValueError("Invalid attempt field")
    return "DELETE FROM sale_setting_attempts WHERE " + " AND ".join(clauses) + " RETURNING attempt_id"
