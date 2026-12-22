"""Exercise the Studio boundary without starting Studio or executing Luau."""

import asyncio
import json
import sys
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, call

import pytest

from forge import studio

PLACE = {
    "id": "instance-1",
    "mode": "Edit",
    "name": "Example",
    "placeId": 123,
    "universeId": 456,
    "persistedToCloud": True,
}


def response(text, error=False):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        isError=error,
    )


def client_for(studios, result=None):
    results = [response(json.dumps({"studios": studios}))]
    if result:
        results.append(
            response("- Current Studio Mode: Edit\n- Available DataModels: Edit")
        )
        results.append(result)
    return SimpleNamespace(call_tool=AsyncMock(side_effect=results))


def test_request_only_lists_studios(monkeypatch):
    studios = [PLACE, PLACE | {"id": "instance-2", "mode": "Play"}]
    client = client_for(studios)

    @asynccontextmanager
    async def fake_session():
        yield client

    monkeypatch.setattr(studio, "session", fake_session)
    assert asyncio.run(studio.request()) == studios
    client.call_tool.assert_awaited_once_with("list_roblox_studios", arguments={})


@pytest.mark.parametrize(
    "changed",
    [
        [],
        [PLACE | {"id": "instance-2"}],
        [PLACE | {"mode": "Play"}],
        [PLACE | {"name": "Other"}],
        [PLACE | {"placeId": 124}],
        [PLACE | {"universeId": 1}],
        [PLACE | {"file": "file.rbxl"}],
        [PLACE | {"persistedToCloud": False}],
    ],
)
def test_rejects_changed_target(changed):
    client = client_for(changed)
    with pytest.raises(RuntimeError, match="target changed"):
        asyncio.run(studio.perform(client, PLACE, "source"))
    assert client.call_tool.await_count == 1


@pytest.mark.parametrize(
    "studios", [None, [PLACE, PLACE], [{"name": "Missing ID"}], ["invalid"]]
)
def test_rejects_invalid_or_ambiguous_studio_list(studios):
    client = client_for(studios)
    with pytest.raises(RuntimeError, match="Invalid Studio list"):
        asyncio.run(studio.perform(client, PLACE, "source"))
    assert client.call_tool.await_count == 1


def test_sends_once_to_confirmed_instance():
    result = 'Result: "Forge created Test (2) (35 parts)"'
    client = client_for(
        [PLACE | {"id": "other"}, PLACE | {"state": "Updated"}], response(result)
    )
    assert asyncio.run(studio.perform(client, PLACE, "source")) == result
    assert client.call_tool.await_args_list == [
        call("list_roblox_studios", arguments={}),
        call("get_studio_state", arguments={"studio_id": PLACE["id"]}),
        call(
            "execute_luau",
            arguments={
                "studio_id": PLACE["id"],
                "datamodel_type": "Edit",
                "code": "source",
                "timeout": 45,
            },
        ),
    ]


@pytest.mark.parametrize(
    "result, error",
    [
        (response("Denied", error=True), "Denied"),
        (response('error at return "Forge created " .. model.Name'), "Check Explorer"),
        (response(""), "Check Explorer"),
    ],
)
def test_ambiguous_execution_is_never_retried(result, error):
    client = client_for([PLACE], result)
    with pytest.raises(RuntimeError, match=error):
        asyncio.run(studio.perform(client, PLACE, "source"))
    assert client.call_tool.await_count == 3


def test_no_write_if_edit_mode_changes_during_review():
    client = client_for([PLACE])
    client.call_tool.side_effect = [
        response(json.dumps({"studios": [PLACE]})),
        response("- Current Studio Mode: Play\n- Available DataModels: Edit, Client"),
    ]
    with pytest.raises(RuntimeError, match="no longer ready"):
        asyncio.run(studio.perform(client, PLACE, "source"))
    assert client.call_tool.await_count == 2


def test_only_local_executable_override(monkeypatch, tmp_path):
    monkeypatch.setenv("FORGE_STUDIO_MCP", "some command")
    with pytest.raises(ValueError):
        studio.launcher()
    exe = tmp_path / "StudioMCP.exe"
    exe.touch()
    monkeypatch.setenv("FORGE_STUDIO_MCP", str(exe))
    params = studio.launcher()
    assert params.command == str(exe)
    assert params.env is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows launcher")
def test_launcher_handles_spaces_and_metacharacters(monkeypatch, tmp_path):
    root = tmp_path / "Data & Files"
    bat = root / "Roblox" / "mcp.bat"
    bat.parent.mkdir(parents=True)
    bat.touch()
    monkeypatch.setenv("LOCALAPPDATA", str(root))
    monkeypatch.delenv("FORGE_STUDIO_MCP", raising=False)
    params = studio.launcher()
    assert params.cwd == bat.parent
    assert params.args == ["/d", "/c", r".\mcp.bat"]


def test_grouped_errors_show_actionable_message():
    exc = ExceptionGroup(
        "Transport", [ExceptionGroup("Session", [RuntimeError("Denied")])]
    )
    assert studio.error_text(exc) == "Denied"
