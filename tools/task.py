"""Task tools backed by the Vetmanager task and task-read endpoints."""

from datetime import date, datetime
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field, StrictBool

from auth.context import VETMANAGER_AUTH_MODE_USER_TOKEN
from exceptions import ToolInputError, VetmanagerError, reportable_error
from filters import build_list_query_params, eq, gte, lte
from pet_status_confirmation import TTL, consume, issue
from runtime_auth import get_current_runtime_credentials
from validators import LimitParam
from vetmanager_client import VetmanagerClient

_CREATE = "/rest/api/task"
_READ = "/rest/api/userCalls"
_ACTOR = "/rest/api/user/CurrentId"
_PURPOSE = "task-create"
_IDS = ("id", "pet_id", "creator_id", "user_id", "position_id", "clinic_id")
_SORT = [{"property": "dt", "direction": "ASC"}, {"property": "id", "direction": "ASC"}]
_STATUS = {"save", "called", "deleted"}
_UNCONFIRMED = (
    "Task creation outcome is unconfirmed. Verify the task in Vetmanager or look for it "
    "with get_tasks if you have read access. Do not repeat the POST based on an empty list."
)

PositiveId = Annotated[int, Field(strict=True, gt=0)]
OptionalId = Annotated[int, Field(strict=True, ge=0)]


def _integer(value) -> int:
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 20:
        return int(value)
    raise reportable_error("Invalid Task identifier in the upstream response.")


def _date(value: str) -> str:
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise ToolInputError("Task dates must be calendar dates in YYYY-MM-DD format.")


def _data(payload) -> dict:
    if isinstance(payload, dict) and payload.get("success") is True and isinstance(payload.get("data"), dict):
        return payload["data"]
    raise reportable_error("Invalid Task response from Vetmanager.")


def _project(record, *, include_text: bool) -> dict:
    if not isinstance(record, dict) or record.get("type") != "task":
        raise reportable_error("Task response contains a record of another type.")
    if any(key not in record for key in _IDS):
        raise reportable_error("Task response is missing an identifier.")
    result = {key: _integer(record[key]) for key in _IDS[:3]}
    for key in _IDS[3:]:
        value = record[key]
        result[key] = 0 if value is None else _integer(value)
    if not result["id"] or not result["pet_id"]:
        raise reportable_error("Task response is missing an identifier.")
    deadline = record.get("dt")
    status = record.get("status")
    if not isinstance(status, str) or status not in _STATUS or not isinstance(deadline, str) or len(deadline) != 19:
        raise reportable_error("Task response contains an invalid date or status.")
    try:
        if datetime.fromisoformat(deadline).isoformat(sep=" ") != deadline:
            raise ValueError
    except ValueError:
        raise reportable_error("Task response contains an invalid date.") from None
    result.update(type="task", dt=deadline, status=status)
    if include_text:
        for field in ("note", "exec_note"):
            text = record.get(field)
            if text is not None:
                if not isinstance(text, str):
                    raise reportable_error("Task response contains invalid text.")
                result[field] = text
    return result


async def _read_tasks(path: str, **kwargs) -> dict:
    client = VetmanagerClient()
    try:
        payload = await client.get(path, cache=False, **kwargs)
    except (VetmanagerError, ValueError):
        raise reportable_error("Task could not be read from Vetmanager.") from None
    if client.last_response_status_code != 200:
        raise reportable_error("Invalid Task read status from Vetmanager.")
    return _data(payload)


async def _author(client: VetmanagerClient) -> int:
    credentials = get_current_runtime_credentials()
    if credentials is None or credentials.vetmanager_auth.auth_mode != VETMANAGER_AUTH_MODE_USER_TOKEN:
        raise ToolInputError("Connect Vetmanager with a user token to create Tasks.")
    try:
        response = await client.get(_ACTOR, cache=False)
        if (
            client.last_response_status_code == 200
            and isinstance(response, dict)
            and set(response) == {"user_id"}
        ):
            author = _integer(response["user_id"])
            if author:
                return author
    except (VetmanagerError, ToolError, ValueError):
        pass
    raise ToolInputError("The Vetmanager user token did not identify a Task author.")


async def _create(client: VetmanagerClient, body: dict) -> dict:
    try:
        payload = await client.post(_CREATE, json=body, retry=False)
    except VetmanagerError as exc:
        if exc.status_code in {400, 401, 403, 404, 406, 422}:
            raise ToolInputError(f"Vetmanager rejected Task creation (HTTP {exc.status_code}).") from None
        raise reportable_error(_UNCONFIRMED) from None
    except ValueError:
        raise reportable_error(_UNCONFIRMED) from None
    try:
        if client.last_response_status_code != 201:
            raise reportable_error(_UNCONFIRMED)
        data = _data(payload)
        rows = data.get("userCalls")
        if _integer(data.get("totalCount")) != 1 or not isinstance(rows, list) or len(rows) != 1:
            raise reportable_error(_UNCONFIRMED)
        row = rows[0]
        if not isinstance(row, dict) or row.get("note") != body["note"]:
            raise reportable_error(_UNCONFIRMED)
        task = _project(row, include_text=False)
        if (
            task["status"] != "save"
            or task["dt"][:10] != body["dt"]
            or any(task[key] != body.get(key, 0) for key in _IDS if key != "id")
        ):
            raise reportable_error(_UNCONFIRMED)
    except ToolError:
        raise reportable_error(_UNCONFIRMED) from None
    return {"task": task}


