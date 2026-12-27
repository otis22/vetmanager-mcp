"""Regressions for Stage 221 clinical profile completeness."""

import asyncio
import json
from unittest.mock import Mock

import httpx
import pytest
import respx
from fastmcp.exceptions import ToolError

from server import mcp
from tests.runtime_factories import patch_runtime_credentials

DOMAIN = "testclinic"
API_KEY = "test-key-mock"
BASE = "https://testclinic.vetmanager.cloud"


def billing_mock():
    return respx.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").mock(
        return_value=httpx.Response(200, json={"data": {"url": BASE}})
    )


@pytest.mark.asyncio
@respx.mock
async def test_profile_exposes_fullness_and_resolved_diagnosis_titles():
    billing_mock()
    respx.get(f"{BASE}/rest/api/pet/740").mock(return_value=httpx.Response(
        200, json={"data": {"pet": {"id": 740, "alias": "Муся"}}}
    ))
    respx.get(f"{BASE}/rest/api/MedicalCards").mock(return_value=httpx.Response(
        200, json={"data": {"totalCount": 7, "medicalCards": [
            {"id": 7, "diagnos": "124", "weight": "3.9"},
            {"id": 1, "diagnos": "124", "weight": "5.2"},
        ]}}
    ))
    respx.get(f"{BASE}/rest/api/MedicalCards/AllDiagnoses").mock(return_value=httpx.Response(
        200, json={"data": {"diagnoses": [{"id": 124, "title": "Хроническая болезнь почек"}]}}
    ))
    respx.get(f"{BASE}/rest/api/MedicalCards/Vaccinations").mock(
        return_value=httpx.Response(200, json={"data": {"medicalcards": []}})
    )
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY)
    with headers, runtime:
        payload = (await mcp.call_tool("get_pet_profile", {"pet_id": 740})).structured_content
    assert payload["medical_cards_total"] == 7
    assert payload["medical_cards_returned"] == 2
    assert payload["medical_cards_truncated"] is True
    assert payload["diagnoses"] == ["Хроническая болезнь почек"]
    assert payload["unresolved_diagnosis_ids"] == []
    assert payload["diagnoses_reference"] == {
        "returned": 1, "total_known": False, "pagination_supported": False,
    }
    assert all(card["diagnosis_titles"] == ["Хроническая болезнь почек"] for card in payload["last_medical_cards"])


@pytest.mark.asyncio
@respx.mock
async def test_profile_deduplicates_card_patient_without_losing_clinical_fields():
    billing_mock()
    respx.get(f"{BASE}/rest/api/pet/740").mock(return_value=httpx.Response(
        200, json={"data": {"pet": {"id": 740, "alias": "Муся"}}}
    ))
    respx.get(f"{BASE}/rest/api/MedicalCards").mock(return_value=httpx.Response(
        200, json={"data": {"totalCount": 1, "medicalCards": [{
            "id": 7, "patient_id": 740, "admission_id": 55,
            "patient": {"id": 740, "alias": "Муся", "weight": "3.9"},
            "weight": "3.9", "temperature": "38.4",
            "description": "Креатинин 251", "recomendation": "Почечная диета",
            "diagnos": "124",
        }]}}
    ))
    respx.get(f"{BASE}/rest/api/MedicalCards/AllDiagnoses").mock(return_value=httpx.Response(
        200, json={"data": {"diagnoses": [{"id": 124, "title": "Почечная недостаточность"}]}}
    ))
    respx.get(f"{BASE}/rest/api/MedicalCards/Vaccinations").mock(
        return_value=httpx.Response(200, json={"data": {"medicalcards": []}})
    )
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY)
    with headers, runtime:
        payload = (await mcp.call_tool("get_pet_profile", {"pet_id": 740})).structured_content

    card = payload["last_medical_cards"][0]
    assert "patient" not in card
    assert card["pet_id"] == 740
    assert card["admission_id"] == 55
    assert card["weight"] == "3.9"
    assert card["temperature"] == "38.4"
    assert card["description"] == "Креатинин 251"
    assert card["recomendation"] == "Почечная диета"
    assert card["diagnosis_titles"] == ["Почечная недостаточность"]


