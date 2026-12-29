"""Regression tests for Stage 86/321 — create_admission payload contract
and get_medical_cards_by_client_id pet filter (owner_id) + IN-batch.

Context: baseline super-review 2026-04-17 found that:
- create_admission sent payload with {pet_id, client_id, doctor_id, date, status}
  but the Vetmanager admission entity expects
  {patient_id, client_id, user_id, clinic_id, admission_date, description}.
- get_medical_cards_by_client_id filtered pets by {property: client_id} but
  Pet FK since stage 77.4 is owner_id. Medical cards fetched in N+1 loop
  over pets instead of a single batched IN-query.

These tests pin the fixed contract and prevent regression.
"""

import json
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from fastmcp.exceptions import ToolError, ValidationError

from server import mcp
from tests.runtime_factories import patch_runtime_credentials

DOMAIN = "testclinic"
API_KEY = "test-key-mock"
BASE = "https://testclinic.vetmanager.cloud"


def billing_mock():
    return respx.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").mock(
        return_value=httpx.Response(200, json={"data": {"url": BASE}})
    )


def bearer_runtime_patch():
    return patch_runtime_credentials(
        DOMAIN,
        API_KEY,
        bearer_token="mock-token",
        bearer_token_id=1,
        connection_id=1,
    )


def _body_of(route) -> dict:
    return json.loads(route.calls.last.request.content)


def _filter_of(route) -> list[dict]:
    url = str(route.calls.last.request.url)
    q = parse_qs(urlparse(url).query)
    return json.loads(q["filter"][0]) if "filter" in q else []


def _filter_of_call(call) -> list[dict]:
    url = str(call.request.url)
    q = parse_qs(urlparse(url).query)
    return json.loads(q["filter"][0]) if "filter" in q else []


def _query_of(route) -> dict[str, list[str]]:
    url = str(route.calls.last.request.url)
    return parse_qs(urlparse(url).query)


def _sort_of(route) -> list[dict]:
    url = str(route.calls.last.request.url)
    q = parse_qs(urlparse(url).query)
    return json.loads(q["sort"][0]) if "sort" in q else []




