"""Task tools verify actor binding, write confirmation and safe result projections."""

import asyncio
import json
import logging

import httpx
import pytest
import respx
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError

import vetmanager_client
from exceptions import AuthError
from pet_status_confirmation import consume
from runtime_auth import use_runtime_credentials
from server import mcp
from tests.runtime_factories import (
    make_client_with_resolved_runtime,
    make_runtime_credentials,
    patch_runtime_credentials,
)
from tests.test_stage271_tool_list_visibility import _install_http_request, _list_through_middleware
from token_scopes import FULL_ACCESS_SCOPES, REQUEST_NOT_MAPPED, required_scope_for_request
from tool_access_registry import TOKEN_PRESET_SCOPES
from tool_scope_security import ScopeDeniedToolError, ToolVisibilityMiddleware
from tools import task
from tools.feedback import FeedbackValidationMiddleware
from vetmanager_auth import VETMANAGER_AUTH_MODE_USER_TOKEN

DOMAIN = "task-fixture"
BASE = f"https://{DOMAIN}.vetmanager.cloud"
READ_TASK_TOOLS = {"get_tasks", "get_task_by_id"}
INPUT = {"pet_id": 7, "dt": "2028-02-29", "note": "Synthetic task note", "user_id": 4}
ROW = {
    "id": "8", "type": "task", "pet_id": "7", "creator_id": "9", "user_id": "4",
    "position_id": None, "clinic_id": "0", "dt": "2028-02-29 02:00:00",
    "status": "save", "note": INPUT["note"], "exec_note": "Synthetic comment",
    "pet": {"owner": {"name": "Synthetic nested owner"}},
}


def _context(*, author=True, hidden=False, scopes=("tasks.read", "tasks.write")):
    options = {"auth_mode": VETMANAGER_AUTH_MODE_USER_TOKEN} if author else {}
    return patch_runtime_credentials(DOMAIN, "mock-test-key", scopes=scopes,
                                     is_depersonalized=hidden, **options)


def _billing():
    respx.get(f"https://billing-api.vetmanager.cloud/host/{DOMAIN}").mock(
        return_value=httpx.Response(200, json={"data": {"url": BASE}})
    )


def _actor(*user_ids):
    responses = [httpx.Response(200, json={"user_id": user_id}) for user_id in user_ids]
    return respx.get(f"{BASE}/rest/api/user/CurrentId").mock(side_effect=responses)


def _list(*rows):
    return {"success": True, "data": {"userCalls": list(rows), "totalCount": len(rows)}}


@pytest.mark.asyncio
@respx.mock
async def test_task_round_trip_writes_once_and_projects_private_data():
    _billing()
    actor = _actor(9, 9, 9)
    post = respx.post(f"{BASE}/rest/api/task").mock(return_value=httpx.Response(201, json=_list(ROW)))
    listed = respx.get(f"{BASE}/rest/api/userCalls").mock(return_value=httpx.Response(200, json=_list(ROW)))
    respx.get(f"{BASE}/rest/api/userCalls/8").mock(return_value=httpx.Response(
        200, json={"success": True, "data": {"userCalls": ROW}},
    ))
    headers, runtime = _context(hidden=True)
    with headers, runtime:
        preview = (await mcp.call_tool("create_task", INPUT)).structured_content
        assert post.call_count == 0
        assert preview["creator_id"] == 9
        assert INPUT["note"] not in json.dumps(preview)
        confirmation = {**INPUT, "confirm": True, "confirmation": preview["confirmation"]}
        results = await asyncio.gather(
            mcp.call_tool("create_task", confirmation), mcp.call_tool("create_task", confirmation),
            return_exceptions=True,
        )
        successes = [result.structured_content for result in results if not isinstance(result, Exception)]
        assert len(successes) == 1
        fetched = (await mcp.call_tool("get_task_by_id", {"task_id": 8})).structured_content
        page = (await mcp.call_tool("get_tasks", {"pet_id": 7})).structured_content
    assert actor.calls[0].request.headers["X-USER-TOKEN"] == "mock-test-key"
    assert post.call_count == 1
    posted = json.loads(post.calls[0].request.content)
    assert posted["creator_id"] == 9
    assert posted["type"] == "task"
    assert posted["note"] == INPUT["note"]
    filters = json.loads(listed.calls[0].request.url.params["filter"])
    assert {"property": "type", "operator": "=", "value": "task"} in filters
    for task in (successes[0]["task"], fetched["task"], page["tasks"][0]):
        assert task["id"] == 8
        assert task["creator_id"] == 9
        assert task["dt"] == ROW["dt"]
        assert not {"pet", "note", "exec_note"} & task.keys()


