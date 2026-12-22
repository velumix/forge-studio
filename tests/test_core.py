"""Exercise the app backend and an in-process MCP client, without Roblox Studio."""

import asyncio
import base64
import json
import sqlite3
from collections import Counter
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import quote

import pytest
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import ImageContent, TextContent, ToolAnnotations
from PIL import Image
from pydantic import AnyUrl

from forge import core, projects, server
from forge.geometry import bounds


@pytest.fixture(autouse=True)
def isolated_projects(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "DB", tmp_path / "data" / "test.db")
    monkeypatch.setattr(server, "RENDER_DIR", tmp_path / "artifacts" / "renders")
    monkeypatch.setattr(server, "notify_desktop", Mock())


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


def test_mcp_annotations_and_guide():
    async def run():
        async with create_connected_server_and_client_session(server.app) as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            for name in (
                "generators",
                "list_projects",
                "create_project",
                "export_luau",
                "forge_catalog",
                "forge_list_projects",
                "forge_get_project",
                "forge_update_project",
                "forge_delete_project",
                "forge_render_views",
            ):
                assert tools[name].annotations == ToolAnnotations(
                    readOnlyHint=name
                    not in {
                        "create_project",
                        "forge_update_project",
                        "forge_delete_project",
                    },
                    destructiveHint=name == "forge_delete_project",
                    idempotentHint=name != "create_project",
                    openWorldHint=False,
                )
            create = tools["create_project"].inputSchema
            assert set(create["properties"]) == {"name", "generator", "settings"}
            catalog = (await client.call_tool("forge_catalog", {})).structuredContent
            assert catalog["moods"] == [
                "los_santos_day",
                "vice_city_golden",
                "neon_rain_night",
            ]
            assert catalog["palettes"] == list(core.PALETTES)
            assert "floors" in catalog["generators"]["azura"]["controls"]
            render = tools["forge_render_views"].inputSchema
            assert render["required"] == ["project"]
            assert render["properties"]["views"]["default"] == "exterior_sheet"
            assert render["properties"]["mood"]["anyOf"][0]["enum"] == catalog["moods"]
            assert set(tools["forge_update_project"].inputSchema["required"]) == {
                "name",
                "settings",
            }
            uri = AnyUrl("forge://guide/workflow")
            assert any(r.uri == uri for r in (await client.list_resources()).resources)
            guide = (await client.read_resource(uri)).contents[0]
            assert guide.mimeType == "text/markdown"
            assert (
                "forge_render_views" in guide.text
                and "forge_update_project" in guide.text
            )
            templates = (await client.list_resource_templates()).resourceTemplates
            assert any(
                t.uriTemplate == "forge://projects/{name}/stats" for t in templates
            )

    asyncio.run(run())


