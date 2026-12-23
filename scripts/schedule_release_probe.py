"""Exact live node and wire checks for the schedule GET release profile."""

import logging
from datetime import date, timedelta
import json
from unittest.mock import patch

import httpx
import pytest

from resources.admission_status import ACTIVE_ADMISSION_STATUSES


def profile_operation(request, profile, config):
    """Reject external writes and requests outside the declared read sequence."""
    url = request.url
    if request.method != "GET" or url.scheme != "https" or url.port is not None:
        raise ValueError("outbound request is outside the GET release profile")
    key = request.headers.get("x-rest-api-key")
    discovery = profile["discovery"]
    if (request.method == discovery["method"] and url.host in discovery["hosts"]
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


def _transport_check(profile, config, receipt):
    def begin(request):
        try:
            operation = profile_operation(request, profile, config)
            schedule = profile["schedule"]["pages"]
            planned = [["discovery"], *[["schedule", *page] for page in schedule]]
            index = len(receipt["requests"])
            if index >= len(planned) or operation != planned[index]:
                raise ValueError("outbound request is missing, repeated or out of sequence")
        except (ValueError, KeyError, TypeError):
            receipt["refused"] += 1
            raise ValueError("outbound request is outside the approved profile sequence") from None
        receipt["requests"].append([*operation, None])
        return operation

    def finish(operation, response, body):
        if response.status_code != 200:
            raise ValueError("non-success status in schedule release profile")
        if operation[0] == "schedule":
            check_schedule_envelope(json.loads(body), operation[1:], config["rows"])
        receipt["requests"][-1][-1] = response.status_code
        return response

    sync = httpx.HTTPTransport.handle_request
    asynchronous = httpx.AsyncHTTPTransport.handle_async_request

    def send(transport, request):
        operation = begin(request)
        response = sync(transport, request)
        return finish(operation, response, response.read())

    async def send_async(transport, request):
        operation = begin(request)
        response = await asynchronous(transport, request)
        return finish(operation, response, await response.aread())

    return patch.object(httpx.HTTPTransport, "handle_request", send), patch.object(
        httpx.AsyncHTTPTransport, "handle_async_request", send_async,
    )


def run_probe(profile, config, directory):
    """Install the wire checks before pytest imports and retain them through cleanup."""
    global _active_profile
    _active_profile = profile, config
    receipt = {"requests": [], "refused": 0}
    sync, asynchronous = _transport_check(profile, config, receipt)
    logging.disable(logging.CRITICAL)
    try:
        with sync, asynchronous:
            return pytest.main([
                "-W", "error", "-q", "--tb=no", "-p", "no:cacheprovider", "-p", "pytest_asyncio.plugin",
                f"--junitxml={directory / 'profile.xml'}", *profile["nodes"],
            ])
    finally:
        (directory / "operations.json").write_text(json.dumps(receipt) + "\n")
