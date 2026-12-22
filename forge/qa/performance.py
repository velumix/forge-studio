"""Estimate compiler batches without running CSG or baking PNGs during edits."""

from collections import Counter, defaultdict
from math import ceil
from types import SimpleNamespace

from ..compiler import chunker, textures
from ..ir import LightSpec


def _triangles(v):
    raw = len(v.triangles) // 3 or {
        "Cylinder": 44,
        "Ball": 32,
        "Wedge": 8,
        "CornerWedge": 6,
    }.get(v.shape, 12)
    return raw + 12 * len(v.cutouts)


def _estimate(graph, volumes):
    static, shared = chunker.batching(graph, volumes)
    groups = defaultdict(int)
    structural = set()
    faces = sum(map(_triangles, volumes))
    for v in static:
        layer = chunker._key(v)
        category = "Solid" if layer in {"Shell", "Trim"} else layer
        group = v.merge_group, category, v.material_id
        if layer == "Shell" and "levels" not in graph.metadata:
            structural.add(group)
        groups[group] += _triangles(v)
    batches = len(shared)
    keys = {}
    glass = maximum = 0
    for group, size in groups.items():
        _, layer, material = group
        count = ceil(size / chunker.MAX_TRIS)
        batches += count
        maximum = max(maximum, ceil(size / count))
        if layer == "Glass":
            glass += count
        if layer == "Solid":
            layer = "Shell" if group in structural else "Trim"
        key = textures._key(SimpleNamespace(material=material, layer=layer))
        if key:
            keys[key] = None
    for family in shared:
        key = textures._key(
            SimpleNamespace(material=family[0].material_id, layer="Kit")
        )
        if key:
            keys[key] = None
        maximum = max(maximum, _triangles(family[0]))
    return keys, {
        "total_triangles": faces,
        "estimated_draw_calls": batches,
        "max_chunk_triangles": maximum,
        "transparent_batches": glass,
    }


def inspect(graph, volumes, manifest, report):
    data = manifest or {}
    metrics = report.metrics
    block = metrics["buildings"] > 1
    keys, guess = _estimate(graph, volumes)
    chunks = data.get("chunks", [])
    sizes = data.get("embedded_sizes", textures.plan_sizes(graph, keys))
    memory = textures.estimate_vram(sizes)
    uploaded = data.get("max_file_bytes", 0)
    size_mb = data.get("glb_size_mb", uploaded / 1e6)
    draws = data.get(
        "estimated_draw_calls", len(chunks) or guess["estimated_draw_calls"]
    )
    transparent = (
        sum(c.get("layer") == "Glass" for c in chunks)
        if chunks
        else guess["transparent_batches"]
    )
    tris = [c.get("triangles", 0) for c in chunks]
    peak = max(
        [
            data.get(
                "max_chunk_triangles", 0 if chunks else guess["max_chunk_triangles"]
            ),
            *tris,
        ]
    )
    total = data.get(
        "total_triangles", sum(tris) if chunks else guess["total_triangles"]
    )
    vram = data.get("estimated_vram_mb", round(memory, 3))
    sets = data.get("pbr_material_sets", len(sizes))
    metrics.update(
        budget_basis="manifest" if manifest is not None else "estimated",
        total_triangles=total,
        estimated_draw_calls=draws,
        max_chunk_triangles=peak,
        estimated_vram_mb=vram,
        pbr_material_sets=sets,
        transparent_batches=transparent,
        glb_size_mb=size_mb if manifest else None,
    )
    limit = 120 if block else 45
    if draws > limit:
        report.warn(
            "DRAW_CALLS",
            graph.id,
            f"{draws} draw calls exceed {limit}.",
            "Batch compatible details and share the master trim sheet.",
        )
    repeated = Counter(
        (v.name, v.shape, v.size, v.material_id, v.color)
        for v in volumes
        if v.role == "kit_instance" and not v.transparency and not v.instance_key
    )
    for (name, *_), count in repeated.items():
        if count >= 3:
            report.warn(
                "DRAW_CALLS",
                name,
                f"{count} identical kits have no instance key.",
                f"Set instance_key={name!r} on matching components.",
            )
    for c in chunks:
        ext = c.get("extent", 0)
        if isinstance(ext, (list, tuple)):
            ext = max(ext, default=0)
        if ext > 2048 or c.get("triangles", 0) > 18000:
            report.error(
                "MESH_BUDGET",
                c.get("name", graph.id),
                f"Chunk spans {ext:g} studs and has {c.get('triangles', 0)} triangles.",
                "Split the mesh before 18,000 triangles or 2,048 studs.",
            )
    if (peak > 18000 and max(tris, default=0) <= 18000) or data.get(
        "max_extent", 0
    ) > 2048:
        report.error(
            "MESH_BUDGET",
            graph.id,
            "A chunk exceeds the import limits.",
            "Split into chunks below 18,000 triangles and 2,048 studs.",
        )
    if size_mb > 20 or uploaded > 20_000_000:
        report.error(
            "MESH_BUDGET",
            graph.id,
            f"GLB export is {max(size_mb, uploaded / 1e6):.2f} MB.",
            "Use smaller embedded textures or export buildings separately.",
        )
    if total > 600000:
        report.warn(
            "MESH_BUDGET",
            graph.id,
            f"{total:,} visible triangles.",
            "Replace upper-floor geometry with opaque atlases.",
        )
    if any(v.can_touch or v.can_query for v in volumes):
        report.warn(
            "MESH_BUDGET",
            graph.id,
            "Visual geometry participates in touch or query events.",
            "Use separate primitive collision proxies.",
        )
    cap = 64 if block else 25
    if vram > cap:
        report.error(
            "VRAM_BUDGET",
            graph.id,
            f"{vram:g} MiB exceeds {cap} MiB"
            + (" and the 96 MiB hard ceiling." if vram > 96 else "."),
            "Share TintMask variants and reduce embedded texture resolution.",
        )
    if sets > 24 or data.get("duplicate_tint_sets"):
        report.warn(
            "VRAM_BUDGET",
            graph.id,
            "Too many separate texture sets.",
            "Reuse the same TintMask set across colors.",
        )
    if transparent > (24 if block else 8):
        report.warn(
            "TRANSPARENCY_BATCH",
            graph.id,
            f"{transparent} transparent batches.",
            "Merge transparent glass into shared glazing meshes.",
        )
    lights = [v for v in graph.walk() if isinstance(v, LightSpec)]
    shadows = [v for v in lights if v.shadows]
    metrics.update(lights=len(lights), shadow_lights=len(shadows))
    maximum = 6 if block else 2
    if len(shadows) > maximum:
        excess = ", ".join(v.name for v in shadows[maximum:])
        report.error(
            "SHADOW_LIGHT_BUDGET",
            graph.id,
            f"{len(shadows)} shadow lights exceed {maximum}.",
            f"Set Shadows=false on {excess}.",
        )
    for lamp in lights:
        if lamp.range > 32:
            report.error(
                "SHADOW_LIGHT_BUDGET",
                lamp.name,
                f"Range {lamp.range:g} exceeds 32.",
                "Clamp Range to 32 studs.",
            )
    if len(lights) - len(shadows) > (40 if block else 16):
        report.warn(
            "SHADOW_LIGHT_BUDGET",
            graph.id,
            "Many fill lights are active simultaneously.",
            "Stream fill lights with interiors.",
        )
    for v in volumes:
        if v.role in ("trim", "furniture", "decal") and v.cast_shadow:
            report.error(
                "SHADOW_LIGHT_BUDGET",
                v.name,
                "Small decor casts shadows.",
                "Set CastShadow=false.",
            )
