"""Blueprint authoring over MCP and the same desktop-facing persistence path."""

import asyncio
import json
from copy import deepcopy
from unittest.mock import Mock

import pytest
import yaml
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import ImageContent
from pydantic import AnyUrl

from forge import blueprint, core, server
from forge.blueprint.patcher import apply_patch


@pytest.fixture
def document(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "DB", tmp_path / "data" / "projects.db")
    monkeypatch.setattr(server, "RENDER_DIR", tmp_path / "renders")
    monkeypatch.setattr(server, "notify_desktop", Mock())
    return blueprint.generator.defaults()


def test_portable_yaml_and_atomic_json_patch(document, tmp_path):
    path = blueprint.write_file(tmp_path / "palm", document)
    assert path.name == "palm.forge.json" and blueprint.read_file(path) == document
    assert blueprint.parse(yaml.safe_dump(document)) == document
    with pytest.raises(ValueError):
        blueprint.parse("a: &a [*a]")
    edits = [
        {"op": "add", "path": "/palette", "value": {"primary": "#FED321"}},
        {"op": "replace", "path": "/palette/primary", "value": "#FF0987"},
        {"op": "copy", "from": "/palette/primary", "path": "/palette/trim"},
        {"op": "move", "from": "/palette/primary", "path": "/palette/roof"},
        {"op": "remove", "path": "/palette/trim"},
    ]
    assert apply_patch(document, edits)["palette"] == {"roof": "#FF0987"}
    with pytest.raises(ValueError):
        apply_patch(document, [*edits, {"op": "remove", "path": "/buildings"}])
    assert "palette" not in document


def test_semantic_edits(document):
    address = {"building_id": "building", "wing_id": "main", "story_id": "ground"}
    annex = deepcopy(document["buildings"][0]["wings"][0])
    annex.update(id="cafe", attach={"to": "main", "edge": "west"})
    ops = [address | {"op": "add_room", "room": {"id": n}} for n in ["lounge", "bar"]]
    doc = apply_patch(
        document,
        [
            *ops,
            address
            | {
                "op": "add_connection",
                "from_room": "lounge",
                "to_room": "bar",
                "door_type": "archway",
            },
            address | {"op": "set_story_count", "repeat": 2},
            address
            | {"op": "update_facade", "side": "east", "facade_patch": {"bay_width": 8}},
            {
                "op": "set_roof",
                "building_id": "building",
                "wing_id": "main",
                "roof_spec": {"type": "hip"},
            },
            {"op": "add_wing", "building_id": "building", "wing_spec": annex},
            {"op": "swap_material", "slot": "primary", "material_id": "running_brick"},
            {"op": "update_palette", "updates": {"accent": "#BB9999"}},
            {"op": "set_realism", "updates": {"wetness": 0.6}},
        ],
    )
    a, b = doc["buildings"][0]["wings"]
    story = a["stories"][0]
    assert story["repeat"] == 2 and story["facade"]["east"]["bay_width"] == 8
    assert story["interior"]["connections"][0]["from"] == "lounge"
    assert a["roof"]["type"] == "hip" and b == annex
    assert (
        doc["materials"]["primary"] == "running_brick"
        and doc["realism"]["wetness"] == 0.6
    )


def test_mcp_creation_history_and_render(document):
    async def run():
        async with create_connected_server_and_client_session(server.app) as client:
            tools = {
                tool.name: tool.annotations
                for tool in (await client.list_tools()).tools
            }
            assert (
                tools["forge_create_blueprint"]
                == tools["forge_patch_blueprint"]
                == server.CREATE
            )
            assert (
                tools["forge_get_schema"] == server.READ
                and tools["forge_author_plugin"] == server.UPDATE
            )
            assert not (
                await client.call_tool("forge_get_schema", {"section": "patch"})
            ).isError
            schema = await client.read_resource(AnyUrl("forge://schema/blueprint.json"))
            assert "buildings" in json.loads(schema.contents[0].text)["properties"]
            call = await client.call_tool(
                "forge_create_blueprint", {"blueprint": document}
            )
            assert not call.isError, call.content
            key = document["name"]
            assert core.projects()[key] == ["blueprint", document]
            edit = {"op": "replace", "path": "/style", "value": "modern_glass"}
            args = {"name": key, "operations": [edit]}
            result = await client.call_tool("forge_patch_blueprint", args)
            assert not result.isError, result.content
            assert core.history(key) == [("blueprint", document)]
            resource = await client.read_resource(
                AnyUrl("forge://projects/New%20building/blueprint.json")
            )
            assert json.loads(resource.contents[0].text)["style"] == "modern_glass"
            failed = await client.call_tool(
                "forge_patch_blueprint",
                args | {"operations": [edit | {"value": "no-such-style"}]},
            )
            assert failed.isError and len(core.history(key)) == 1
            assert server.notify_desktop.call_count == 2
            result = await client.call_tool(
                "forge_render_views", {"project": key, "views": "hero"}
            )
            assert not result.isError and isinstance(result.content[1], ImageContent)
            assert server.forge_get_project(key)["type"] == "blueprint"
            server.forge_delete_project(key)
            assert not core.history(key)

    asyncio.run(run())


def test_live_blueprint_editor_preserves_undo(document):
    from PySide6.QtWidgets import QApplication

    from forge.window import Window

    app = QApplication.instance() or QApplication(["forge", "-platform", "offscreen"])
    window = Window(auto_connect=False)
    name = document["name"]
    server.forge_create_blueprint(document)
    window.handle_command(server.notify_desktop.call_args.args[0])
    assert window.name == name and window.kind == "blueprint"
    server.forge_patch_blueprint(
        name, {"op": "set_realism", "updates": {"mood": "neon_rain_night"}}
    )
    window.handle_command(server.notify_desktop.call_args.args[0])
    assert window.view.mood == "neon_rain_night"
    window.undo()
    assert window.params == document
    window.redo()
    assert window.params == core.projects()[name][1]
    window.close()
    window.deleteLater()
    app.processEvents()
