"""Shared, Qt-independent preview defaults, scene preparation and camera math."""

from dataclasses import dataclass

import numpy as np

from .core import is_light
from .geometry import frame_guide, part_bounds
from .renderer import frame, material_key, pack


@dataclass(frozen=True)
class ViewDefaults:
    site: int = 0
    angles: tuple[float, float] = (34, 23)
    zoom: float = 1.0
    evening: bool = False


DEFAULTS = {
    "apartment": ViewDefaults(1, (27, 7)),
    "city": ViewDefaults(2, (32, 23)),
    "park": ViewDefaults(3, (30, 21)),
    "blueprint": ViewDefaults(4, (26, 15), 1.03),
    "meridian_corner": ViewDefaults(4, (26, 14), 1.04),
    "azura": ViewDefaults(4, (19, -5), 1.075, True),
    "drive": ViewDefaults(5, (14, 4), 1.075, True),
}


def defaults(kind):
    return DEFAULTS.get(kind, ViewDefaults())


def collision_view(scene):
    # Treads sit above the continuous physical ramp. Reveal the walking plane.
    parts = [p for p in scene.parts if p.name not in ("Nosing", "Tread")]
    return parts + [c.preview() for c in scene.collisions]


def compose_preview_parts(scene, *, show_collisions=False, qa_parts=()):
    parts = collision_view(scene) if show_collisions else scene.parts
    if qa_parts:
        return list(parts) + list(qa_parts)
    return parts


def pack_preview(parts, textured, signs):
    if not textured:
        return pack(parts), ()
    from .textures import resolve

    names = {material_key(p) for p in parts if p.transparency < 1}
    resolved = {}
    for name in sorted(names):
        if name in ("windows", "decals"):
            resolved[name] = name
        elif key := resolve(name):
            resolved[name] = key
    if "print_atlas" in resolved:
        from .textures.print_atlas import extended

        if extended(parts):
            resolved["print_atlas"] = "print_atlas_hd"
    # The shader supports the complete catalog plus additional sign boards.
    # Keep the tube fallback on any signs that exceed the layer budget.
    remaining = 64 - len(set(resolved.values()))
    for name in sorted(names.intersection(signs))[:remaining]:
        resolved[name] = name
    ids = tuple(sorted(set(resolved.values())))
    layers = {name: ids.index(key) + 1 for name, key in resolved.items()}
    return pack(parts, layers), ids


def prepare(view, scene, kind):
    """Install the renderer inputs shared by an offscreen camera and a Qt viewport."""
    config = defaults(kind)
    parts = compose_preview_parts(
        scene,
        show_collisions=getattr(view, "show_collisions", False),
        qa_parts=getattr(view, "qa_parts", ()) if getattr(view, "show_qa", False) else (),
    )
    # Keep raw plugins on the fast path. Graphs use the same material aliases
    # as the mesh compiler, with one texture layer shared across palette tints.
    graph = scene.graph
    view.realism = graph.metadata.get("realism", {}) if graph else {}
    view.material_seed = graph.seed if graph else 42
    view.signs = {}
    if graph:
        from .ir import InteractiveInstance

        for sign in graph.walk():
            if isinstance(sign, InteractiveInstance) and sign.kind == "SurfaceGui":
                props = sign.properties
                if name := props.get("texture"):
                    view.signs[name] = (
                        props["text"],
                        sign.size[0] / sign.size[1],
                        props.get("neon", True),
                    )
    view.data, view.material_ids = pack_preview(
        parts, graph or any(p.material_id for p in parts), view.signs
    )
    lamps = [
        (*p.position, 15 if p.name == "Diffuser" else 8)
        for p in scene.parts
        if is_light(p)
    ]
    view.lamp_colors = np.tile(np.array([1, 0.58, 0.24, 1], dtype="f4"), (32, 1))
    if scene.lights is not None:
        lamps = [(*p.position, p.range) for p in scene.lights]
        for i, light in enumerate(scene.lights[:32]):
            view.lamp_colors[i] = [
                *(c / 255 for c in bytes.fromhex(light.color)),
                light.brightness,
            ]
    view.lights = np.zeros((32, 4), dtype="f4")
    view.light_count = min(len(lamps), 32)
    if lamps:
        view.lights[: view.light_count] = lamps[:32]
    lo, hi = part_bounds(scene.parts)
    low, high = lo.min(axis=0), hi.max(axis=0)
    view.center = (high + low) * 0.5
    view.extent = high - low
    floor = scene.parts[0]
    view.site = (floor.size[0] / 2, floor.size[2] / 2 + floor.position[2], config.site)
    view.default = config.angles
    view.home_zoom = config.zoom
    view.guide = frame_guide(lo, hi, view.center, view.default)
    view.dirty = True
    return lo, hi


def street_pitch(view, aspect):
    # Derive pitch from orbit distance so the lens sits at six studs above grade.
    result = frame(view.center, view.extent, 17, 0, aspect, 1, view.pan, view.guide)
    distance = np.linalg.norm(result[2] - view.center)
    return float(
        np.degrees(np.arcsin(np.clip((6 - view.center[1]) / distance, -0.95, 0.95)))
    )
