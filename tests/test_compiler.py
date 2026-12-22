"""Validate the wire representation independently of Forge's in-memory meshes."""

import json
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import trimesh
from pygltflib import GLTF2

from forge import blueprint, core, server
from forge.compiler.chunker import build_chunks
from forge.compiler.export import compile_asset
from forge.ir import SceneGraph


def array(file, idx):
    accessor = file.accessors[idx]
    view = file.bufferViews[accessor.bufferView]
    n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[accessor.type]
    start = (view.byteOffset or 0) + (accessor.byteOffset or 0)
    assert start % 4 == 0
    dtype = {5123: "<u2", 5126: "<f4"}[accessor.componentType]
    return np.frombuffer(
        file.binary_blob(), dtype, count=accessor.count * n, offset=start
    ).reshape(-1, n)


def verify(file):
    for mesh in file.meshes:
        assert len(mesh.primitives) == 1
        prim = mesh.primitives[0]
        assert 0 <= prim.material < len(file.materials)
        idx = array(file, prim.indices).reshape(-1, 3)
        assert 0 < len(idx) <= 18000
        p, n, t, uv = [
            array(file, getattr(prim.attributes, key))
            for key in ("POSITION", "NORMAL", "TANGENT", "TEXCOORD_0")
        ]
        assert len(p) == len(n) == len(t) == len(uv) and idx.max() < len(p)
        assert np.ptp(p, axis=0).max() <= 1024 * 0.28 + 0.0001
        assert t.shape[1] == 4 and set(t[:, 3]) <= {1, -1}
        assert np.allclose(np.linalg.norm(n, axis=1), 1, atol=0.0001)
        assert np.allclose(np.linalg.norm(t[:, :3], axis=1), 1, atol=0.0001)
        assert np.max(abs((t[:, :3] * n).sum(axis=1))) <= 0.001
        tex = uv[idx]
        assert np.all(np.abs(np.linalg.det(tex[:, 1:] - tex[:, :1])) > 0)
        tris = p[idx].astype(float)
        assert np.all(
            np.linalg.norm(
                np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1
            )
            > 0
        )


def test_budgets_and_roundtrip_of_six_story_hotel(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DB", tmp_path / "projects.db")
    monkeypatch.setattr(server, "EXPORT_DIR", tmp_path / "exports")
    doc = blueprint.read_file(core.ROOT / "examples" / "coral_court.forge.json")
    doc["buildings"][0]["wings"][0]["stories"][1]["repeat"] = 5
    core.save("Six floor landmark", "blueprint", doc)
    report = server.forge_compile_and_export("Six floor landmark")
    assert json.loads(Path(report["manifest"]).read_text(encoding="utf-8")) == report
    assert report["input_primitives"] > 6000
    assert report["unique_meshes"] <= 30 and report["max_file_bytes"] < 18_000_000
    assert (
        report["watertight_chunks"]
        == f"{report['unique_meshes']}/{report['unique_meshes']}"
    )
    assert report["collision_primitives"] > 0 and report["interactive_instances"] > 0
    assert (
        report["instanced_nodes"]
        and report["estimated_draw_calls"] < report["mesh_nodes"]
    )
    refs = Counter()
    for path in report["files"]:
        file = GLTF2().load(path)
        verify(file)
        refs.update(n.mesh for n in file.nodes if n.mesh is not None)
    assert max(refs.values()) >= 3
    assert Path(report["overlay"]).is_file()


def test_glb_meters_and_instance_world_bounds(tmp_path):
    graph = SceneGraph("Footing")
    for x in (3, 9, 15):
        graph.box("Post", x, 5, 4, 2, 10, 2, "F6EFAC", instance_key="post")
    report = compile_asset(graph, output_dir=tmp_path)
    scene = trimesh.load_scene(report["glb"])
    assert len(scene.geometry) == 1
    assert np.allclose(
        scene.bounds, np.array([[2, 0, 3], [16, 10, 5]]) * 0.28, atol=1e-6
    )
    verify(GLTF2().load(report["glb"]))


def test_partition_closed_overlong_solid():
    g = SceneGraph()
    g.box("Deck", 0, 4, 0, 1900, 2, 44, "C2BCBB")
    halves = list(build_chunks(g))
    assert len(halves) == 2
    meshes = [trimesh.Trimesh(c.vertices, c.faces, process=False) for c in halves]
    assert all(m.is_watertight for m in meshes)
    assert sum(m.volume for m in meshes) == pytest.approx(1900 * 2 * 44)


def test_glass_has_dedicated_batch():
    graph = SceneGraph("Gallery")
    for i in range(150):
        graph.box(
            "Window",
            i * 3,
            6,
            3,
            2,
            8,
            0.2,
            "1AADCC",
            "Glass",
            role="glass_transparent",
            transparency=0.48,
            instance_key="pane",
        )
    graph.box("Opaque", 0, 6, 8, 2, 8, 0.2, "1AADCC", "Glass", role="glass_opaque")
    chunks = list(build_chunks(graph))
    assert len(chunks) == 2
    assert {c.layer for c in chunks} == {"Glass", "Glazing"}
    assert not any(c.instances for c in chunks)