@pytest.mark.asyncio
@respx.mock
async def test_create_client_maps_fields_to_api_contract():
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/client").mock(
        return_value=httpx.Response(201, json={"data": {"id": 101}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "create_client",
            {
                "first_name": "Ivan",
                "last_name": "Petrov",
                "phone": "+79991234567",
                "email": "ivan@example.invalid",
            },
        )

    body = _body_of(route)
    assert body == {
        "first_name": "Ivan",
        "last_name": "Petrov",
        "cell_phone": "+79991234567",
        "email": "ivan@example.invalid",
    }
    assert "phone" not in body
    assert "firstName" not in body
    assert "lastName" not in body


@pytest.mark.asyncio
async def test_create_payment_is_not_registered_as_mcp_tool():
    tools = await mcp.list_tools()
    assert "create_payment" not in {tool.name for tool in tools}


@pytest.mark.asyncio
async def test_invoice_create_tools_are_not_registered_as_mcp_tools():
    tools = await mcp.list_tools()
    tool_names = {tool.name for tool in tools}
    assert "create_invoice" not in tool_names
    assert "add_invoice_document" not in tool_names


@pytest.mark.asyncio
@respx.mock
async def test_create_hospitalization_maps_fields_to_api_contract():
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/hospital").mock(
        return_value=httpx.Response(201, json={"data": {"id": 104}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "create_hospitalization",
            {
                "pet_id": 5,
                "doctor_id": 3,
                "date_in": "2026-04-20T10:00:00",
                "block_id": 7,
                "description": "overnight stay",
            },
        )

    body = _body_of(route)
    assert body == {
        "patient_id": 5,
        "doctor_id": 3,
        "date_in": "2026-04-20 10:00:00",
        "hospital_block_id": 7,
        "description": "overnight stay",
    }
    assert "pet_id" not in body
    assert "block_id" not in body


@pytest.mark.asyncio
@respx.mock
async def test_create_medical_card_maps_fields_to_api_contract():
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(201, json={"data": {"id": 105}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "create_medical_card",
            {
                "patient_id": 5,
                "doctor_id": 3,
                "clinic_id": 9,
                "date_create": "2026-04-20",
                "description": "Checkup",
                "diagnosis_ids": [32],
                "treatment": "None",
                "recomendation": "Observe",
                "weight": 4.2,
            },
        )

    body = _body_of(route)
    assert body == {
        "patient_id": 5,
        "doctor_id": 3,
        "clinic_id": 9,
        "date_create": "2026-04-20",
        "meet_result_id": 0,
        "description": "Checkup",
        "diagnos": '[{"id":32,"type":1}]',
        "treatment": "None",
        "recomendation": "Observe",
        "weight": 4.2,
    }
    assert "diagnosis" not in body
    assert "diagnosis_ids" not in body


@pytest.mark.asyncio
@respx.mock
async def test_create_medical_card_sends_explicit_zero_meet_result():
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(201, json={"data": {"id": 106}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool("create_medical_card", {
            "patient_id": 5, "doctor_id": 3, "clinic_id": 9,
            "date_create": "2026-04-20", "description": "Checkup",
            "meet_result_id": 0,
        })
    assert _body_of(route)["meet_result_id"] == 0


@pytest.mark.asyncio
@respx.mock
async def test_update_medical_card_maps_fields_to_api_contract():
    billing_mock()
    respx.get(f"{BASE}/rest/api/MedicalCards/42").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 1, "medicalCards": {
            "id": 42, "patient_id": 7, "doctor_id": 8, "clinic_id": 9,
        }}})
    )
    route = respx.put(f"{BASE}/rest/api/MedicalCards/42").mock(
        return_value=httpx.Response(200, json={"data": {"id": 42}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "update_medical_card",
            {
                "card_id": 42,
                "description": "Updated",
                "diagnosis_ids": [19],
                "temperature": 38.5,
            },
        )

    body = _body_of(route)
    assert body == {
        "patient_id": 7,
        "doctor_id": 8,
        "clinic_id": 9,
        "description": "Updated",
        "diagnos": '[{"id":19,"type":1}]',
        "temperature": 38.5,
    }
    assert "diagnosis" not in body




@pytest.mark.asyncio
@respx.mock
async def test_create_admission_maps_fields_to_api_contract():
    """External names map to the fields accepted by AdmissionController."""
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(201, json={"data": {"id": 42}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "create_admission",
            {
                "pet_id": 5,
                "client_id": 1,
                "doctor_id": 3,
                "clinic_id": 9,
                "date": "2026-04-20T10:00:00",
                "reason": "checkup",
            },
        )

    assert route.call_count == 1
    body = _body_of(route)
    assert body["patient_id"] == 5
    assert body["client_id"] == 1
    assert body["user_id"] == 3
    assert body["clinic_id"] == 9
    assert body["admission_date"] == "2026-04-20 10:00:00"
    assert body["description"] == "checkup"
    assert "pet_id" not in body
    assert "doctor_id" not in body
    assert "date" not in body


@pytest.mark.asyncio
@respx.mock
async def test_create_admission_does_not_send_status_controlled_by_upstream():
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(201, json={"data": {"id": 7}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "create_admission",
            {
                "pet_id": 5,
                "client_id": 1,
                "doctor_id": 3,
                "clinic_id": 9,
                "date": "2026-04-20T10:00:00",
            },
        )

    body = _body_of(route)
    assert "status" not in body


@pytest.mark.asyncio
@respx.mock
async def test_create_admission_rejects_obsolete_status_argument():
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(201, json={"data": {"id": 8}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch, pytest.raises(ValidationError):
        await mcp.call_tool(
            "create_admission",
            {
                "pet_id": 5,
                "client_id": 1,
                "doctor_id": 3,
                "clinic_id": 9,
                "date": "2026-04-20T10:00:00",
                "status": "not_confirmed",
            },
        )

    assert not route.called


@pytest.mark.asyncio
@respx.mock
async def test_create_admission_rejects_any_obsolete_status_value():
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(201, json={"data": {"id": 999}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(ValidationError):
            await mcp.call_tool(
                "create_admission",
                {
                    "pet_id": 5,
                    "client_id": 1,
                    "doctor_id": 3,
                    "clinic_id": 9,
                    "date": "2026-04-20T10:00:00",
                    "status": "assigned",
                },
            )

    assert route.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_create_admission_normalizes_vm_datetime_edge_cases():
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(201, json={"data": {"id": 42}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        for value in (
            "2026-04-20T10:15",
            "2026-04-20T10:15:30.987654",
            "2026-04-20 10:15:30",
        ):
            await mcp.call_tool(
                "create_admission",
                {
                    "pet_id": 5,
                    "client_id": 1,
                    "doctor_id": 3,
                    "clinic_id": 9,
                    "date": value,
                },
            )

    assert json.loads(route.calls[0].request.content)["admission_date"] == "2026-04-20 10:15:00"
    assert json.loads(route.calls[1].request.content)["admission_date"] == "2026-04-20 10:15:30"
    assert json.loads(route.calls[2].request.content)["admission_date"] == "2026-04-20 10:15:30"


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize(
    "bad_date",
    [
        "2026-04-20",
        "2026-04-20 10:15",
        "2026-04-20T10:15:00Z",
        "2026-04-20T10:15:00+03:00",
        "not-a-date",
    ],
)
async def test_create_admission_rejects_invalid_vm_datetime_before_http(bad_date):
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/admission").mock(
        return_value=httpx.Response(201, json={"data": {"id": 42}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(ToolError, match="invalid VM datetime"):
            await mcp.call_tool(
                "create_admission",
                {
                    "pet_id": 5,
                    "client_id": 1,
                    "doctor_id": 3,
                    "clinic_id": 9,
                    "date": bad_date,
                },
            )

    assert route.call_count == 0




@pytest.mark.asyncio
@respx.mock
async def test_get_medical_cards_by_client_id_filters_pets_by_owner_id():
    """Step 1 must filter pets by owner_id (not legacy client_id)."""
    billing_mock()
    pet_route = respx.get(f"{BASE}/rest/api/pet").mock(
        return_value=httpx.Response(
            200,
            json={"data": {"pet": [{"id": 7, "alias": "Barney", "owner_id": 42}]}},
        )
    )
    respx.get(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(
            200,
            json={"success": True, "data": {"totalCount": 0, "medicalCards": []}},
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool("get_medical_cards_by_client_id", {"client_id": 42})

    filters = _filter_of(pet_route)
    assert any(
        f.get("property") == "owner_id" and str(f.get("value")) == "42"
        for f in filters
    ), f"expected owner_id=42 filter, got {filters}"
    assert not any(f.get("property") == "client_id" for f in filters)


@pytest.mark.asyncio
@respx.mock
async def test_get_medical_cards_by_client_id_batches_medcards_via_in_operator():
    """Step 2 must fetch medical cards for all pets in ONE request using
    patient_id IN [...], not N sequential calls."""
    billing_mock()
    respx.get(f"{BASE}/rest/api/pet").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": {
                    "pet": [
                        {"id": 1, "alias": "A", "owner_id": 42},
                        {"id": 2, "alias": "B", "owner_id": 42},
                        {"id": 3, "alias": "C", "owner_id": 42},
                    ]
                }
            },
        )
    )
    medcard_route = respx.get(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 4,
                    "medicalCards": [
                        {"id": 100, "patient_id": 1, "description": "A1"},
                        {"id": 101, "patient_id": 1, "description": "A2"},
                        {"id": 102, "patient_id": 2, "description": "B1"},
                        {"id": 103, "patient_id": 3, "description": "C1"},
                    ],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_medical_cards_by_client_id", {"client_id": 42}
        )

    assert medcard_route.call_count == 1, (
        f"expected 1 batched medcard call, got {medcard_route.call_count}"
    )

    filters = _filter_of(medcard_route)
    in_filter = next(
        (f for f in filters if f.get("property") == "patient_id"), None
    )
    assert in_filter is not None, f"no patient_id filter: {filters}"
    assert in_filter.get("operator", "").lower() == "in", (
        f"expected IN operator, got {in_filter}"
    )
    assert sorted(in_filter.get("value", [])) == [1, 2, 3]

    structured = result.structured_content or {}
    assert structured.get("pets_count") == 3
    assert structured.get("medical_cards_count") == 4


@pytest.mark.asyncio
@respx.mock
async def test_get_medical_cards_by_client_id_no_pets_short_circuits():
    """If client has no pets, must return empty result without hitting MedicalCards."""
    billing_mock()
    respx.get(f"{BASE}/rest/api/pet").mock(
        return_value=httpx.Response(200, json={"data": {"pet": []}})
    )
    medcard_route = respx.get(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(200, json={"data": {"medicalCards": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_medical_cards_by_client_id", {"client_id": 999}
        )

    assert medcard_route.call_count == 0
    structured = result.structured_content or {}
    assert structured.get("pets_count") == 0
    assert structured.get("medical_cards") == []




@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("staff", "expected_ids"),
    [
        ({}, [1, 2, 3]),
        ({"doctor_id": 7}, [1, 2]),
        ({"creator_id": 8}, [1, 3]),
        ({"doctor_id": 7, "creator_id": 8}, [1]),
        ({"doctor_id": 7, "creator_id": 8, "clinic_id": 3}, [1]),
        ({"doctor_id": 0, "creator_id": -1}, [1, 2, 3]),
    ],
)
@respx.mock
async def test_stage380_staff_filters_are_upstream_and_preserve_pagination(staff, expected_ids):
    billing_mock()
    cards = [
        {"id": 1, "doctor_id": 7, "creator_id": 8, "clinic_id": 3},
        {"id": 2, "doctor_id": 7, "creator_id": 9, "clinic_id": 4},
        {"id": 3, "doctor_id": 6, "creator_id": 8, "clinic_id": 3},
    ]
    seen = []

    def upstream(request):
        filters = json.loads(request.url.params["filter"])
        seen.append(filters)
        assert {"property": "date_create", "value": "2026-07-01 00:00:00", "operator": ">="} in filters
        assert {"property": "date_create", "value": "2026-07-04 00:00:00", "operator": "<"} in filters
        selected = cards
        for key in ("doctor_id", "creator_id", "clinic_id"):
            clauses = [f for f in filters if f["property"] == key]
            if clauses:
                selected = [card for card in selected if card[key] == int(clauses[0]["value"])]
        return httpx.Response(200, json={"success": True, "data": {
            "totalCount": len(selected), "medicalCards": selected[:1],
        }})

    respx.get(f"{BASE}/rest/api/MedicalCards").mock(side_effect=upstream)
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool("get_medical_cards_by_date", {
            "date_from": "2026-07-01", "date_to": "2026-07-03", "limit": 1, **staff,
        })
    body = result.structured_content or {}
    assert len(seen) == 1
    for key in ("doctor_id", "creator_id", "clinic_id"):
        clauses = [f for f in seen[0] if f["property"] == key]
        assert clauses == ([{"property": key, "value": str(staff[key]), "operator": "="}]
                           if staff.get(key, 0) > 0 else [])
    assert body["total"] == len(expected_ids)
    assert body["total_known"] is True
    assert body["truncated"] is (len(expected_ids) > 1)
    assert body["medical_cards_count"] == 1
    assert [card["id"] for card in body["medical_cards"]] == expected_ids[:1]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("doctor_id", "expected_ids"),
    [(None, [1, 2, 3]), (7, [1, 2]), (999, [])],
)
@respx.mock
async def test_stage416_doctor_period_filter_including_empty_match(doctor_id, expected_ids):
    billing_mock()
    cards = [{"id": 1, "doctor_id": 7}, {"id": 2, "doctor_id": 7},
             {"id": 3, "doctor_id": 6}]
    seen = []

    def upstream(request):
        filters = json.loads(request.url.params["filter"])
        clauses = [f for f in filters if f["property"] == "doctor_id"]
        seen.append(clauses)
        selected = cards if not clauses else [
            card for card in cards if card["doctor_id"] == int(clauses[0]["value"])
        ]
        return httpx.Response(200, json={"success": True, "data": {
            "totalCount": len(selected), "medicalCards": selected,
        }})

    respx.get(f"{BASE}/rest/api/MedicalCards").mock(side_effect=upstream)
    headers_patch, runtime_patch = bearer_runtime_patch()
    arguments = {"date_from": "2026-07-01", "date_to": "2026-07-03", "limit": 10}
    if doctor_id is not None:
        arguments["doctor_id"] = doctor_id
    with headers_patch, runtime_patch:
        result = await mcp.call_tool("get_medical_cards_by_date", arguments)

    assert result.is_error is False
    assert seen == [[{"property": "doctor_id", "value": str(doctor_id), "operator": "="}]
                    if doctor_id is not None else []]
    body = result.structured_content
    assert body["success"] is True
    assert body["total"] == len(expected_ids)
    assert body["medical_cards_count"] == len(expected_ids)
    assert body["truncated"] is False
    assert [card["id"] for card in body["medical_cards"]] == expected_ids
    if doctor_id is not None:
        assert all(card["doctor_id"] == doctor_id for card in body["medical_cards"])


@pytest.mark.asyncio
@respx.mock
async def test_stage380_noninteger_staff_id_rejected_before_http():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(200, json={"data": {"medicalCards": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        for key in ("doctor_id", "creator_id"):
            with pytest.raises((ToolError, ValidationError)):
                await mcp.call_tool("get_medical_cards_by_date", {
                    "date": "2026-07-01", key: "not-an-integer",
                })
    assert route.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_get_medical_cards_by_date_uses_half_open_date_filter_without_clinic_by_default():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 2,
                    "medicalCards": [
                        {"id": 1, "date_create": "2026-07-01 00:00:00"},
                        {"id": 2, "date_create": "2026-07-01 23:59:59"},
                    ],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_medical_cards_by_date",
            {"date": "2026-07-01", "limit": 20},
        )

    filters = _filter_of(route)
    assert {"property": "date_create", "value": "2026-07-01 00:00:00", "operator": ">="} in filters
    assert {"property": "date_create", "value": "2026-07-02 00:00:00", "operator": "<"} in filters
    assert not any(f.get("property") == "clinic_id" for f in filters)
    assert _sort_of(route) == [
        {"property": "date_create", "direction": "ASC"},
        {"property": "id", "direction": "ASC"},
    ]

    structured = result.structured_content or {}
    assert structured["date_from"] == "2026-07-01"
    assert structured["date_to"] == "2026-07-01"
    assert structured["clinic_filter_applied"] is False
    assert structured["clinic_id"] is None
    assert structured["total"] == 2
    assert structured["total_known"] is True
    assert structured["medical_cards_count"] == 2
    assert structured["truncated"] is False
    assert structured["owner_context_available"] is False


@pytest.mark.asyncio
@respx.mock
async def test_get_medical_cards_by_date_applies_optional_clinic_filter_and_truncation():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 120,
                    "medicalcards": [{"id": 10, "clinic_id": 3}],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_medical_cards_by_date",
            {
                "date_from": "2026-07-01",
                "date_to": "2026-07-03",
                "clinic_id": 3,
                "limit": 1,
                "offset": 20,
            },
        )

    filters = _filter_of(route)
    assert {"property": "date_create", "value": "2026-07-01 00:00:00", "operator": ">="} in filters
    assert {"property": "date_create", "value": "2026-07-04 00:00:00", "operator": "<"} in filters
    assert {"property": "clinic_id", "value": "3", "operator": "="} in filters

    structured = result.structured_content or {}
    assert structured["clinic_filter_applied"] is True
    assert structured["clinic_id"] == 3
    assert structured["total"] == 120
    assert structured["total_known"] is True
    assert structured["medical_cards_count"] == 1
    assert structured["truncated"] is True
    assert structured["medical_cards"] == [{"id": 10, "clinic_id": 3}]


@pytest.mark.asyncio
@respx.mock
async def test_get_medical_cards_by_date_marks_total_unknown_without_total_count():
    billing_mock()
    respx.get(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(
            200,
            json={"success": True, "data": {"medicalcard": [{"id": 7}]}},
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_medical_cards_by_date",
            {"date": "2026-07-01"},
        )

    structured = result.structured_content or {}
    assert structured["total"] is None
    assert structured["total_known"] is False
    assert structured["truncated"] is None
    assert structured["medical_cards_count"] == 1


@pytest.mark.asyncio
@respx.mock
async def test_get_medical_cards_by_date_rejects_invalid_date_arguments():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(200, json={"data": {"medicalCards": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(Exception):
            await mcp.call_tool(
                "get_medical_cards_by_date",
                {"date": "2026-07-01", "date_from": "2026-07-01", "date_to": "2026-07-02"},
            )
        with pytest.raises(Exception):
            await mcp.call_tool(
                "get_medical_cards_by_date",
                {"date_from": "2026-07-01"},
            )
        with pytest.raises(Exception):
            await mcp.call_tool(
                "get_medical_cards_by_date",
                {"date_from": "2026-07-03", "date_to": "2026-07-01"},
            )
        with pytest.raises(Exception):
            await mcp.call_tool(
                "get_medical_cards_by_date",
                {"date": "not-a-date"},
            )

    assert route.call_count == 0




@pytest.mark.asyncio
@respx.mock
async def test_create_hospitalization_maps_payload_to_snake_case():
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/hospital").mock(
        return_value=httpx.Response(201, json={"data": {"id": 20}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "create_hospitalization",
            {
                "pet_id": 5,
                "doctor_id": 3,
                "date_in": "2026-04-21T09:00:00",
                "block_id": 2,
                "description": "ICU",
            },
        )

    body = _body_of(route)
    assert body["patient_id"] == 5
    assert body["doctor_id"] == 3
    assert body["date_in"] == "2026-04-21 09:00:00"
    assert body["hospital_block_id"] == 2
    assert body["description"] == "ICU"
    assert "petId" not in body
    assert "doctorId" not in body
    assert "dateIn" not in body
    assert "blockId" not in body


@pytest.mark.asyncio
@respx.mock
async def test_update_hospitalization_maps_payload_to_snake_case():
    billing_mock()
    route = respx.put(f"{BASE}/rest/api/hospital/3").mock(
        return_value=httpx.Response(200, json={"data": {"id": 3}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "update_hospitalization",
            {
                "hospital_id": 3,
                "date_out": "2026-04-22T10:00:00",
                "block_id": 4,
                "status": "closed",
            },
        )

    body = _body_of(route)
    assert body["date_out"] == "2026-04-22 10:00:00"
    assert body["hospital_block_id"] == 4
    assert body["status"] == "closed"
    assert "dateOut" not in body
    assert "blockId" not in body


@pytest.mark.asyncio
@respx.mock
async def test_update_hospitalization_empty_date_out_is_omitted():
    billing_mock()
    route = respx.put(f"{BASE}/rest/api/hospital/3").mock(
        return_value=httpx.Response(200, json={"data": {"id": 3}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "update_hospitalization",
            {
                "hospital_id": 3,
                "date_out": "",
                "status": "open",
            },
        )

    assert _body_of(route) == {"status": "open"}


@pytest.mark.asyncio
@respx.mock
async def test_get_payments_rejects_client_id_before_http():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/payment").mock(
        return_value=httpx.Response(200, json={"data": [{"id": 1}]})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(ToolError, match="get_client_payment_applications"):
            await mcp.call_tool("get_payments", {"client_id": 42, "limit": 20})

    assert len(route.calls) == 0


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("property_name", ["client_id", "clientId"])
async def test_get_payments_rejects_raw_client_id_filter_before_http(property_name):
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/payment").mock(
        return_value=httpx.Response(200, json={"data": [{"id": 1}]})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(ToolError, match="get_client_payment_applications"):
            await mcp.call_tool(
                "get_payments",
                {
                    "filter": [
                        {"property": property_name, "value": 42, "operator": "="}
                    ],
                    "limit": 20,
                },
            )

    assert len(route.calls) == 0


@pytest.mark.asyncio
@respx.mock
async def test_get_payments_uses_create_date_filters_for_march_2026_revenue():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/payment").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 0, "payment": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "get_payments",
            {"date_from": "2026-03-01", "date_to": "2026-03-31", "limit": 100},
        )

    filters = _filter_of(route)
    by_operator = {
        f.get("operator"): f.get("value")
        for f in filters
        if f.get("property") == "create_date"
    }
    assert by_operator[">="] == "2026-03-01 00:00:00"
    assert by_operator["<"] == "2026-04-01 00:00:00"


@pytest.mark.asyncio
@respx.mock
async def test_get_payments_date_filters_merge_with_caller_filters():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/payment").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 0, "payment": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "get_payments",
            {
                "date_from": "2026-03-01",
                "filter": [
                    {"property": "payment_type", "operator": "=", "value": "cash"}
                ],
                "limit": 20,
            },
        )

    filters = _filter_of(route)
    assert any(
        f.get("property") == "create_date"
        and f.get("operator") == ">="
        and f.get("value") == "2026-03-01 00:00:00"
        for f in filters
    )
    assert any(
        f.get("property") == "payment_type"
        and f.get("operator") == "="
        and f.get("value") == "cash"
        for f in filters
    )


@pytest.mark.asyncio
@respx.mock
async def test_get_client_payment_applications_filters_closing_rows_by_client_and_date():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/closingOfInvoices").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "closingOfInvoices": [
                        {
                            "id": 10,
                            "client_id": 42,
                            "plus_type_document": "payment",
                            "plus_document_id": 5,
                            "minus_type_document": "invoice",
                            "minus_document_id": 7,
                            "create_date": "2026-07-08 12:30:00",
                            "plus_payment": {"id": 5, "status": "exec"},
                            "invoice": {"id": 7, "client_id": 42, "pet_id": 9},
                        }
                    ],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_client_payment_applications",
            {
                "client_id": 42,
                "date_from": "2026-07-08",
                "date_to": "2026-07-08",
                "limit": 20,
            },
        )

    filters = _filter_of(route)
    assert {"property": "client_id", "value": 42, "operator": "="} in filters
    assert {"property": "plus_type_document", "value": "payment", "operator": "="} in filters
    assert {
        "property": "create_date",
        "value": "2026-07-08 00:00:00",
        "operator": ">=",
    } in filters
    assert {
        "property": "create_date",
        "value": "2026-07-09 00:00:00",
        "operator": "<",
    } in filters

    data = result.structured_content["data"]
    assert data["client_id"] == 42
    assert data["count"] == 1
    assert data["total"] == 1
    assert data["truncated"] is False
    assert data["closingOfInvoices"][0]["plus_payment"]["id"] == 5


@pytest.mark.asyncio
@respx.mock
async def test_get_client_payment_applications_propagates_closing_failure_message():
    billing_mock()
    respx.get(f"{BASE}/rest/api/closingOfInvoices").mock(
        return_value=httpx.Response(
            200,
            json={"success": False, "message": "closing lookup temporarily failed"},
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_client_payment_applications",
            {"client_id": 42, "limit": 20},
        )

    payload = result.structured_content
    assert payload["success"] is False
    assert payload["message"] == "closing lookup temporarily failed"
    assert payload["data"]["closingOfInvoices"] == []


@pytest.mark.asyncio
@respx.mock
async def test_get_client_payment_applications_pet_filter_uses_invoice_ids():
    billing_mock()
    invoice_route = respx.get(f"{BASE}/rest/api/invoice").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 2,
                    "invoice": [{"id": "7", "client_id": 42, "pet_id": 9}, {"id": "8"}],
                },
            },
        )
    )
    closing_route = respx.get(f"{BASE}/rest/api/closingOfInvoices").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 1,
                    "closingOfInvoices": [
                        {
                            "id": 10,
                            "client_id": 42,
                            "plus_type_document": "payment",
                            "minus_type_document": "invoice",
                            "minus_document_id": 7,
                        }
                    ],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_client_payment_applications",
            {"client_id": 42, "pet_id": 9, "limit": 20},
        )

    invoice_filters = _filter_of(invoice_route)
    assert {"property": "client_id", "value": 42, "operator": "="} in invoice_filters
    assert {"property": "pet_id", "value": 9, "operator": "="} in invoice_filters

    closing_filters = _filter_of(closing_route)
    assert {"property": "minus_type_document", "value": "invoice", "operator": "="} in closing_filters
    assert {"property": "minus_document_id", "value": [7, 8], "operator": "IN"} in closing_filters
    assert result.structured_content["data"]["pet_id"] == 9


@pytest.mark.asyncio
@respx.mock
async def test_get_client_payment_applications_pet_filter_no_invoices_short_circuits():
    billing_mock()
    invoice_route = respx.get(f"{BASE}/rest/api/invoice").mock(
        return_value=httpx.Response(
            200,
            json={"success": True, "data": {"totalCount": 0, "invoice": []}},
        )
    )
    closing_route = respx.get(f"{BASE}/rest/api/closingOfInvoices").mock(
        return_value=httpx.Response(200, json={"data": {"closingOfInvoices": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_client_payment_applications",
            {"client_id": 42, "pet_id": 999, "limit": 20},
        )

    assert invoice_route.called
    assert len(closing_route.calls) == 0
    data = result.structured_content["data"]
    assert data["closingOfInvoices"] == []
    assert data["count"] == 0
    assert data["total"] == 0


@pytest.mark.asyncio
@respx.mock
async def test_get_client_payment_applications_pet_filter_propagates_invoice_failure():
    billing_mock()
    respx.get(f"{BASE}/rest/api/invoice").mock(
        return_value=httpx.Response(
            200,
            json={"success": False, "message": "invoice lookup temporarily failed"},
        )
    )
    closing_route = respx.get(f"{BASE}/rest/api/closingOfInvoices").mock(
        return_value=httpx.Response(200, json={"data": {"closingOfInvoices": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(ToolError, match="invoice lookup temporarily failed"):
            await mcp.call_tool(
                "get_client_payment_applications",
                {"client_id": 42, "pet_id": 9, "limit": 20},
            )

    assert len(closing_route.calls) == 0


@pytest.mark.asyncio
@respx.mock
async def test_get_client_payment_applications_pet_filter_rejects_large_invoice_fanout():
    billing_mock()
    respx.get(f"{BASE}/rest/api/invoice").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "totalCount": 101,
                    "invoice": [{"id": i} for i in range(1, 101)],
                },
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(ToolError, match="client-level call without pet_id"):
            await mcp.call_tool(
                "get_client_payment_applications",
                {"client_id": 42, "pet_id": 9, "limit": 20},
            )


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("total_fields", [{}, {"totalCount": None}], ids=["omitted", "null"])
async def test_get_client_payment_applications_pet_filter_rejects_unknown_full_invoice_page(total_fields):
    billing_mock()
    respx.get(f"{BASE}/rest/api/invoice").mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "data": {"invoice": [{"id": i} for i in range(1, 101)], **total_fields},
            },
        )
    )
    closing_route = respx.get(f"{BASE}/rest/api/closingOfInvoices").mock(
        return_value=httpx.Response(200, json={"data": {"closingOfInvoices": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(ToolError, match="unknown total") as error:
            await mcp.call_tool(
                "get_client_payment_applications",
                {"client_id": 42, "pet_id": 9, "limit": 20},
            )

    assert "Check the pet invoices and payment applications manually." in str(error.value)
    assert len(closing_route.calls) == 0


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("invoice_data", [
    pytest.param({"invoice": []}, id="empty-without-total"),
    pytest.param({"invoice": [], "totalCount": None}, id="empty-null-total"),
    pytest.param([], id="legacy-empty"),
    pytest.param({"totalCount": 0}, id="absent-array"),
    pytest.param({"invoice": None, "totalCount": 0}, id="null-array"),
    pytest.param({"invoice": {"1": {"id": 7}}, "totalCount": 1}, id="object-array"),
    pytest.param({"invoice": [{"id": 7}, None], "totalCount": 2}, id="damaged-row"),
    pytest.param({"invoice": [{"id": 7}], "totalCount": 2}, id="missing-invoice"),
    pytest.param({"invoice": [{"id": 7}, {"id": 8}], "totalCount": 1}, id="extra-invoice"),
    pytest.param({"invoice": [], "totalCount": 1}, id="contradictory-empty"),
    pytest.param({"invoice": [{"id": 7}], "totalCount": 0}, id="contradictory-zero"),
    pytest.param({"invoice": [{"id": 7}], "totalCount": True}, id="boolean-total"),
    pytest.param({"invoice": [{"id": 7}], "totalCount": -1}, id="negative-total"),
    pytest.param({"invoice": [{"id": 7}], "totalCount": "1.0"}, id="fractional-string-total"),
    pytest.param({"invoice": [{"id": 7}], "totalCount": 1.0}, id="float-total"),
    pytest.param({"invoice": [{"id": 7}], "totalCount": "unknown"}, id="unparseable-total"),
    pytest.param({"invoice": [{"id": 7}, {}], "totalCount": 2}, id="absent-id"),
    pytest.param({"invoice": [{"id": 7}, {"id": "007"}], "totalCount": 2}, id="duplicate-id"),
    pytest.param({"invoice": [{"id": True}], "totalCount": 1}, id="boolean-id"),
    pytest.param({"invoice": [{"id": 0}], "totalCount": 1}, id="zero-id"),
    pytest.param({"invoice": [{"id": -1}], "totalCount": 1}, id="negative-id"),
    pytest.param({"invoice": [{"id": 7.0}], "totalCount": 1}, id="float-id"),
    pytest.param({"invoice": [{"id": "bad"}], "totalCount": 1}, id="unparseable-id"),
    pytest.param({"invoice": [{"id": i} for i in range(1, 102)], "totalCount": 100}, id="row-cap"),
])
async def test_pet_payment_refuses_unconfirmed_invoices_before_closing(invoice_data):
    billing_mock()
    invoice_route = respx.get(f"{BASE}/rest/api/invoice").mock(return_value=httpx.Response(
        200, json={"success": True, "data": invoice_data},
    ))
    closing_route = respx.get(f"{BASE}/rest/api/closingOfInvoices").mock(return_value=httpx.Response(
        200, json={"success": True, "data": {"totalCount": 0, "closingOfInvoices": []}},
    ))
    headers, runtime = bearer_runtime_patch()
    with headers, runtime, pytest.raises(ToolError, match="Cannot confirm completeness of the pet invoice list"):
        await mcp.call_tool("get_client_payment_applications", {"client_id": 42, "pet_id": 9})
    assert invoice_route.call_count == 1
    assert closing_route.call_count == 0


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize(("shape", "count"), [
    ("omitted", 1), ("omitted", 99), ("null", 1), ("null", 99),
    ("legacy", 1), ("legacy", 99), ("confirmed", 2), ("confirmed", 100),
    ("decimal", 2), ("decimal", 100),
])
async def test_pet_payment_preserves_accepted_invoice_lists(shape, count):
    billing_mock()
    ids = list(range(7, 7 + count))
    invoices = [{"id": f"0{item}" if item % 2 else item} for item in ids]
    data = {"invoice": invoices}
    if shape == "null":
        data["totalCount"] = None
    if shape == "confirmed":
        data["totalCount"] = count
    if shape == "decimal":
        data["totalCount"] = str(count)
    payload = {"data": invoices} if shape == "legacy" else {"success": True, "data": data}
    invoice_route = respx.get(f"{BASE}/rest/api/invoice").mock(return_value=httpx.Response(200, json=payload))
    payment = {
        "id": 55, "client_id": 42, "plus_type_document": "payment", "minus_type_document": "invoice",
        "minus_document_id": ids[-1], "create_date": "2026-03-05 11:00:00",
    }
    closing_route = respx.get(f"{BASE}/rest/api/closingOfInvoices").mock(return_value=httpx.Response(
        200, json={"success": True, "data": {"totalCount": 1, "closingOfInvoices": [payment]}},
    ))
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        result = await mcp.call_tool("get_client_payment_applications", {
            "client_id": 42, "pet_id": 9, "date_from": "2026-03-05", "date_to": "2026-03-05",
            "limit": 1, "sort": [{"property": "id", "direction": "DESC"}],
        })
    assert invoice_route.call_count == closing_route.call_count == 1
    assert _filter_of(invoice_route) == [
        {"property": "client_id", "operator": "=", "value": 42},
        {"property": "pet_id", "operator": "=", "value": 9},
    ]
    assert _filter_of(closing_route) == [
        {"property": "client_id", "operator": "=", "value": 42},
        {"property": "plus_type_document", "operator": "=", "value": "payment"},
        {"property": "create_date", "operator": ">=", "value": "2026-03-05 00:00:00"},
        {"property": "create_date", "operator": "<", "value": "2026-03-06 00:00:00"},
        {"property": "minus_type_document", "operator": "=", "value": "invoice"},
        {"property": "minus_document_id", "operator": "IN", "value": ids},
    ]
    assert result.structured_content == {"success": True, "data": {
        "client_id": 42, "pet_id": 9, "date_from": "2026-03-05", "date_to": "2026-03-05",
        "limit": 1, "offset": 0, "count": 1, "total": 1, "truncated": False,
        "closingOfInvoices": [payment],
    }}


@pytest.mark.asyncio
@respx.mock
async def test_pet_payment_keeps_source_refusal_even_with_confirmed_invoice_rows():
    billing_mock()
    invoice_route = respx.get(f"{BASE}/rest/api/invoice").mock(return_value=httpx.Response(200, json={
        "success": False, "message": "invoice source refused",
        "data": {"invoice": [{"id": 7}], "totalCount": 1},
    }))
    closing_route = respx.get(f"{BASE}/rest/api/closingOfInvoices").mock(return_value=httpx.Response(
        200, json={"success": True, "data": {"totalCount": 0, "closingOfInvoices": []}},
    ))
    headers, runtime = bearer_runtime_patch()
    with headers, runtime, pytest.raises(ToolError, match="invoice source refused"):
        await mcp.call_tool("get_client_payment_applications", {"client_id": 42, "pet_id": 9})
    assert invoice_route.call_count == 1
    assert closing_route.call_count == 0


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize(("total_fields", "total", "truncated"), [
    ({"totalCount": 3}, 3, True), ({}, None, None), ({"totalCount": None}, None, None),
], ids=["known", "omitted", "null"])
async def test_pet_payment_paginates_closings_by_their_own_total(total_fields, total, truncated):
    billing_mock()
    respx.get(f"{BASE}/rest/api/invoice").mock(return_value=httpx.Response(200, json={
        "success": True, "data": {"invoice": [{"id": 7}, {"id": 8}], "totalCount": 2},
    }))
    closing_route = respx.get(f"{BASE}/rest/api/closingOfInvoices").mock(return_value=httpx.Response(200, json={
        "success": True, "data": {"closingOfInvoices": [{"id": 55, "minus_document_id": 8}], **total_fields},
    }))
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        result = await mcp.call_tool("get_client_payment_applications", {
            "client_id": 42, "pet_id": 9, "limit": 1, "offset": 1,
            "sort": [{"property": "id", "direction": "DESC"}],
        })
    query = closing_route.calls.last.request.url.params
    assert query["limit"] == query["offset"] == "1"
    assert json.loads(query["sort"]) == [{"property": "id", "direction": "DESC"}]
    data = result.structured_content["data"]
    assert data["count"] == 1 and data["total"] == total and data["truncated"] is truncated


@pytest.mark.asyncio
@respx.mock
async def test_get_payments_one_sided_date_ranges_and_rollover():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/payment").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 0, "payment": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool("get_payments", {"date_from": "2026-12-31"})
        await mcp.call_tool("get_payments", {"date_to": "2028-02-29"})

    from_filters = _filter_of_call(route.calls[0])
    to_filters = _filter_of_call(route.calls[1])
    assert {
        (f.get("property"), f.get("operator"), f.get("value"))
        for f in from_filters
        if f.get("property") == "create_date"
    } == {("create_date", ">=", "2026-12-31 00:00:00")}
    assert {
        (f.get("property"), f.get("operator"), f.get("value"))
        for f in to_filters
        if f.get("property") == "create_date"
    } == {("create_date", "<", "2028-03-01 00:00:00")}


@pytest.mark.asyncio
@respx.mock
async def test_get_payments_rejects_invalid_range_and_create_date_filter_conflict():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/payment").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 0, "payment": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(Exception) as range_exc:
            await mcp.call_tool(
                "get_payments",
                {"date_from": "2026-06-27", "date_to": "2026-06-26"},
            )
        with pytest.raises(Exception) as conflict_exc:
            await mcp.call_tool(
                "get_payments",
                {
                    "date_from": "2026-06-26",
                    "filter": [
                        {
                            "property": "create_date",
                            "operator": ">=",
                            "value": "2026-06-26 12:00:00",
                        }
                    ],
                },
            )

    assert "date_from must be on or before date_to" in str(range_exc.value)
    assert "Do not pass create_date in filter" in str(conflict_exc.value)
    assert len(route.calls) == 0


@pytest.mark.asyncio
@respx.mock
async def test_get_payments_preserves_raw_create_date_filter_without_date_args():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/payment").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 0, "payment": []}})
    )
    raw_filter = {
        "property": "create_date",
        "operator": ">=",
        "value": "2026-06-26 12:00:00",
    }
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool("get_payments", {"filter": [raw_filter], "limit": 20})

    assert raw_filter in _filter_of(route)


@pytest.mark.asyncio
@respx.mock
async def test_get_invoices_uses_client_id_filter_not_legacy_query_param():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/invoice").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 0, "invoice": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool("get_invoices", {"client_id": 42, "limit": 20})

    filters = _filter_of(route)
    assert any(
        f.get("property") == "client_id" and f.get("value") == 42
        for f in filters
    ), f"expected client_id filter, got {filters}"
    assert "client_id" not in _query_of(route)


@pytest.mark.asyncio
@respx.mock
async def test_get_invoice_documents_uses_document_id_filter_for_invoice_id():
    billing_mock()
    posted_good = {"id": 5, "title": "Синтетическое название при оформлении"}
    renamed_good = {**posted_good, "title": "Текущее справочное название"}
    line = {
        "id": 7, "document_id": 50, "good_id": 5,
        "quantity": "2.0000000000", "price": "260.0000000000",
        "good": renamed_good, "document": {"id": 50, "status": "exec"},
    }
    unnamed = {**line, "id": 8, "good_id": 6, "good": None}
    route = respx.get(f"{BASE}/rest/api/invoiceDocument").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {
            "invoiceDocument": [line, unnamed], "totalCount": 4,
        }})
    )
    detail_route = respx.get(f"{BASE}/rest/api/invoiceDocument/8").respond(
        200, json={"success": True, "data": {"invoiceDocument": unnamed}},
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool("get_invoice_documents", {"invoice_id": 50, "limit": 2, "offset": 1})
        detail = await mcp.call_tool("get_invoice_document_by_id", {"doc_id": 8})

    filters = _filter_of(route)
    generated_properties = {f.get("property") for f in filters}
    assert generated_properties == {"document_id"}
    assert any(
        f.get("property") == "document_id" and f.get("value") == 50
        for f in filters
    )
    assert "invoiceId" not in _query_of(route)
    assert not {"invoice_id", "invoiceId", "documentId"} & generated_properties
    assert _query_of(route)["limit"] == ["2"]
    assert _query_of(route)["offset"] == ["1"]
    assert route.call_count == detail_route.call_count == 1
    data = result.structured_content["data"]
    assert data["invoiceDocument"] == [line, unnamed]
    assert data["totalCount"] == 4
    assert detail.structured_content["data"]["invoiceDocument"] == unnamed
    guidance = data["mcp_invoice_title_guidance"]
    assert guidance == detail.structured_content["data"]["mcp_invoice_title_guidance"]
    assert "current catalog" in guidance and "unknown" in guidance
    assert "original invoice" in guidance and "medical record" in guidance
    assert posted_good["title"] not in json.dumps(data, ensure_ascii=False)
    denied_headers, denied_runtime = patch_runtime_credentials(DOMAIN, API_KEY, scopes=())
    with denied_headers, denied_runtime:
        with pytest.raises(ToolError, match="finance.read"):
            await mcp.call_tool("get_invoice_documents", {"invoice_id": 50})
    assert route.call_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_property", ["invoice_id", "invoiceId", "documentId", "document_id"])
@respx.mock
async def test_get_invoice_documents_rejects_conflicting_caller_filters(bad_property):
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/invoiceDocument").mock(
        return_value=httpx.Response(200, json={"data": [{"id": 1}]})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(ToolError, match="Use the invoice_id argument"):
            await mcp.call_tool(
                "get_invoice_documents",
                {
                    "invoice_id": 50,
                    "filter": [{"property": bad_property, "value": 50, "operator": "="}],
                },
            )

    assert not route.called


@pytest.mark.asyncio
@respx.mock
async def test_create_client_maps_payload_to_snake_case():
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/client").mock(
        return_value=httpx.Response(201, json={"data": {"id": 99}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "create_client",
            {
                "first_name": "Eve",
                "last_name": "Smith",
                "phone": "+7 999 123-45-67",
                "email": "eve@example.com",
            },
        )

    body = _body_of(route)
    assert body["first_name"] == "Eve"
    assert body["last_name"] == "Smith"
    assert body["cell_phone"] == "+7 999 123-45-67"
    assert body["email"] == "eve@example.com"
    assert "firstName" not in body
    assert "lastName" not in body
    assert "phone" not in body


@pytest.mark.asyncio
@respx.mock
async def test_get_breeds_uses_pet_type_id_filter_not_legacy_query_param():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/breed").mock(
        return_value=httpx.Response(200, json={"data": [{"id": 1}]})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool("get_breeds", {"pet_type_id": 7, "limit": 20})

    filters = _filter_of(route)
    assert any(
        f.get("property") == "pet_type_id" and f.get("value") == 7
        for f in filters
    ), f"expected pet_type_id filter, got {filters}"
    assert "petTypeId" not in _query_of(route)


@pytest.mark.asyncio
@respx.mock
async def test_get_good_sale_params_uses_good_id_filter_not_legacy_query_param():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/goodSaleParam").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 0, "goodSaleParam": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool("get_good_sale_params", {"good_id": 7, "limit": 20})

    filters = _filter_of(route)
    assert any(
        f.get("property") == "good_id" and f.get("value") == 7
        for f in filters
    ), f"expected good_id filter, got {filters}"
    assert "goodId" not in _query_of(route)


@pytest.mark.asyncio
@respx.mock
async def test_get_cities_uses_title_filter_not_legacy_query_param():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/city").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 0, "city": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool("get_cities", {"title": "Москва", "limit": 20})

    filters = _filter_of(route)
    assert any(
        f.get("property") == "title" and f.get("value") == "%Москва%"
        and f.get("operator") == "LIKE"
        for f in filters
    ), f"expected title LIKE filter, got {filters}"
    assert "title" not in _query_of(route)


@pytest.mark.asyncio
@respx.mock
async def test_get_streets_uses_city_id_filter_not_legacy_query_param():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/street").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 0, "street": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool("get_streets", {"city_id": 5, "limit": 20})

    filters = _filter_of(route)
    assert any(
        f.get("property") == "city_id" and f.get("value") == 5
        for f in filters
    ), f"expected city_id filter, got {filters}"
    assert "cityId" not in _query_of(route)


@pytest.mark.asyncio
@respx.mock
async def test_get_combo_manual_items_uses_name_id_filter_not_legacy_query_param():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/ComboManualItem").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 0, "comboManualItem": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "get_combo_manual_items",
            {"combo_manual_name_id": 9, "limit": 20},
        )

    filters = _filter_of(route)
    assert any(
        f.get("property") == "combo_manual_id" and f.get("value") == 9
        for f in filters
    ), f"expected combo_manual_id filter, got {filters}"
    assert not any(
        f.get("property") == "combo_manual_name_id" for f in filters
    ), "фантомное имя поля вернулось в фильтр"
    assert "comboManualNameId" not in _query_of(route)


@pytest.mark.asyncio
@respx.mock
async def test_get_vaccinations_reports_truncation_metadata():
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/MedicalCards/Vaccinations").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": {
                    "medicalcards": [
                        {"id": 1, "name": "A", "pet_id": 66},
                        {"id": 2, "name": "B", "pet_id": 66},
                        {"id": 3, "name": "C", "pet_id": 66},
                    ],
                    "totalCount": 3,
                },
                "success": True,
            },
        )
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool("get_vaccinations", {"pet_id": 66, "limit": 2})

    data = result.structured_content
    assert data["returnedCount"] == 2
    assert data["totalCount"] == 3
    assert data["truncated"] is True
    assert [row["id"] for row in data["vaccinations"]] == [1, 2]
    assert _query_of(route)["pet_id"] == ["66"]


@pytest.mark.asyncio
@respx.mock
async def test_get_medical_cards_by_client_id_paginates_owner_pets():
    billing_mock()
    pet_requests: list[dict[str, list[str]]] = []
    card_route = respx.get(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 0, "medicalCards": []}})
    )

    def _pet_response(request: httpx.Request) -> httpx.Response:
        query = parse_qs(urlparse(str(request.url)).query)
        pet_requests.append(query)
        offset = int(query.get("offset", ["0"])[0])
        pets = [{"id": pet_id} for pet_id in range(1, 101)] if offset == 0 else [{"id": 101}]
        return httpx.Response(
            200,
            json={"data": {"totalCount": 101, "pet": pets}},
        )

    respx.get(f"{BASE}/rest/api/pet").mock(side_effect=_pet_response)
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_medical_cards_by_client_id",
            {"client_id": 42, "limit": 20},
        )

    assert [request["offset"][0] for request in pet_requests] == ["0", "100"]
    assert result.structured_content["pets_count"] == 101
    assert result.structured_content["pets_total"] == 101
    assert result.structured_content["pets_truncated"] is False
    card_filters = _filter_of(card_route)
    patient_filter = next(f for f in card_filters if f.get("property") == "patient_id")
    assert patient_filter["operator"].upper() == "IN"
    assert patient_filter["value"] == list(range(1, 102))


@pytest.mark.asyncio
@respx.mock
async def test_get_medical_cards_by_client_id_marks_truncated_on_empty_pet_page_before_total():
    billing_mock()
    pet_requests: list[dict[str, list[str]]] = []

    def _pet_response(request: httpx.Request) -> httpx.Response:
        query = parse_qs(urlparse(str(request.url)).query)
        pet_requests.append(query)
        offset = int(query.get("offset", ["0"])[0])
        pets = [{"id": pet_id} for pet_id in range(1, 101)] if offset == 0 else []
        return httpx.Response(
            200,
            json={"data": {"totalCount": 300, "pet": pets}},
        )

    respx.get(f"{BASE}/rest/api/pet").mock(side_effect=_pet_response)
    respx.get(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(200, json={"data": {"totalCount": 0, "medicalCards": []}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        result = await mcp.call_tool(
            "get_medical_cards_by_client_id",
            {"client_id": 42, "limit": 20},
        )

    assert [request["offset"][0] for request in pet_requests] == ["0", "100"]
    assert result.structured_content["pets_count"] == 100
    assert result.structured_content["pets_total"] == 300
    assert result.structured_content["pets_truncated"] is True
    assert result.structured_content["medical_cards_total"] == 0
    assert result.structured_content["medical_cards_has_more"] is False


@pytest.mark.asyncio
@respx.mock
async def test_create_timesheet_normalizes_datetime_payload():
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(201, json={"data": {"id": 77}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "create_timesheet",
            {
                "doctor_id": 7,
                "begin_datetime": "2026-04-24T09:30:15.123",
                "end_datetime": "2026-04-24 18:00:00",
                "clinic_id": 2,
                "type": 2,
            },
        )

    body = _body_of(route)
    assert body["begin_datetime"] == "2026-04-24 09:30:15"
    assert body["end_datetime"] == "2026-04-24 18:00:00"


@pytest.mark.asyncio
@respx.mock
async def test_create_timesheet_rejects_timezone_datetime_before_http():
    billing_mock()
    route = respx.post(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(201, json={"data": {"id": 77}})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        with pytest.raises(ToolError):
            await mcp.call_tool(
                "create_timesheet",
                {
                    "doctor_id": 7,
                    "type": 2,
                    "begin_datetime": "2026-04-24T09:30:00+03:00",
                    "end_datetime": "2026-04-24T18:00:00",
                    "clinic_id": 2,
                },
            )

    assert not route.called


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize(
    ("date", "expected_begin_upper", "expected_end_lower"),
    [
        ("2026-04-21", "2026-04-22 00:00:00", "2026-04-21 00:00:00"),
        ("2026-04-22", "2026-04-23 00:00:00", "2026-04-22 00:00:00"),
    ],
)
async def test_get_timesheets_maps_date_to_overlap_datetime_filters(
    date: str,
    expected_begin_upper: str,
    expected_end_lower: str,
):
    billing_mock()
    route = respx.get(f"{BASE}/rest/api/timesheet").mock(
        return_value=httpx.Response(200, json={"data": [{"id": 1}]})
    )
    headers_patch, runtime_patch = bearer_runtime_patch()
    with headers_patch, runtime_patch:
        await mcp.call_tool(
            "get_timesheets",
            {"doctor_id": 7, "date": date, "limit": 20},
        )

    filters = _filter_of(route)
    assert any(
        f.get("property") == "doctor_id" and f.get("value") == 7
        for f in filters
    ), f"expected doctor_id filter, got {filters}"
    assert any(
        f.get("property") == "begin_datetime"
        and f.get("operator") == "<"
        and f.get("value") == expected_begin_upper
        for f in filters
    ), f"expected begin_datetime overlap upper bound, got {filters}"
    assert any(
        f.get("property") == "end_datetime"
        and f.get("operator") == ">"
        and f.get("value") == expected_end_lower
        for f in filters
    ), f"expected end_datetime overlap lower bound, got {filters}"
    assert "date" not in _query_of(route)


def _owner_pets_page(ids, **data):
    return {"data": {"pet": [{"id": pet_id} for pet_id in ids], **data}}


@pytest.mark.asyncio
@pytest.mark.parametrize(("pages", "expected_ids", "truncated"), [
    pytest.param([_owner_pets_page([], totalCount=0)], [], False, id="confirmed-empty"),
    pytest.param([_owner_pets_page([1, 101], totalCount=2)], [1, 101], False, id="two-pets"),
    pytest.param([
        _owner_pets_page(range(1, 101), totalCount=101),
        _owner_pets_page([101], totalCount=101),
    ], list(range(1, 102)), False, id="known-101"),
    pytest.param([
        _owner_pets_page(range(1, 101)),
        _owner_pets_page([101]),
    ], list(range(1, 102)), False, id="missing-first-total"),
    pytest.param([
        _owner_pets_page(range(1, 101), totalCount=None),
        _owner_pets_page([]),
    ], list(range(1, 101)), False, id="unknown-then-empty"),
    pytest.param([
        _owner_pets_page(range(1, 101)),
        _owner_pets_page(range(101, 201)),
    ], list(range(1, 201)), True, id="unknown-two-full"),
    pytest.param([
        _owner_pets_page(range(1, 101), totalCount=101),
        _owner_pets_page(["100"], totalCount=101),
    ], list(range(1, 101)), True, id="duplicate-later-page"),
    pytest.param([
        _owner_pets_page(range(1, 101), totalCount=101),
        _owner_pets_page([], totalCount=None),
    ], list(range(1, 101)), True, id="known-then-empty"),
    pytest.param([_owner_pets_page([1], totalCount=101)], [1], True, id="short-before-total"),
    pytest.param([_owner_pets_page([], totalCount=1)], [], True, id="empty-before-total"),
    pytest.param([_owner_pets_page([], totalCount="not-a-count")], [], True, id="invalid-total"),
    pytest.param([_owner_pets_page([None, True], totalCount=2)], [], True, id="invalid-ids"),
    pytest.param([{"success": False, "data": {"pet": []}}], [], True, id="pet-rest-refusal"),
    pytest.param([{"data": {"totalCount": 0}}], [], True, id="missing-pet-list"),
    pytest.param([
        _owner_pets_page(range(1, 101), totalCount=101),
        _owner_pets_page([101], totalCount=102),
    ], list(range(1, 102)), True, id="changed-total"),
    pytest.param([
        _owner_pets_page(range(offset + 1, offset + 101), totalCount=2001)
        for offset in range(0, 2000, 100)
    ], list(range(1, 2001)), True, id="20-page-limit"),
])
@respx.mock
async def test_owner_history_pet_coverage(pages, expected_ids, truncated):
    billing_mock()
    offsets = []

    def pet_response(request):
        query = parse_qs(request.url.query.decode())
        assert query["limit"] == ["100"]
        assert json.loads(query["filter"][0])[0]["property"] == "owner_id"
        offset = int(query["offset"][0])
        offsets.append(offset)
        page = pages[offset // 100] if offset // 100 < len(pages) else _owner_pets_page([])
        return httpx.Response(200, json=page)

    def card_response(request):
        query = parse_qs(request.url.query.decode())
        pet_ids = json.loads(query["filter"][0])[0]["value"]
        cards = [{"id": 900, "patient_id": 101}] if 101 in pet_ids else []
        return httpx.Response(200, json={"data": {"totalCount": len(cards), "medicalCards": cards}})

    respx.get(f"{BASE}/rest/api/pet").mock(side_effect=pet_response)
    card_route = respx.get(f"{BASE}/rest/api/MedicalCards").mock(side_effect=card_response)

    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        response = await mcp.call_tool("get_medical_cards_by_client_id", {"client_id": 42})

    data = response.structured_content
    assert data["success"] is True
    assert data["pets_truncated"] is truncated
    assert data["pets_count"] == len(expected_ids)
    assert offsets == [index * 100 for index in range(len(pages))]
    assert card_route.call_count == bool(expected_ids)
    assert [card["id"] for card in data["medical_cards"]] == ([900] if 101 in expected_ids else [])
    if expected_ids:
        assert _filter_of(card_route)[0]["value"] == expected_ids
    elif truncated:
        assert data["medical_cards_count"] == 0
        assert data["medical_cards_total"] is None
        assert data["medical_cards_has_more"] is None
        assert data.get("message") != "No pets found for this client."
    else:
        assert data["medical_cards_total"] == 0
        assert data["medical_cards_has_more"] is False
        assert data["message"] == "No pets found for this client."


@pytest.mark.asyncio
@pytest.mark.parametrize(("scope", "missing_scope"), [
    pytest.param("medical_cards.read", "pets.read", id="medical_cards.read"),
    pytest.param("pets.read", "medical_cards.read", id="pets.read"),
])
@respx.mock
async def test_owner_history_requires_both_scopes_before_rest(scope, missing_scope):
    resolver_route = billing_mock()
    pet_route = respx.get(f"{BASE}/rest/api/pet").mock(return_value=httpx.Response(
        200, json={"data": {"pet": [], "totalCount": 0}},
    ))
    card_route = respx.get(f"{BASE}/rest/api/MedicalCards").mock(return_value=httpx.Response(200))
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY, scopes=(scope,))
    with headers, runtime, pytest.raises(ToolError, match="not permitted for this token") as error:
        await mcp.call_tool("get_medical_cards_by_client_id", {"client_id": 42})
    assert f"Missing scopes: {missing_scope}." in str(error.value)
    assert not resolver_route.called
    assert not pet_route.called
    assert not card_route.called


@pytest.mark.asyncio
@pytest.mark.parametrize("pet_count", [1, 2])
@pytest.mark.parametrize("list_key", ["medicalCards", "medicalcards"])
@pytest.mark.parametrize("offset", [0, 1])
@pytest.mark.parametrize("has_row", [False, True])
@pytest.mark.parametrize("status", [False, True, None], ids=["refused", "accepted", "absent"])
@respx.mock
async def test_owner_history_card_response_status(pet_count, list_key, offset, has_row, status):
    billing_mock()
    pet_route = respx.get(f"{BASE}/rest/api/pet").mock(return_value=httpx.Response(
        200, json=_owner_pets_page(range(1, pet_count + 1), totalCount=pet_count),
    ))
    rows = [{"id": 900, "patient_id": pet_count, "description": "project out"}] if has_row else []
    total = offset + len(rows) + int(bool(offset and rows))
    body = {"data": {list_key: rows, "totalCount": total}, "message": "synthetic upstream message"}
    if status is not None:
        body["success"] = status
    card_route = respx.get(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(200, json=body),
    )
    args = {"client_id": 42, "limit": 1, "offset": offset, "fields": ["id"]}
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        if status is False:
            with pytest.raises(ToolError, match="Vetmanager refused to read medical cards") as error:
                await mcp.call_tool("get_medical_cards_by_client_id", args)
            assert "synthetic upstream message" not in str(error.value)
        else:
            result = await mcp.call_tool("get_medical_cards_by_client_id", args)
            data = result.structured_content
            assert data["success"] is True
            assert data["medical_cards"] == ([{"id": 900}] if has_row else [])
            assert data["medical_cards_count"] == len(rows)
            assert data["medical_cards_total"] == total
            assert data["medical_cards_has_more"] is bool(offset and rows)
    assert pet_route.call_count == card_route.call_count == 1
    assert _query_of(card_route)["offset"] == [str(offset)]


@pytest.mark.asyncio
@pytest.mark.parametrize(("payload", "refused"), [
    pytest.param({"success": False, "data": {"medicalCards": [None], "totalCount": {}}},
                 True, id="refused-before-invalid-rows"),
    pytest.param({"success": False, "data": {"medicalCards": []}},
                 True, id="refused-with-no-total"),
    pytest.param({"success": 0, "data": {"medicalCards": [], "totalCount": 0}},
                 False, id="numeric-zero-is-not-boolean-false"),
])
@respx.mock
async def test_owner_history_only_explicit_false_refuses_before_parsing(payload, refused):
    billing_mock()
    respx.get(f"{BASE}/rest/api/pet").mock(return_value=httpx.Response(
        200, json=_owner_pets_page([1], totalCount=1),
    ))
    card_route = respx.get(f"{BASE}/rest/api/MedicalCards").mock(
        return_value=httpx.Response(200, json=payload),
    )
    headers, runtime = bearer_runtime_patch()
    with headers, runtime:
        if refused:
            with pytest.raises(ToolError, match="Vetmanager refused to read medical cards"):
                await mcp.call_tool("get_medical_cards_by_client_id", {"client_id": 42})
        else:
            result = await mcp.call_tool("get_medical_cards_by_client_id", {"client_id": 42})
            assert result.structured_content["success"] is True
            assert result.structured_content["medical_cards"] == []
    assert card_route.call_count == 1