def register(mcp: FastMCP) -> None:
    @mcp.tool
    async def create_task(
        pet_id: PositiveId,
        dt: str,
        note: str,
        user_id: OptionalId = 0,
        position_id: OptionalId = 0,
        clinic_id: OptionalId = 0,
        confirm: StrictBool = False,
        confirmation: str = "",
    ) -> dict:
        """Preview or confirm creation of a Task for a pet using a Vetmanager user token.

        Domain synonyms: создать задачу, поручение, задача по питомцу.

        First call without confirmation. Show the user the exact note you sent,
        due date, pet, proposed author, branch and assignee. Confirm with the same
        fields and the token from that preview. The server verifies the token
        and fields; the assistant is responsible for getting the user's consent.

        Args:
            pet_id: Numeric ID of the pet.
            dt: Due date in YYYY-MM-DD format.
            note: Description of the task, up to 250 characters.
            user_id: Assigned employee ID. Set exactly one of user_id and position_id.
            position_id: Assigned job position ID. Set exactly one assignee.
            clinic_id: Branch ID, or zero to omit a branch.
            confirm: True after the user approves the proposed task.
            confirmation: Single-use token from the preview.
        """
        _date(dt)
        if bool(user_id) == bool(position_id):
            raise ToolInputError("Set exactly one of user_id or position_id.")
        if not note.strip() or len(note) > 250 or any(
            ord(char) > 0xFFFF or 0xD800 <= ord(char) <= 0xDFFF for char in note
        ):
            raise ToolInputError("Task descriptions require 1 to 250 characters without four-byte symbols.")
        if bool(confirm) != bool(confirmation):
            raise ToolInputError("Confirm using the token from the exact Task preview.")
        client = VetmanagerClient()
        creator_id = await _author(client)
        body = {
            "type": "task", "pet_id": pet_id, "creator_id": creator_id,
            "dt": dt, "note": note, "clinic_id": clinic_id,
        }
        assignee = {"user_id": user_id} if user_id else {"position_id": position_id}
        body.update(assignee)
        if not confirm:
            return {
                "pet_id": pet_id, "creator_id": creator_id, "dt": dt,
                "clinic_id": clinic_id, **assignee, "expires_in_seconds": TTL,
                "confirmation": issue(body, purpose=_PURPOSE),
            }
        consume(confirmation, body, purpose=_PURPOSE)
        return await _create(client, body)

    @mcp.tool
    async def get_tasks(
        date_from: str = "",
        date_to: str = "",
        pet_id: OptionalId = 0,
        user_id: OptionalId = 0,
        position_id: OptionalId = 0,
        creator_id: OptionalId = 0,
        clinic_id: OptionalId = Field(default_factory=lambda: None),
        status: str = "",
        limit: LimitParam = 20,
        offset: OptionalId = 0,
    ) -> dict:
        """List Tasks by due date, pet, assignment, creator, branch or status.

        Domain synonyms: список задач, найти поручения, задачи по питомцу.

        Dates use YYYY-MM-DD and include both endpoints. Results sort by due date
        then Task ID. Offset and limit select a page. Omit clinic_id to include all
        branches, or set clinic_id to 0 for tasks without a branch.
        """
        filters = [eq("type", "task")]
        if date_from:
            filters.append(gte("dt", _date(date_from) + " 00:00:00"))
        if date_to:
            filters.append(lte("dt", _date(date_to) + " 23:59:59"))
        if date_from and date_to and date_from > date_to:
            raise ToolInputError("date_from must be on or before date_to.")
        if status and status not in _STATUS:
            raise ToolInputError("Task status must be save, called or deleted.")
        criteria = {
            "pet_id": pet_id, "user_id": user_id, "position_id": position_id,
            "creator_id": creator_id,
        }
        criteria = {key: value for key, value in criteria.items() if value}
        if clinic_id is not None:
            criteria["clinic_id"] = clinic_id
        if status:
            criteria["status"] = status
        filters.extend(eq(key, str(value)) for key, value in criteria.items())
        params = build_list_query_params(limit=limit, offset=offset, sort=_SORT, filters=filters)
        data = await _read_tasks(_READ, params=params)
        rows = data.get("userCalls")
        total = _integer(data.get("totalCount"))
        if not isinstance(rows, list) or len(rows) != min(limit, max(0, total - offset)):
            raise reportable_error("Invalid Task page from Vetmanager.")
        include_text = not get_current_runtime_credentials().is_depersonalized
        tasks = [_project(row, include_text=include_text) for row in rows]
        for task in tasks:
            deadline = task["dt"][:10]
            if ((date_from and deadline < date_from) or (date_to and deadline > date_to)
                    or any(task[key] != value for key, value in criteria.items())):
                raise reportable_error("Task response does not match the requested filters.")
        order = [(task["dt"], task["id"]) for task in tasks]
        if order != sorted(order) or len({task["id"] for task in tasks}) != len(tasks):
            raise reportable_error("Invalid Task order from Vetmanager.")
        return {"tasks": tasks, "total_count": total}

    @mcp.tool
    async def get_task_by_id(task_id: PositiveId) -> dict:
        """Get the Task with the given ID, including deadline and assignment.

        Domain synonyms: карточка задачи, поручение по ID, сведения о задаче.

        Args:
            task_id: Unique numeric ID of the Task.
        """
        data = await _read_tasks(f"{_READ}/{task_id}")
        include_text = not get_current_runtime_credentials().is_depersonalized
        task = _project(data.get("userCalls"), include_text=include_text)
        if task["id"] != task_id:
            raise reportable_error("Task response does not match the requested ID.")
        return {"task": task}
