"""Attachment inventory is derived only from each tool's visible card HTML."""
import pytest

from server import mcp
from tests.runtime_factories import patch_runtime_credentials
from vetmanager_client import VetmanagerClient

_PROXY = "https://files.vetmanager2.ru/vetmanager-public-user-files/testclinic/var/downloads"
_LEGACY = "https://vetmanager-public-user-files.s3.amazonaws.com/testclinic/var/downloads"
_PHOTO = f"{_PROXY}/photo.jpeg?size=large&size=large"
_AUDIO = f"{_PROXY}/sound.mp3"
_OPAQUE = f"{_PROXY}/opaque"
_DESCRIPTION = (
    f'<a href="{_PHOTO.replace("&", "&amp;")}">Photo</a><img src="{_PHOTO}">'
    f'<a href="{_AUDIO}">Recording</a><img src="{_OPAQUE}" alt="">'
    f'<img src="{_PROXY}/decoration.jpg" role="presentation"><img src="/icons/checkbox.png">'
    f'<a href="{_PROXY}/bad.pdf?next=https%253A%252F%252Fexample.com">Nested</a>'
    f'<a href="{_PROXY}/../bad.pdf">Traversal</a><a href="{_PROXY}/part%2fother.pdf">Separator</a>'
    f'<a href="{_PROXY.replace("files.vetmanager2.ru", "files.vetmanager2.ru.example.com")}/lookalike">Bad</a>'
    f'<a href="{_PROXY.replace("/testclinic/", "/otherclinic/")}/foreign">Bad</a>'
    f'<a href="{_PROXY.replace("https:", "http:")}/insecure">Bad</a>'
)


@pytest.mark.asyncio
@pytest.mark.parametrize("tool_name", ["get_medical_card_by_id", "get_pet_discharge_history"])
async def test_visible_files_are_deduplicated_in_both_tools(monkeypatch, tool_name, caplog):
    card = {"id": 5, "description": _DESCRIPTION}

    async def get(_client, path, **_kwargs):
        assert path == "/rest/api/MedicalCards/5"
        return {"data": {"medicalCards": card.copy()}}

    async def history(*_args, **_kwargs):
        return {"medical_cards": {"records": [card.copy()], "complete": True, "gaps": []},
                "complete": True, "gaps": []}

    monkeypatch.setattr(VetmanagerClient, "get", get)
    monkeypatch.setattr("tools.discharge_history.fetch_history", history)
    credentials = patch_runtime_credentials("testclinic", "test-key-mock", is_depersonalized=True)
    with credentials[0], credentials[1]:
        if tool_name == "get_medical_card_by_id":
            result = (await mcp.call_tool(tool_name, {"card_id": 5})).structured_content
            actual = result["data"]["medicalCards"]
        else:
            result = (await mcp.call_tool(tool_name, {
                "pet_id": 7, "date_from": "2026-01-10", "date_to": "2026-01-20",
            })).structured_content
            actual = result["medical_cards"]["records"][0]
            assert result["medical_cards"]["complete"] is False
            assert result["gaps"] == ["medical_cards:5:attachment_unread"]

    assert actual["description"] == _DESCRIPTION
    assert actual["attachments_status"] == "checked"
    assert actual["attachments"] == [
        {"url": _PHOTO, "kind": "image", "format": "jpeg"},
        {"url": _AUDIO, "kind": "audio", "format": "mp3"},
        {"url": _OPAQUE, "kind": "file", "format": None},
    ]
    assert _PHOTO not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize(("description", "status", "attachments"), [
    ('<img src="/checkbox.png">', "checked", []),
    (None, "source_unavailable", None),
    ("x" * (256 * 1024 + 1), "limit_reached", None),
    (f'<a href="{_PROXY}/file">file</a>' * 257, "limit_reached", None),
    (f'<a href="{_LEGACY}/file.pdf">legacy</a>', "unsupported_source", None),
    (f'<a href="{_PROXY}/file?%74oken=synthetic">private</a>', "restricted", None),
    (f'<a href="{_PROXY}/file?pass%77ord=synthetic">private</a>', "restricted", None),
    (f'<a href="{_PROXY.replace("https://", "https://fictional@")}/file">private</a>',
     "restricted", None),
], ids=["icon", "missing", "html-limit", "link-limit", "legacy", "query-auth", "query-password", "userinfo"])
async def test_attachment_check_states(monkeypatch, description, status, attachments):
    async def get(_client, _path, **_kwargs):
        return {"data": {"medicalCards": {"id": 5, "description": description}}}

    monkeypatch.setattr(VetmanagerClient, "get", get)
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock")
    with headers, runtime:
        response = await mcp.call_tool("get_medical_card_by_id", {"card_id": 5})
    card = response.structured_content["data"]["medicalCards"]
    assert card["attachments_status"] == status
    assert card["attachments"] == attachments


@pytest.mark.asyncio
async def test_parser_failure_preserves_discharge_records(monkeypatch):
    async def history(*_args, **_kwargs):
        return {"medical_cards": {"records": [{"id": 5, "description": "Stored clinical text"}],
                                  "complete": True, "gaps": []},
                "complete": True, "gaps": []}

    def malformed_decl(*_args):
        raise AssertionError("Synthetic parser failure")

    monkeypatch.setattr("tools.discharge_history.fetch_history", history)
    monkeypatch.setattr("tools.medical_card_attachments._Links.feed", malformed_decl)
    headers, runtime = patch_runtime_credentials("testclinic", "test-key-mock")
    with headers, runtime:
        response = await mcp.call_tool("get_pet_discharge_history", {
            "pet_id": 7, "date_from": "2026-01-10", "date_to": "2026-01-20",
        })
    body = response.structured_content
    card = body["medical_cards"]["records"][0]
    assert card["description"] == "Stored clinical text"
    assert card["attachments"] is None
    assert card["attachments_status"] == "source_unavailable"
    assert body["complete"] is False
    assert body["gaps"] == ["medical_cards:5:attachments_source_unavailable"]
