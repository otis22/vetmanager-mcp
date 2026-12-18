"""Live check for stage 225: the diagnosis field is written as a reference.

The contract was established by probing devtr6 on 2026-09-01 (card 818):
`diagnos` holds a JSON array string of `{"id", "type"}`; a value that decodes
to a bare integer answers HTTP 500 and is not saved; free text answers 201 and
is stored verbatim. This test drives the same path through the tool.

The live checks use only cards explicitly marked by the stage 225 fixture.
The creation check takes its context from a verified synthetic fixture.

Run against the dedicated test contour:

    docker compose --profile test run --rm -T test pytest -m real_api \\
        tests/test_stage225_live_diagnosis_contract.py
"""

import json
import os
import re

import pytest
from fastmcp.exceptions import ToolError

from filters import build_list_query_params, eq, like
from server import mcp
from tests.runtime_factories import (
    make_client_with_resolved_runtime,
    patch_runtime_credentials,
)

TEST_DOMAIN = os.environ.get("TEST_DOMAIN", "")
TEST_API_KEY = os.environ.get("TEST_API_KEY", "")

skip_if_no_creds = pytest.mark.skipif(
    not TEST_DOMAIN or not TEST_API_KEY,
    reason="TEST_DOMAIN and TEST_API_KEY not set — skipping real API tests",
)

_MC_ENDPOINT = "/rest/api/MedicalCards"
_DIAGNOSES_ENDPOINT = "/rest/api/MedicalCards/AllDiagnoses"
MARKER = "MCP live check stage 225"
_RECOMMENDATION = "MCP synthetic recommendation stage 225"
_CARD_CONTEXT = ("patient_id", "doctor_id", "clinic_id")


def _client():
    return make_client_with_resolved_runtime(TEST_DOMAIN, TEST_API_KEY)


async def _read(card_id: int) -> dict:
    response = await _client().get(f"{_MC_ENDPOINT}/{card_id}")
    record = response.get("data", {}).get("medicalCards")
    if isinstance(record, list):
        record = record[0] if record else None
    if not isinstance(record, dict):
        pytest.skip("Medical-card read returned no record.")
    return record


async def _some_diagnosis_ids(count: int) -> list[int]:
    response = await _client().get(_DIAGNOSES_ENDPOINT, params={"limit": count, "offset": 0})
    rows = response.get("data", {}).get("diagnoses") or []
    ids = [int(row["id"]) for row in rows if isinstance(row, dict) and row.get("id")]
    if len(ids) < count:
        pytest.skip("Diagnosis catalogue on this contour is too small for the check.")
    return ids[:count]


async def _admission_result_id() -> int:
    manuals = await _client().get("/rest/api/ComboManualName", params={"limit": 100, "offset": 0})
    names = manuals.get("data", {}).get("comboManualName") or []
    manual = next((row for row in names if row.get("name") == "admission_result"), None)
    if not manual:
        pytest.skip("Admission-result manual is unavailable on this test contour.")
    items_response = await _client().get("/rest/api/ComboManualItem", params={"limit": 100, "offset": 0})
    items = items_response.get("data", {}).get("comboManualItem") or []
    item = next((row for row in items if str(row.get("combo_manual_id")) == str(manual["id"])
                 and str(row.get("is_active")) in {"1", "True"}), None)
    if not item:
        pytest.skip("No active admission result on this test contour.")
    return int(item["id"])


def _positive_id(value) -> int | None:
    text = str(value)
    if not text.isascii() or not text.isdecimal():
        return None
    number = int(text)
    return number if number > 0 else None


async def _fixture_patients(get):
    """Yield only live pets whose synthetic stage 520 owners are confirmed."""
    if TEST_DOMAIN != "devtr6":
        pytest.fail("The medical-card fixtures can only be used on devtr6.")
    params = build_list_query_params(
        limit=20, offset=0, sort=[{"property": "id", "direction": "DESC"}],
        filters=[like("alias", "MCP520-%")],
    )
    listing = await get("/rest/api/pet", params=params)
    for candidate in listing.get("data", {}).get("pet") or []:
        if not isinstance(candidate, dict):
            continue
        patient_id = _positive_id(candidate.get("id"))
        alias = candidate.get("alias")
        if (
            patient_id is None
            or not isinstance(alias, str)
            or not re.fullmatch(r"MCP520-[0-9A-F]{8}", alias)
        ):
            continue
        pet = (await get(f"/rest/api/pet/{patient_id}")).get("data", {}).get("pet")
        if (
            not isinstance(pet, dict)
            or _positive_id(pet.get("id")) != patient_id
            or pet.get("alias") != alias
            or pet.get("status") != "alive"
        ):
            continue
        owner_id = _positive_id(pet.get("owner_id"))
        if owner_id is None:
            continue
        owner = (await get(f"/rest/api/client/{owner_id}")).get("data", {}).get("client")
        if (
            isinstance(owner, dict)
            and _positive_id(owner.get("id")) == owner_id
            and owner.get("first_name") == "Synthetic"
            and owner.get("last_name") == alias
            and owner.get("status") == "ACTIVE"
        ):
            yield patient_id


def _matches_card(record, card_id: int, patient_id: int, *, marked: bool) -> bool:
    return (
        isinstance(record, dict)
        and _positive_id(record.get("id")) == card_id
        and _positive_id(record.get("patient_id")) == patient_id
        and all(_positive_id(record.get(field)) for field in _CARD_CONTEXT)
        and (not marked or record.get("description") == MARKER)
    )


