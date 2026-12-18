"""Live guard for stage 247.5: the shape of a medical-card update response.

Vetmanager answers a successful update with `201`, returns only the fields that
were sent, and names the payload key differently than a read does. None of that
loses data, but our code carries a double lookup because of it, and the vendor
task 12353 asks for the contract to be aligned.

These assertions therefore describe what is wrong today. When the vendor fixes
it, this test fails — and that failure is the signal to drop the workaround
rather than carry it forever.

Run against the dedicated test contour:

    docker compose --profile test run --rm -T test pytest -m real_api \\
        tests/test_stage247_live_update_contract.py
"""

import os

import pytest

from host_resolver import resolve_vetmanager_host
from tests.test_stage225_live_diagnosis_contract import select_marked_card

TEST_DOMAIN = os.environ.get("TEST_DOMAIN", "")
TEST_API_KEY = os.environ.get("TEST_API_KEY", "")

skip_if_no_creds = pytest.mark.skipif(
    not TEST_DOMAIN or not TEST_API_KEY,
    reason="TEST_DOMAIN and TEST_API_KEY not set — skipping real API tests",
)

MARKER = "MCP live check stage 247"
_CARD_PATH = "/rest/api/MedicalCards"
_CONTEXT = ("patient_id", "doctor_id", "clinic_id")


@skip_if_no_creds
@pytest.mark.real_api
@pytest.mark.asyncio
async def test_update_response_contract_still_differs_from_the_read() -> None:
    import httpx

    host = await resolve_vetmanager_host(TEST_DOMAIN)
    headers = {"X-REST-API-KEY": TEST_API_KEY, "X-USE-XALLHEADER": "true"}
    async with httpx.AsyncClient(base_url=host, headers=headers, timeout=30) as client:
        async def get_json(path: str, **kwargs) -> dict:
            response = await client.get(path, **kwargs)
            response.raise_for_status()
            return response.json()

        stored = await select_marked_card(get_json, require_recommendation=True)
        card_id = int(stored["id"])
        original = str(stored.get("recomendation") or "")

        body = {field: stored[field] for field in _CONTEXT}
        body["recomendation"] = MARKER
        written = None
        try:
            written = await client.put(f"{_CARD_PATH}/{card_id}", json=body)
        finally:
            body["recomendation"] = original
            restored = await client.put(f"{_CARD_PATH}/{card_id}", json=body)
            restored.raise_for_status()
            back = (await client.get(f"{_CARD_PATH}/{card_id}")).json()["data"]["medicalCards"]
            back = back[0] if isinstance(back, list) else back
            assert str(back.get("recomendation") or "") == original, (
                f"Restore did not take: card {card_id} still differs from its original value."
            )

        assert written is not None
        payload = written.json()

        assert written.status_code == 201, (
            "Vetmanager now answers an update with "
            f"{written.status_code} — task 12353 may be fixed; drop the workaround."
        )

        data = payload["data"]
        assert "medicalcards" in data, (
            "The write key changed — check whether it now matches the read key "
            "`medicalCards`, and simplify tools/medical_card.py if so."
        )

        echoed = data["medicalcards"]
        assert set(echoed) <= set(body) | {"client_id"}, (
            "The write response now carries more than the sent fields — it may "
            "have become a full record; re-check whether the extra read is still needed."
        )
        assert len(echoed) < len(stored)
