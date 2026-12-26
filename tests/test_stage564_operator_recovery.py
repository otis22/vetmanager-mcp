"""Unknown dispatches stay fenced; local recovery requires terminal evidence."""

import json
import hashlib
import os
import subprocess
import sys

import httpx
import pytest
import respx

import sale_setting_attempts
from runtime_auth import use_runtime_credentials
from tests.runtime_factories import make_runtime_credentials, patch_runtime_credentials
from tests import test_stage563_sale_markup as markup
from tests import test_stage564_sale_price_range as price_range
from token_scopes import SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE


pytestmark = pytest.mark.usefixtures("sale_setting_storage")


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("kind", ["markup", "range"])
@pytest.mark.parametrize("reply", ["lost", "wrong-id", "accepted", "accepted-false"])
async def test_visible_target_does_not_release_unknown_dispatch(kind, reply):
    scenario = markup if kind == "markup" else price_range
    resources = scenario.mocks()
    row, put = resources[0], resources[-1]
    requests = []

    def write(request):
        value = json.loads(request.content)
        requests.append(value)
        row.update(value)
        if reply == "lost":
            raise httpx.ReadTimeout("synthetic response unavailable")
        receipt_row = dict(row, id=39) if reply == "wrong-id" else row
        return httpx.Response(202 if reply.startswith("accepted") else 201, json={
            "success": reply != "accepted-false", "data": {"goodSaleParam": [receipt_row]},
        })

    put.mock(side_effect=write)
    preview = await scenario.call()
    try:
        await scenario.call(confirm=True, confirmation=preview["confirmation"])
    except Exception:
        assert reply == "accepted-false"
    headers, runtime = patch_runtime_credentials(
        "stage563" if kind == "markup" else "stage564", "test-key",
        scopes=(SCOPE_INVENTORY_READ, SCOPE_INVENTORY_WRITE),
    )
    with headers, runtime, use_runtime_credentials(make_runtime_credentials(
        "stage563" if kind == "markup" else "stage564", "test-key",
    )):
        pending = await sale_setting_attempts.pending(38)
        assert pending is not None, "A visible goal is not a terminal PUT receipt."
        assert pending.acknowledged is False and pending.dispatched is True
        with pytest.raises(Exception, match="pending|unconfirmed|unknown"):
            await scenario.call()
    assert len(requests) == 1


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("reply", ["wrong-id", "accepted"])
async def test_persisted_acknowledgement_is_exact_and_terminal(reply):
    row, good, _, put = markup.mocks()

    def write(request):
        row.update(json.loads(request.content))
        good["prime_cost"] = "101"
        return httpx.Response(202 if reply == "accepted" else 201, json={
            "success": True, "data": {"goodSaleParam": [dict(row, id=39) if reply == "wrong-id" else row]},
        })

    put.mock(side_effect=write)
    preview = await markup.call()
    result = await markup.call(confirm=True, confirmation=preview["confirmation"])
    assert result["verified"] is False
    headers, runtime = patch_runtime_credentials("stage563", "test-key")
    with headers, runtime, use_runtime_credentials(make_runtime_credentials("stage563", "test-key")):
        attempt = await sale_setting_attempts.pending(38)
        assert attempt is not None and attempt.acknowledged is False


@pytest.mark.asyncio
@respx.mock
async def test_exact_terminal_receipt_is_persisted_before_verification():
    row, good, _, put = markup.mocks()
    received = {}

    def write(request):
        row.update(json.loads(request.content))
        received.update(success=True, data={"goodSaleParam": [dict(row)]})
        good["prime_cost"] = "101"
        return httpx.Response(201, json=received)

    put.mock(side_effect=write)
    preview = await markup.call()
    result = await markup.call(confirm=True, confirmation=preview["confirmation"])
    assert result["write_acknowledged"] is True and result["verified"] is False
    with use_runtime_credentials(make_runtime_credentials("stage563", "test-key")):
        attempt = await sale_setting_attempts.pending(38)
        saved = json.loads(attempt.terminal_receipt)
        assert saved == {
            "status": 201, "success": True, "sale_param_id": 38,
            "response_sha256": hashlib.sha256(json.dumps(
                received, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
            ).encode()).hexdigest(),
        }


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("receipt", [None, "{}", "not-json", json.dumps({
    "status": 201, "success": True, "sale_param_id": 39, "response_sha256": "a" * 64,
})])
async def test_public_reconciliation_requires_the_saved_exact_receipt(receipt):
    from tools.warehouse import _sale_setting_state

    row, _, _, put = markup.mocks()
    with use_runtime_credentials(make_runtime_credentials("stage563", "test-key")):
        snapshot = await _sale_setting_state(38, 34, 1)
        attempt = await sale_setting_attempts.claim(snapshot, {"markup": "30.125"}, "markup")
        await sale_setting_attempts.mark_dispatched(attempt)
        row["markup"] = "30.125"
        attempt.terminal_status = 201
        attempt.terminal_receipt = receipt
        await sale_setting_attempts.record_outcome(attempt, uncertain=True, acknowledged=True)
    with pytest.raises(Exception, match="pending|unconfirmed|unknown"):
        await markup.call()
    assert put.call_count == 0


