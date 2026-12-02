"""Diagnosis resolution and vaccination completeness in a discharge."""

import asyncio
from datetime import date
import json
from types import SimpleNamespace

from fastmcp.exceptions import ToolError
import pytest

from exceptions import VetmanagerError
from server import mcp
from tests.runtime_factories import patch_runtime_credentials
from token_scopes import SCOPE_ADMISSIONS_READ, SCOPE_PETS_READ
from tools.discharge_history import _add_vaccinations, fetch_history

_START, _END = date(2026, 1, 10), date(2026, 1, 20)
_ARGS = {"pet_id": 7, "date_from": _START.isoformat(), "date_to": _END.isoformat()}


def _card(card_id, *references, **fields):
    return {"id": card_id, "patient_id": 7, "date_create": "2026-01-11",
            "diagnos": json.dumps([{"id": reference, "type": 1} for reference in references]), **fields}


def _install_history(monkeypatch, cards, catalog, *, vaccinations=()):
    calls = []

    async def get(path, params=None, *, retry=True):
        calls.append(path)
        if path.startswith("/rest/api/Diagnoses/"):
            return await catalog(int(path.rsplit("/", 1)[1]), retry=retry)
        if path == "/rest/api/pet/7":
            return {"data": {"pet": {"id": 7}}}
        key = {"/rest/api/admission": "admission", "/rest/api/MedicalCards": "medicalCards",
               "/rest/api/MedicalCards/Vaccinations": "medicalcards", "/rest/api/hospital": "hospital"}[path]
        rows = {"medicalCards": cards, "medicalcards": list(vaccinations)}.get(key, [])
        return {"data": {key: rows, "totalCount": len(rows)}}

    monkeypatch.setattr("tools.discharge_history.VetmanagerClient", lambda: SimpleNamespace(get=get))
    return calls


def _catalog_row(identifier, title):
    return {"data": {"diagnoses": {"id": identifier, "title": title}}}


@pytest.mark.asyncio
async def test_catalog_is_used_only_for_missing_unique_references(monkeypatch):
    existing = {"id": 8, "title": "Already identified"}
    blanks = [{"id": 3, "title": "", "status": "active"},
              {"id": "3", "status": "inherited"}]
    cards = [_card(1, 8, 3, diagnoses=[existing, None, *blanks, "invalid"]), _card(2, 3, 9, 10, 11),
             _card(3, 12, date_create="2025-01-01"), _card(4, 13, patient_id=999)]

    async def catalog(identifier, *, retry):
        assert not retry
        if identifier == 10:
            raise VetmanagerError("Not found", status_code=404)
        if identifier == 11:
            return _catalog_row(identifier, "   ")
        return _catalog_row(identifier if identifier == 3 else 99, "Catalog diagnosis")

    calls = _install_history(monkeypatch, cards, catalog)
    result = await fetch_history(**_ARGS, finance_allowed=False)
    assert [path for path in calls if "/Diagnoses/" in path] == [
        f"/rest/api/Diagnoses/{identifier}" for identifier in (3, 9, 10, 11)
    ]
    first, second = result["medical_cards"]["records"]
    assert first["diagnoses"] == [existing, *({**entry, "title": "Catalog diagnosis"} for entry in blanks)]
    assert first["diagnos"] == cards[0]["diagnos"]
    assert second["diagnoses"] == [{"id": 3, "title": "Catalog diagnosis"}, *(
        {"id": identifier, "title": None} for identifier in (9, 10, 11)
    )]
    assert "medical_cards:1:diagnosis_title_unresolved" not in result["medical_cards"]["gaps"]
    assert "medical_cards:2:diagnosis_title_unresolved" in result["medical_cards"]["gaps"]


