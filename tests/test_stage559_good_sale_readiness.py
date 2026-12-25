import json

import pytest
import respx

from server import mcp
from tests.runtime_factories import patch_runtime_credentials
from token_scopes import SCOPE_INVENTORY_WRITE, SCOPE_REFERENCE_READ


DOMAIN = "readiness-test"
BASE = "https://readiness-test.vetmanager.cloud"
GOOD = {"id": "41", "title": "Synthetic service", "is_active": 1, "is_for_sale": "1", "prime_cost": 17}
VARIANT = {"id": "73", "good_id": "41", "clinic_id": "2", "status": "active"}


def _page(entity, records, total=None):
    return {
        "success": True,
        "data": {entity: records, "totalCount": len(records) if total is None else total},
    }


def _created(record=GOOD, total=1, router=respx):
    router.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").respond(
        json={"data": {"url": BASE}}
    )
    receipt = _page("good", [record], total=total)
    return router.post(f"{BASE}/rest/api/good").respond(201, json=receipt), receipt


def _clinics(records=None, router=respx):
    if records is None:
        records = [{"id": 2, "status": "ACTIVE"}]
    return router.get(f"{BASE}/rest/api/clinics").respond(json=_page("clinics", records))


async def _call(*, scopes=None, **extra):
    auth = {} if scopes is None else {"scopes": scopes}
    header_patch, runtime_patch = patch_runtime_credentials(DOMAIN, "mock-test-key", **auth)
    with header_patch, runtime_patch:
        response = await mcp.call_tool("create_good", {"title": GOOD["title"], "prime_cost": 17, **extra})
    return response.structured_content


def _assert_created(response, post, receipt):
    assert response["success"] is True
    assert response["data"] == receipt["data"]
    assert post.call_count == 1
    assert json.loads(post.calls.last.request.content) == {
        "title": GOOD["title"], "prime_cost": 17, "is_for_sale": 1, "is_active": 1,
    }
    return response["sale_readiness"]


@respx.mock
async def test_ready_in_requested_branch():
    post, receipt = _created()
    clinic = _clinics()
    sale = respx.get(f"{BASE}/rest/api/goodSaleParam").respond(
        json=_page("goodSaleParam", [VARIANT], total=2)
    )

    answer = await _call(clinic_id=2)
    readiness = _assert_created(answer, post, receipt)
    assert readiness["status"] == "ready"
    assert (readiness["good_id"], readiness["clinic_id"], readiness["sale_param_id"]) == (41, 2, 73)
    assert "price" not in readiness
    assert json.loads(clinic.calls.last.request.url.params["filter"]) == [
        {"property": "status", "value": "ACTIVE", "operator": "="},
        {"property": "id", "value": 2, "operator": "="},
    ]
    assert json.loads(sale.calls.last.request.url.params["filter"]) == [
        {"property": "good_id", "value": 41, "operator": "="},
        {"property": "clinic_id", "value": 2, "operator": "="},
        {"property": "status", "value": "active", "operator": "="},
    ]
    assert [call.request.method for call in (post.calls[0], clinic.calls[0], sale.calls[0])] == [
        "POST", "GET", "GET",
    ]


@respx.mock
async def test_missing_variant_in_only_branch():
    post, receipt = _created()
    clinic = _clinics()
    respx.get(f"{BASE}/rest/api/goodSaleParam").respond(json=_page("goodSaleParam", []))

    readiness = _assert_created(await _call(), post, receipt)
    assert (readiness["status"], readiness["good_id"], readiness["clinic_id"]) == ("missing", 41, 2)
    assert "sale parameter" in readiness["message"]
    assert json.loads(clinic.calls.last.request.url.params["filter"]) == [
        {"property": "status", "value": "ACTIVE", "operator": "="},
    ]


@respx.mock
async def test_read_error_retains_created_id_without_reposting():
    post, receipt = _created()
    _clinics()
    respx.get(f"{BASE}/rest/api/goodSaleParam").respond(500, text="upstream-only diagnostic")

    readiness = _assert_created(await _call(clinic_id=2), post, receipt)
    assert (readiness["status"], readiness["good_id"], readiness["clinic_id"]) == ("check_failed", 41, 2)
    assert "get_good_sale_params" in readiness["message"]
    assert "upstream-only diagnostic" not in readiness["message"]


@pytest.mark.parametrize("branches", [[], [{"id": 1, "status": "ACTIVE"}, {"id": 2, "status": "ACTIVE"}]])
@respx.mock
async def test_no_branch_assumption(branches):
    post, receipt = _created()
    _clinics(branches)

    readiness = _assert_created(await _call(), post, receipt)
    assert (readiness["status"], readiness["good_id"], readiness["clinic_id"]) == ("check_failed", 41, None)


@pytest.mark.parametrize("scopes", [
    (SCOPE_INVENTORY_WRITE,),
    (SCOPE_INVENTORY_WRITE, SCOPE_REFERENCE_READ),
])
@respx.mock
async def test_inventory_write_still_allows_creation_without_read_scopes(scopes):
    post, receipt = _created()
    if SCOPE_REFERENCE_READ in scopes:
        _clinics()

    readiness = _assert_created(await _call(clinic_id=2, scopes=scopes), post, receipt)
    assert (readiness["status"], readiness["good_id"]) == ("check_failed", 41)


