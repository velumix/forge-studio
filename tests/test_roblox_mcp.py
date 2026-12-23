"""Targeted tests for the unified Roblox Studio MCP bridge (scripts + models)."""

import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from forge import server, studio

PLACE_EDIT = {
    "id": "studio-1",
    "mode": "Edit",
    "name": "ViceCityPlace",
    "placeId": 1001,
    "universeId": 2002,
    "persistedToCloud": True,
}
PLACE_PLAY = PLACE_EDIT | {"id": "studio-2", "mode": "Play", "name": "Testing"}


def _resp(text, *, error=False):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        isError=error,
    )


def _mock_session(monkeypatch, responses):
    client = SimpleNamespace(call_tool=AsyncMock(side_effect=responses))

    @asynccontextmanager
    async def fake_session():
        yield client

    monkeypatch.setattr(studio, "session", fake_session)
    return client


def test_luau_long_string_and_path_splitting():
    tricky = "\nlocal a = [=[hello]=]\nprint('ok]')"
    encoded = studio.luau_long_string(tricky)
    assert encoded.startswith("[==[\n") and encoded.endswith("]==]")
    assert tricky in encoded

    assert studio.split_instance_path("game/ServerScriptService/Doors/Open") == [
        "ServerScriptService",
        "Doors",
        "Open",
    ]
    assert studio.split_instance_path("Workspace.GrandHotel") == [
        "Workspace",
        "GrandHotel",
    ]
    with pytest.raises(ValueError):
        studio.split_instance_path("game")


def test_resolve_studio_auto_selects_sole_edit_and_rejects_ambiguous():
    client = SimpleNamespace(
        call_tool=AsyncMock(
            side_effect=[
                _resp(json.dumps({"studios": [PLACE_EDIT, PLACE_PLAY]})),
                _resp("- Current Studio Mode: Edit\n- Available DataModels: Edit"),
            ]
        )
    )
    resolved = asyncio.run(studio.resolve_studio(client, require_edit=True))
    assert resolved["id"] == PLACE_EDIT["id"]

    # Ambiguous when two Edit places are open and no studio_id is given.
    client2 = SimpleNamespace(
        call_tool=AsyncMock(
            side_effect=[
                _resp(
                    json.dumps(
                        {"studios": [PLACE_EDIT, PLACE_EDIT | {"id": "studio-3"}]}
                    )
                )
            ]
        )
    )
    with pytest.raises(RuntimeError, match="Multiple Studio windows"):
        asyncio.run(studio.resolve_studio(client2, require_edit=True))


def test_mutations_require_explicit_confirmation():
    with pytest.raises(PermissionError, match="confirmed=True"):
        asyncio.run(
            studio.write_script("ServerScriptService/Main", "print('hi')", confirmed=False)
        )
    with pytest.raises(PermissionError, match="confirmed=True"):
        asyncio.run(
            studio.patch_script(
                "ServerScriptService/Main",
                [{"target": "a", "replacement": "b"}],
                confirmed=False,
            )
        )
    with pytest.raises(PermissionError, match="confirmed=True"):
        asyncio.run(
            studio.modify_instance("Workspace/Box", action="delete", confirmed=False)
        )
    with pytest.raises(PermissionError, match="confirmed=True"):
        asyncio.run(studio.insert_marketplace_asset(123456, confirmed=False))
    with pytest.raises(PermissionError, match="confirmed=True"):
        asyncio.run(studio.run_luau("print(1)", confirmed=False))
    with pytest.raises(PermissionError, match="confirmed=True"):
        asyncio.run(studio.playtest("play", confirmed=False))


