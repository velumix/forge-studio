"""Verify exported buffers as well as the budget report for every showcase."""

import asyncio
import json
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pytest
from mcp.shared.memory import create_connected_server_and_client_session
from pydantic import AnyUrl
from pygltflib import GLTF2

from forge import blueprint, core, server
from forge.compiler.textures import estimate_vram, plan_sizes

from .benchmark_v2 import SHOWCASES, run
from .test_compiler import array, verify


@pytest.mark.parametrize("slug", SHOWCASES)
def test_showcase(slug, tmp_path):
    summary, report = asyncio.run(run(slug, tmp_path))
    assert summary["errors"] == []
    assert report["budget_status"] == "PASS" and report["audit"]["passed"]
    stats = summary["metrics"]
    block = slug == "vice_downtown_block"
    assert stats["buildings"] == (4 if block else 1)
    assert stats["rooms"] == stats["reachable_rooms"] > 0
    assert stats["estimated_vram_mb"] < (64 if block else 25)
    assert stats["estimated_draw_calls"] < (120 if block else 45)
    assert stats["budget_basis"] == "manifest"
    assert 0 < stats["max_chunk_triangles"] <= 18_000
    assert stats["transparent_batches"] == 1
    assert 0 < report["max_file_bytes"] <= 18_000_000
    assert report["collision_primitives"] and report["zero_uv"] == 0
    assert report["mood"] in Path(report["lighting"]).read_text(encoding="utf-8")
    assert Path(report["overlay"]).is_file()
    assert report["pbr_material_sets"] >= 8
    assert len(report["files"]) == 1
    glb = GLTF2().load(report["glb"])
    verify(glb)
    # Seams split vertex indices and independent solids can touch along an edge.
    # Every edge in the actual binary must have a matching reverse in position space.
    for mesh in glb.meshes:
        prim = mesh.primitives[0]
        points = array(glb, prim.attributes.POSITION)
        faces = array(glb, prim.indices).reshape(-1, 3)
        # Importers can silently discard coincident faces using the same
        # indices, even in a mesh with perfectly balanced edge counts.
        assert len(np.unique(np.sort(faces, axis=1), axis=0)) == len(faces)
        inverse = np.unique(points, axis=0, return_inverse=True)[1].reshape(-1)
        a = inverse[faces].astype("i8")
        b = np.roll(a, 1, axis=1)
        np.testing.assert_array_equal(
            np.sort((a * len(points) + b).ravel()),
            np.sort((b * len(points) + a).ravel()),
        )
    count = len(glb.meshes)
    assert count == report["unique_meshes"]
    assert report["watertight_chunks"] == f"{count}/{count}"
    nodes = sum(node.mesh is not None for node in glb.nodes)
    assert nodes == report["mesh_nodes"]
    if block:
        assert nodes > count and report["instanced_nodes"] > 3
    else:
        assert nodes < 30
    assert set(summary["sheets_bytes"]) == {"exterior", "interior", "material"}


def test_audit_and_playbook_roundtrip(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "DB", tmp_path / "projects.db")
    name = "Art Deco Hotel"
    core.save(name, "blueprint", blueprint.generator.defaults())

    async def check():
        async with create_connected_server_and_client_session(server.app) as client:
            tools = {t.name: t.annotations for t in (await client.list_tools()).tools}
            assert tools["forge_audit_scene"] == server.READ
            assert tools["forge_compile_and_export"] == server.UPDATE
            result = await client.call_tool("forge_audit_scene", {"project": name})
            assert not result.isError
            uri = AnyUrl(f"forge://projects/{quote(name)}/audit.json")
            resource = (await client.read_resource(uri)).contents[0]
            assert resource.mimeType == "application/json"
            assert json.loads(resource.text) == result.structuredContent
            guide = AnyUrl("forge://guide/architectural-playbook.md")
            assert (
                "forge_audit_scene"
                in (await client.read_resource(guide)).contents[0].text
            )
            prompts = {p.name for p in (await client.list_prompts()).prompts}
            for key in (
                "design_landmark",
                "design_enterable_interior",
                "design_city_block",
                "visual_critique_loop",
            ):
                assert key in prompts
                message = (await client.get_prompt(key)).messages[0]
                assert "forge_" in message.content.text

    asyncio.run(check())


def test_texture_plan_preserves_facade_first():
    graph = blueprint.generator.generate(blueprint.generator.defaults()).graph
    graph.metadata["materials"] = {"primary": "smooth_stucco"}
    keys = ["smooth_stucco", "trim_sheet", "windows"] + [
        f"signage_{n}" for n in range(20)
    ]
    sizes = plan_sizes(graph, keys)
    assert sizes["smooth_stucco"] == 1024
    assert sizes == plan_sizes(graph, list(reversed(keys)))
    assert estimate_vram(sizes) <= 25
    assert min(sizes.values()) >= 256


def test_mcp_reuses_one_preview_until_a_desktop_edit(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "DB", tmp_path / "saved.db")
    monkeypatch.setattr(server, "notify_desktop", lambda msg: None)
    doc = blueprint.generator.defaults()
    doc["name"] = "Shared preview"
    server.forge_create_blueprint(doc)
    before = server._blueprint_scene.cache_info()
    initial = server.forge_get_project(doc["name"])
    server.forge_audit_scene(doc["name"])
    after = server._blueprint_scene.cache_info()
    assert after.hits - before.hits == 2 and after.currsize == 1
    doc["buildings"][0]["wings"][0]["stories"][0]["height"] = 23
    core.save(doc["name"], "blueprint", doc, replace=True)
    updated = server.forge_get_project(doc["name"])
    assert updated["bounds"]["max"][1] > initial["bounds"]["max"][1]
    assert server._blueprint_scene.cache_info().misses == after.misses + 1
