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
            "fields": ["id", "invoice_id"],
        })

    data = result.structured_content["data"]
    assert data["limited"] is True
    assert data["limited_reason"] == "upstream_call_budget"
    assert data["next_offset"] is None
    assert data["upstream_calls"] == 20
    assert len(invoice_route.calls) == 20
    assert data["invoiceDocument"] == [] and data["totalCount"] is None
    assert data["advice"] == "Narrow date_from/date_to before retrying; offset cannot continue an incomplete scan."
    assert "current catalog" in data["mcp_invoice_title_guidance"]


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


def _period_document(position_id, *, invoice_id=1, good_id=10, quantity=1):
    return {"id": position_id, "document_id": invoice_id, "good_id": good_id,
            "sale_param_id": 3, "quantity": quantity}


def _mock_period_invoices(count=1):
    _billing_mock()

    def respond(request):
        offset = int(_query(request)["offset"][0])
        rows = [{"id": number, "invoice_date": "2026-09-12 10:00:00"}
                for number in range(offset + 1, min(offset + 100, count) + 1)]
        return httpx.Response(200, json={"success": True, "data": {"invoice": rows, "totalCount": count}})

    return respx.get(f"{BASE}/rest/api/invoice").mock(side_effect=respond)


def _document_response(rows, total):
    return httpx.Response(200, json={"success": True, "data": {
        "invoiceDocument": rows, "totalCount": total,
    }})


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("scenario", ["same-page", "short-page", "across-batches", "locally-excluded"])
async def test_period_rejects_repeated_normalized_position_id(scenario):
    invoice_calls = _mock_period_invoices(501 if scenario == "across-batches" else 1)
    if scenario == "short-page":
        pages = [
            _document_response([_period_document(i) for i in range(1, 101)], 102),
            _document_response([_period_document("0100")], 102),
            _document_response([_period_document(102)], 102),
        ]
    elif scenario == "across-batches":
        pages = [
            _document_response([_period_document(11)], 1),
            _document_response([_period_document("11", invoice_id=501)], 1),
        ]
    else:
        invoice_id = 2 if scenario == "locally-excluded" else 1
        pages = [
            _document_response([_period_document(11), _period_document("011", invoice_id=invoice_id)], 3),
            _document_response([_period_document(12)], 3),
        ]
    documents = respx.get(f"{BASE}/rest/api/invoiceDocument").mock(side_effect=pages)
    goods = {"good_ids": [10, 11]} if scenario == "across-batches" else {}
    with pytest.raises(ToolError, match="repeated invoiceDocument id"):
        await _filtered_period_call(limit=1, offset=1, **goods)
    assert documents.call_count == (2 if scenario in {"short-page", "across-batches"} else 1)
    assert invoice_calls.call_count == (6 if scenario == "across-batches" else 1)
    queries = [_query(call.request) for call in documents.calls]
    if scenario == "across-batches":
        batches = [json.loads(query["filter"][0])[0]["value"] for query in queries]
        assert batches == [list(range(1, 501)), [501]]
    if scenario == "short-page":
        assert [int(query["offset"][0]) for query in queries] == [0, 100]


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize(("last_row", "message"), [
    (_period_document(31, good_id=11), "does not match the requested invoice and goods filters"),
    (_period_document(None), "invalid record id in invoiceDocument response"),
    (None, "malformed invoiceDocument rows"),
], ids=["filter", "id", "shape"])
async def test_period_keeps_page_error_priority_over_repeated_id(last_row, message):
    _mock_period_invoices()
    documents = respx.get(f"{BASE}/rest/api/invoiceDocument").mock(return_value=_document_response([
        _period_document(30), _period_document("30"), last_row,
    ], 4))
    with pytest.raises(ToolError, match=message):
        await _filtered_period_call(good_id=10)
    assert documents.call_count == 1


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize(("budget", "repeated"), [
    ("upstream_call_budget", True), ("upstream_call_budget", False),
    ("time_budget", True), ("time_budget", False),
], ids=["calls-repeat", "calls-clean", "time-repeat", "time-clean"])
async def test_period_checks_received_page_before_budget(monkeypatch, budget, repeated):
    _mock_period_invoices()
    clock = [0.0]
    monkeypatch.setattr(finance, "monotonic", lambda: clock[0])
    if budget == "upstream_call_budget":
        monkeypatch.setattr(finance, "_INVOICE_DOCUMENT_PERIOD_CALL_BUDGET", 2)

    def respond(request):
        assert _query(request)["offset"] == ["0"]
        if budget == "time_budget":
            clock[0] = 1800.0
        return _document_response([_period_document(11), _period_document("11" if repeated else 12)], 3)

    documents = respx.get(f"{BASE}/rest/api/invoiceDocument").mock(side_effect=respond)
    if repeated:
        with pytest.raises(ToolError, match="repeated invoiceDocument id"):
            await _filtered_period_call(limit=1, good_id=10)
    else:
        result = await _filtered_period_call(limit=1, good_id=10)
        data = result.structured_content["data"]
        assert data["limited"] is True and data["limited_reason"] == budget
        assert data["invoiceDocument"] == [] and data["totalCount"] is None
        assert data["upstream_calls"] == 2 and data["next_offset"] is None
    assert documents.call_count == 1


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize(("control", "goods"), [
    (7, {}), (10, {"good_id": 10}), (106, {"good_ids": [10, 11]}),
], ids=["two-quantities", "equal-quantities", "two-pages"])
async def test_period_preserves_distinct_positions_and_quantity_by_unit(control, goods):
    _mock_period_invoices()
    rows = ([_period_document(i) for i in range(1, 101)] + [_period_document(101, quantity=6)]
            if control == 106 else
            [_period_document(11, quantity=5), _period_document(12, quantity=control - 5)])

    def respond(request):
        offset = int(_query(request)["offset"][0])
        return _document_response(rows[offset:offset + 100], len(rows))

    documents = respx.get(f"{BASE}/rest/api/invoiceDocument").mock(side_effect=respond)
    actual = []
    for offset in range(0, len(rows), 100):
        result = await _filtered_period_call(limit=100, offset=offset, **goods)
        data = result.structured_content["data"]
        assert data["totalCount"] == len(rows) and data["limited"] is False
        assert data["next_offset"] == (100 if len(rows) > 100 and offset == 0 else None)
        actual.extend(data["invoiceDocument"])
    assert [row["id"] for row in actual] == ([11, 12] if control < 100 else list(range(1, 102)))
    assert [row["quantity"] for row in actual] == [row["quantity"] for row in rows]
    assert {(row["good_id"], row["sale_param_id"], row["invoice_id"]) for row in actual} == {(10, 3, 1)}
    assert sum(row["quantity"] for row in actual) == control
    assert documents.call_count == (2 if control == 106 else 1)
