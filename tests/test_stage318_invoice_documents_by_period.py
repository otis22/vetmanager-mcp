"""Stage 318 guards for bounded period invoice-document collection."""

import json
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from fastmcp.exceptions import ToolError, ValidationError

import tools.finance as finance
from server import mcp
from tests.runtime_factories import patch_runtime_credentials

DOMAIN = "testclinic"
API_KEY = "test-key-mock"
BASE = "https://testclinic.vetmanager.cloud"


def _runtime_patch():
    return patch_runtime_credentials(DOMAIN, API_KEY, bearer_token="mock-token")


def _billing_mock():
    return respx.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").mock(
        return_value=httpx.Response(200, json={"data": {"url": BASE}})
    )


def _query(request: httpx.Request) -> dict[str, list[str]]:
    return parse_qs(urlparse(str(request.url)).query)


@pytest.mark.asyncio
@respx.mock
async def test_period_tool_reads_whole_batches_before_global_page_and_never_sends_over_500_ids():
    """Guard: changing the safe batch constant above 500 makes this test red."""
    _billing_mock()
    invoices = [
        {"id": invoice_id, "invoice_date": "2026-09-12 10:00:00"}
        for invoice_id in range(1, 552)
    ]

    def invoice_response(request: httpx.Request) -> httpx.Response:
        query = _query(request)
        offset = int(query["offset"][0])
        return httpx.Response(200, json={"success": True, "data": {
            "invoice": invoices[offset:offset + 100], "totalCount": len(invoices),
        }})

    document_batch_sizes: list[int] = []

    def document_response(request: httpx.Request) -> httpx.Response:
        query = _query(request)
        filters = json.loads(query["filter"][0])
        ids = filters[0]["value"]
        document_batch_sizes.append(len(ids))
        offset = int(query["offset"][0])
        rows = [
            {"id": invoice_id, "document_id": invoice_id, "good_id": 10}
            for invoice_id in ids
        ]
        return httpx.Response(200, json={"success": True, "data": {
            "invoiceDocument": rows[offset:offset + 100], "totalCount": len(rows),
        }})

    invoice_route = respx.get(f"{BASE}/rest/api/invoice").mock(side_effect=invoice_response)
    document_route = respx.get(f"{BASE}/rest/api/invoiceDocument").mock(side_effect=document_response)
    headers_patch, runtime_patch = _runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool("get_invoice_documents_by_period", {
            "date_from": "2026-09-12", "date_to": "2026-09-12", "limit": 25, "offset": 490,
        })

    data = result.structured_content["data"]
    assert data["limited"] is False
    assert data["totalCount"] == 551
    assert [row["invoice_id"] for row in data["invoiceDocument"]] == list(range(491, 516))
    assert all(size <= 500 for size in document_batch_sizes)
    assert max(document_batch_sizes) == 500
    assert len(invoice_route.calls) == 6
    assert len(document_route.calls) == 6
    assert all(
        json.loads(_query(call.request)["sort"][0]) == [
            {"property": "document_id", "direction": "ASC"},
            {"property": "id", "direction": "ASC"},
        ]
        for call in document_route.calls
    )


@pytest.mark.asyncio
@respx.mock
async def test_period_tool_marks_scan_limited_when_invoice_pages_consume_budget(monkeypatch):
    monkeypatch.setattr(finance, "_INVOICE_DOCUMENT_PERIOD_CALL_BUDGET", 20)
    _billing_mock()
    invoices = [{"id": item, "invoice_date": "2026-09-12 10:00:00"} for item in range(1, 2002)]

    def invoice_response(request: httpx.Request) -> httpx.Response:
        offset = int(_query(request)["offset"][0])
        return httpx.Response(200, json={"success": True, "data": {
            "invoice": invoices[offset:offset + 100], "totalCount": len(invoices),
        }})

    invoice_route = respx.get(f"{BASE}/rest/api/invoice").mock(side_effect=invoice_response)
    headers_patch, runtime_patch = _runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool("get_invoice_documents_by_period", {
            "date_from": "2026-09-12", "date_to": "2026-09-12",
        })

    data = result.structured_content["data"]
    assert data["limited"] is True
    assert data["limited_reason"] == "upstream_call_budget"
    assert data["next_offset"] is None
    assert data["upstream_calls"] == 20
    assert len(invoice_route.calls) == 20


@pytest.mark.asyncio
async def test_period_tool_rejects_negative_offset_before_upstream_call():
    headers_patch, runtime_patch = _runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(ToolError, match="offset must be 0 or greater"):
            await mcp.call_tool("get_invoice_documents_by_period", {
                "date_from": "2026-09-12", "date_to": "2026-09-12", "offset": -1,
            })


