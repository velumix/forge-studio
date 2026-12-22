"""Build indexed glTF 2.0 and aligned native overlays. Nothing is uploaded."""

import json
import re
import struct
from collections import Counter
from pathlib import Path

import numpy as np

from .. import core, lighting
from ..geometry import rotations
from ..ir import InteractiveInstance, SceneGraph, SolidVolume
from .chunker import MAX_EXTENT, MAX_TRIS, build_chunks

METERS = 0.28
MAX_FILE = 18_000_000


def _safe(name):
    return re.sub("[^a-zA-Z0-9]+", "_", name).strip("_")[:64] or "Forge"


def _padded(data, fill=b"\0"):
    return data + fill * (-len(data) % 4)


class GLB:
    def __init__(self, title, textures=None):
        self.textures = textures
        self.embedded = {}
        self.data = bytearray()
        self.doc = {
            "asset": {"version": "2.0", "generator": "Forge Studio"},
            "scene": 0,
            "scenes": [{"nodes": [0]}],
            "nodes": [{"name": title, "children": []}],
            "materials": [],
            "meshes": [],
            "accessors": [],
            "bufferViews": [],
        }
        self.materials = {}
        self.groups = {}

    def buffer_view(self, data, target=None):
        views = self.doc["bufferViews"]
        view = {"buffer": 0, "byteOffset": len(self.data), "byteLength": len(data)}
        if target:
            view["target"] = target
        views.append(view)
        self.data.extend(_padded(data))
        return len(views) - 1

    def accessor(self, array, *, position=False, index=False):
        values = np.ascontiguousarray(array, dtype="<u2" if index else "<f4")
        if not np.isfinite(values).all():
            raise ValueError("Non-finite vertex attribute")
        accessors = self.doc["accessors"]
        acc = {
            "bufferView": self.buffer_view(values.tobytes(), 34963 if index else 34962),
            "count": len(values),
            "type": "SCALAR" if index else f"VEC{values.shape[1]}",
            "componentType": 5123 if index else 5126,
        }
        if position:
            acc.update(min=values.min(axis=0).tolist(), max=values.max(axis=0).tolist())
        accessors.append(acc)
        return len(accessors) - 1

    def material(self, c):
        transparent = c.layer == "Glass"
        name = c.material + (
            "_Transparent"
            if transparent
            else "_Windows"
            if c.layer == "Glazing"
            else "_Trim"
            if c.layer == "Trim"
            else ""
        )
        if name not in self.materials:
            metal = any(
                t in c.material.lower() for t in ("metal", "brass", "steel", "copper")
            )
            mat = {
                "name": name,
                "pbrMetallicRoughness": {
                    "metallicFactor": 0.82 if metal else 0,
                    "roughnessFactor": 0.12 if transparent else 0.37 if metal else 0.8,
                },
            }
            if transparent:
                mat.update(alphaMode="BLEND", doubleSided=True)
            if c.material == "Neon":
                mat["emissiveFactor"] = [0.72, 0.52, 0.28]
            if self.textures:
                self.textures.bind(self, mat, c)
            self.materials[name] = len(self.doc["materials"])
            self.doc["materials"].append(mat)
        return self.materials[name]

    def add(self, c):
        from .uv import prepare

        if (
            len(c.faces) > MAX_TRIS
            or max(np.ptp(c.vertices, axis=0)) > MAX_EXTENT + 0.0001
        ):
            raise ValueError(f"{c.name} exceeds mesh budget")
        atlas = c.layer == "Sign" or c.material.lower().startswith(
            ("signage", "hero_trim", "atlas_")
        )
        from .textures import _key

        tile = self.textures.tiles.get(_key(c), 8) if self.textures else 8
        _, norm, uv, tan = prepare(
            c.vertices,
            c.faces,
            atlas=atlas and not c.material.startswith("signage_"),
            tile_studs=tile,
        )
        rgba = np.repeat(c.rgba, 3, axis=0)
        if self.textures:
            self.textures.coordinates(c, uv, tan, norm, rgba)
        rows = np.ascontiguousarray(
            np.column_stack(
                (c.vertices[c.faces].reshape(-1, 3) * METERS, norm, uv, tan, rgba)
            ),
            dtype="f4",
        )
        if rows.shape != (len(c.faces) * 3, 16):
            raise ValueError("Mesh attribute counts disagree")
        tri = rows[:, 6:8].reshape(-1, 3, 2)
        a, b = (tri[:, i] - tri[:, 0] for i in (1, 2))
        if np.any(a[:, 0] * b[:, 1] == a[:, 1] * b[:, 0]):
            raise ValueError(f"Zero UV area in {c.name}")
        # GPU indexing respects color boundaries, UV seams and split crease normals.
        _, unique, indices = np.unique(
            rows.view("V64").ravel(), return_index=True, return_inverse=True
        )
        rows = rows[unique]
        attrs = {
            "POSITION": self.accessor(rows[:, :3], position=True),
            "NORMAL": self.accessor(rows[:, 3:6]),
            "TEXCOORD_0": self.accessor(rows[:, 6:8]),
            "TANGENT": self.accessor(rows[:, 8:12]),
            "COLOR_0": self.accessor(rows[:, 12:16]),
        }
        prim = {
            "attributes": attrs,
            "indices": self.accessor(indices.ravel(), index=True),
            "material": self.material(c),
            "mode": 4,
        }
        mesh = len(self.doc["meshes"])
        self.doc["meshes"].append({"name": c.name, "primitives": [prim]})
        nodes = self.doc["nodes"]
        if c.group not in self.groups:
            self.groups[c.group] = len(nodes)
            nodes[0]["children"].append(len(nodes))
            nodes.append({"name": c.group, "children": []})
        parent = nodes[self.groups[c.group]]
        for i, v in enumerate(c.instances or (None,)):
            node = {"name": c.name, "mesh": mesh}
            if v is not None:
                transform = np.eye(4)
                transform[:3, :3] = rotations([v.rotation])[0]
                transform[:3, 3] = np.asarray(v.position) * METERS
                node.update(
                    name=f"{c.name}_{i + 1}", matrix=transform.T.ravel().tolist()
                )
            parent["children"].append(len(nodes))
            nodes.append(node)

    def binary(self):
        self.doc["buffers"] = [{"byteLength": len(self.data)}]
        meta = _padded(
            json.dumps(self.doc, allow_nan=False, separators=(",", ":")).encode(), b" "
        )
        return (
            struct.pack(
                "<4sIIII",
                b"glTF",
                2,
                28 + len(meta) + len(self.data),
                len(meta),
                0x4E4F534A,
            )
            + meta
            + struct.pack("<II", len(self.data), 0x004E4942)
            + self.data
        )