def test_confirmation_rejects_non_urlsafe_token_before_encoding():
    with pytest.raises(ToolError, match="Invalid confirmation"):
        consume("a" * 32 + "\ud800", {}, purpose="task-create")


@pytest.mark.asyncio
@respx.mock
async def test_task_confirmation_rejects_changed_author():
    _billing()
    _actor(9, 10)
    post = respx.post(f"{BASE}/rest/api/task")
    headers, runtime = _context()
    with headers, runtime:
        preview = (await mcp.call_tool("create_task", INPUT)).structured_content
        with pytest.raises(ToolError, match="(?i)confirmation"):
            await mcp.call_tool("create_task", {**INPUT, "confirm": True, "confirmation": preview["confirmation"]})
    assert not post.called


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [
    {"note": "Changed note"}, {"pet_id": 12}, {"clinic_id": 4},
    {"user_id": 5}, {"user_id": 0, "position_id": 5}, {"dt": "2028-03-01"},
])
@respx.mock
async def test_task_confirmation_binds_each_preview_field(changes):
    _billing()
    _actor(9, 9)
    post = respx.post(f"{BASE}/rest/api/task")
    headers, runtime = _context()
    with headers, runtime:
        preview = (await mcp.call_tool("create_task", INPUT)).structured_content
        with pytest.raises(ToolError, match="(?i)confirmation"):
            await mcp.call_tool("create_task", {
                **INPUT, **changes, "confirm": True, "confirmation": preview["confirmation"],
            })
    assert not post.called


