"""One live node collected only by the schedule release profile."""

import asyncio

from scripts import schedule_release_probe
from host_resolver import reset_billing_resolver
from server import mcp
from vm_transport.breaker import reset_breakers
from vm_transport.pool import reset_shared_http_client
from tests.runtime_factories import patch_runtime_credentials


async def _close_profile_clients():
    failures = await asyncio.gather(
        reset_billing_resolver(), reset_shared_http_client(), reset_breakers(), return_exceptions=True,
    )
    if any(isinstance(result, BaseException) for result in failures):
        raise RuntimeError("cleanup of schedule profile clients failed")


def test_get_daily_schedule():
    profile, config = schedule_release_probe._active_profile

    async def exercise():
        headers, runtime = patch_runtime_credentials(
            config["domain"], config["key"], scopes=("admissions.read",),
        )
        expected = config["rows"]
        try:
            with headers, runtime:
                for limit, offset in profile["schedule"]["pages"]:
                    result = await mcp.call_tool("get_daily_schedule", {
                        "date": config["day"], "clinic_id": config["clinic_id"],
                        "limit": limit, "offset": offset,
                    })
                    payload = result.structured_content
                    page = expected[offset:offset + limit]
                    following = offset + len(page)
                    assert not result.is_error and payload["success"] is True
                    assert payload["totalCount"] == len(expected)
                    assert payload["returnedCount"] == len(page)
                    assert payload["next_offset"] == (following if following < len(expected) else None)
                    assert schedule_release_probe._pairs(payload["data"]["admission"]) == page
        finally:
            await _close_profile_clients()

    asyncio.run(exercise())