@pytest.mark.asyncio
@pytest.mark.parametrize("raw", ["not JSON", '[{"id":0},{"type":1}]'])
async def test_malformed_references_preserve_raw_fields_and_gap_without_lookup(monkeypatch, raw):
    unrelated = {"id": 8, "title": "A different diagnosis"}
    cards = [_card(1, diagnos=raw, diagnos_text="Existing clinical text", diagnoses=[unrelated])]

    async def catalog(*args, **kwargs):
        pytest.fail("malformed references must not reach the catalog")

    calls = _install_history(monkeypatch, cards, catalog)
    result = await fetch_history(**_ARGS, finance_allowed=False)
    card = result["medical_cards"]["records"][0]
    assert card["diagnos"] == raw and card["diagnos_text"] == "Existing clinical text"
    assert card["diagnoses"] == [unrelated]
    assert "medical_cards:1:diagnosis_title_unresolved" in result["medical_cards"]["gaps"]
    assert not any("/Diagnoses/" in path for path in calls)


@pytest.mark.asyncio
async def test_catalog_budget_counts_failed_calls(monkeypatch):
    async def catalog(identifier, *, retry):
        assert not retry
        raise VetmanagerError("Not found", status_code=404)

    calls = _install_history(monkeypatch, [_card(1, *range(1, 12))], catalog)
    result = await fetch_history(**_ARGS, finance_allowed=False)
    assert [path for path in calls if "/Diagnoses/" in path] == [
        f"/rest/api/Diagnoses/{identifier}" for identifier in range(1, 11)
    ]
    assert result["medical_cards"]["records"][0]["diagnoses"][-1] == {"id": 11, "title": None}
    assert "/rest/api/MedicalCards/Vaccinations" in calls


@pytest.mark.asyncio
async def test_catalog_has_one_deadline_and_cancels_the_active_lookup(monkeypatch):
    deadlines = []
    cancelled = asyncio.Event()
    timeout_at = asyncio.timeout_at

    def record_timeout(deadline):
        deadlines.append(deadline)
        return timeout_at(deadline)

    async def catalog(identifier, *, retry):
        assert not retry
        if identifier == 1:
            await asyncio.sleep(0.01)
            return _catalog_row(identifier, "First diagnosis")
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    monkeypatch.setattr("tools.discharge_history._DIAGNOSIS_LOOKUP_SECONDS", 0.2, raising=False)
    monkeypatch.setattr("tools.discharge_history.asyncio", SimpleNamespace(
        get_running_loop=asyncio.get_running_loop, timeout_at=record_timeout,
    ), raising=False)
    calls = _install_history(monkeypatch, [_card(1, 1, 2, 3)], catalog)
    result = await asyncio.wait_for(fetch_history(**_ARGS, finance_allowed=False), 1.0)
    assert [path for path in calls if "/Diagnoses/" in path] == [
        "/rest/api/Diagnoses/1", "/rest/api/Diagnoses/2"
    ]
    assert len(deadlines) == 2 and deadlines[0] == deadlines[1]
    assert cancelled.is_set()
    assert result["medical_cards"]["records"][0]["diagnoses"] == [
        {"id": 1, "title": "First diagnosis"}, {"id": 2, "title": None}, {"id": 3, "title": None},
    ]
    assert "/rest/api/MedicalCards/Vaccinations" in calls


@pytest.mark.asyncio
async def test_registered_tool_requires_medical_card_scope_before_reading_catalog(monkeypatch):
    async def catalog(*args, **kwargs):
        pytest.fail("scope-denied caller must not reach the catalog")

    calls = _install_history(monkeypatch, [_card(1, 3)], catalog)
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock", scopes=(
        SCOPE_ADMISSIONS_READ, SCOPE_PETS_READ,
    ))
    with headers, runtime, pytest.raises(ToolError, match="medical_cards.read"):
        await mcp.call_tool("get_pet_discharge_history", _ARGS)
    assert calls == []


