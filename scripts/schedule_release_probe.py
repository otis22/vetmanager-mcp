"""Run the registered schedule tool with a fixed, read-only request profile."""

import argparse
import asyncio
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from datetime import date, timedelta
import json
import logging
import os
from pathlib import Path
import re
import sys
from unittest.mock import patch

from resources.admission_status import ACTIVE_ADMISSION_STATUSES
from scripts.train_handoff_core import ArtifactStore, json_object, sha256


PAGES = [[100, 0], [1, 0], [1, 1], [1, 2], [2, 0], [2, 2]]
PROFILE = {
    "discovery": {"method": "GET", "hosts": ["billing-api.vetmanager.cloud", "billing-api.vetmanager.ru"],
                  "path": "/host/{domain}"},
    "schedule": {"method": "GET", "path": "/rest/api/admission", "sort": ["admission_date", "id"], "pages": PAGES},
}


def _plan(pages, *, discovery=True):
    steps = [["discovery"]] if discovery else []
    return steps + [["schedule", *page] for page in pages]


def live_pages(row_count, seam):
    """Cover the confirmed fixture and put the equal-time pair on separate pages."""
    if (type(row_count) is not int or not 2 <= row_count <= 100
            or type(seam) is not int or not 0 <= seam < row_count - 1):
        raise ValueError("invalid shape of the confirmed schedule fixture")
    return [[100, 0], [1, seam], [1, seam + 1], *[[2, offset] for offset in range(0, row_count, 2)], [2, row_count]]

def profile_operation(request, profile, config):
    """Reject external writes and requests outside the declared read sequence."""
    url = request.url
    if request.method != "GET" or url.scheme != "https" or url.port is not None:
        raise ValueError("outbound request is outside the GET release profile")
    key = request.headers.get("x-rest-api-key")
    discovery = profile["discovery"]
    if (discovery and request.method == discovery["method"] and url.host in discovery["hosts"]
            and url.path == discovery["path"].format(domain=config["domain"]) and not url.query and not key):
        return ["discovery"]
    schedule = profile["schedule"]
    if (request.method != schedule["method"] or url.host != config["host"]
            or url.path != schedule["path"] or key != config["key"]):
        raise ValueError("outbound request is outside the GET release profile")
    params = url.params
    if sorted(key for key, _ in params.multi_items()) != ["filter", "limit", "offset", "sort"]:
        raise ValueError("outbound schedule query parameters differ")
    page = [int(params["limit"]), int(params["offset"])]
    expected_sort = [{"property": field, "direction": "ASC"} for field in schedule["sort"]]
    if (page not in schedule["pages"] or json.loads(params["sort"]) != expected_sort
            or json.loads(params["filter"]) != _filters(config)):
        raise ValueError("outbound schedule query differs from the selected fixture")
    return ["schedule", *page]


def _filters(config):
    day = date.fromisoformat(config["day"])
    return [
        {"property": "admission_date", "operator": ">=", "value": f"{day} 00:00:00"},
        {"property": "admission_date", "operator": "<", "value": f"{day + timedelta(days=1)} 00:00:00"},
        {"property": "status", "operator": "IN", "value": list(ACTIVE_ADMISSION_STATUSES)},
        {"property": "clinic_id", "operator": "=", "value": config["clinic_id"]},
    ]


def _pairs(rows):
    pairs = []
    for row in rows:
        admission_id = row["id"]
        if type(admission_id) is not int:
            raise ValueError("schedule admission ID must be an integer")
        pairs.append([row["admission_date"], admission_id])
    return pairs


def check_schedule_envelope(body, page, expected):
    limit, offset = page
    try:
        payload = body["data"]
        total_count = payload.get("totalCount")
        good = (body.get("success") is True and type(total_count) is int and total_count == len(expected)
                and _pairs(payload["admission"]) == expected[offset:offset + limit])
    except (AttributeError, KeyError, TypeError, ValueError):
        good = False
    if not good:
        raise ValueError("upstream schedule envelope differs from the verified fixture")


