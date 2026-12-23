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
    vertex_uv: np.ndarray | None = None
    corner_uv: np.ndarray | None = None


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


def _sprays(cards):
    """Keep the six local UV anchors of each card through physical batching."""
    from ..sprays import FACES, MESHES, PROFILES, TRIANGLES, VERTICES, uv

    if any(
        v.spray_cell not in range(4)
        or v.triangles not in (TRIANGLES, MESHES[v.spray_cell])
        for v in cards
    ):
        raise ValueError("The spray atlas requires a closed leaf card and a cell")
    if len(cards) * len(FACES) > MAX_TRIS:
        for half in _bisect(cards):
            yield from _sprays(half)
        return
    sizes = np.asarray([v.size for v in cards])
    centers = np.asarray([v.position for v in cards])
    local = np.stack(
        [
            VERTICES if v.triangles == TRIANGLES else PROFILES[v.spray_cell]
            for v in cards
        ]
    )
    points = local * sizes[:, None, :] @ csg._rotations(cards).transpose(0, 2, 1)
    points = (points + centers[:, None, :]).reshape(-1, 3)
    if np.ptp(points, axis=0).max() > MAX_EXTENT:
        if len(cards) == 1:
            raise ValueError("Leaf card exceeds the mesh extent budget")
        for half in _bisect(cards):
            yield from _sprays(half)
        return
    ids = np.arange(len(cards), dtype="i4")
    faces = (FACES + ids[:, None, None] * len(VERTICES)).reshape(-1, 3)
    mesh = csg._mesh(points, faces, ids.repeat(len(FACES)))
    if not mesh.watertight:
        raise ValueError("Leaf card collapsed at export precision")
    colors = np.asarray([_linear(v) for v in cards], dtype="f4")[mesh.sources]
    coords = np.concatenate([uv(v.spray_cell) for v in cards])
    yield points, faces, colors, coords


def _printed(pieces, rectangles):
    """Project in each prop's own frame before batching across rooms and floors."""
    from ..textures import print_atlas

    mesh = csg.combine(pieces, union=False)
    if not mesh.watertight:
        raise ValueError("Open geometry in a printed furnishing")
    if len(mesh.faces) > MAX_TRIS or np.ptp(mesh.vertices, axis=0).max() > MAX_EXTENT:
        if len(pieces) == 1:
            raise ValueError("Printed prop exceeds the mesh budget")
        # Split by triangle weight so a cluster of pillows does not
        # overfill one half while the other contains only book spines.
        pos = np.asarray([v.position for v in pieces])
        order = pos[:, np.ptp(pos, axis=0).argmax()].argsort(kind="stable")
        cost = np.bincount(mesh.sources, minlength=len(pieces))[order].cumsum()
        mid = 1 + int(np.abs(cost[:-1] * 2 - cost[-1]).argmin())
        for half in (
            [pieces[i] for i in order[:mid]],
            [pieces[i] for i in order[mid:]],
        ):
            yield from _printed(half, rectangles)
        return
    ids = np.array([p.print_cell if p.material_id != "Plastic" else -1 for p in pieces])
    if any(
        p.material_id != "Plastic" and p.print_cell not in range(len(rectangles))
        for p in pieces
    ):
        raise ValueError("Missing or invalid interior print cell")
    cell = ids[mesh.sources]
    center = np.asarray([p.position for p in pieces])[mesh.sources]
    size = np.asarray([p.size for p in pieces])[mesh.sources]
    local = (mesh.vertices[mesh.faces] - center[:, None]) @ csg._rotations(pieces)[
        mesh.sources
    ]
    local /= size[:, None]
    x, y, z = local.transpose(2, 0, 1)
    # Side faces of books pick up the binding cloth, never a second title.
    u, v = x.copy(), -y
    books = (cell >= 0) & (cell < 16)
    panels = (cell == 16) | (cell == 17)
    pages = books & ((np.abs(y.mean(1)) > 0.49999) | (z.mean(1) < -0.49999))
    cell[pages] = print_atlas.PAGES
    cell[panels & (y.mean(1) < 0.49999)] = print_atlas.LEATHER
    horizontal = pages | panels | (cell == 23) | (cell == 26)
    v[horizontal] = z[horizontal]
    sides = books & ~pages & (z.min(1) < 0.47499)
    u[sides] = -0.475 + 0.015 * z[sides]
    # Preserve a nonzero chart on every edge, including thin menu sides
    # and the return at the foot of the bed runner.
    uv = np.stack((u, v), axis=-1)
    flat = np.abs(np.linalg.det(uv[:, 1:] - uv[:, :1])) < 1e-9
    if flat.any():
        edges = local[:, 1:] - local[:, :1]
        axis = np.abs(np.cross(edges[:, 0], edges[:, 1])).argmax(1)
        for k, pair in enumerate(((2, 1), (0, 2), (0, 1))):
            mask = flat & (axis == k)
            uv[mask] = local[mask][:, :, pair]
    # CSG may reorder triangles. Recover each sewn corner's original pattern
    # coordinate by matching its local vertex to the undecomposed garment.
    from ..arch.pillows import COVERS, panel_uv

    for origin, piece in enumerate(pieces):
        if piece.print_cell not in COVERS:
            continue
        chart = panel_uv(piece.print_cell, len(piece.triangles))
        if chart is None:
            continue
        points, indices = np.unique(
            np.asarray(piece.triangles), axis=0, return_index=True
        )
        mask = mesh.sources == origin
        vertices, inverse = np.unique(mesh.faces[mask].ravel(), return_inverse=True)
        targets = (mesh.vertices[vertices] - piece.position) @ csg._rotations([piece])[
            0
        ]
        delta = targets[:, None, :] / piece.size - points
        nearest = np.einsum("ijk,ijk->ij", delta, delta).argmin(axis=1)
        uv[mask] = chart[indices[nearest]][inverse].reshape(-1, 3, 2) - 0.5
    # The circulation plaque is stored clockwise to leave a wide bay for the print.
    sign = cell == print_atlas.CIRCULATION
    uv[sign] = uv[sign, :, ::-1] * (-1, 1)
    rect = rectangles[cell]
    neutral = cell == -1
    # Plain plastic has no authored map. Keep its original vertex tint and
    # sample only the neutral patch in the right-hand textile page.
    rect[neutral] = (0.875, 0.328125, 0.0625, 0.0625)
    uv = (uv.clip(-0.5, 0.5) + 0.5) * rect[:, None, 2:] + rect[:, None, :2]
    colors = np.ones((len(cell), 4), dtype="f4")
    if neutral.any():
        colors[neutral] = np.asarray([_linear(v) for v in pieces])[
            mesh.sources[neutral]
        ]
    yield mesh.vertices, mesh.faces, colors, uv.astype("f4")