@pytest.mark.asyncio
@respx.mock
async def test_non_ok_author_response_cannot_confirm_or_consume_preview():
    _billing()
    respx.get(f"{BASE}/rest/api/user/CurrentId").mock(side_effect=[
        httpx.Response(200, json={"user_id": 9}),
        httpx.Response(302, json={"user_id": 9}),
        httpx.Response(200, json={"user_id": 9}),
    ])
    post = respx.post(f"{BASE}/rest/api/task").mock(return_value=httpx.Response(201, json=_list(ROW)))
    headers, runtime = _context()
    with headers, runtime:
        preview = (await mcp.call_tool("create_task", INPUT)).structured_content
        confirm = {**INPUT, "confirm": True, "confirmation": preview["confirmation"]}
        with pytest.raises(ToolError, match="identify"):
            await mcp.call_tool("create_task", confirm)
        assert not post.called
        await mcp.call_tool("create_task", confirm)
    assert post.call_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("name,arguments", [
    ("create_task", {"note": "PRIVATE_TASK_530", "confirmation": "PRIVATE_TOKEN_530"}),
    ("create_task", {**INPUT, "pet_id": "PRIVATE_TASK_530", "confirmation": ["PRIVATE_TOKEN_530"]}),
    ("get_tasks", {"pet_id": "PRIVATE_TASK_530"}),
    ("get_task_by_id", {"task_id": "PRIVATE_TASK_530"}),
])
async def test_task_validation_keeps_arguments_out_of_response_and_log(name, arguments):
    server = FastMCP("task-validation")
    task.register(server)
    server.add_middleware(FeedbackValidationMiddleware())
    records = []
    handler = logging.Handler()
    handler.emit = records.append
    logger = logging.getLogger("fastmcp.server.server")
    logger.addHandler(handler)
    try:
        async with Client(server) as client:
            response = await client.call_tool(name, arguments, raise_on_error=False)
    finally:
        logger.removeHandler(handler)
    assert response.is_error
    assert f"{name} inputSchema" in response.content[0].text
    logged = "\n".join(record.getMessage() + str(record.exc_info or "") for record in records)
    assert "input omitted" in logged
    for private in ("PRIVATE_TASK_530", "PRIVATE_TOKEN_530"):
        assert private not in response.content[0].text
        assert private not in logged


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.ConnectError])
@respx.mock
async def test_task_failed_post_is_not_retried_or_replayed(error, monkeypatch):
    monkeypatch.setattr(vetmanager_client, "MAX_RETRIES_WRITE", 2)
    _billing()
    _actor(9, 9, 9)
    stored_tasks = []

    def fail_write(request):
        if error is httpx.ReadTimeout:
            stored_tasks.append(json.loads(request.content))
        raise error("private note")

    post = respx.post(f"{BASE}/rest/api/task").mock(side_effect=fail_write)
    listing = respx.get(f"{BASE}/rest/api/userCalls").mock(return_value=httpx.Response(200, json=_list()))
    headers, runtime = _context()
    with headers, runtime:
        preview = (await mcp.call_tool("create_task", INPUT)).structured_content
        confirm = {**INPUT, "confirm": True, "confirmation": preview["confirmation"]}
        with pytest.raises(ToolError, match="outcome") as failure:
            await mcp.call_tool("create_task", confirm)
        assert "private note" not in str(failure.value)
        assert "Do not repeat the POST based on an empty list." in str(failure.value)
        if error is httpx.ReadTimeout:
            page = (await mcp.call_tool("get_tasks", {"pet_id": INPUT["pet_id"]})).structured_content
            assert page == {"tasks": [], "total_count": 0}
            assert len(stored_tasks) == 1
        with pytest.raises(ToolError, match="(?i)confirmation"):
            await mcp.call_tool("create_task", confirm)
    assert post.call_count == 1
    assert listing.call_count == (1 if error is httpx.ReadTimeout else 0)
    assert len(stored_tasks) == (1 if error is httpx.ReadTimeout else 0)


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [
    {"dt": "2027-02-29"}, {"user_id": 0}, {"position_id": 2},
    {"note": "x" * 251}, {"note": "test 🐈"}, {"note": " "},
])
@respx.mock
async def test_invalid_task_is_rejected_before_upstream(changes):
    headers, runtime = _context()
    with headers, runtime, pytest.raises(ToolError):
        await mcp.call_tool("create_task", {**INPUT, **changes})
    assert not respx.calls


@pytest.mark.asyncio
@respx.mock
async def test_no_task_author_for_api_key_and_calls_are_not_tasks():
    _billing()
    respx.get(f"{BASE}/rest/api/userCalls").mock(return_value=httpx.Response(
        200, json=_list(ROW, {**ROW, "type": "call"}),
    ))
    respx.get(f"{BASE}/rest/api/userCalls/8").mock(return_value=httpx.Response(
        200, json={"success": True, "data": {"userCalls": {**ROW, "type": "call"}}},
    ))
    headers, runtime = _context(author=False)
    with headers, runtime:
        with pytest.raises(ToolError, match="user token"):
            await mcp.call_tool("create_task", INPUT)
        with pytest.raises(ToolError, match="Task"):
            await mcp.call_tool("get_tasks", {})
        with pytest.raises(ToolError, match="Task"):
            await mcp.call_tool("get_task_by_id", {"task_id": 8})