def test_mcp_project_edits(monkeypatch):
    notifications = []

    def observe(message):
        # A desktop receiving IPC must already see the committed state.
        notifications.append((message, core.projects().get(message["name"])))

    monkeypatch.setattr(server, "notify_desktop", observe)

    async def run():
        async with create_connected_server_and_client_session(server.app) as client:
            name = "Café / Gardens"
            args = {"name": name, "generator": "park", "settings": {"seed": 75}}
            assert not (await client.call_tool("create_project", args)).isError
            params = {"name": name}
            stats = (
                await client.call_tool("forge_get_project", params)
            ).structuredContent
            assert (
                stats["settings"]
                == server.plugins["park"].defaults() | args["settings"]
            )
            scene = server.plugins["park"].generate(stats["settings"])
            assert core.live_preview(name, "park", stats["settings"]).scene == scene
            low, high = bounds(scene.parts)
            assert stats["bounds"]["min"] == pytest.approx(low, abs=0.0001)
            assert stats["bounds"]["max"] == pytest.approx(high, abs=0.0001)
            assert stats["parts"] == len(scene.parts)
            assert stats["materials"] == Counter(part.material for part in scene.parts)
            telemetry = stats["telemetry"]
            assert telemetry["part_count"] == stats["parts"]
            assert telemetry["part_cap"] == 10_000
            assert telemetry["parts_remaining"] == 10_000 - stats["parts"]
            assert telemetry["light_count"] == sum(
                part.material == "Neon"
                and part.name in ("Diffuser", "Lamp", "Canopy light")
                for part in scene.parts
            )
            assert telemetry["semi_transparent_glass"] == sum(
                part.material == "Glass" and 0 < part.transparency < 1
                for part in scene.parts
            )
            assert telemetry["instancing_candidates"] > 0
            assert any("instancing" in message for message in telemetry["warnings"])
            listing = await client.call_tool("forge_list_projects", {})
            assert listing.structuredContent["projects"] == [stats]
            uri = AnyUrl(f"forge://projects/{quote(name, safe='')}/stats")
            original = (await client.read_resource(uri)).contents[0]
            assert original.mimeType == "application/json"
            assert json.loads(original.text) == stats

            bad = params | {"settings": {"seed": -1}}
            assert (await client.call_tool("forge_update_project", bad)).isError
            assert core.projects()[name][1] == stats["settings"]
            patch = {
                "name": "café / gardens",
                "settings": {"palette": "Forest"},
                "focus": False,
            }
            changed = (
                await client.call_tool("forge_update_project", patch)
            ).structuredContent
            assert changed["settings"] == stats["settings"] | patch["settings"]
            assert changed["modified"] >= stats["modified"]
            assert core.live_preview(name, "park", stats["settings"]) is None
            updated_scene = server.plugins["park"].generate(changed["settings"])
            assert (
                core.live_preview(name, "park", changed["settings"]).scene
                == updated_scene
            )
            assert (
                json.loads((await client.read_resource(uri)).contents[0].text)
                == changed
            )
            repeated = await client.call_tool("forge_update_project", patch)
            assert repeated.structuredContent == changed
            deleted = await client.call_tool("forge_delete_project", params)
            assert deleted.structuredContent == {"name": name, "deleted": True}
            assert core.live_preview(name, "park", changed["settings"]) is None
            again = await client.call_tool("forge_delete_project", params)
            assert not again.structuredContent["deleted"]
            assert (await client.call_tool("forge_update_project", patch)).isError
            assert (await client.call_tool("forge_get_project", params)).isError
            assert not core.projects()
            updated = {"cmd": "project_updated", "name": name}
            assert notifications == [
                (updated | {"focus": True}, ["park", stats["settings"]]),
                (updated | {"focus": False}, ["park", changed["settings"]]),
                (updated | {"focus": False}, ["park", changed["settings"]]),
                ({"cmd": "project_deleted", "name": name}, None),
            ]

    asyncio.run(run())


def test_project_edit_does_not_overwrite_a_concurrent_save():
    core.save("Garden", "park", {"seed": 80})
    stale = projects.get("Garden")
    scene = server.plugins["park"].generate({"seed": 81})
    core.save("Garden", "park", {"seed": 82}, replace=True)
    with pytest.raises(ValueError, match="changed"):
        stale.update({"seed": 81}, scene)
    assert core.projects()["Garden"][1]["seed"] == 82


def test_failed_preview_rolls_back_the_edit(monkeypatch):
    core.save("Garden", "park", {"seed": 80})
    monkeypatch.setattr(
        core, "cache_preview", Mock(side_effect=ValueError("invalid preview"))
    )
    with pytest.raises(ValueError, match="invalid preview"):
        server.forge_update_project("Garden", {"seed": 81})
    assert core.projects()["Garden"][1] == {"seed": 80}
    server.notify_desktop.assert_not_called()


def test_unavailable_project_keeps_other_saves_visible():
    core.save("Unknown", "missing", {})
    core.save("Garden", "park", {})
    garden, unavailable = server.forge_list_projects()["projects"]
    assert garden["parts"] > 0
    assert "missing" in unavailable["error"]