@pytest.mark.asyncio
async def test_registered_tool_sanitizes_both_title_sources(monkeypatch):
    private_title = "owner@example.com"

    async def catalog(identifier, *, retry):
        return _catalog_row(identifier, private_title)

    _install_history(monkeypatch, [_card(1, 3, 4, diagnoses=[{"id": 3, "title": private_title}])], catalog)
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock", is_depersonalized=True)
    with headers, runtime:
        result = (await mcp.call_tool("get_pet_discharge_history", _ARGS)).structured_content
    titles = {item["id"]: item["title"] for item in result["medical_cards"]["records"][0]["diagnoses"]}
    assert titles[3] == titles[4] and titles[3] and private_title not in titles[3]


async def _vaccinations(rows):
    async def get(path, *, params):
        assert path == "/rest/api/MedicalCards/Vaccinations"
        assert params == {"pet_id": 7, "limit": 100}
        return {"data": {"medicalcards": rows, "totalCount": len(rows)}}

    result = {}
    await _add_vaccinations(SimpleNamespace(get=get), result, 7, _START, _END, {"10"})
    return result["vaccinations"]


def _vaccination(identifier, **fields):
    return {"id": identifier, "medcard_id": 10, "pet_id": 7, "date": "2026-01-16", **fields}


@pytest.mark.asyncio
async def test_only_dated_owned_unique_vaccinations_are_counted():
    section = await _vaccinations([
        _vaccination(1, date="2026-01-10"), _vaccination(2, date="2026-01-20 23:59:59"),
        _vaccination(3, date="2026-01-21"), _vaccination(4, date="2026-01-12 25:00:00"),
        _vaccination(5, pet_id=9), _vaccination(6, medcard_id=99),
        _vaccination(7), _vaccination("00000000000000000000007"), _vaccination(None), _vaccination(0),
        _vaccination(True),
    ])
    assert [row["id"] for row in section["records"]] == [1, 2]
    assert section["count"] == 2 and section["complete"] is False
    assert "vaccinations:patient_link_unverified" in section["gaps"]
    assert "vaccinations:unknown_date_boundary" in section["gaps"]
    assert "vaccinations:duplicate_or_missing_id" in section["gaps"]


@pytest.mark.asyncio
@pytest.mark.parametrize("reverse", [False, True])
async def test_conflicting_duplicates_are_excluded_before_ownership_and_date(reverse):
    rows = [_vaccination(1), _vaccination(1, pet_id=9), _vaccination(2),
            _vaccination(2, date="2026-01-21")]
    section = await _vaccinations(list(reversed(rows)) if reverse else rows)
    assert section["records"] == [] and section["count"] == 0
    assert section["complete"] is False
    assert "vaccinations:duplicate_or_missing_id" in section["gaps"]


@pytest.mark.asyncio
async def test_duplicate_after_projection_limit_invalidates_earlier_row():
    section = await _vaccinations([_vaccination(identifier) for identifier in range(1, 101)] + [_vaccination(1)])
    assert [row["id"] for row in section["records"]] == list(range(2, 101))
    assert section["count"] == 99 and section["complete"] is False
    assert "vaccinations:upstream_limit_exceeded" in section["gaps"]
    assert "vaccinations:duplicate_or_missing_id" in section["gaps"]


@pytest.mark.asyncio
async def test_matching_total_does_not_make_zero_complete():
    section = await _vaccinations([_vaccination(1, date="2026-01-21")])
    assert section["count"] == 0 and section["complete"] is False
    assert section["gaps"] == ["vaccinations:unpageable_or_unknown_total"]


@pytest.mark.asyncio
async def test_catalog_accepts_large_ids_and_keeps_gap_for_unresolved_row_with_same_card_id(monkeypatch):
    large_id = 9223372036854775807
    cards = [_card(1, str(large_id)), _card("1", 3)]

    async def catalog(identifier, *, retry):
        if identifier == large_id:
            return _catalog_row(identifier, "Confirmed diagnosis")
        raise VetmanagerError("Not found", status_code=404)

    calls = _install_history(monkeypatch, cards, catalog)
    result = await fetch_history(**_ARGS, finance_allowed=False)
    section = result["medical_cards"]
    assert f"/rest/api/Diagnoses/{large_id}" in calls
    assert section["records"][0]["diagnoses"] == [{"id": large_id, "title": "Confirmed diagnosis"}]
    assert section["records"][1]["diagnoses"] == [{"id": 3, "title": None}]
    assert "medical_cards:1:diagnosis_title_unresolved" in section["gaps"]


