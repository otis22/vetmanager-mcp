"""Synthetic account pages shared by browser tests and screenshot capture."""

from datetime import datetime, timedelta, timezone

from storage_models import Account
from web_html import render_account_page


NOW = datetime(2026, 7, 10, 12, 0, tzinfo=timezone.utc)


class _Connection:
    auth_mode = "domain_api_key"
    domain = "clinic"
    status = "active"


def _token_view(**overrides) -> dict[str, object]:
    token = {
        "id": 10,
        "name": "ops",
        "token_prefix": "vm_st_safe",
        "access_label": "Analytics",
        "privacy_label": "Depersonalized",
        "status": "active",
        "ip_mask": "*.*.*.*",
        "expires_at_raw": NOW + timedelta(days=21),
        "expires_at": "2026-07-31 12:00 UTC",
        "last_used_at_raw": None,
        "last_used_at": "Не использовался",
        "request_count": 0,
    }
    token.update(overrides)
    if token["request_count"] and "last_used_at_raw" not in overrides and "last_used_at" not in overrides:
        token["last_used_at_raw"] = NOW
        token["last_used_at"] = "2026-07-10 12:00 UTC"
    return token


def _account_page(**overrides) -> str:
    account = Account(id=1, email="owner@example.org", status="active")
    kwargs = dict(
        csrf_token="csrf-token",
        script_nonce="nonce",
        active_connection_count=1,
        bearer_token_count=0,
        active_connection=_Connection(),
        integration_health_status="active",
        integration_health_reason="ok",
        bearer_tokens=[],
        oauth_grants=[],
        activation_now=NOW,
    )
    kwargs.update(overrides)
    if "bearer_tokens" in overrides and "bearer_token_count" not in overrides:
        kwargs["bearer_token_count"] = len(overrides["bearer_tokens"])
    return render_account_page(account, **kwargs)