def test_telemetry_distinguishes_glass_lights_and_repeated_opaque_parts():
    scene = core.Scene()
    for i in range(3):
        scene.box("Frame", i, 0, 0, 1, 2, 3, "FFFFFF", "Metal", rotation=(0, i * 20, 0))
    for alpha in (0, 0.5, 1):
        scene.box("Pane", 0, 0, 0, 1, 2, 3, "FFFFFF", "Glass", transparency=alpha)
    scene.box("Fabric", 0, 0, 0, 1, 2, 3, "FFFFFF", "Fabric", transparency=0.1)
    scene.box("Sign", 0, 0, 0, 1, 2, 3, "FFFFFF", "Neon")
    scene.box("Lamp", 0, 0, 0, 1, 2, 3, "FFFFFF", "Neon")
    info = projects.telemetry(scene, "apartment")
    assert info["semi_transparent_glass"] == 1
    assert info["semi_transparent_parts"] == 2
    assert info["light_count"] == 1 and info["shadow_casting_lights"] == 0
    assert info["instancing_groups"] == 1 and info["instancing_candidates"] == 3
    assert info["unbatched_parts"] == 5


def test_telemetry_flags_excess_transparency_lights_and_batching():
    scene = core.Scene()
    for i in range(201):
        scene.box("Pane", i, 0, 0, 1, 1, 1, "FFFFFF", "Glass", transparency=0.5)
    for i in range(41):
        scene.box("Diffuser", i, 0, 1, 1, 1, 1, "FFFFFF", "Neon")
    info = projects.telemetry(scene, "city")
    assert info["light_count"] == 41
    assert info["unbatched_parts"] == 201
    warnings = " ".join(info["warnings"])
    assert (
        "overdraw" in warnings
        and "fill lights" in warnings
        and "draw calls" in warnings
    )


def test_mcp_render_views():
    name = "../Palm / Café"
    settings = {"seed": 123, "floors": 4}
    core.save(name, "apartment", settings)

    async def run():
        async with create_connected_server_and_client_session(server.app) as client:
            args = {"project": name}
            invalid = await client.call_tool(
                "forge_render_views", args | {"width": 99999}
            )
            assert invalid.isError and not server.RENDER_DIR.exists()
            for options, size, count in (
                ({}, (1260, 840), 6),
                (
                    {
                        "views": "interior_sheet",
                        "mood": "los_santos_day",
                        "width": 640,
                        "height": 480,
                    },
                    (640, 480),
                    4,
                ),
                (
                    {
                        "views": [45, 25, 1.2],
                        "cut_y": 6,
                        "mood": "neon_rain_night",
                        "width": 320,
                        "height": 240,
                    },
                    (320, 240),
                    1,
                ),
            ):
                result = await client.call_tool("forge_render_views", args | options)
                assert not result.isError, result.content
                text, image = result.content
                assert isinstance(text, TextContent)
                assert isinstance(image, ImageContent) and image.mimeType == "image/png"
                summary = json.loads(text.text)
                assert summary["project"] == name and summary["parts"] > 0
                assert summary["bounds"]["size"][1] > 0
                assert len(summary["views"]) == count
                assert len(summary["moods"]) == len(summary["cuts"]) == count
                if count == 6:
                    assert set(summary["views"]) == {
                        "hero",
                        "street",
                        "front",
                        "back",
                        "left",
                        "right",
                    }
                    assert "vice_city_golden" in summary["moods"]
                elif count == 4:
                    assert summary["mood"] == "los_santos_day"
                    assert summary["cuts"] == pytest.approx(
                        [y + 6.5 for y in summary["floor_elevations"]]
                    )
                else:
                    assert summary["mood"] == "neon_rain_night"
                    assert summary["cuts"] == [6]
                assert (summary["width"], summary["height"]) == size
                png = base64.b64decode(image.data, validate=True)
                path = Path(summary["path"])
                assert path.parent == server.RENDER_DIR and path.read_bytes() == png
                with Image.open(BytesIO(png)) as rendered:
                    assert rendered.format == "PNG" and rendered.size == size
                    rendered.verify()
                assert len(png) < 300_000
            server.notify_desktop.assert_not_called()
            assert core.projects()[name][1] == settings

    asyncio.run(run())
