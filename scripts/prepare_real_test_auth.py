"""Prepare missing user-token test settings without printing credentials."""

import asyncio
from json import JSONDecodeError
import logging
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from exceptions import (AuthError, HostResolutionError, HostResolutionTimeoutError, VetmanagerError,
                        VetmanagerTimeoutError, VetmanagerTlsError)
from host_resolver import resolve_vetmanager_host
from tests.live_test_lifecycle import close_loop_http_clients
from vetmanager_connection_service import exchange_user_token


def failure_reason(phase, error):
    if phase == "configuration":
        return "configuration"
    if phase in ("host_resolution", "token_exchange") and isinstance(
            error, (HostResolutionError, HostResolutionTimeoutError)):
        return "host_resolution"
    if phase == "token_exchange":
        if isinstance(error, AuthError) and not os.environ.get("TEST_USER_LOGIN", "").strip():
            return "configuration"
        if (isinstance(error, (AuthError, VetmanagerTlsError, JSONDecodeError))
                or type(error) is VetmanagerTimeoutError
                or (isinstance(error, VetmanagerError) and type(error.status_code) is int
                    and 300 <= error.status_code < 600)):
            return "token_exchange"
    return None


async def prepare(path, require_all=False, require_api=False, *, failure=None):
    values = {}
    phase = None
    try:
        required = ("TEST_DOMAIN", "TEST_API_KEY", "TEST_USER_LOGIN", "TEST_USER_PASSWORD")
        missing = [key for key in required if not os.environ.get(key)]
        if require_api and not require_all:
            missing = [key for key in required[:2] if not os.environ.get(key)]
        if (require_all or require_api) and missing:
            print("Required real test settings missing: " + ", ".join(missing), file=sys.stderr)
            phase = "configuration"
            raise ValueError("Incomplete real test contour")
        if os.environ.get("TEST_USER_LOGIN") and os.environ.get("TEST_USER_PASSWORD"):
            if not os.environ.get("TEST_USER_TOKEN"):
                phase = "token_exchange"
                host, token = await exchange_user_token(
                    os.environ["TEST_DOMAIN"], login=os.environ["TEST_USER_LOGIN"],
                    password=os.environ["TEST_USER_PASSWORD"])
                values["TEST_USER_TOKEN"] = token
            else:
                phase = "host_resolution"
                host = await resolve_vetmanager_host(os.environ["TEST_DOMAIN"])
            phase = None
            values["TEST_USER_TOKEN_BASE_URL"] = host
        if any("\n" in value or "\r" in value for value in values.values()):
            raise ValueError("Unexpected credential format")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as stream:
            for key, value in values.items():
                stream.write(f"{key}={value}\n")
    except Exception as exc:
        if failure is not None:
            failure.append((exc, failure_reason(phase, exc)))
        raise
    finally:
        await close_loop_http_clients()


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    failure = []
    try:
        asyncio.run(prepare(sys.argv[1], require_all="--require-all" in sys.argv[2:],
                            require_api="--require-api" in sys.argv[2:], failure=failure))
    except Exception as exc:
        if failure and failure[0][0] is exc and (reason := failure[0][1]):
            try:
                marker = Path(sys.argv[1]).with_name("auth-failure")
                fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w") as stream:
                    stream.write(reason + "\n")
            except OSError:
                pass
        print(f"Test auth preparation failed: {type(exc).__name__}", file=sys.stderr)
        raise SystemExit(1)