@pytest.mark.parametrize("records,total", [
    ([], 1),
    ([{**VARIANT, "clinic_id": 3}], 1),
    ([{**VARIANT, "good_id": 42}], 1),
    ([{**VARIANT, "status": "disabled"}], 1),
])
@respx.mock
async def test_inconsistent_sale_params_are_not_a_verified_outcome(records, total):
    post, receipt = _created()
    _clinics()
    respx.get(f"{BASE}/rest/api/goodSaleParam").respond(json=_page("goodSaleParam", records, total))

    readiness = _assert_created(await _call(clinic_id=2), post, receipt)
    assert readiness["status"] == "check_failed"
    assert readiness["good_id"] == 41


@pytest.mark.parametrize("bad_id", [None, "9" * 5000], ids=["absent", "unparseable"])
@respx.mock
async def test_created_card_without_usable_id_is_preserved(bad_id):
    post, receipt = _created({**GOOD, "id": bad_id})

    readiness = _assert_created(await _call(clinic_id=2), post, receipt)
    assert (readiness["status"], readiness["good_id"]) == ("check_failed", None)
    assert "existing card" in readiness["message"]


@respx.mock
async def test_inactive_card_with_variant_is_not_ready():
    post, receipt = _created({**GOOD, "is_active": 0})
    _clinics()
    respx.get(f"{BASE}/rest/api/goodSaleParam").respond(json=_page("goodSaleParam", [VARIANT]))

    readiness = _assert_created(await _call(clinic_id=2), post, receipt)
    assert (readiness["status"], readiness["good_id"]) == ("missing", 41)
    assert "active" in readiness["message"]


@respx.mock
async def test_malformed_card_read_does_not_hide_successful_creation():
    post, receipt = _created({"id": "41", "title": GOOD["title"]})
    _clinics()
    respx.get(f"{BASE}/rest/api/goodSaleParam").respond(json=_page("goodSaleParam", [VARIANT]))
    respx.get(f"{BASE}/rest/api/good/41").respond(json=[{"unexpected": "list"}])

    readiness = _assert_created(await _call(clinic_id=2), post, receipt)
    assert (readiness["status"], readiness["good_id"], readiness["clinic_id"]) == ("check_failed", 41, 2)


@pytest.mark.parametrize("count, active", [(0, 1), (2, 0)], ids=["empty-active", "multiple-inactive"])
@respx.mock
async def test_contradictory_card_read_cannot_establish_readiness(count, active):
    post, receipt = _created({"id": "41", "title": GOOD["title"]})
    _clinics()
    respx.get(f"{BASE}/rest/api/goodSaleParam").respond(json=_page("goodSaleParam", [VARIANT]))
    respx.get(f"{BASE}/rest/api/good/41").respond(json={
        "success": True, "data": {"good": {**GOOD, "is_active": active}, "totalCount": count},
    })

    readiness = _assert_created(await _call(clinic_id=2), post, receipt)
    assert (readiness["status"], readiness["good_id"], readiness["clinic_id"]) == ("check_failed", 41, 2)


@pytest.mark.parametrize("count_metadata", [{}, {"totalCount": 1}], ids=["absent", "one"])
@respx.mock
async def test_card_read_with_consistent_metadata_confirms_readiness(count_metadata):
    post, receipt = _created({"id": "41", "title": GOOD["title"]})
    _clinics()
    respx.get(f"{BASE}/rest/api/goodSaleParam").respond(json=_page("goodSaleParam", [VARIANT]))
    respx.get(f"{BASE}/rest/api/good/41").respond(json={
        "success": True, "data": {"good": GOOD, **count_metadata},
    })

    readiness = _assert_created(await _call(clinic_id=2), post, receipt)
    assert (readiness["status"], readiness["good_id"], readiness["sale_param_id"]) == ("ready", 41, 73)


async def test_contradictory_creation_count_does_not_select_an_id():
    with respx.mock(assert_all_called=False) as router:
        post, receipt = _created(total=2, router=router)
        clinics = _clinics(router=router)
        router.get(f"{BASE}/rest/api/goodSaleParam").respond(json=_page("goodSaleParam", [VARIANT]))
        readiness = _assert_created(await _call(clinic_id=2), post, receipt)
    assert (readiness["status"], readiness["good_id"]) == ("check_failed", None)
    assert clinics.call_count == 0


async def test_deleted_branch_cannot_establish_readiness():
    with respx.mock(assert_all_called=False) as router:
        post, receipt = _created(router=router)
        _clinics([{"id": 2, "status": "DELETED"}], router=router)
        sale = router.get(f"{BASE}/rest/api/goodSaleParam").respond(json=_page("goodSaleParam", [VARIANT]))
        readiness = _assert_created(await _call(), post, receipt)
    assert (readiness["status"], readiness["good_id"]) == ("check_failed", 41)
    assert sale.call_count == 0


@pytest.mark.parametrize("flag", [True, 1.0, False, 0.0], ids=["true", "one-float", "false", "zero-float"])
async def test_malformed_card_flag_does_not_prove_sale_readiness(flag):
    card = {**GOOD, "is_active": flag}
    with respx.mock(assert_all_called=False) as router:
        post, receipt = _created(card, router=router)
        _clinics(router=router)
        router.get(f"{BASE}/rest/api/goodSaleParam").respond(json=_page("goodSaleParam", [VARIANT]))
        card_read = router.get(f"{BASE}/rest/api/good/41").respond(json={"success": True, "data": {"good": card}})
        readiness = _assert_created(await _call(clinic_id=2), post, receipt)
    assert (readiness["status"], readiness["good_id"], readiness["clinic_id"]) == ("check_failed", 41, 2)
    assert card_read.call_count == 1