def batching(graph, volumes, instance_budget=3):
    """Static imports trade some material variation for fewer individual Studio nodes."""
    static_mode = graph.metadata.get("batch_mode") == "static"
    block = sum(isinstance(b, Building) for b in graph.site.children) > 1
    if (block or static_mode) and any(v.spray_cell is not None for v in volumes):
        # The atlas supplies leaf detail. Keep opaque cores in the existing
        # static Grass batch, including when several have identical shapes.
        volumes = [
            replace(v, material_id="Grass", instance_key=None)
            if v.material_id == "leaf_canopy"
            else v
            for v in volumes
        ]
    if not static_mode:
        if graph.site.metadata.get("signs"):
            instance_budget = max(1, instance_budget - 1)
        return instancing.partition(
            volumes, instance_budget, max_instances=72 if block else None
        )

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
    if any(
        v.material_id == "brushed_brass" and v.merge_group == "Exterior"
        for v in volumes
    ):
        exterior["Metal"] = "brushed_brass"
    interior = {"SmoothPlastic": "Fabric", "CeramicTiles": "Marble"}
    static = []
    for v in volumes:
        palette = interior if v.merge_group == "Interior" else exterior
        key = palette.get(v.material_id)
        static.append(replace(v, material_id=key) if key else v)
    return static, []


def build_chunks(graph, *, instance_budget=3):
    records = list(_record(graph))
    from ..textures import print_atlas

    volumes = [
        replace(v, material_id="print_atlas", print_cell=print_atlas.CHINA)
        if v.material_id == "porcelain"
        else v
        for v, _ in records
    ]
    static, shared = batching(graph, volumes, instance_budget)
    # All chunks reference the same image, including batches split across floors.
    extended = print_atlas.extended(volumes)
    rects = print_atlas.rectangles(extended=extended)
    combine_trim = extended and graph.metadata.get("batch_mode") == "static"
    # Material consolidation may copy static volumes. The partition retains
    # their source order even when repeated objects leave for a shared mesh.
    instanced = {id(v) for family in shared for v in family}
    locations = (loc for v, loc in records if id(v) not in instanced)
    buckets = defaultdict(lambda: defaultdict(list))
    legacy = "levels" in graph.metadata
    for v, location in zip(static, locations, strict=True):
        layer = _key(v)
        structural = layer == "Shell" and not legacy
        # Retain material and alpha boundaries. Static detail shares compatible
        # batches but stays out of structural boolean unions.
        category = layer if layer not in ("Shell", "Trim") else "Solid"
        key = v.merge_group, category, v.material_id
        # Extended cabinet prints use the same art for color and emission.
        # Keep physical surfaces separate from the two backlit finishes.
        if extended and v.material_id == "print_atlas":
            if v.print_cell in range(18, 23):
                key = v.merge_group, category, "print_atlas_crt"
            elif v.print_cell in range(31, 36):
                key = v.merge_group, category, "print_atlas_marquee"
        if (
            combine_trim
            and v.merge_group == "Interior"
            and layer == "Trim"
            and v.material_id == "Plastic"
        ):
            key = v.merge_group, category, "print_atlas"
        buckets[key][location, structural].append(v)
    sequence = count(1)
    for (group, category, material), assemblies in sorted(buckets.items()):
        if material in ("print_atlas", "print_atlas_crt", "print_atlas_marquee"):
            props = [v for vs in assemblies.values() for v in vs]
            for points, faces, colors, coords in _printed(props, rects):
                name = f"{group}_{category}_{material}_{next(sequence):02}"
                yield Chunk(
                    name,
                    group,
                    material,
                    "Trim",
                    points,
                    faces,
                    colors,
                    corner_uv=coords,
                )
            continue
        if material == "spray_atlas":
            cards = [v for vs in assemblies.values() for v in vs]
            for points, faces, colors, coords in _sprays(cards):
                name = f"{group}_{category}_{material}_{next(sequence):02}"
                yield Chunk(
                    name,
                    group,
                    material,
                    category,
                    points,
                    faces,
                    colors,
                    vertex_uv=coords,
                )
            continue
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