@pytest.mark.asyncio
async def test_catalog_connection_failure_preserves_other_sections(monkeypatch):
    async def catalog(identifier, *, retry):
        raise ConnectionResetError("synthetic connection failure")

    _install_history(monkeypatch, [_card(10, 3)], catalog, vaccinations=[_vaccination(1)])
    result = await fetch_history(**_ARGS, finance_allowed=False)
    assert result["medical_cards"]["records"][0]["diagnoses"] == [{"id": 3, "title": None}]
    assert "medical_cards:10:diagnosis_title_unresolved" in result["medical_cards"]["gaps"]
    assert result["vaccinations"]["count"] == 1
    assert "invoices" in result


@pytest.mark.asyncio
async def test_null_ownership_link_cannot_be_substituted_by_the_other_link():
    section = await _vaccinations([_vaccination(1, pet_id=None), _vaccination(2, medcard_id=None)])
    assert section["count"] == 0
    assert "vaccinations:patient_link_unverified" in section["gaps"]


@pytest.mark.asyncio
async def test_fetch_history_uses_only_owned_cards_for_vaccination_links(monkeypatch):
    async def catalog(*args, **kwargs):
        pytest.fail("cards without diagnoses must not reach the catalog")

    rows = [dict(id=9223372036854775807, medcard_id=10, date="2026-01-16"),
            dict(id=2, medcard_id=99, date="2026-01-17")]
    _install_history(monkeypatch, [_card(10), _card(99, patient_id=999)], catalog, vaccinations=rows)
    result = await fetch_history(**_ARGS, finance_allowed=False)
    section = result["vaccinations"]
    assert [row["id"] for row in section["records"]] == [9223372036854775807]
    assert section["count"] == 1 and "vaccinations:patient_link_unverified" in section["gaps"]


@pytest.mark.asyncio
async def test_cancelling_discharge_propagates_through_catalog_lookup(monkeypatch):
    started = asyncio.Event()

    async def catalog(identifier, *, retry):
        started.set()
        await asyncio.Event().wait()

    calls = _install_history(monkeypatch, [_card(10, 3)], catalog)
    task = asyncio.create_task(fetch_history(**_ARGS, finance_allowed=False))
    try:
        await asyncio.wait_for(started.wait(), 1)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert "/rest/api/MedicalCards/Vaccinations" not in calls


@pytest.mark.asyncio
@pytest.mark.parametrize("foreign_id", [10, "010"])
@pytest.mark.parametrize("reverse", [False, True])
async def test_conflicting_card_ownership_cannot_confirm_vaccination(monkeypatch, foreign_id, reverse):
    async def catalog(*args, **kwargs):
        pytest.fail("cards without diagnoses must not reach the catalog")

    cards = [_card(10), _card(foreign_id, patient_id=999)]
    vaccination = {"id": 1, "medcard_id": 10, "date": "2026-01-16"}
    _install_history(monkeypatch, list(reversed(cards)) if reverse else cards,
                     catalog, vaccinations=[vaccination])
    result = await fetch_history(**_ARGS, finance_allowed=False)
    section = result["vaccinations"]
    assert section["records"] == [] and section["count"] == 0
    assert "vaccinations:patient_link_unverified" in section["gaps"]


@pytest.mark.asyncio
async def test_exact_vaccination_limit_includes_a_confirmed_pet_only_row():
    rows = [_vaccination(identifier) for identifier in range(1, 101)]
    rows[0].pop("medcard_id")
    section = await _vaccinations(rows)
    assert section["count"] == 100 and section["complete"] is False
    assert section["records"][0]["id"] == 1
    assert section["gaps"] == ["vaccinations:unpageable_or_unknown_total", "vaccinations:limit_reached"]