@pytest.mark.asyncio
@respx.mock
async def test_profile_makes_unresolved_diagnosis_id_explicit():
    billing_mock()
    respx.get(f"{BASE}/rest/api/pet/740").mock(return_value=httpx.Response(
        200, json={"data": {"pet": {"id": 740, "alias": "Муся"}}}
    ))
    respx.get(f"{BASE}/rest/api/MedicalCards").mock(return_value=httpx.Response(
        200, json={"data": {"totalCount": 1, "medicalCards": [{"id": 1, "diagnos": "999"}]}}
    ))
    respx.get(f"{BASE}/rest/api/MedicalCards/AllDiagnoses").mock(
        return_value=httpx.Response(200, json={"data": {"diagnoses": []}})
    )
    respx.get(f"{BASE}/rest/api/MedicalCards/Vaccinations").mock(
        return_value=httpx.Response(200, json={"data": {"medicalcards": []}})
    )
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY)
    with headers, runtime:
        payload = (await mcp.call_tool("get_pet_profile", {"pet_id": 740})).structured_content
    assert payload["unresolved_diagnosis_ids"] == ["999"]
    assert payload["last_medical_cards"][0]["unresolved_diagnosis_ids"] == ["999"]


@pytest.mark.asyncio
@respx.mock
async def test_profile_does_not_treat_absent_diagnosis_as_unresolved():
    billing_mock()
    respx.get(f"{BASE}/rest/api/pet/748").mock(return_value=httpx.Response(
        200, json={"data": {"pet": {"id": 748, "alias": "Тимоша"}}}
    ))
    respx.get(f"{BASE}/rest/api/MedicalCards").mock(return_value=httpx.Response(
        200, json={"data": {"totalCount": 5, "medicalCards": [
            {"id": 1, "diagnos": 0},
            {"id": 2, "diagnos": "0"},
            {"id": 3, "diagnos": ""},
            {"id": 4},
            {"id": 5, "diagnos": "999"},
        ]}}
    ))
    respx.get(f"{BASE}/rest/api/MedicalCards/AllDiagnoses").mock(
        return_value=httpx.Response(200, json={"data": {"diagnoses": []}})
    )
    respx.get(f"{BASE}/rest/api/MedicalCards/Vaccinations").mock(
        return_value=httpx.Response(200, json={"data": {"medicalcards": []}})
    )
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY)
    with headers, runtime:
        payload = (await mcp.call_tool("get_pet_profile", {"pet_id": 748})).structured_content

    assert payload["unresolved_diagnosis_ids"] == ["999"]
    assert [card["unresolved_diagnosis_ids"] for card in payload["last_medical_cards"]] == [
        [], [], [], [], ["999"],
    ]


@pytest.mark.asyncio
@respx.mock
async def test_profile_empty_pet_is_explicit_not_found_without_fanout():
    billing_mock()
    respx.get(f"{BASE}/rest/api/pet/999").mock(return_value=httpx.Response(200, json={"data": {"pet": []}}))
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY)
    with headers, runtime:
        with pytest.raises(ToolError, match="Pet 999 not found"):
            await mcp.call_tool("get_pet_profile", {"pet_id": 999})


@pytest.mark.asyncio
@respx.mock
async def test_find_pets_by_alias_uses_embedded_context_without_owner_n_plus_one():
    billing_mock()
    respx.get(f"{BASE}/rest/api/pet").mock(return_value=httpx.Response(
        200, json={"data": {"totalCount": 2, "pet": [{
            "id": 740, "alias": "Муся", "owner_id": 662, "type_id": 1,
            "breed_id": 1, "birthday": "2012-06-15", "status": "alive",
            "owner": {
                "id": 662, "last_name": "Иванова", "first_name": "Анна",
                "middle_name": "Сергеевна", "cell_phone": "+79990000000",
                "passport_series": "1234 567890",
            },
            "type": {"id": 1, "title": "Кошки"},
            "breed": {"id": 1, "title": "Беспородная"},
        }]}}
    ))
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY)
    with headers, runtime:
        payload = (await mcp.call_tool("find_pets_by_alias", {"alias": "Муся"})).structured_content
    assert payload["data"]["totalCount"] == 2
    assert payload["has_more"] is True
    assert payload["data"]["pets"] == [{
        "id": 740, "alias": "Муся", "client_id": 662, "type_id": 1,
        "breed_id": 1, "birthday": "2012-06-15", "status": "alive",
        "type": "Кошки", "breed": "Беспородная",
        "owner": {"name": "Иванова Анна Сергеевна", "phone": "+79990000000"},
    }]
    assert all("/rest/api/client/" not in str(call.request.url) for call in respx.calls)