@pytest.mark.asyncio
async def test_task_write_is_hidden_with_api_key_but_read_is_visible(monkeypatch):
    available_tools = await mcp.list_tools()
    headers, runtime = _context(author=False)
    credentials = make_runtime_credentials(DOMAIN, "mock-test-key", scopes=("tasks.read", "tasks.write"))

    async def call_next(_context):
        return available_tools

    with headers, runtime, use_runtime_credentials(credentials):
        with monkeypatch.context() as patches:
            _install_http_request(patches, True)
            tools = await ToolVisibilityMiddleware().on_list_tools(object(), call_next)
        with pytest.raises(ToolError, match="user token"):
            await mcp.call_tool("create_task", INPUT)
    names = {tool.name for tool in tools}
    assert READ_TASK_TOOLS <= names
    assert "create_task" not in names


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("preset", "expected_tools"),
    [
        ("full_access", READ_TASK_TOOLS | {"create_task"}),
        ("report_ai", READ_TASK_TOOLS),
        ("frontdesk", READ_TASK_TOOLS),
        ("doctor", READ_TASK_TOOLS),
        ("read_only", set()),
        ("finance", set()),
        ("inventory", set()),
        ("tasks_read", READ_TASK_TOOLS),
        ("tasks_manage", READ_TASK_TOOLS | {"create_task"}),
    ],
)
@respx.mock
async def test_task_preset_catalogue_and_direct_calls_agree(preset, expected_tools, monkeypatch):
    scopes = TOKEN_PRESET_SCOPES[preset]
    task_calls = {
        "get_tasks": ({}, "tasks.read"),
        "get_task_by_id": ({"task_id": 8}, "tasks.read"),
        "create_task": (INPUT, "tasks.write"),
    }

    async def peek():
        return scopes

    with monkeypatch.context() as patches:
        tools = await _list_through_middleware(
            patches, http=True, peek=peek, available_tools=await mcp.list_tools(),
        )
    visible = {tool.name for tool in tools}
    assert visible.intersection(task_calls) == expected_tools

    _billing()
    _actor(9)
    respx.get(f"{BASE}/rest/api/userCalls").mock(
        return_value=httpx.Response(200, json=_list(ROW)),
    )
    respx.get(f"{BASE}/rest/api/userCalls/8").mock(return_value=httpx.Response(
        200, json={"success": True, "data": {"userCalls": ROW}},
    ))
    headers, runtime = _context(scopes=scopes)
    with headers, runtime:
        for name, (arguments, required_scope) in task_calls.items():
            if name in expected_tools:
                assert (await mcp.call_tool(name, arguments)).structured_content
            else:
                calls_before = len(respx.calls)
                with pytest.raises(ScopeDeniedToolError, match=required_scope) as denied:
                    await mcp.call_tool(name, arguments)
                assert denied.value.required_scopes == (required_scope,)
                assert len(respx.calls) == calls_before


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path", "required_scope"),
    [
        ("get", "/rest/api/userCalls", "tasks.read"),
        ("get", "/rest/api/userCalls/8", "tasks.read"),
        ("get", "/rest/api/user/CurrentId", "tasks.write"),
        ("post", "/rest/api/task", "tasks.write"),
    ],
)
@respx.mock
async def test_the_rest_client_refuses_task_paths_to_a_legacy_full_access_key(method, path, required_scope):
    _billing()
    respx.request(method.upper(), f"{BASE}{path}").mock(return_value=httpx.Response(200, json={}))
    client = make_client_with_resolved_runtime(DOMAIN, "mock-test-key", scopes=FULL_ACCESS_SCOPES)
    arguments = {"json": {}} if method == "post" else {}

    with pytest.raises(AuthError, match=required_scope) as denied:
        await getattr(client, method)(path, **arguments)

    assert denied.value.status_code == 403
    assert not respx.calls


def test_task_transport_paths_are_exact():
    assert required_scope_for_request("GET", "/rest/api/user/CurrentId") == "tasks.write"
    assert required_scope_for_request("GET", "/rest/api/user/9") == "users.read"
    assert required_scope_for_request("GET", "/rest/api/userCalls") == "tasks.read"
    assert required_scope_for_request("GET", "/rest/api/userCalls/8") == "tasks.read"
    assert required_scope_for_request("POST", "/rest/api/task") == "tasks.write"
    for method, path in (("PUT", "/rest/api/task/8"), ("DELETE", "/rest/api/task/8"),
                         ("POST", "/rest/api/userCalls/execCall"), ("GET", "/rest/api/userCalls/other")):
        assert required_scope_for_request(method, path) == REQUEST_NOT_MAPPED


