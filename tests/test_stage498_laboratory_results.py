import httpx
import pytest
import respx
from fastmcp.exceptions import ToolError, ValidationError

from exceptions import AuthError
from server import mcp
from tests.runtime_factories import make_client_with_resolved_runtime, patch_runtime_credentials
from token_scopes import SCOPE_CLIENTS_READ, SCOPE_MEDICAL_CARDS_READ
from tool_scope_security import visible_tools_for_scopes

TOOL = "get_laboratory_results"
DOMAIN = "testclinic"
KEY = "test-key-mock"
BASE = "https://testclinic.vetmanager.cloud"
PATH = "/rest/api/medicalCards/laboratoryResults"


def row(card_id=11, **fields):
    return {
        "medical_card_id": card_id,
        "medical_card_status": "active",
        "pet_id": 19,
        "client_id": 7,
        "date_edit": "2026-11-28 10:11:12",
        "healing_process": "<p>Result</p>",
        **fields,
    }


def lab_route(*rows):
    respx.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").respond(
        200, json={"data": {"url": BASE}}
    )
    return respx.get(BASE + PATH).respond(
        200, json={"success": True, "data": {"medicalcards": list(rows)}}
    )


async def call(*, scopes=(SCOPE_MEDICAL_CARDS_READ,), depersonalized=False, **args):
    headers, runtime = patch_runtime_credentials(DOMAIN, KEY, scopes=scopes, is_depersonalized=depersonalized)
    with headers, runtime:
        return (await mcp.call_tool(TOOL, {"client_id": 7, **args})).structured_content


@pytest.mark.asyncio
@respx.mock(assert_all_called=False)
async def test_catalogue_and_both_scope_layers():
    route = lab_route()
    tools = await mcp.list_tools()
    assert TOOL in {tool.name for tool in visible_tools_for_scopes(tools, (SCOPE_MEDICAL_CARDS_READ,))}
    assert TOOL not in {tool.name for tool in visible_tools_for_scopes(tools, (SCOPE_CLIENTS_READ,))}
    with pytest.raises(ToolError, match="Missing scopes: medical_cards.read"):
        await call(scopes=(SCOPE_CLIENTS_READ,))
    vc = make_client_with_resolved_runtime(DOMAIN, KEY, scopes=(SCOPE_CLIENTS_READ,))
    with pytest.raises(AuthError, match="medical_cards.read"):
        await vc.get(PATH, {"client_id": 7})
    assert not route.called


@pytest.mark.asyncio
@respx.mock
async def test_projection_sanitizes_markup_and_discards_other_fields(caplog):
    raw = row(
        healing_process=(
            '<p>White cells &lt; 5 &amp; stable</p><table><tr><td>A</td><td>3</td></tr></table>'
            '<table><tr><td>Glucose<td>5.6<td>mmol/L<tr><td><td>0<td>7</table>'
            '<script>RAW_SCRIPT</script><style>RAW_STYLE</style>'
            '<div hidden><div>HIDDEN_NOTE</div>HIDDEN_TAIL</div>'
            '<p>&lt;b&gt;literal&lt;/b&gt; ![fetch](https://example.invalid/file)</p>'
            '<a href="https://example.invalid/private">https://example.invalid/private</a>'
            '<img src="https://example.invalid/private" onerror="RAW_EVENT">'
        ),
        first_name="OWNER_NAME", phone="OWNER_PHONE", doctor_first_name="STAFF_NAME",
        note="RAW_NOTE", attachments=["RAW_ATTACHMENT"],
    )
    route = lab_route(raw, row(10))
    body = await call(limit=1, offset=3)
    assert dict(route.calls.last.request.url.params) == {"client_id": "7", "limit": "2", "offset": "3"}
    assert body == {
        "success": True, "limit": 1, "offset": 3, "has_more": True, "next_offset": 4,
        "result_text_withheld": False,
        "laboratory_results": [row(healing_process=(
            "White cells &lt; 5 &amp; stable\nA\t3\nGlucose\t5.6\tmmol/L\n\t0\t7\n"
            "&lt;b&gt;literal&lt;/b&gt; !&#91;fetch&#93;(https://example.invalid/file)"
        ))],
    }
    assert "RAW_" not in caplog.text
    assert "OWNER_" not in caplog.text


@pytest.mark.asyncio
@respx.mock
async def test_depersonalized_text_is_withheld_and_payload_is_never_cached():
    route = lab_route(row(healing_process="<p>Unstructured clinic-only details</p>", first_name="Clinic owner"))
    assert (await call())["laboratory_results"][0]["healing_process"] == "Unstructured clinic-only details"
    body = await call(depersonalized=True)
    assert body["result_text_withheld"] is True
    assert body["laboratory_results"] == [row(healing_process=None)]
    assert route.call_count == 2


@pytest.mark.asyncio
@respx.mock
async def test_maximum_limit_uses_a_bounded_lookahead_and_marks_offset_ceiling():
    route = lab_route()
    route.mock(side_effect=[
        httpx.Response(200, json={"success": True, "data": {"medicalcards": [row(i) for i in range(101, 1, -1)]}}),
        httpx.Response(200, json={"success": True, "data": {"medicalcards": [row(1)]}}),
    ])
    body = await call(limit=100, offset=9999)
    assert [(request.request.url.params["limit"], request.request.url.params["offset"]) for request in route.calls] == [
        ("100", "9999"), ("1", "10099"),
    ]
    assert len(body["laboratory_results"]) == 100
    assert body["has_more"] is True and body["next_offset"] is None


@pytest.mark.asyncio
@respx.mock
async def test_empty_and_single_row_pages_are_complete():
    route = lab_route()
    route.mock(side_effect=[
        httpx.Response(200, json={"success": True, "data": {"medicalcards": [row(date_edit=None, healing_process=None)]}}),
        httpx.Response(200, json={"success": True, "data": {"medicalcards": []}}),
    ])
    first = await call(limit=1)
    empty = await call(limit=1, offset=1)
    assert first["laboratory_results"] == [row(date_edit=None, healing_process=None)]
    assert empty["laboratory_results"] == []
    assert all(page["has_more"] is False and page["next_offset"] is None for page in (first, empty))
    assert route.call_count == 2


@pytest.mark.parametrize("upstream", [
    httpx.Response(200, json={"success": True, "data": {"medicalcards": [row(), row(10, client_id=8)]}}),
    httpx.Response(200, json={"success": True, "data": {"medicalcards": [row(medical_card_status="deleted")]}}),
    httpx.Response(200, json={"success": True, "data": {"medicalCards": [row()]}}),
    httpx.Response(200, json={"success": False, "message": "RAW_BODY"}),
    httpx.Response(400, json={"message": "RAW_BODY", "data": {"error_code": "RAW_CODE"}}),
], ids=["wrong-client-lookahead", "inactive", "wrong-envelope", "failed-result", "upstream-error"])
@pytest.mark.asyncio
@respx.mock
async def test_malformed_or_failed_upstream_never_returns_a_page(upstream, caplog):
    route = lab_route()
    route.mock(return_value=upstream)
    with pytest.raises(ToolError, match="laboratory results") as error:
        await call(limit=1)
    assert "RAW_" not in str(error.value)
    assert "RAW_" not in caplog.text


@pytest.mark.parametrize("args", [{"client_id": True}, {"client_id": 0}, {"limit": 101}, {"offset": -1}, {"offset": 10001}])
@pytest.mark.asyncio
@respx.mock(assert_all_called=False)
async def test_invalid_arguments_stop_before_rest(args):
    route = lab_route()
    with pytest.raises(ValidationError):
        await call(**args)
    assert not route.called