def _transport_check(profile, config, receipt, *, synthetic=False):
    import httpx

    plan = _plan(profile["schedule"]["pages"], discovery=profile["discovery"] is not None)

    def begin(request):
        try:
            operation = profile_operation(request, profile, config)
            index = len(receipt["requests"])
            if index >= len(plan) or operation != plan[index]:
                raise ValueError("outbound request is missing, repeated or out of sequence")
        except (ValueError, KeyError, TypeError):
            receipt["refused"] += 1
            raise ValueError("outbound request is outside the approved profile sequence") from None
        receipt["requests"].append([*operation, None])
        return operation

    def finish(operation, response, body):
        receipt["requests"][-1][-1] = response.status_code
        if response.status_code != 200:
            raise ValueError("non-success status in schedule release profile")
        if operation[0] == "schedule":
            check_schedule_envelope(json.loads(body), operation[1:], config["rows"])
        return response

    sync = httpx.HTTPTransport.handle_request
    asynchronous = httpx.AsyncHTTPTransport.handle_async_request

    def send(transport, request):
        operation = begin(request)
        response = _synthetic_response(operation, config) if synthetic else sync(transport, request)
        return finish(operation, response, response.read())

    async def send_async(transport, request):
        operation = begin(request)
        response = _synthetic_response(operation, config) if synthetic else await asynchronous(transport, request)
        return finish(operation, response, await response.aread())

    return patch.object(httpx.HTTPTransport, "handle_request", send), patch.object(
        httpx.AsyncHTTPTransport, "handle_async_request", send_async,
    )


def _synthetic_response(operation, config):
    import httpx

    if operation == ["discovery"]:
        return httpx.Response(200, json={"data": {"url": f"https://{config['host']}"}})
    _, limit, offset = operation
    rows = [{"admission_date": when, "id": identifier} for when, identifier in config["rows"][offset:offset + limit]]
    return httpx.Response(200, json={"success": True, "data": {"admission": rows, "totalCount": len(config["rows"])}})


def _live_fixture(raw):
    if len(raw) > 8192:
        raise ValueError("schedule fixture is too large")
    config = json_object(raw)
    domain = "devslon67"
    if (set(config) != {"domain", "key", "host", "day", "clinic_id", "rows"} or config["domain"] != domain
            or config["host"] not in {f"{domain}.{suffix}" for suffix in ("vetmanager2.ru", "vetmanager.ru", "vetmanager.cloud")}
            or not isinstance(config["key"], str) or not config["key"]
            or type(config["clinic_id"]) is not int or config["clinic_id"] < 1):
        raise ValueError("unsupported stand or schedule fixture")
    day = date.fromisoformat(config["day"])
    rows = config["rows"]
    if (day.isoformat() != config["day"] or not isinstance(rows, list) or not 2 <= len(rows) <= 100 or any(
        not isinstance(row, list) or len(row) != 2 or not isinstance(row[0], str)
        or not row[0].startswith(f"{day} ") or type(row[1]) is not int or row[1] < 1 for row in rows
    ) or rows != sorted(rows) or len({row[1] for row in rows}) != len(rows)):
        raise ValueError("fixture requires sorted synthetic admissions")
    seam = next((index for index, (left, right) in enumerate(zip(rows, rows[1:])) if left[0] == right[0]), None)
    return config, live_pages(len(rows), seam)


def _approved_live_fixture(name, digest):
    from scripts.offline_gate_manifest import source_fingerprint
    from scripts.train_handoff import _check_incident_safety

    if not name or not re.fullmatch(r"[a-f0-9]{64}", digest or ""):
        raise ValueError("live schedule GET requires the confirmed assessment")
    store = ArtifactStore(Path("/evidence"))
    assessment = store.json(name, digest)
    _check_incident_safety(store, assessment["artifacts"], assessment, ["schedule-get"])
    if assessment["schedule_get_input_fingerprint"] != source_fingerprint():
        raise ValueError("live schedule GET inputs differ from the approved fingerprint")
    raw = sys.stdin.buffer.read(8193)
    if sha256(raw) != assessment["schedule_get_fixture_sha256"]:
        raise ValueError("live schedule GET fixture differs from the approved input")
    config, pages = _live_fixture(raw)
    shape = assessment["schedule_get_fixture_shape"]
    if pages != live_pages(shape["rows"], shape["seam"]):
        raise ValueError("live schedule GET fixture differs from the approved shape")
    return config, pages