@pytest.mark.asyncio
@pytest.mark.parametrize("http_status,row", [(200, ROW), (201, {**ROW, "pet_id": "999"}),
                                             (201, {**ROW, "dt": "2028-03-01 02:00:00"}),
                                             (201, {**ROW, "creator_id": {"name": "hidden"}})])
@respx.mock
async def test_task_write_requires_201_and_matching_scalar_task(http_status, row):
    _billing()
    _actor(9, 9)
    post = respx.post(f"{BASE}/rest/api/task").mock(return_value=httpx.Response(http_status, json=_list(row)))
    headers, runtime = _context(scopes=("tasks.write",))
    with headers, runtime:
        preview = (await mcp.call_tool("create_task", INPUT)).structured_content
        with pytest.raises(ToolError, match="outcome"):
            await mcp.call_tool("create_task", {**INPUT, "confirm": True, "confirmation": preview["confirmation"]})
    assert post.call_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "row",
    [
        pytest.param({**ROW, "note": "Unexpected synthetic note"}, id="changed"),
        pytest.param({key: value for key, value in ROW.items() if key != "note"}, id="missing"),
    ],
)
@respx.mock
async def test_task_write_with_unverified_note_has_unconfirmed_outcome(row, caplog):
    _billing()
    _actor(9, 9, 9)
    post = respx.post(f"{BASE}/rest/api/task").mock(return_value=httpx.Response(201, json=_list(row)))
    headers, runtime = _context(hidden=True)
    with headers, runtime:
        preview = (await mcp.call_tool("create_task", INPUT)).structured_content
        confirm = {**INPUT, "confirm": True, "confirmation": preview["confirmation"]}
        with pytest.raises(ToolError, match="outcome is unconfirmed") as failure:
            await mcp.call_tool("create_task", confirm)
        with pytest.raises(ToolError, match="(?i)confirmation"):
            await mcp.call_tool("create_task", confirm)
    assert post.call_count == 1
    for private in (INPUT["note"], "Unexpected synthetic note"):
        assert private not in str(failure.value)
        assert private not in caplog.text


@pytest.mark.asyncio
@respx.mock
async def test_task_accepts_a_note_of_250_characters():
    _billing()
    _actor(9, 9)
    note = "щ" * 250
    post = respx.post(f"{BASE}/rest/api/task").mock(
        return_value=httpx.Response(201, json=_list({**ROW, "note": note})),
    )
    inputs = {**INPUT, "note": note}
    headers, runtime = _context()
    with headers, runtime:
        preview = (await mcp.call_tool("create_task", inputs)).structured_content
        result = await mcp.call_tool("create_task", {**inputs, "confirm": True, "confirmation": preview["confirmation"]})
    assert result.structured_content["task"]["id"] == 8
    assert post.call_count == 1
    assert json.loads(post.calls[0].request.content)["note"] == note
    assert "note" not in result.structured_content["task"]


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [
    pytest.param({"pet_id": 990001}, id="pet"),
    pytest.param({"user_id": 990001}, id="employee"),
    pytest.param({"user_id": 0, "position_id": 990001}, id="position"),
    pytest.param({"clinic_id": 990001}, id="branch"),
])
@respx.mock
async def test_task_rejected_for_unknown_identifier_can_only_be_attempted_once(changes, monkeypatch):
    _billing()
    _actor(9, 9, 9)
    monkeypatch.setattr(vetmanager_client, "MAX_RETRIES_WRITE", 2)
    post = respx.post(f"{BASE}/rest/api/task").mock(
        return_value=httpx.Response(406, json={"message": "Synthetic upstream rejection details"}),
    )
    inputs = {**INPUT, **changes}
    headers, runtime = _context()
    with headers, runtime:
        preview = (await mcp.call_tool("create_task", inputs)).structured_content
        confirm = {**inputs, "confirm": True, "confirmation": preview["confirmation"]}
        with pytest.raises(ToolError, match=r"Task creation \(HTTP 406\)") as failure:
            await mcp.call_tool("create_task", confirm)
        with pytest.raises(ToolError, match="(?i)confirmation"):
            await mcp.call_tool("create_task", confirm)
    assert post.call_count == 1
    assert "Synthetic upstream rejection details" not in str(failure.value)


