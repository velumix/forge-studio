"""Multi-asset World / District Assembler: combine saved buildings + 3D models onto one grid.

Because building an entire city block one lonely project at a time is like painting a mural
through a keyhole. Drop saved Blueprints & Models at (X, Y, Z, yaw) and we snap, check overlaps,
and compile the whole district cleanly.
"""

from __future__ import annotations

import json
from dataclasses import replace
from math import cos, radians, sin
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt

from . import blueprint, core, modeler, projects
from .geometry import part_bounds
from .ir import (
    CollisionPrimitive,
    InteractiveInstance,
    SceneGraph,
    SolidVolume,
)

MAX_WORLD_DOC = 2_000_000


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class PlacementSpec(_Base):
    project: str = Field(min_length=1, max_length=48)
    label: str | None = Field(None, max_length=48)
    position: tuple[StrictFloat, StrictFloat, StrictFloat] = (0.0, 0.0, 0.0)
    yaw: StrictFloat = 0.0
    scale: StrictFloat = Field(1.0, gt=0.05, le=20.0)
    ground: StrictBool = True


class WorldSpec(_Base):
    schema_version: Literal["world-1.0"] = "world-1.0"
    name: str = Field(min_length=1, max_length=48)
    seed: StrictInt = Field(42, ge=0, le=999999)
    mood: Literal["los_santos_day", "vice_city_golden", "neon_rain_night"] = (
        "vice_city_golden"
    )
    weathering: StrictFloat = Field(0.3, ge=0.0, le=1.0)
    wetness: StrictFloat = Field(0.25, ge=0.0, le=1.0)
    ground_pad: tuple[StrictFloat, StrictFloat] | None = None
    placements: list[PlacementSpec] = Field(min_length=1, max_length=64)


def parse_world(source) -> dict:
    if isinstance(source, str):
        if len(source) > MAX_WORLD_DOC:
            raise ValueError("World document exceeds the 2 MB limit.")
        source = json.loads(source)
    if not isinstance(source, dict):
        raise TypeError("Expected a JSON object for world specification.")
    return WorldSpec.model_validate(source).model_dump(mode="json", exclude_unset=True)


def _rotate_xz(pt, yaw_deg: float, scale: float, offset):
    r = radians(yaw_deg)
    c, s = cos(r), sin(r)
    x, y, z = pt[0] * scale, pt[1] * scale, pt[2] * scale
    rx = x * c + z * s + offset[0]
    rz = -x * s + z * c + offset[2]
    return (rx, y + offset[1], rz)


def _load_child_scene(project_name: str, *, _seen: frozenset[str]):
    if project_name.lower() in _seen:
        raise ValueError(f"Recursive world placement cycle detected on {project_name!r}.")
    saved = projects.get(project_name)
    if saved.generator == "blueprint":
        return blueprint.generator.generate(saved.settings)
    if saved.generator == "model":
        return modeler.generator.generate(saved.settings)
    if saved.generator == "world":
        return compile_world(saved.settings, _seen=_seen | {project_name.lower()}).to_scene()
    plugins = core.discover()
    if saved.generator not in plugins:
        raise ValueError(f"Unavailable generator {saved.generator!r} for {project_name!r}.")
    return plugins[saved.generator].generate(plugins[saved.generator].defaults() | saved.settings)


