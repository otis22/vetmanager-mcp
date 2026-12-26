"""Read one sale attempt for a separately fenced host operator; never delete it."""

import argparse
import asyncio
import json
import os

from auth.vetmanager import resolve_vetmanager_credentials
from runtime_auth import RuntimeCredentials, use_runtime_credentials
from sale_setting_recovery import RecoveryBlocked, show_attempt, verify_attempt
from storage import get_session_factory
from storage_models import ACCOUNT_STATUS_ACTIVE, CONNECTION_STATUS_ACTIVE, Account, VetmanagerConnection
from token_scopes import SCOPE_INVENTORY_READ


async def read(args) -> dict:
    """Use an existing active encrypted connection with read-only runtime scopes."""
    encryption_key = os.environ.get("STORAGE_ENCRYPTION_KEY", "")
    if not encryption_key or not os.environ.get("WEB_SESSION_SECRET", ""):
        raise RecoveryBlocked("existing_storage_configuration_required")
    async with get_session_factory()() as session:
        connection = await session.get(VetmanagerConnection, args.connection_id)
        account = await session.get(Account, connection.account_id) if connection is not None else None
        if (connection is None or connection.status != CONNECTION_STATUS_ACTIVE
                or account is None or account.status != ACCOUNT_STATUS_ACTIVE):
            raise RecoveryBlocked("active_connection_required")
        auth = resolve_vetmanager_credentials(connection, encryption_key=encryption_key)
        credentials = RuntimeCredentials(
            vetmanager_auth=auth, source="operator-recovery-reader", account_id=account.id,
            connection_id=connection.id, scopes=(SCOPE_INVENTORY_READ,),
        )
    with use_runtime_credentials(credentials):
        if args.operation == "show":
            return await show_attempt(args.sale_param_id)
        return await verify_attempt(
            args.sale_param_id, args.good_id, args.clinic_id, args.attempt_id,
            refresh_cache=args.refresh_cache,
        )


def main(argv=None) -> int:
    """Print bounded evidence only; completion is exclusively a host operation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("show", "verify"))
    parser.add_argument("--connection-id", required=True, type=int)
    parser.add_argument("--sale-param-id", required=True, type=int)
    parser.add_argument("--good-id", type=int)
    parser.add_argument("--clinic-id", type=int)
    parser.add_argument("--attempt-id")
    parser.add_argument("--refresh-cache", action="store_true")
    args = parser.parse_args(argv)
    if args.connection_id <= 0 or args.sale_param_id <= 0:
        parser.error("Connection and sale IDs must be positive")
    if args.operation == "verify" and (not args.good_id or not args.clinic_id or not args.attempt_id):
        parser.error("Verification requires exact good, clinic and attempt IDs")
    if args.operation == "show" and args.refresh_cache:
        parser.error("Show cannot change cache generations")
    try:
        result = asyncio.run(read(args))
    except Exception:
        print(json.dumps({"status": "blocked", "reason": "reader_did_not_confirm_attempt"}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