@pytest.mark.asyncio
@respx.mock
async def test_task_read_only_grant_and_scalar_projection(monkeypatch):
    _billing()
    listed = respx.get(f"{BASE}/rest/api/userCalls").mock(side_effect=[
        httpx.Response(200, json=_list(ROW)),
        httpx.Response(200, json=_list({**ROW, "status": {"name": "Synthetic nested owner"}})),
    ])
    record = respx.get(f"{BASE}/rest/api/userCalls/8").mock(side_effect=[
        httpx.Response(200, json={"success": True, "data": {"userCalls": ROW}}),
        httpx.Response(200, json={"success": True, "data": {"userCalls": {**ROW, "clinic_id": {"name": "hidden"}}}}),
    ])
    async def peek():
        return ("tasks.read",)

    with monkeypatch.context() as patches:
        tools = await _list_through_middleware(patches, http=True, peek=peek)
    names = {tool.name for tool in tools}
    assert {"get_tasks", "get_task_by_id"} <= names and "create_task" not in names
    headers, runtime = _context(author=False, scopes=("tasks.read",))
    with headers, runtime:
        result = (await mcp.call_tool("get_tasks", {})).structured_content
        card = (await mcp.call_tool("get_task_by_id", {"task_id": 8})).structured_content
        for task in (result["tasks"][0], card["task"]):
            assert task["note"] == ROW["note"] and task["exec_note"] == ROW["exec_note"]
            assert "pet" not in task
        with pytest.raises(ToolError, match="invalid date or status"):
            await mcp.call_tool("get_tasks", {})
        with pytest.raises(ToolError, match="Invalid Task identifier"):
            await mcp.call_tool("get_task_by_id", {"task_id": 8})
    assert listed.call_count == record.call_count == 2


@pytest.mark.asyncio
@respx.mock
async def test_task_confirmation_rejects_replaced_upstream_token_for_same_author():
    _billing()
    _actor(9, 9)
    post = respx.post(f"{BASE}/rest/api/task")
    headers, runtime = _context()
    with headers, runtime:
        preview = (await mcp.call_tool("create_task", INPUT)).structured_content
    headers, runtime = patch_runtime_credentials(
        DOMAIN, "other-mock-test-key", scopes=("tasks.write",), auth_mode=VETMANAGER_AUTH_MODE_USER_TOKEN,
    )
    with headers, runtime, pytest.raises(ToolError, match="(?i)confirmation"):
        await mcp.call_tool("create_task", {**INPUT, "confirm": True, "confirmation": preview["confirmation"]})
    assert not post.called


@pytest.mark.asyncio
@respx.mock
async def test_task_can_be_assigned_to_a_position_with_no_user():
    _billing()
    _actor(9, 9)
    assigned = {**ROW, "user_id": "0", "position_id": "18"}
    post = respx.post(f"{BASE}/rest/api/task").mock(return_value=httpx.Response(201, json=_list(assigned)))
    headers, runtime = _context(scopes=("tasks.write",))
    arguments = {key: value for key, value in INPUT.items() if key != "user_id"}
    arguments["position_id"] = 18
    with headers, runtime:
        preview = (await mcp.call_tool("create_task", arguments)).structured_content
        confirm = {**arguments, "confirm": True, "confirmation": preview["confirmation"]}
        result = (await mcp.call_tool("create_task", confirm)).structured_content
    assert result["task"]["position_id"] == 18
    body = json.loads(post.calls[0].request.content)
    assert body["position_id"] == 18 and "user_id" not in body