async def _select_fixture_card(get, *, marked: bool, require_recommendation: bool = False) -> dict:
    async for patient_id in _fixture_patients(get):
        filters = [eq("patient_id", str(patient_id))]
        if marked:
            filters.append(eq("description", MARKER))
        params = build_list_query_params(
            limit=20, offset=0, sort=[{"property": "id", "direction": "DESC"}],
            filters=filters,
        )
        listing = await get(_MC_ENDPOINT, params=params)
        for candidate in listing.get("data", {}).get("medicalCards") or []:
            if not isinstance(candidate, dict):
                continue
            card_id = _positive_id(candidate.get("id"))
            if card_id is None or _positive_id(candidate.get("patient_id")) != patient_id:
                continue
            if marked and candidate.get("description") != MARKER:
                continue
            response = await get(f"{_MC_ENDPOINT}/{card_id}")
            stored = response.get("data", {}).get("medicalCards")
            if isinstance(stored, list):
                stored = stored[0] if stored else None
            if not _matches_card(stored, card_id, patient_id, marked=marked):
                continue
            if require_recommendation and not isinstance(stored.get("recomendation"), str):
                continue
            return stored
    if marked:
        pytest.fail("No verified stage 225 card for a synthetic patient. Run the stage 225 creation test first.")
    pytest.fail("No verified synthetic patient with a readable medical-card context.")


async def select_marked_card(get, *, require_recommendation: bool = False) -> dict:
    """Select an existing, directly verified stage 225 card for an update."""
    return await _select_fixture_card(get, marked=True, require_recommendation=require_recommendation)


@skip_if_no_creds
@pytest.mark.real_api
@pytest.mark.asyncio
async def test_real_diagnosis_ids_are_stored_as_a_reference_array() -> None:
    context = await _select_fixture_card(_client().get, marked=False)
    patient_id = int(context["patient_id"])
    ids = await _some_diagnosis_ids(2)
    meet_result_id = await _admission_result_id()

    headers_patch, runtime_patch = patch_runtime_credentials(TEST_DOMAIN, TEST_API_KEY)
    with headers_patch, runtime_patch:
        created = await mcp.call_tool("create_medical_card", {
            "patient_id": patient_id,
            "doctor_id": int(context["doctor_id"]),
            "clinic_id": int(context["clinic_id"]),
            "meet_result_id": meet_result_id,
            "date_create": "2026-09-01 12:00:00",
            "description": MARKER,
            "recomendation": _RECOMMENDATION,
            "diagnosis_ids": ids[:1],
        })

    rows = created.structured_content["data"]["medicalCards"]
    card_id = int(rows[0]["id"] if isinstance(rows, list) else rows["id"])
    assert card_id != int(context["id"])
    stored = await _read(card_id)
    assert _matches_card(stored, card_id, patient_id, marked=True)
    assert stored["recomendation"] == _RECOMMENDATION
    assert json.loads(stored["diagnos"]) == [{"id": ids[0], "type": 1}]

    with headers_patch, runtime_patch:
        await mcp.call_tool("update_medical_card", {
            "card_id": card_id, "diagnosis_ids": ids, "diagnosis_type": 2,
        })
    stored = await _read(card_id)
    assert _matches_card(stored, card_id, patient_id, marked=True)
    assert json.loads(stored["diagnos"]) == [{"id": ids[0], "type": 2}, {"id": ids[1], "type": 2}]

    with headers_patch, runtime_patch:
        await mcp.call_tool("update_medical_card", {
            "card_id": card_id, "diagnosis_text": "уточняется",
        })
    stored = await _read(card_id)
    assert stored["diagnos_text"] == "уточняется"
    assert json.loads(stored["diagnos"]) == [{"id": ids[0], "type": 2}, {"id": ids[1], "type": 2}]


@skip_if_no_creds
@pytest.mark.real_api
@pytest.mark.asyncio
async def test_real_upstream_still_refuses_a_bare_number_in_diagnos() -> None:
    """The defect reported to Vetmanager is still there.

    When it is fixed, this test fails and the local guard can be reconsidered
    instead of being carried forever.
    """
    context = await select_marked_card(_client().get)
    ids = await _some_diagnosis_ids(1)
    payload = {field: context[field] for field in ("patient_id", "doctor_id", "clinic_id")}
    payload["diagnos"] = str(ids[0])

    from exceptions import VetmanagerError

    with pytest.raises(VetmanagerError) as raised:
        await _client().put(f"{_MC_ENDPOINT}/{int(context['id'])}", json=payload)
    assert raised.value.status_code == 500


@skip_if_no_creds
@pytest.mark.real_api
@pytest.mark.asyncio
async def test_real_tool_refuses_the_bad_shapes_before_reaching_upstream() -> None:
    context = await select_marked_card(_client().get)
    headers_patch, runtime_patch = patch_runtime_credentials(TEST_DOMAIN, TEST_API_KEY)
    with headers_patch, runtime_patch:
        for args in (
            {"diagnosis_ids": [], "diagnosis_type": 1},
            {"diagnosis_ids": [1], "diagnosis_type": 9},
            {"diagnosis": "гастрит"},
        ):
            with pytest.raises(ToolError):
                await mcp.call_tool("update_medical_card", {
                    "card_id": int(context["id"]), **args,
                })
        with pytest.raises(ToolError):
            await mcp.call_tool("create_medical_card", {
                "patient_id": int(context["patient_id"]),
                "doctor_id": int(context["doctor_id"]),
                "clinic_id": int(context["clinic_id"]),
                "date_create": "2026-09-01 12:00:00",
                "diagnosis_text": "не сохранится при создании",
            })