@pytest.mark.asyncio
@respx.mock
async def test_find_pets_by_alias_fetches_owner_only_when_embedded_owner_is_missing():
    billing_mock()
    respx.get(f"{BASE}/rest/api/pet").mock(return_value=httpx.Response(
        200, json={"data": {"totalCount": 1, "pet": [{
            "id": 740, "alias": "Муся", "owner_id": 662, "type_id": 1,
            "breed_id": 1, "birthday": "2012-06-15", "status": "alive",
            "type": {"id": 1, "title": "Кошки"},
            "breed": {"id": 1, "title": "Беспородная"},
        }]}}
    ))
    owner_route = respx.get(f"{BASE}/rest/api/client/662").mock(return_value=httpx.Response(
        200, json={"data": {"client": {
            "id": 662, "last_name": "Иванова", "first_name": "Анна",
            "cell_phone": "+79990000000",
        }}}
    ))
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY)
    with headers, runtime:
        payload = (await mcp.call_tool("find_pets_by_alias", {"alias": "Муся"})).structured_content

    assert owner_route.call_count == 1
    assert payload["data"]["pets"][0]["owner"] == {"name": "Иванова Анна", "phone": "+79990000000"}


@pytest.mark.asyncio
async def test_find_pets_by_alias_uses_global_depersonalization_wrapper(monkeypatch):
    import tools.pet as pet_module

    async def fake_crud_list(*args, **kwargs):
        return {"success": True, "data": {"pet": [{
            "id": 740, "alias": "Муся", "owner_id": 662, "type_id": 1,
            "breed_id": 1, "birthday": "2012-06-15", "status": "alive",
            "owner": {"id": 662, "last_name": "Иванова", "first_name": "Анна", "cell_phone": "+79990000000"},
            "type": {"id": 1, "title": "Кошки"},
            "breed": {"id": 1, "title": "Беспородная"},
        }], "totalCount": 1}}

    async def fake_get(self, path, **kwargs):
        raise AssertionError(f"unexpected owner fallback request: {path}")

    monkeypatch.setattr(pet_module, "crud_list", fake_crud_list)
    monkeypatch.setattr(pet_module.VetmanagerClient, "get", fake_get)
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY, is_depersonalized=True)
    with headers, runtime:
        payload = (await mcp.call_tool("find_pets_by_alias", {"alias": "Муся"})).structured_content

    candidate = payload["data"]["pets"][0]
    assert candidate["client_id"] == 662
    assert candidate["type"] == "Кошки"
    assert candidate["breed"] == "Беспородная"
    assert candidate["owner"] == {"name": "[client:662:name]", "phone": "[client:662:phone]"}
    assert "passport_series" not in candidate["owner"]


def _alias_page(pets, *, total=None):
    billing_mock()
    return respx.get(f"{BASE}/rest/api/pet").mock(return_value=httpx.Response(
        200, json={"data": {"pet": pets, "totalCount": len(pets) if total is None else total}}
    ))


def _alias_client(owner_id):
    return {"id": owner_id, "first_name": f"Synthetic {owner_id}", "cell_phone": f"5550000{owner_id}"}


def _alias_pet(pet_id, owner_id, **extra):
    return {"id": pet_id, "alias": "Alias synthetic", "owner_id": owner_id, **extra}


def _projected_owner_spy(monkeypatch):
    from tools import pet as module

    spy = Mock(wraps=module._owner_summary)
    monkeypatch.setattr(module, "_owner_summary", spy)
    return spy


async def _call_alias(*, depersonalized=False):
    headers, runtime = patch_runtime_credentials(DOMAIN, API_KEY, is_depersonalized=depersonalized)
    with headers, runtime:
        return (await mcp.call_tool("find_pets_by_alias", {
            "alias": "Alias synthetic", "limit": 2, "offset": 4, "mask_contacts": True,
        })).structured_content