async def _filtered_period_call(**kwargs):
    headers, runtime = _runtime_patch()
    with headers, runtime:
        return await mcp.call_tool("get_invoice_documents_by_period", {
            "date_from": "2026-09-12", "date_to": "2026-09-12",
            "clinic_id": 2, "status": "exec", **kwargs,
        })


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize(
    ("goods", "good_filter", "expected_ids"),
    [
        ({"good_id": 10}, {"property": "good_id", "operator": "=", "value": 10}, [101, 102]),
        ({"good_ids": [10, 11, 10]}, {"property": "good_id", "operator": "IN", "value": [10, 11]}, [101, 102, 103]),
        ({"good_id": 99}, {"property": "good_id", "operator": "=", "value": 99}, []),
    ],
)
async def test_period_goods_filter_reaches_rest_and_preserves_totals(goods, good_filter, expected_ids):
    _billing_mock()
    rows = [
        {"id": 101, "document_id": 1, "good_id": "10"},
        {"id": 102, "document_id": 2, "good_id": 10},
        {"id": 103, "document_id": 2, "good_id": 11},
        {"id": 104, "document_id": 2, "good_id": 12},
    ]

    def invoices(request):
        filters = {item["property"]: item["value"] for item in json.loads(_query(request)["filter"][0])}
        assert filters["clinic_id"] == 2 and filters["status"] == "exec"
        assert filters["invoice_date"].startswith("2026-09-13")
        return httpx.Response(200, json={"success": True, "data": {"totalCount": 2, "invoice": [
            {"id": 1, "invoice_date": "2026-09-12 10:00:00"},
            {"id": 2, "invoice_date": "2026-09-12 11:00:00"},
        ]}})

    def documents(request):
        filters = json.loads(_query(request)["filter"][0])
        assert filters == [
            {"property": "document_id", "operator": "IN", "value": [1, 2]},
            good_filter,
        ]
        matching = [row for row in rows if row["id"] in expected_ids]
        return httpx.Response(200, json={"success": True, "data": {
            "totalCount": len(matching), "invoiceDocument": matching,
        }})

    respx.get(f"{BASE}/rest/api/invoice").mock(side_effect=invoices)
    respx.get(f"{BASE}/rest/api/invoiceDocument").mock(side_effect=documents)
    result = await _filtered_period_call(limit=1, **goods)
    data = result.structured_content["data"]
    assert data["limited"] is False
    assert data["totalCount"] == len(expected_ids)
    assert [row["id"] for row in data["invoiceDocument"]] == expected_ids[:1]
    assert data["next_offset"] == (1 if len(expected_ids) > 1 else None)
    if "good_ids" in goods:
        legacy = await _filtered_period_call(limit=1, good_ids=json.dumps(goods["good_ids"]))
        assert legacy.structured_content == result.structured_content


@pytest.mark.asyncio
@pytest.mark.parametrize(("invoice_id", "actual_good_id"), [(1, 11), (2, 10)])
async def test_period_goods_filter_rejects_unexpected_upstream_rows(monkeypatch, invoice_id, actual_good_id):
    async def listing(path, **kwargs):
        if path == "/rest/api/invoice":
            return {"success": True, "data": {"totalCount": 1, "invoice": [
                {"id": 1, "invoice_date": "2026-09-12 10:00:00"},
            ]}}
        return {"success": True, "data": {"totalCount": 1, "invoiceDocument": [
            {"id": 30, "document_id": invoice_id, "good_id": actual_good_id},
        ]}}

    monkeypatch.setattr(finance, "crud_list", listing)
    with pytest.raises(ToolError, match="does not match the requested invoice and goods filters"):
        await _filtered_period_call(good_id=10)


@pytest.mark.asyncio
@pytest.mark.parametrize("goods", [
    {"good_id": 0}, {"good_id": True}, {"good_ids": []}, {"good_ids": [-1]},
    {"good_ids": list(range(1, 22))}, {"good_id": 10, "good_ids": [11]},
])
async def test_period_goods_filter_rejects_invalid_input_before_upstream(monkeypatch, goods):
    async def unexpected_call(*args, **kwargs):
        pytest.fail("invalid goods arguments reached the upstream API")

    monkeypatch.setattr(finance, "crud_list", unexpected_call)
    with pytest.raises((ToolError, ValidationError)):
        await _filtered_period_call(**goods)


@pytest.mark.asyncio
@respx.mock
async def test_period_goods_filter_counts_full_encoded_query_size():
    _billing_mock()
    invoice_ids = list(range(9_000_000_000_000_000_000, 9_000_000_000_000_000_500))
    goods_ids = list(range(9_100_000_000_000_000_000, 9_100_000_000_000_000_020))
    requests = []

    def invoices(request):
        offset = int(_query(request)["offset"][0])
        rows = [{"id": item, "invoice_date": "2026-09-12 10:00:00"} for item in invoice_ids[offset:offset + 100]]
        return httpx.Response(200, json={"success": True, "data": {"totalCount": len(invoice_ids), "invoice": rows}})

    def documents(request):
        filters = json.loads(_query(request)["filter"][0])
        assert filters[1]["value"] == goods_ids
        requests.append(filters[0]["value"])
        assert len(request.url.query) <= 7000
        return httpx.Response(200, json={"success": True, "data": {"totalCount": 0, "invoiceDocument": []}})

    respx.get(f"{BASE}/rest/api/invoice").mock(side_effect=invoices)
    respx.get(f"{BASE}/rest/api/invoiceDocument").mock(side_effect=documents)
    await _filtered_period_call(good_ids=goods_ids)
    assert len(requests) > 1
    assert [item for batch in requests for item in batch] == invoice_ids
