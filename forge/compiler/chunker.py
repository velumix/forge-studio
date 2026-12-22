"""Combine co-material assemblies. Preserve complete closed solids at every split."""

from collections import defaultdict
from dataclasses import dataclass, replace
from itertools import count

import numpy as np

from ..arch import Building, Wing
from ..ir import SolidVolume, Story
from . import csg, instancing

MAX_TRIS = 18000
MAX_EXTENT = 1024


@dataclass
class Chunk:
    name: str
    group: str
    material: str
    layer: str
    vertices: np.ndarray
    faces: np.ndarray
    rgba: np.ndarray  # one linear RGBA per triangle, before UV seam expansion
    instances: tuple = ()


def _record(node, building="", wing="", story=-1):
    if isinstance(node, Building):
        building = node.id
    if isinstance(node, Wing):
        wing = node.id
    if isinstance(node, Story):
        story = node.index
    for e in node.elements:
        if (
            isinstance(e, SolidVolume)
            and e.transparency < 1
            and not e.preview_only
            and e.name not in ("Open leaf", "Lift gate")
        ):
            yield e, (building, wing, story)
    for child in node.children:
        yield from _record(child, building, wing, story)


def _key(v):
    if v.transparency:
        return "Glass"
    if v.role == "glass_opaque":
        return "Glazing"
    if v.role == "foliage":
        return "Foliage"
    if v.material == "Neon" or v.role == "decal":
        return "Sign" if v.material == "Neon" else "Trim"
    if v.role in ("floor_slab", "interior_wall", "exterior_shell", "roof"):
        return "Shell"
    return "Trim"


def _linear(v):
    def channel(c):
        x = c / 255
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    return (*(channel(c) for c in bytes.fromhex(v.color)), 1 - v.transparency)


def _bisect(vs):
    pos = np.asarray([v.position for v in vs])
    order = pos[:, np.ptp(pos, axis=0).argmax()].argsort(kind="stable")
    mid = len(order) // 2
    return [vs[i] for i in order[:mid]], [vs[i] for i in order[mid:]]


def _split_one(vertices, faces, rgba, depth=0):
    """A single long or very detailed solid needs a geometric cut with solid caps."""
    import manifold3d as m

    span = np.ptp(vertices, axis=0)
    if len(faces) <= MAX_TRIS and max(span) <= MAX_EXTENT:
        yield vertices, faces, rgba
        return
    if depth >= 20:
        raise ValueError("Unable to subdivide one solid within the mesh budget")
    axis = span.argmax()
    solid = m.Manifold(
        m.Mesh64(
            np.ascontiguousarray(vertices, dtype="f8"),
            np.ascontiguousarray(faces, dtype="u8"),
        )
    )
    halves = solid.split_by_plane(
        np.eye(3)[axis], vertices[:, axis].min() + span[axis] * 0.5
    )
    for half in halves:
        if half.is_empty():
            raise ValueError("Cannot bisect open or degenerate geometry")
        raw = half.to_mesh64()
        f = np.asarray(raw.tri_verts, dtype="i4")
        yield from _split_one(
            raw.vert_properties[:, :3],
            f,
            np.repeat(rgba[:1], len(f), axis=0),
            depth + 1,
        )


def _compile(vs, union):
    raw = csg.combine(vs, union=union)
    if not raw.watertight or not len(raw.faces):
        raise ValueError(f"Open or empty geometry in {vs[0].name}")
    rgb = np.asarray([_linear(v) for v in vs], dtype="f4")[
        np.asarray(raw.sources, dtype=int)
    ]
    if len(vs) > 1 and (
        len(raw.faces) > MAX_TRIS or np.ptp(raw.vertices, axis=0).max() > MAX_EXTENT
    ):
        for half in _bisect(vs):
            yield from _compile(half, union)
    else:
        yield from _split_one(raw.vertices, raw.faces, rgb)


def _coalesce(assemblies):
    # Try complete stories and wings before spatially subdividing any one assembly.
    points, triangles, tints = [], [], []
    lower = upper = None
    vertices = faces = 0
    for (location, union), volumes in sorted(assemblies.items()):
        for v, f, c in _compile(volumes, union):
            lo, hi = v.min(axis=0), v.max(axis=0)
            if points:
                lower, upper = np.minimum(lower, lo), np.maximum(upper, hi)
                if faces + len(f) > MAX_TRIS or max(upper - lower) > MAX_EXTENT:
                    yield np.vstack(points), np.vstack(triangles), np.vstack(tints)
                    points, triangles, tints = [], [], []
                    vertices = faces = 0
            if not points:
                lower, upper = lo, hi
            points.append(v)
            triangles.append(f + vertices)
            tints.append(c)
            vertices += len(v)
            faces += len(f)
    if points:
        yield np.vstack(points), np.vstack(triangles), np.vstack(tints)


def batching(graph, volumes, instance_budget=3):
    """Static imports trade some material variation for fewer individual Studio nodes."""
    if graph.metadata.get("batch_mode") != "static":
        if graph.site.metadata.get("signs"):
            instance_budget = max(1, instance_budget - 1)
        return instancing.partition(volumes, instance_budget)

    # Consolidate only implicit Roblox finishes. Keep authored PBR slots,
    # alpha boundaries, per-vertex tints and Interior / Exterior streaming groups.
    exterior = {
        "LeafyGrass": "Grass",
        "Limestone": "Concrete",
        "Pavement": "Concrete",
        "Brick": "Concrete",
        "Ground": "Concrete",
        "SmoothPlastic": "CeramicTiles",
    }
    interior = {"SmoothPlastic": "Fabric", "CeramicTiles": "Marble"}
    static = []
    for v in volumes:
        palette = interior if v.merge_group == "Interior" else exterior
        key = palette.get(v.material_id)
        static.append(replace(v, material_id=key) if key else v)
    return static, []


def build_chunks(graph, *, instance_budget=3):
    records = list(_record(graph))
    volumes = [v for v, _ in records]
    static, shared = batching(graph, volumes, instance_budget)
    located = (
        records if shared else zip(static, (loc for _, loc in records), strict=True)
    )
    locations = {id(v): loc for v, loc in located}
    buckets = defaultdict(lambda: defaultdict(list))
    legacy = "levels" in graph.metadata
    for v in static:
        location = locations[id(v)]
        layer = _key(v)
        structural = layer == "Shell" and not legacy
        # Retain material and alpha boundaries. Static detail shares compatible
        # batches but stays out of structural boolean unions.
        category = layer if layer not in ("Shell", "Trim") else "Solid"
        key = v.merge_group, category, v.material_id
        buckets[key][location, structural].append(v)
    sequence = count(1)
    for (group, category, material), assemblies in sorted(buckets.items()):
        if category == "Solid":
            category = "Shell" if any(union for _, union in assemblies) else "Trim"
        for points, faces, colors in _coalesce(assemblies):
            name = f"{group}_{category}_{material}_{next(sequence):02}"
            yield Chunk(name, group, material, category, points, faces, colors)
    for family in shared:
        v = family[0]
        local = replace(v, position=(0, 0, 0), rotation=(0, 0, 0))
        label = f"{v.merge_group}_Kit_{v.material_id}_{next(sequence):02}"
        for points, faces, colors in _compile([local], False):
            yield Chunk(
                label,
                v.merge_group,
                v.material_id,
                "Kit",
                points,
                faces,
                colors,
                tuple(family),
            )