def test_write_and_patch_script_with_undo_recording(monkeypatch):
    # First call: read_script inside patch_script; second call: write_script with patched source.
    read_payload = json.dumps(
        {
            "path": "ServerScriptService/Doors/Controller",
            "class": "Script",
            "enabled": True,
            "source": "local SPEED = 12\nprint(SPEED)\n",
        }
    )
    write_payload = json.dumps(
        {
            "path": "ServerScriptService/Doors/Controller",
            "class": "Script",
            "created": False,
            "bytes": 30,
        }
    )
    client = _mock_session(
        monkeypatch,
        [
            _resp(json.dumps({"studios": [PLACE_EDIT]})),
            _resp(read_payload),
            _resp(json.dumps({"studios": [PLACE_EDIT]})),
            _resp("- Current Studio Mode: Edit\n- Available DataModels: Edit"),
            _resp(write_payload),
        ],
    )
    res = asyncio.run(
        studio.patch_script(
            "ServerScriptService/Doors/Controller",
            [{"target": "local SPEED = 12", "replacement": "local SPEED = 24"}],
            confirmed=True,
        )
    )
    assert res["edits_applied"] == 1
    assert res["path"] == "ServerScriptService/Doors/Controller"
    # Verify ChangeHistoryService undo wrapper and updated Luau source were sent.
    write_call = client.call_tool.await_args_list[-1]
    assert write_call.args[0] == "execute_luau"
    sent_code = write_call.kwargs["arguments"]["code"]
    assert "TryBeginRecording" in sent_code
    assert "local SPEED = 24" in sent_code


def test_patch_script_rejects_missing_or_ambiguous_target(monkeypatch):
    read_payload = json.dumps(
        {
            "path": "ReplicatedStorage/Util",
            "class": "ModuleScript",
            "source": "local x = 1\nlocal x = 1\n",
        }
    )
    _mock_session(
        monkeypatch,
        [_resp(json.dumps({"studios": [PLACE_EDIT]})), _resp(read_payload)],
    )
    with pytest.raises(ValueError, match="matched 2 times"):
        asyncio.run(
            studio.patch_script(
                "ReplicatedStorage/Util",
                [{"target": "local x = 1", "replacement": "local x = 2"}],
                confirmed=True,
            )
        )


def test_modify_instance_and_insert_asset_and_playtest(monkeypatch):
    client = _mock_session(
        monkeypatch,
        [
            # modify_instance
            _resp(json.dumps({"studios": [PLACE_EDIT]})),
            _resp("- Current Studio Mode: Edit\n- Available DataModels: Edit"),
            _resp(json.dumps({"action": "update", "name": "Tower", "class": "Model", "parent": "Workspace"})),
            # insert_marketplace_asset
            _resp(json.dumps({"studios": [PLACE_EDIT]})),
            _resp("- Current Studio Mode: Edit\n- Available DataModels: Edit"),
            _resp(json.dumps({"asset_id": 987654, "name": "Lamp", "class": "Model", "parent": "Workspace", "descendants": 4})),
            # playtest
            _resp(json.dumps({"studios": [PLACE_EDIT]})),
            _resp("Started playtest"),
        ],
    )
    mod = asyncio.run(
        studio.modify_instance(
            "Workspace/OldTower",
            new_name="Tower",
            position=(10, 0, -5),
            attributes={"Owner": "Forge"},
            add_tags=["Building"],
            confirmed=True,
        )
    )
    assert mod["name"] == "Tower"

    ins = asyncio.run(
        studio.insert_marketplace_asset(
            "rbxassetid://987654", position=(0, 5, 0), name="Lamp", confirmed=True
        )
    )
    assert ins["asset_id"] == 987654

    pt = asyncio.run(studio.playtest("play", confirmed=True))
    assert pt["action"] == "play"
    assert client.call_tool.await_args_list[-1].args[0] == "start_stop_play"


def test_mcp_server_registers_all_roblox_tools_and_annotations():
    tools = {t.name: t for t in asyncio.run(server.app.list_tools())}
    expected_read = {
        "roblox_list_studios",
        "roblox_explore_tree",
        "roblox_inspect_instance",
        "roblox_read_script",
        "roblox_search_scripts",
        "roblox_console",
        "roblox_screenshot",
    }
    expected_update = {
        "roblox_write_script",
        "roblox_patch_script",
        "roblox_insert_asset",
        "roblox_send_forge_model",
        "roblox_playtest",
    }
    expected_mutate = {
        "roblox_modify_instance",
        "roblox_execute_luau",
    }
    for name in expected_read:
        assert tools[name].annotations == server.READ
    for name in expected_update:
        assert tools[name].annotations == server.UPDATE
    for name in expected_mutate:
        assert tools[name].annotations == server.STUDIO_MUTATE
