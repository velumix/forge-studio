"""Exercise the app backend and an in-process MCP client, without Roblox Studio."""

import asyncio
import json
import sqlite3

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from forge import core, server


@pytest.fixture(autouse=True)
def isolated_projects(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "DB", tmp_path / "data" / "test.db")


@pytest.mark.parametrize("key", ["apartment", "city", "park", "azura", "drive"])
def test_bundled_generators(key):
    plugin = core.discover()[key]
    default = plugin.generate({})
    assert default == plugin.generate(plugin.defaults())
    assert default != plugin.generate({"seed": 88})
    for upper in (False, True):
        settings = {
            name: upper if isinstance(c.default, bool) else (c.high if upper else c.low)
            for name, c in plugin.controls.items()
        }
        scene = plugin.generate(settings)
        assert 0 < len(scene.parts) <= core.MAX_PARTS
        source = core.luau(scene, "Study")
        assert source.count('    {"') == len(scene.parts)


@pytest.mark.parametrize(
    "invalid",
    [
        {"floors": 0},
        {"floors": True},
        {"width": 999},
        {"seed": -1},
        {"seed": 1_000_000},
        {"balconies": 1},
        {"palette": ["Glacier"]},
        {"palette": "missing"},
        {"floorz": 4},
    ],
)
def test_invalid_settings(invalid):
    with pytest.raises(ValueError):
        core.discover()["apartment"].generate(invalid)


def test_missing_settings():
    with pytest.raises(TypeError):
        core.discover()["apartment"].generate(None)


def test_broken_plugin_isolated(monkeypatch):
    original = core.import_module

    def load(name):
        if name == "plugins.apartment":
            raise SyntaxError("incomplete")
        return original(name)

    monkeypatch.setattr(core, "import_module", load)
    errors = {}
    plugins = core.discover(errors)
    assert "apartment" not in plugins and "park" in plugins
    assert errors["apartment"] == "SyntaxError: incomplete"


@pytest.mark.parametrize(
    ("index", "value"),
    [
        (0, ""),
        (1, float("nan")),
        (2, float("inf")),
        (3, 10001),
        (4, 0),
        (5, -1),
        (6, 2049),
        (7, "GG0000"),
        (8, 'Metal"]'),
    ],
)
def test_invalid_parts(index, value):
    args = ["Wall", 0, 0, 0, 1, 1, 1, "FFFFFF", "Metal"]
    args[index] = value
    with pytest.raises(ValueError):
        core.Scene().box(*args)


def test_luau_export_quotes_text_and_keeps_geometry():
    scene = core.Scene()
    name = 'Café "A" \\ B"); return --'
    scene.box(name, 2, -1, 1.75, 2, 1, 0.25, "FFA012", "Wood")
    source = core.luau(scene, name, [1, 2, -3])
    assert json.loads(source.splitlines()[1].removeprefix("local base = ")) == name
    assert "local origin = Vector3.new(1,2,-3)" in source
    row = source.splitlines()[4].strip()
    assert json.loads("[" + row[1:-2] + "]") == [
        name,
        2,
        -1,
        1.75,
        2,
        1,
        0.25,
        "FFA012",
        "Wood",
    ]
    for origin in ((0, 0), (True, 1, 0), (0, 0, float("inf"))):
        with pytest.raises(ValueError):
            core.luau(scene, name, origin)
    with pytest.raises(ValueError):
        core.luau(scene, "no\nnewlines")


def test_project_roundtrip_and_explicit_replace():
    core.save("  Elm Court  ", "park", {"seed": 123})
    core.save("Vin's flats", "apartment", {})
    assert list(core.projects()) == ["Vin's flats", "Elm Court"]
    with pytest.raises(sqlite3.IntegrityError):
        core.save("ELM COURT", "city", {})
    assert core.projects()["Elm Court"] == ["park", {"seed": 123}]
    core.save("Elm Court", "park", {"seed": 321}, replace=True)
    assert next(iter(core.projects())) == "Elm Court"
    assert core.projects()["Elm Court"] == ["park", {"seed": 321}]
    for title in ["  ", "test\nname", "A" * 49]:
        with pytest.raises(ValueError):
            core.save(title, "park", {})


def test_mcp_roundtrip():
    async def run():
        async with create_connected_server_and_client_session(server.app) as client:
            catalog = await client.call_tool("generators", {})
            assert "park" in catalog.structuredContent["generators"]
            args = {"name": "Garden", "generator": "park", "settings": {"seed": 75}}
            created = await client.call_tool("create_project", args)
            assert created.structuredContent["parts"] > 0
            for bad in (
                args,
                args | {"name": "Other", "generator": "absent"},
                args | {"name": "Other", "settings": {"seed": -1}},
            ):
                assert (await client.call_tool("create_project", bad)).isError
            listing = await client.call_tool("list_projects", {})
            assert list(listing.structuredContent) == ["Garden"]
            assert listing.structuredContent["Garden"][1]["seed"] == 75
            result = await client.call_tool("export_luau", {"name": "Garden"})
            assert not result.isError
            scene = core.discover()["park"].generate(args["settings"])
            assert result.content[0].text == core.luau(scene, "Garden")

    asyncio.run(run())