CHILD = r'''
import asyncio,json,os,sys
from pathlib import Path
os.environ['DATABASE_URL']=sys.argv[1]
import httpx,respx
import sale_setting_attempts
from tests import test_stage563_sale_markup as markup
from tests import test_stage564_sale_price_range as price_range

async def main():
    scenario=markup if sys.argv[3]=='markup' else price_range
    mode=sys.argv[4]
    with respx.mock:
        parts=scenario.mocks()
        row,put=parts[0],parts[-1]
        original=sale_setting_attempts.record_outcome
        async def record(attempt,**kwargs):
            await original(attempt,**kwargs)
            os._exit(79)
        sale_setting_attempts.record_outcome=record
        def write(request):
            row.update(json.loads(request.content))
            with Path(sys.argv[2]).open('x') as stream:
                json.dump({'row':row,'mode':mode},stream)
                stream.flush()
                os.fsync(stream.fileno())
            if mode=='lost':os._exit(79)
            return httpx.Response(202 if mode=='accepted' else 201,json={
                'success':True,'data':{'goodSaleParam':[dict(row,id=39) if mode=='wrong-id' else row]}})
        put.mock(side_effect=write)
        preview=await scenario.call()
        await scenario.call(confirm=True,confirmation=preview['confirmation'])
    os._exit(91)
asyncio.run(main())
'''


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("kind", ["markup", "range"])
@pytest.mark.parametrize("mode", ["known", "lost", "wrong-id", "accepted"])
async def test_real_hard_exit_requires_known_receipt_and_reader_never_unfences(
    kind, mode, tmp_path, sale_setting_storage,
):
    scenario = markup if kind == "markup" else price_range
    parts = scenario.mocks()
    row, put = parts[0], parts[-1]
    saved = tmp_path / "synthetic-put-receipt.json"
    process = subprocess.run(
        [sys.executable, "-c", CHILD, str(sale_setting_storage.kw["bind"].url), str(saved), kind, mode],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), capture_output=True, text=True, timeout=30,
    )
    assert process.returncode == 79, process.stderr
    row.update(json.loads(saved.read_text())["row"])
    domain = "stage563" if kind == "markup" else "stage564"
    with use_runtime_credentials(make_runtime_credentials(domain, "test-key")):
        before = await sale_setting_attempts.pending(38)
        assert before is not None and before.dispatched is True
        assert before.uncertain is (mode in {"wrong-id", "accepted"})
        assert before.acknowledged is (mode == "known")
        assert before.terminal_status == (201 if mode == "known" else None)
        attempt_id = before.attempt_id
    with pytest.raises(Exception, match="pending|unconfirmed|unknown"):
        await scenario.call()
    from sale_setting_recovery import verify_attempt

    with use_runtime_credentials(make_runtime_credentials(domain, "test-key", scopes=(SCOPE_INVENTORY_READ,))):
        if mode == "known":
            verdict = await verify_attempt(38, 34, 1, attempt_id)
            assert verdict["status"] == "verified"
            assert verdict["attempt"]["attempt_id"] == attempt_id
            assert verdict["observed_digest"] == before.expected_digest
        else:
            with pytest.raises(Exception, match="terminal|receipt|unknown"):
                await verify_attempt(38, 34, 1, attempt_id)
        assert (await sale_setting_attempts.pending(38)).attempt_id == attempt_id
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("kind", ["markup", "range"])
@pytest.mark.parametrize("failure", ["wrong-row", "unchanged-field", "timeout", "changed-attempt", "cache"])
async def test_reader_retains_protection_when_fresh_confirmation_is_incomplete(kind, failure, monkeypatch):
    import sale_setting_recovery as recovery
    from tools.warehouse import _sale_setting_state

    scenario = markup if kind == "markup" else price_range
    parts = scenario.mocks()
    row, put = parts[0], parts[-1]
    domain = "stage563" if kind == "markup" else "stage564"
    headers, runtime = patch_runtime_credentials(domain, "test-key", scopes=(SCOPE_INVENTORY_READ,))
    with headers, runtime, use_runtime_credentials(make_runtime_credentials(domain, "test-key")):
        snapshot = await _sale_setting_state(38, 34, 1)
        target = {"markup": "30"} if kind == "markup" else {"min_price": "10", "max_price": "20"}
        attempt = await sale_setting_attempts.claim(snapshot, target, kind,
            catalogue_id="34_38_0" if kind == "range" else None)
        await sale_setting_attempts.mark_dispatched(attempt)
        attempt.terminal_status = 201
        attempt.terminal_receipt = json.dumps({"status": 201, "success": True, "sale_param_id": 38,
                                               "response_sha256": "a" * 64})
        await sale_setting_attempts.record_outcome(attempt, uncertain=True, acknowledged=True)
        row.update(target)
        if failure == "wrong-row":
            row["id"] = 39
        elif failure == "unchanged-field":
            row["coefficient"] = "0.5"
        elif failure == "timeout":
            respx.get(f"{scenario.BASE}/rest/api/goodSaleParam/38").mock(
                side_effect=httpx.ReadTimeout("synthetic read timeout"))
        elif failure == "changed-attempt":
            original = recovery._sale_setting_state
            async def replace_attempt(*args):
                result = await original(*args)
                await sale_setting_attempts.release(attempt)
                await sale_setting_attempts.claim(snapshot, target, kind)
                return result
            monkeypatch.setattr(recovery, "_sale_setting_state", replace_attempt)
        else:
            async def denied_refresh(*_args):
                return False
            monkeypatch.setattr(recovery.VetmanagerClient, "invalidate_cached_reads", denied_refresh)
        with pytest.raises(recovery.RecoveryBlocked):
            await recovery.verify_attempt(38, 34, 1, attempt.attempt_id, refresh_cache=failure == "cache")
        pending = await sale_setting_attempts.pending(38)
        assert pending is not None
        assert (pending.attempt_id != attempt.attempt_id) is (failure == "changed-attempt")
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("kind", ["price", "status"])
async def test_nonterminal_false_legacy_reply_keeps_the_shared_row_protected(kind):
    await legacy_nonterminal_case(kind, success=False, visible=False)


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("kind", ["price", "status"])
@pytest.mark.parametrize("success", [False, True])
async def test_visible_legacy_target_does_not_make_202_terminal(kind, success):
    await legacy_nonterminal_case(kind, success=success, visible=True)