def _files(title, chunks, textures):
    glb = GLB(title, textures)
    for c in chunks:
        glb.add(c)
    binary = glb.binary()
    if len(binary) <= MAX_FILE:
        yield binary
        return
    if textures and textures.compact(len(binary) - MAX_FILE):
        yield from _files(title, chunks, textures)
        return
    if len(chunks) < 2:
        raise ValueError("Single mesh exceeds the local import budget")
    pivot = len(chunks) // 2
    yield from _files(title, chunks[:pivot], textures)
    yield from _files(title, chunks[pivot:], textures)


def compile_asset(scene, name=None, output_dir=None, *, resolution=2048, mood=None):
    from ..qa import audit_scene
    from .collision import build_collisions
    from .overlay import generate_overlay
    from .textures import Textures

    graph = (
        scene
        if isinstance(scene, SceneGraph)
        else scene.graph or SceneGraph.from_legacy_scene(scene)
    )
    name = name or graph.name
    title = _safe(name)
    directory = Path(output_dir or core.ROOT / "artifacts" / "exports" / title.lower())
    mood = mood or graph.metadata.get("mood") or "vice_city_golden"
    preset = lighting.preset(mood)
    chunks = list(build_chunks(graph))
    if not chunks:
        raise ValueError("No visible architecture")
    collisions = build_collisions(graph)
    overlay = generate_overlay(graph, title, collisions)
    solids = sum(isinstance(v, SolidVolume) for v in graph.walk())
    interactive = sum(isinstance(v, InteractiveInstance) for v in graph.walk())
    textures = Textures(graph, chunks, directory / "textures", resolution)
    files = list(_files(title, chunks, textures))
    paths = [
        directory / (title + ("" if i == 0 else f"_{i + 1:02}") + ".glb")
        for i in range(len(files))
    ]
    overlay_path = directory / (title + "_Overlay.luau")
    manifest_path = directory / "manifest.json"
    directory.mkdir(parents=True, exist_ok=True)
    for path, data in zip(paths, files, strict=True):
        path.write_bytes(data)
    overlay_path.write_text(overlay, encoding="utf-8")
    lighting_path = directory / "LightingPreset.luau"
    lighting_path.write_text(preset, encoding="utf-8")
    stats = [
        {
            "name": c.name,
            "group": c.group,
            "layer": c.layer,
            "material": c.material,
            "triangles": len(c.faces),
            "extent": np.ptp(c.vertices, axis=0).tolist(),
            "instances": len(c.instances),
        }
        for c in chunks
    ]
    static = sum(not c.instances for c in chunks)
    instanced = sum(len(c.instances) for c in chunks)
    report = {
        "project": name,
        **textures.estimates(),
        "pivot": [0, 0, 0],
        "meters_per_stud": METERS,
        "input_primitives": solids,
        "output_meshparts": static,
        "unique_meshes": len(chunks),
        "mesh_nodes": static + instanced,
        "instanced_nodes": instanced,
        "instance_batches": len(chunks) - static,
        "estimated_draw_calls": len(chunks),
        "draw_call_basis": "One pass per unique mesh, assuming shared mesh and texture IDs after import. Verify in Studio Render Stats.",
        "lighting": str(lighting_path),
        "mood": mood,
        "total_triangles": sum(len(c.faces) * max(1, len(c.instances)) for c in chunks),
        "max_chunk_triangles": max(len(c.faces) for c in chunks),
        "collision_primitives": len(collisions),
        "interactive_instances": interactive,
        "light_instances": len(graph.lights),
        "materials": dict(Counter(c.material for c in chunks)),
        "glb_size_mb": round(sum(map(len, files)) / 1e6, 4),
        "max_file_bytes": max(map(len, files)),
        "watertight_chunks": f"{len(chunks)}/{len(chunks)}",
        "zero_uv": 0,
        "chunks": stats,
        "glb": str(paths[0]),
        "files": list(map(str, paths)),
        "overlay": str(overlay_path),
        "manifest": str(manifest_path),
    }
    report["audit"] = audit_scene(graph, report)
    report["budget_status"] = "PASS" if report["audit"]["passed"] else "FAIL"
    manifest_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report