@pytest.mark.asyncio
@respx.mock
async def test_task_confirmation_rejects_replaced_oauth_access_subject():
    from runtime_auth import use_runtime_credentials
    from tests.runtime_factories import make_runtime_credentials

    _billing()
    _actor(9, 9)
    post = respx.post(f"{BASE}/rest/api/task")
    credentials = make_runtime_credentials(
        DOMAIN, "synthetic-oauth-upstream-user-token", auth_mode=VETMANAGER_AUTH_MODE_USER_TOKEN,
        scopes=("tasks.write",),
    )
    credentials.source = "oauth"
    credentials.auth_subject_type = "oauth_access_token"
    credentials.auth_subject_id = 32
    with use_runtime_credentials(credentials):
        preview = (await mcp.call_tool("create_task", INPUT)).structured_content
    credentials.auth_subject_id = 33
    with use_runtime_credentials(credentials), pytest.raises(ToolError, match="(?i)confirmation"):
        await mcp.call_tool("create_task", {**INPUT, "confirm": True, "confirmation": preview["confirmation"]})
    assert not post.called


@pytest.mark.asyncio
@respx.mock
async def test_task_pages_enforce_totals_and_stable_order_for_equal_deadlines():
    _billing()
    first = {**ROW, "id": "8"}
    second = {**ROW, "id": "9"}
    data = {"success": True, "data": {"userCalls": [first], "totalCount": 2}}
    next_data = {"success": True, "data": {"userCalls": [second], "totalCount": 2}}
    route = respx.get(f"{BASE}/rest/api/userCalls").mock(side_effect=[
        httpx.Response(200, json=data),
        httpx.Response(200, json=next_data),
        httpx.Response(200, json=_list(second, first)),
        httpx.Response(200, json=_list(first, first)),
        httpx.Response(200, json=_list(second)),
        httpx.Response(200, json=data),
        httpx.Response(200, json={"success": True, "data": {"userCalls": [], "totalCount": 2}}),
    ])
    headers, runtime = _context(scopes=("tasks.read",))
    with headers, runtime:
        page_one = (await mcp.call_tool("get_tasks", {"limit": 1})).structured_content
        page_two = (await mcp.call_tool("get_tasks", {"limit": 1, "offset": 1})).structured_content
        assert [page["tasks"][0]["id"] for page in (page_one, page_two)] == [8, 9]
        assert all(page["total_count"] == 2 for page in (page_one, page_two))
        for _ in range(2):
            with pytest.raises(ToolError, match="order"):
                await mcp.call_tool("get_tasks", {})
        with pytest.raises(ToolError, match="page"):
            await mcp.call_tool("get_tasks", {"offset": 1})
        with pytest.raises(ToolError, match="page"):
            await mcp.call_tool("get_tasks", {"limit": 2})
        with pytest.raises(ToolError, match="page"):
            await mcp.call_tool("get_tasks", {"offset": 1})
    assert [call.request.url.params["offset"] for call in route.calls[:2]] == ["0", "1"]
    assert json.loads(route.calls[0].request.url.params["sort"]) == [
        {"property": "dt", "direction": "ASC"}, {"property": "id", "direction": "ASC"},
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("filters", [
    {"pet_id": 25}, {"user_id": 5}, {"position_id": 5}, {"clinic_id": 5},
    {"creator_id": 5}, {"status": "called"}, {"date_from": "2028-03-01"}, {"date_to": "2028-02-28"},
])
@respx.mock
async def test_task_list_rejects_rows_outside_requested_filters(filters):
    _billing()
    respx.get(f"{BASE}/rest/api/userCalls").mock(return_value=httpx.Response(200, json=_list(ROW)))
    headers, runtime = _context(scopes=("tasks.read",))
    with headers, runtime, pytest.raises(ToolError, match="requested filters"):
        await mcp.call_tool("get_tasks", filters)


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["creator_id", "clinic_id", "user_id", "position_id"])
@respx.mock
async def test_task_read_requires_explicit_identifier_fields(field):
    _billing()
    record = {key: value for key, value in ROW.items() if key != field}
    respx.get(f"{BASE}/rest/api/userCalls/8").mock(return_value=httpx.Response(
        200, json={"success": True, "data": {"userCalls": record}},
    ))
    headers, runtime = _context(scopes=("tasks.read",))
    with headers, runtime, pytest.raises(ToolError, match="missing an identifier"):
        await mcp.call_tool("get_task_by_id", {"task_id": 8})


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["get_tasks", "get_task_by_id"])
@respx.mock
async def test_task_read_rejects_redirect_with_well_formed_payload(name):
    _billing()
    if name == "get_tasks":
        path, arguments, payload = "userCalls", {}, _list(ROW)
    else:
        path, arguments = "userCalls/8", {"task_id": 8}
        payload = {"success": True, "data": {"userCalls": ROW}}
    respx.get(f"{BASE}/rest/api/{path}").mock(return_value=httpx.Response(302, json=payload))
    headers, runtime = _context(scopes=("tasks.read",))
    with headers, runtime, pytest.raises(ToolError, match="read status"):
        await mcp.call_tool(name, arguments)