@pytest.mark.asyncio
@pytest.mark.parametrize("form", ["embedded", "object", "single"])
@pytest.mark.parametrize("ref_type", [int, str])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("conflict", [False, True])
@respx.mock
async def test_alias_page_checks_owner_identity(monkeypatch, form, ref_type, reverse, conflict):
    owner_ids = [7, 8] if not reverse else [8, 7]
    pets = [_alias_pet(100 + owner_id, ref_type(owner_id)) for owner_id in owner_ids]
    routes = []
    for row, owner_id in zip(pets, owner_ids, strict=True):
        supplied = 15 - owner_id if conflict else owner_id
        client = _alias_client(str(supplied) if ref_type is int else supplied)
        if form == "embedded":
            row["owner"] = client
        else:
            record = [client] if form == "single" else client
            routes.append(respx.get(f"{BASE}/rest/api/client/{owner_id}").mock(return_value=httpx.Response(
                200, json={"success": True, "data": {"client": record}},
            )))
    if form == "embedded" and conflict:
        pets[:0] = [_alias_pet(110, 10, owner=_alias_client(10)), _alias_pet(109, 9)]
        forbidden_get = respx.get(f"{BASE}/rest/api/client/9").mock(return_value=httpx.Response(
            200, json={"data": {"client": _alias_client(9)}},
        ))
    route = _alias_page(pets, total=9)
    project = _projected_owner_spy(monkeypatch)
    if conflict:
        with pytest.raises(ToolError, match="Verify the owner manually") as error:
            await _call_alias()
        assert all(value not in str(error.value) for value in ("Synthetic", "5550000", "totalCount", "has_more"))
        project.assert_not_called()
        if form == "embedded":
            assert forbidden_get.call_count == 0
    else:
        body = await _call_alias()
        assert body == {
            "success": True, "limit": 2, "offset": 4, "has_more": True,
            "data": {"totalCount": 9, "pets": [
                {"id": 100 + owner_id, "alias": "Alias synthetic", "client_id": ref_type(owner_id),
                 "type_id": None, "breed_id": None, "birthday": None, "status": None,
                 "type": None, "breed": None,
                 "owner": {"name": f"Synthetic {owner_id}", "phone": "[redacted-phone]"}}
                for owner_id in owner_ids
            ]},
        }
        assert all(type(row["client_id"]) is ref_type for row in body["data"]["pets"])
    assert all(get.call_count == 1 for get in routes)
    assert sum(
        call.request.url.path.startswith("/rest/api/client/") for call in respx.calls
    ) == len(routes)
    query = route.calls.last.request.url.params
    assert query["limit"] == "2" and query["offset"] == "4"
    assert json.loads(query["filter"]) == [{"property": "alias", "operator": "LIKE", "value": "Alias synthetic"}]


@pytest.mark.asyncio
@pytest.mark.parametrize("late_owner", [7, 8])
@respx.mock
async def test_alias_addressed_conflict_precedes_every_projection(monkeypatch, late_owner):
    _alias_page([_alias_pet(101, 9, owner=_alias_client(9)), _alias_pet(107, 7), _alias_pet(108, 8)])
    completed = []
    fast_done = asyncio.Event()
    project = _projected_owner_spy(monkeypatch)

    async def client_response(request):
        owner_id = int(request.url.path.rsplit("/", 1)[-1])
        if owner_id == late_owner:
            await asyncio.wait_for(fast_done.wait(), timeout=2)
            await asyncio.sleep(0)
        completed.append(owner_id)
        fast_done.set()
        return httpx.Response(200, json={"data": {"client": _alias_client(15 - owner_id if owner_id == 8 else 7)}})

    respx.get(url__regex=rf"{BASE}/rest/api/client/[78]$").mock(side_effect=client_response)
    with pytest.raises(ToolError, match="Verify the owner manually"):
        await _call_alias()
    assert completed == [15 - late_owner, late_owner]
    project.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", [None, "031307", "+31307", " 31307", "３１３０７", "31_307", .5, True, 0, [], {}])