async def legacy_nonterminal_case(kind, *, success, visible):
    row, _, put = price_range.mocks()
    respx.get(f"{price_range.BASE}/rest/api/goodSaleParam").mock(
        return_value=httpx.Response(200, json={"data": {"goodSaleParam": [row], "totalCount": 1}}))
    respx.get(f"{price_range.BASE}/rest/api/clinics/1").mock(
        return_value=httpx.Response(200, json={"data": {"clinics": {"id": 1, "title": "Synthetic"}}}))
    def reply(request):
        if visible:
            row.update(json.loads(request.content))
        return httpx.Response(202, json={"success": success, "data": {"goodSaleParam": [row]}})
    put.mock(side_effect=reply)
    headers, runtime = patch_runtime_credentials("stage564", "test-key")
    with headers, runtime, use_runtime_credentials(make_runtime_credentials("stage564", "test-key")):
        try:
            if kind == "price":
                await price_range.mcp.call_tool("update_good_sale_price", {
                    "sale_param_id": 38, "clinic_id": 1, "scope": "row", "new_price": "600",
                    "expected_price": "500", "confirm": True})
            else:
                args = {"sale_param_id": 38, "clinic_id": 1, "target_status": "disabled"}
                preview = (await price_range.mcp.call_tool("set_good_sale_param_status", args)).structured_content
                await price_range.mcp.call_tool("set_good_sale_param_status", {
                    **args, "confirm": True, "confirmation": preview["confirmation"]})
        except Exception:
            pass
        attempt = await sale_setting_attempts.pending(38)
        assert attempt is not None and attempt.dispatched and not attempt.acknowledged
        with pytest.raises(Exception, match="pending|unconfirmed|active"):
            await price_range.call()
        assert (await sale_setting_attempts.pending(38)).attempt_id == attempt.attempt_id
    assert put.call_count == 1