@pytest.mark.asyncio
@pytest.mark.parametrize("deadline", ["2028-02-29 02:00:00+01:00", "2028-02-29 02:00:00.123456"])
@respx.mock
async def test_task_read_rejects_noncanonical_deadlines(deadline):
    _billing()
    respx.get(f"{BASE}/rest/api/userCalls").mock(return_value=httpx.Response(
        200, json=_list({**ROW, "dt": deadline}),
    ))
    headers, runtime = _context(scopes=("tasks.read",))
    with headers, runtime, pytest.raises(ToolError, match="invalid date"):
        await mcp.call_tool("get_tasks", {})


@pytest.mark.asyncio
@pytest.mark.parametrize("confirm_value", [1, "yes"])
@respx.mock
async def test_task_confirm_requires_json_boolean_before_consuming_preview(confirm_value):
    _billing()
    actor = _actor(9, 9)
    post = respx.post(f"{BASE}/rest/api/task").mock(return_value=httpx.Response(201, json=_list(ROW)))
    headers, runtime = _context()
    with headers, runtime:
        async with Client(mcp) as client:
            preview = (await client.call_tool("create_task", INPUT)).structured_content
            confirm = {**INPUT, "confirmation": preview["confirmation"]}
            invalid = await client.call_tool("create_task", {**confirm, "confirm": confirm_value},
                                             raise_on_error=False)
            assert invalid.is_error
            assert "create_task inputSchema" in invalid.content[0].text
            assert actor.call_count == 1
            assert not post.called
            saved = await client.call_tool("create_task", {**confirm, "confirm": True})
            assert not saved.is_error
    assert post.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_task_list_distinguishes_omitted_branch_from_zero():
    _billing()
    assigned = {**ROW, "id": "9", "clinic_id": "4"}
    route = respx.get(f"{BASE}/rest/api/userCalls").mock(side_effect=[
        httpx.Response(200, json=_list(ROW, assigned)),
        httpx.Response(200, json=_list(ROW)),
    ])
    headers, runtime = _context(scopes=("tasks.read",))
    with headers, runtime:
        all_branches = (await mcp.call_tool("get_tasks", {})).structured_content
        no_branch = (await mcp.call_tool("get_tasks", {"clinic_id": 0})).structured_content
        with pytest.raises(ToolError, match="inputSchema"):
            await mcp.call_tool("get_tasks", {"clinic_id": None})
    assert [row["clinic_id"] for row in all_branches["tasks"]] == [0, 4]
    assert [row["clinic_id"] for row in no_branch["tasks"]] == [0]
    all_filters, unassigned_filters = [json.loads(call.request.url.params["filter"]) for call in route.calls]
    assert not any(item["property"] == "clinic_id" for item in all_filters)
    assert {"property": "clinic_id", "operator": "=", "value": "0"} in unassigned_filters


@pytest.mark.asyncio
@respx.mock
async def test_task_list_zero_branch_rejects_assigned_rows():
    _billing()
    respx.get(f"{BASE}/rest/api/userCalls").mock(return_value=httpx.Response(
        200, json=_list({**ROW, "clinic_id": "4"}),
    ))
    headers, runtime = _context(scopes=("tasks.read",))
    with headers, runtime, pytest.raises(ToolError, match="requested filters"):
        await mcp.call_tool("get_tasks", {"clinic_id": 0})