def compile_world(document: dict | str, *, _seen: frozenset[str] = frozenset()) -> SceneGraph:
    """Assemble multiple saved Forge projects into one unified SceneGraph + overlap report."""
    spec = WorldSpec.model_validate(parse_world(document))
    graph = SceneGraph(name=spec.name, seed=spec.seed)
    graph.metadata["kind"] = "world"
    graph.metadata["realism"] = {
        "mood": spec.mood,
        "weathering": spec.weathering,
        "wetness": spec.wetness,
    }

    if spec.ground_pad is not None:
        gw, gd = float(spec.ground_pad[0]), float(spec.ground_pad[1])
        graph.site.elements.append(
            SolidVolume(
                "WorldPlaza",
                (0.0, -0.5, 0.0),
                (gw, 1.0, gd),
                "565355",
                "Asphalt",
                role="exterior_shell",
                material_id="asphalt_road",
                collide=True,
                can_collide=True,
                can_query=True,
            )
        )

    placed_boxes: list[tuple[str, tuple[float, float, float, float]]] = []
    for idx, item in enumerate(spec.placements, start=1):
        child_scene = _load_child_scene(item.project, _seen=_seen | {spec.name.lower()})
        tag = item.label or f"{item.project}_{idx}"
        child_graph = child_scene.graph or SceneGraph.from_legacy_scene(
            child_scene, item.project
        )

        # Compute child min_y for automatic ground snapping.
        vols = [v for v in child_graph.walk() if isinstance(v, SolidVolume)]
        if not vols:
            continue
        lo, _ = part_bounds(vols)
        min_y = float(lo[:, 1].min()) * item.scale
        base_offset = (
            float(item.position[0]),
            float(item.position[1]) - (min_y if item.ground else 0.0),
            float(item.position[2]),
        )

        world_vols = []
        for elem in child_graph.walk():
            if isinstance(elem, SolidVolume):
                np_pos = _rotate_xz(elem.position, item.yaw, item.scale, base_offset)
                np_size = tuple(float(s) * item.scale for s in elem.size)
                np_rot = (elem.rotation[0], elem.rotation[1] + item.yaw, elem.rotation[2])
                cloned = replace(
                    elem,
                    name=f"{tag}/{elem.name}",
                    position=np_pos,
                    size=np_size,
                    rotation=np_rot,
                )
                graph.site.elements.append(cloned)
                world_vols.append(cloned)
            elif isinstance(elem, CollisionPrimitive):
                np_pos = _rotate_xz(elem.position, item.yaw, item.scale, base_offset)
                np_size = tuple(float(s) * item.scale for s in elem.size)
                np_rot = (elem.rotation[0], elem.rotation[1] + item.yaw, elem.rotation[2])
                graph.site.elements.append(
                    replace(
                        elem,
                        name=f"{tag}/{elem.name}",
                        position=np_pos,
                        size=np_size,
                        rotation=np_rot,
                    )
                )
            elif isinstance(elem, InteractiveInstance):
                np_pos = _rotate_xz(elem.position, item.yaw, item.scale, base_offset)
                np_size = tuple(float(s) * item.scale for s in elem.size)
                props = dict(elem.properties)
                rot = props.get("rotation")
                if rot:
                    props["rotation"] = (rot[0], rot[1] + item.yaw, rot[2])
                else:
                    props["yaw"] = float(props.get("yaw", 0.0)) + item.yaw
                graph.site.elements.append(
                    replace(
                        elem,
                        name=f"{tag}/{elem.name}",
                        position=np_pos,
                        size=np_size,
                        properties=props,
                    )
                )

        for lt in child_graph.lights:
            if len(graph.lights) >= 32:
                break
            graph.lights.append(
                replace(
                    lt,
                    name=f"{tag}/{lt.name}",
                    position=_rotate_xz(lt.position, item.yaw, item.scale, base_offset),
                )
            )

        if world_vols:
            wlo, whi = part_bounds(world_vols)
            placed_boxes.append(
                (
                    tag,
                    (
                        float(wlo[:, 0].min()),
                        float(wlo[:, 2].min()),
                        float(whi[:, 0].max()),
                        float(whi[:, 2].max()),
                    ),
                )
            )

    # Report any accidental building-on-building collisions so the AI fixes spacing immediately.
    overlaps = []
    for i, (name_a, (ax0, az0, ax1, az1)) in enumerate(placed_boxes):
        for name_b, (bx0, bz0, bx1, bz1) in placed_boxes[i + 1 :]:
            if ax0 < bx1 - 0.25 and ax1 > bx0 + 0.25 and az0 < bz1 - 0.25 and az1 > bz0 + 0.25:
                overlaps.append({"a": name_a, "b": name_b})
    graph.metadata["overlaps"] = overlaps
    return graph


class WorldGenerator:
    title = "World District"
    icon = "buildings"
    validated = staticmethod(parse_world)

    @staticmethod
    def defaults():
        return {
            "schema_version": "world-1.0",
            "name": "Downtown Block",
            "mood": "vice_city_golden",
            "ground_pad": [160, 140],
            "placements": [
                {"project": "Hotel Azura", "position": [0, 0, 0], "yaw": 0}
            ],
        }

    @staticmethod
    def generate(settings):
        return compile_world(settings).to_scene()


generator = WorldGenerator()