async def _exercise(config, pages, *, synthetic):
    from host_resolver import reset_billing_resolver
    from server import mcp
    from tests.runtime_factories import patch_runtime_credentials
    from vm_transport.breaker import reset_breakers
    from vm_transport.pool import reset_shared_http_client

    expected = config["rows"]
    origin = nullcontext() if synthetic else patch(
        "vetmanager_client.resolve_vetmanager_host", return_value=f"https://{config['host']}",
    )
    try:
        headers, runtime = patch_runtime_credentials(config["domain"], config["key"], scopes=("admissions.read",))
        with headers, runtime, origin:
            for limit, offset in pages:
                result = await mcp.call_tool("get_daily_schedule", {
                    "date": config["day"], "clinic_id": config["clinic_id"], "limit": limit, "offset": offset,
                })
                payload = result.structured_content
                page = expected[offset:offset + limit]
                following = offset + len(page)
                if (result.is_error or payload["success"] is not True
                        or payload["totalCount"] != len(expected) or payload["returnedCount"] != len(page)
                        or payload["next_offset"] != (following if following < len(expected) else None)
                        or _pairs(payload["data"]["admission"]) != page):
                    raise ValueError("tool result differs from the verified schedule")
    finally:
        outcomes = await asyncio.gather(
            reset_billing_resolver(), reset_shared_http_client(), reset_breakers(), return_exceptions=True,
        )
        if any(isinstance(result, BaseException) for result in outcomes):
            raise RuntimeError("schedule profile cleanup failed")


def validate_receipt(receipt, mode, pages=PAGES):
    expected = {"schema_version": 1, "mode": mode, "refused": 0,
                "requests": [[*step, 200] for step in _plan(pages, discovery=mode == "synthetic")]}
    if (receipt != expected or type(receipt["schema_version"]) is not int or type(receipt["refused"]) is not int
            or any(type(value) is not int for request in receipt["requests"] for value in request[1:])):
        raise ValueError("incomplete or unexpected read-only schedule trace")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("synthetic", "live"))
    parser.add_argument("--assessment")
    parser.add_argument("--assessment-sha256")
    args = parser.parse_args(argv)
    receipt = {"schema_version": 1, "mode": args.mode, "requests": [], "refused": 0}
    previous_logging = logging.root.manager.disable
    status = 0
    try:
        if args.mode == "live":
            config, pages = _approved_live_fixture(args.assessment, args.assessment_sha256)
        else:
            if args.assessment or args.assessment_sha256:
                raise ValueError("synthetic schedule GET does not consume a live assessment")
            config = {"domain": "schedule-test", "host": "schedule-test.vetmanager.cloud", "key": "synthetic",
                      "day": "2026-04-10", "clinic_id": 1,
                      "rows": [["2026-04-10 09:00:00", 1], ["2026-04-10 09:00:00", 2], ["2026-04-10 10:00:00", 3]]}
            pages = PAGES
        synthetic = args.mode == "synthetic"
        profile = {**PROFILE, "discovery": PROFILE["discovery"] if synthetic else None,
                   "schedule": {**PROFILE["schedule"], "pages": pages}}
        sync, asynchronous = _transport_check(profile, config, receipt, synthetic=synthetic)
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as quiet:
            with patch.dict(os.environ, {}, clear=True), redirect_stdout(quiet), redirect_stderr(quiet), sync, asynchronous:
                asyncio.run(_exercise(config, pages, synthetic=synthetic))
        validate_receipt(receipt, args.mode, pages)
    except Exception:
        print("schedule GET profile failed", file=sys.stderr)
        status = 1
    finally:
        logging.disable(previous_logging)
    print(json.dumps(receipt, sort_keys=True))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