@respx.mock
async def test_alias_uses_only_eligible_external_links(invalid):
    valid_id = 31307
    _alias_page([
        _alias_pet(101, invalid, owner=_alias_client(valid_id)), _alias_pet(102, invalid),
        _alias_pet(103, valid_id), _alias_pet(104, str(valid_id), owner=None),
        {"id": 105, "alias": "Alias synthetic", "client_id": valid_id, "owner": _alias_client(valid_id)},
    ])
    route = respx.get(f"{BASE}/rest/api/client/{valid_id}").mock(return_value=httpx.Response(
        200, json={"data": {"client": _alias_client(valid_id)}},
    ))
    rows = (await _call_alias())["data"]["pets"]
    assert rows[0]["client_id"] == rows[1]["client_id"] == invalid
    assert rows[2]["client_id"] == valid_id and rows[3]["client_id"] == str(valid_id)
    assert rows[4]["client_id"] is None
    assert [row["owner"]["name"] for row in rows] == [None, None, f"Synthetic {valid_id}", f"Synthetic {valid_id}", None]
    assert [row["owner"]["phone"] for row in rows] == [None, None, "[redacted-phone]", "[redacted-phone]", None]
    assert route.call_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("owner", [{}, {"first_name": "Synthetic unverified"}, _alias_client("07"), [7], "7"])
@respx.mock
async def test_alias_incomplete_embedded_owner_is_not_replaced(owner):
    _alias_page([_alias_pet(107, 7, owner=owner)])
    assert (await _call_alias())["data"]["pets"][0]["owner"] == {"name": None, "phone": None}
    assert all(not call.request.url.path.startswith("/rest/api/client/") for call in respx.calls)


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [pytest.param(b"", id="empty-body"), None, {}, [], {"data": {"client": []}},
    {"data": {"client": {}}}, {"data": {"client": {"first_name": "Synthetic unverified"}}},
    {"data": {"client": [_alias_client("07")]}}, {"client": _alias_client(7)}, {"data": [_alias_client(7)]}])
@respx.mock
async def test_alias_incomplete_addressed_owner_is_left_blank(payload):
    _alias_page([_alias_pet(107, 7)])
    content = payload if isinstance(payload, bytes) else json.dumps(payload)
    route = respx.get(f"{BASE}/rest/api/client/7").mock(return_value=httpx.Response(200, content=content))
    assert (await _call_alias(depersonalized=True))["data"]["pets"][0]["owner"] == {"name": None, "phone": None}
    assert route.call_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("ids", [(7, 8), (8, 7), (8, 8), (7, 7)])
@respx.mock
async def test_alias_rejects_multiple_addressed_clients_before_projection(monkeypatch, ids):
    _alias_page([_alias_pet(109, 9, owner=_alias_client(9)), _alias_pet(107, 7)])
    respx.get(f"{BASE}/rest/api/client/7").mock(return_value=httpx.Response(
        200, json={"data": {"client": [_alias_client(owner_id) for owner_id in ids]}},
    ))
    project = _projected_owner_spy(monkeypatch)
    with pytest.raises(ToolError, match="Verify the owner manually"):
        await _call_alias()
    project.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("success", [False, None, 0, 1, "true", [], {}])
@respx.mock
async def test_alias_rejects_addressed_source_refusal_before_reading_data(monkeypatch, success):
    _alias_page([_alias_pet(109, 9, owner=_alias_client(9)), _alias_pet(107, 7)])
    respx.get(f"{BASE}/rest/api/client/7").mock(return_value=httpx.Response(200, json={
        "success": success, "message": "Synthetic upstream detail",
        "data": {"client": [_alias_client(7), _alias_client(8)]},
    }))
    project = _projected_owner_spy(monkeypatch)
    with pytest.raises(ToolError, match="owner source") as error:
        await _call_alias(depersonalized=True)
    assert "Synthetic upstream detail" not in str(error.value)
    project.assert_not_called()


@pytest.mark.asyncio
@respx.mock
async def test_alias_keeps_empty_page():
    _alias_page([])
    assert await _call_alias() == {"success": True, "limit": 2, "offset": 4, "has_more": False,
                                  "data": {"pets": [], "totalCount": 0}}
