"""Shared, Qt-independent preview defaults, scene preparation and camera math."""

from dataclasses import dataclass

import numpy as np

from .geometry import frame_guide, part_bounds
from .renderer import frame, pack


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
    "azura": ViewDefaults(4, (19, -5), 1.075, True),
    "drive": ViewDefaults(5, (14, 4), 1.075, True),
}


def defaults(kind):
    return DEFAULTS.get(kind, ViewDefaults())


def is_light(part):
    return part.material == "Neon" and part.name in ("Diffuser", "Lamp", "Canopy light")


def prepare(view, scene, kind):
    """Install the renderer inputs shared by an offscreen camera and a Qt viewport."""
    config = defaults(kind)
    view.data = pack(scene.parts)
    lamps = [
        (*p.position, 15 if p.name == "Diffuser" else 8)
        for p in scene.parts
        if is_light(p)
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
