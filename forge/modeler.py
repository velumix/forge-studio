"""Declarative CSG, lathe, extrusion, bevel & kitbash 3D model compiler for LLMs.

Because forcing an AI to write 400 lines of imperative box math just to model a fountain
or a food truck is stone-age nonsense. Hand it clean JSON; we emit watertight SceneGraphs.
"""

from __future__ import annotations

import json
from math import atan2, cos, degrees, lcm, radians, sin
from typing import Annotated, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt

from .bevel import Bevel
from .geometry import part_bounds, rotations
from .ir import (
    BooleanCutout,
    CollisionPrimitive,
    InteractiveInstance,
    LightSpec,
    SceneGraph,
    SolidVolume,
)
from .solids import prism, revolve

MAX_MODEL_DOC = 2_000_000

Vec3 = tuple[StrictFloat, StrictFloat, StrictFloat]
Vec2 = tuple[StrictFloat, StrictFloat]
Color = Annotated[str, Field(pattern=r"^#?[A-Fa-f0-9]{6}$")]
Positive = Annotated[StrictFloat, Field(gt=0, le=2048)]


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class CutoutSpec(_Base):
    offset: Vec3 = (0.0, 0.0, 0.0)
    size: tuple[Positive, Positive, Positive]
    kind: Literal["DoorOpening", "WindowOpening", "ArchOpening", "StairwellCutout"] = (
        "WindowOpening"
    )


class BevelSpec(_Base):
    radius: Positive
    axis: Literal["x", "y", "z"] | None = None
    rim: StrictFloat = Field(0.0, ge=0.0)
    segments: StrictInt = Field(3, ge=1, le=8)


class LinearArraySpec(_Base):
    count: StrictInt = Field(ge=2, le=128)
    offset: Vec3
    rotate_step: Vec3 = (0.0, 0.0, 0.0)


class RadialArraySpec(_Base):
    count: StrictInt = Field(ge=2, le=128)
    center: Vec2 = (0.0, 0.0)
    radius: StrictFloat = Field(0.0, ge=0.0, le=1024.0)
    start_angle: StrictFloat = 0.0
    sweep_angle: StrictFloat = 360.0
    face_center: StrictBool = True


class PartSpec(_Base):
    """One parametric solid (box, bevel, lathe, polygon extrusion, tube, wedge, sphere, cylinder)."""

    name: str = Field(min_length=1, max_length=64)
    shape: Literal[
        "box",
        "beveled_box",
        "cylinder",
        "sphere",
        "wedge",
        "corner_wedge",
        "extrude",
        "revolve",
        "tube",
    ] = "box"
    position: Vec3 = (0.0, 0.0, 0.0)
    size: tuple[Positive, Positive, Positive] = (4.0, 4.0, 4.0)
    rotation: Vec3 = (0.0, 0.0, 0.0)
    color: Color = "D8D2C5"
    material: str = "Concrete"
    material_id: str = ""
    transparency: StrictFloat = Field(0.0, ge=0.0, le=0.98)
    role: Literal[
        "exterior_shell",
        "interior_wall",
        "floor_slab",
        "roof",
        "trim",
        "glass_opaque",
        "glass_transparent",
        "kit_instance",
        "furniture",
        "foliage",
        "decal",
    ] = "exterior_shell"
    collide: StrictBool = True
    # Shape-specific geometry inputs
    bevel: BevelSpec | None = None
    cutouts: list[CutoutSpec] = Field(default_factory=list, max_length=32)
    points: list[Vec2] | None = Field(None, min_length=3, max_length=256)
    holes: list[list[Vec2]] = Field(default_factory=list, max_length=16)
    height: Positive | None = None
    profile: list[Vec2] | None = Field(None, min_length=2, max_length=128)
    segments: StrictInt = Field(24, ge=8, le=128)
    flutes: StrictInt = Field(0, ge=0, le=32)
    start: Vec3 | None = None
    end: Vec3 | None = None
    radius: Positive | None = None
    # Symmetry & repetition modifiers
    mirror: Literal["none", "x", "z", "xz"] = "none"
    linear_array: LinearArraySpec | None = None
    radial_array: RadialArraySpec | None = None


class GroupSpec(_Base):
    """Reusable sub-assembly with optional transform, mirroring, and arrays."""

    name: str = Field(min_length=1, max_length=64)
    position: Vec3 = (0.0, 0.0, 0.0)
    rotation: Vec3 = (0.0, 0.0, 0.0)
    parts: list[PartSpec] = Field(default_factory=list, max_length=256)
    mirror: Literal["none", "x", "z", "xz"] = "none"
    linear_array: LinearArraySpec | None = None
    radial_array: RadialArraySpec | None = None


class LightItemSpec(_Base):
    name: str = "Lamp"
    kind: Literal["PointLight", "SpotLight", "SurfaceLight"] = "PointLight"
    position: Vec3
    color: Color = "FFDBA5"
    range: StrictFloat = Field(16.0, ge=0.1, le=32.0)
    brightness: StrictFloat = Field(1.5, ge=0.0, le=10.0)
    shadows: StrictBool = False


class InteractiveItemSpec(_Base):
    name: str = Field(min_length=1, max_length=64)
    kind: Literal["Seat", "HingedDoor", "SlidingDoor", "SurfaceGui", "Beam", "TrussPart"]
    position: Vec3
    size: tuple[Positive, Positive, Positive] = (2.0, 1.0, 2.0)
    rotation: Vec3 = (0.0, 0.0, 0.0)
    text: str | None = Field(None, max_length=80)
    color: Color | None = None
    neon: StrictBool = True
    swing: StrictFloat | None = None
    travel: Vec3 | None = None


class ModelSpec(_Base):
    """Root declarative 3D model document (schema_version='model-1.0')."""

    schema_version: Literal["model-1.0"] = "model-1.0"
    name: str = Field(min_length=1, max_length=48)
    seed: StrictInt = Field(42, ge=0, le=999999)
    mood: Literal["los_santos_day", "vice_city_golden", "neon_rain_night"] = (
        "vice_city_golden"
    )
    ground: StrictBool = True
    weathering: StrictFloat = Field(0.25, ge=0.0, le=1.0)
    wetness: StrictFloat = Field(0.15, ge=0.0, le=1.0)
    parts: list[PartSpec] = Field(default_factory=list, max_length=512)
    groups: list[GroupSpec] = Field(default_factory=list, max_length=128)
    lights: list[LightItemSpec] = Field(default_factory=list, max_length=32)
    interactive: list[InteractiveItemSpec] = Field(default_factory=list, max_length=64)


def parse_model(source) -> dict:
    if isinstance(source, str):
        if len(source) > MAX_MODEL_DOC:
            raise ValueError("Model document exceeds the 2 MB limit.")
        source = json.loads(source)
    if not isinstance(source, dict):
        raise TypeError("Expected a JSON object for model specification.")
    return ModelSpec.model_validate(source).model_dump(mode="json", exclude_unset=True)


def _mirror_signs(mode: str) -> list[tuple[int, int]]:
    if mode == "x":
        return [(1, 1), (-1, 1)]
    if mode == "z":
        return [(1, 1), (1, -1)]
    if mode == "xz":
        return [(1, 1), (-1, 1), (1, -1), (-1, -1)]
    return [(1, 1)]


def _expand_transforms(
    base_pos: Vec3,
    base_rot: Vec3,
    mirror: str,
    linear: LinearArraySpec | None,
    radial: RadialArraySpec | None,
) -> list[tuple[Vec3, Vec3]]:
    """Expand mirror + linear_array + radial_array into concrete world (pos, rot) placements."""
    items: list[tuple[Vec3, Vec3]] = [(base_pos, base_rot)]

    if linear is not None:
        ox, oy, oz = linear.offset
        drx, dry, drz = linear.rotate_step
        expanded = []
        for pos, rot in items:
            for i in range(linear.count):
                expanded.append(
                    (
                        (pos[0] + ox * i, pos[1] + oy * i, pos[2] + oz * i),
                        (rot[0] + drx * i, rot[1] + dry * i, rot[2] + drz * i),
                    )
                )
        items = expanded

    if radial is not None:
        cx, cz = radial.center
        step = (
            radial.sweep_angle / radial.count
            if abs(radial.sweep_angle) >= 360.0
            else radial.sweep_angle / max(1, radial.count - 1)
        )
        expanded = []
        for pos, rot in items:
            for i in range(radial.count):
                ang = radial.start_angle + step * i
                rad = radians(ang)
                px = cx + cos(rad) * radial.radius + pos[0]
                pz = cz + sin(rad) * radial.radius + pos[2]
                yaw_add = (-ang + 90.0) if radial.face_center else -ang
                expanded.append(
                    ((px, pos[1], pz), (rot[0], rot[1] + yaw_add, rot[2]))
                )
        items = expanded

    if mirror != "none":
        mirrored = []
        seen = set()
        for pos, rot in items:
            for sx, sz in _mirror_signs(mirror):
                mp = (pos[0] * sx, pos[1], pos[2] * sz)
                # Flip yaw/roll cleanly across reflection axes so wedges/arches stay symmetric.
                ry = -rot[1] if (sx * sz < 0) else rot[1]
                rz = -rot[2] if sx < 0 else rot[2]
                rx = -rot[0] if sz < 0 else rot[0]
                key = (round(mp[0], 4), round(mp[1], 4), round(mp[2], 4), sx, sz)
                if key in seen:
                    continue
                seen.add(key)
                mirrored.append((mp, (rx, ry, rz)))
        items = mirrored

    return items


def _make_volume(spec: PartSpec, pos: Vec3, rot: Vec3, label: str) -> SolidVolume:
    color = spec.color.lstrip("#").upper()
    common = {
        "role": spec.role,
        "material_id": spec.material_id,
        "transparency": spec.transparency,
        "collide": spec.collide,
        "can_collide": spec.collide,
        "can_query": spec.collide,
    }

    if spec.shape == "tube":
        # Connect arbitrary 3D points cleanly with a rotated cylinder — because nobody wants to do atan2 in JSON.
        if spec.start is None or spec.end is None:
            raise ValueError(f"Tube '{spec.name}' requires 'start' and 'end' XYZ points.")
        a = np.asarray(spec.start, dtype="f8")
        b = np.asarray(spec.end, dtype="f8")
        delta = b - a
        length = float(np.linalg.norm(delta))
        if length < 1e-4:
            raise ValueError(f"Tube '{spec.name}' has zero length.")
        diam = float((spec.radius or 0.5) * 2.0)
        mid = tuple(((a + b) * 0.5 + np.asarray(pos, dtype="f8")).tolist())
        # Forge cylinders align their main axis along local X.
        yaw = -degrees(atan2(delta[2], delta[0]))
        horiz = float(np.hypot(delta[0], delta[2]))
        pitch = degrees(atan2(delta[1], horiz))
        return SolidVolume(
            label,
            mid,
            (length, diam, diam),
            color,
            spec.material,
            shape="Cylinder",
            rotation=(0.0, yaw, pitch),
            **common,
        )

    if spec.shape == "extrude":
        if not spec.points or spec.height is None:
            raise ValueError(
                f"Extrude '{spec.name}' requires 'points' (2D XZ polygon) and 'height'."
            )
        shifted = [(p[0] + pos[0], p[1] + pos[2]) for p in spec.points]
        shifted_holes = [
            [(h[0] + pos[0], h[1] + pos[2]) for h in hole] for hole in spec.holes
        ]
        vol = prism(
            label,
            shifted,
            pos[1],
            spec.height,
            color,
            spec.material,
            holes=shifted_holes,
            **common,
        )
        vol.rotation = rot
        return vol

    if spec.shape == "revolve":
        if not spec.profile:
            raise ValueError(
                f"Revolve '{spec.name}' requires 'profile' ([[radius, y], ...] with rising y)."
            )
        # LLMs love authoring horizontal shelves with duplicate Y values; nudge ties by 0.01 stud so manifold3d doesn't throw a fit.
        cleaned = []
        last_y = None
        for r, y in spec.profile:
            y_val = float(y)
            if last_y is not None and y_val <= last_y:
                y_val = last_y + 0.01
            cleaned.append([max(0.05, float(r)), y_val])
            last_y = y_val
        flutes = spec.flutes if spec.flutes >= 4 and len(cleaned) >= 3 else 0
        if flutes:
            step = lcm(4, flutes)
            min_seg = max(spec.segments, flutes * 5)
            seg = ((min_seg + step - 1) // step) * step
            if seg > 128:
                flutes = 0
                seg = max(8, min(128, (spec.segments // 4) * 4))
        else:
            seg = max(8, min(128, (spec.segments // 4) * 4))
        vol = revolve(
            label,
            pos,
            cleaned,
            color,
            spec.material,
            segments=seg,
            flutes=flutes,
            **common,
        )
        vol.rotation = rot
        return vol

    if spec.shape == "beveled_box":
        bv = spec.bevel or BevelSpec(radius=min(spec.size) * 0.12)
        tris = Bevel(bv.radius, bv.axis, bv.rim, bv.segments).triangles(spec.size)
        return SolidVolume(
            label,
            pos,
            spec.size,
            color,
            spec.material,
            shape="BeveledBox",
            rotation=rot,
            triangles=tris,
            **common,
        )

    shape_map = {
        "box": "Block",
        "cylinder": "Cylinder",
        "sphere": "Ball",
        "wedge": "Wedge",
        "corner_wedge": "CornerWedge",
    }
    cutouts = [
        BooleanCutout(c.kind, c.offset, c.size) for c in spec.cutouts
    ]
    return SolidVolume(
        label,
        pos,
        spec.size,
        color,
        spec.material,
        shape=shape_map[spec.shape],
        rotation=rot,
        cutouts=cutouts,
        **common,
    )


def _compose_group_transform(
    local_pos: Vec3, local_rot: Vec3, grp_pos: Vec3, grp_rot: Vec3
) -> tuple[Vec3, Vec3]:
    if any(grp_rot):
        rmat = rotations([grp_rot])[0]
        world = rmat @ np.asarray(local_pos, dtype="f8") + np.asarray(grp_pos, dtype="f8")
    else:
        world = np.asarray(local_pos, dtype="f8") + np.asarray(grp_pos, dtype="f8")
    return (
        (float(world[0]), float(world[1]), float(world[2])),
        (local_rot[0] + grp_rot[0], local_rot[1] + grp_rot[1], local_rot[2] + grp_rot[2]),
    )


def compile_model(document: dict | str) -> SceneGraph:
    """Compile a declarative ModelSpec into a watertight, renderable, exportable SceneGraph."""
    spec = ModelSpec.model_validate(parse_model(document))
    graph = SceneGraph(name=spec.name, seed=spec.seed)
    graph.metadata["kind"] = "model"
    graph.metadata["realism"] = {
        "mood": spec.mood,
        "weathering": spec.weathering,
        "wetness": spec.wetness,
    }

    volumes: list[SolidVolume] = []
    for part_spec in spec.parts:
        placements = _expand_transforms(
            part_spec.position,
            part_spec.rotation,
            part_spec.mirror,
            part_spec.linear_array,
            part_spec.radial_array,
        )
        for idx, (pos, rot) in enumerate(placements, start=1):
            label = part_spec.name if len(placements) == 1 else f"{part_spec.name}_{idx}"
            volumes.append(_make_volume(part_spec, pos, rot, label))

    for grp in spec.groups:
        grp_placements = _expand_transforms(
            grp.position,
            grp.rotation,
            grp.mirror,
            grp.linear_array,
            grp.radial_array,
        )
        for g_idx, (g_pos, g_rot) in enumerate(grp_placements, start=1):
            prefix = grp.name if len(grp_placements) == 1 else f"{grp.name}_{g_idx}"
            for part_spec in grp.parts:
                inner = _expand_transforms(
                    part_spec.position,
                    part_spec.rotation,
                    part_spec.mirror,
                    part_spec.linear_array,
                    part_spec.radial_array,
                )
                for p_idx, (l_pos, l_rot) in enumerate(inner, start=1):
                    w_pos, w_rot = _compose_group_transform(l_pos, l_rot, g_pos, g_rot)
                    suffix = "" if len(inner) == 1 else f"_{p_idx}"
                    volumes.append(
                        _make_volume(
                            part_spec, w_pos, w_rot, f"{prefix}/{part_spec.name}{suffix}"
                        )
                    )

    if not volumes:
        raise ValueError("Model must emit at least one solid part.")

    # Auto-ground so nobody accidentally ships a floating sculpture 4 studs in the air.
    lift_y = 0.0
    if spec.ground:
        lo, _ = part_bounds(volumes)
        min_y = float(lo[:, 1].min())
        if abs(min_y) > 1e-4:
            lift_y = -min_y
            for vol in volumes:
                vol.position = (vol.position[0], vol.position[1] + lift_y, vol.position[2])

    for vol in volumes:
        want_collide = vol.collide and vol.transparency < 0.9
        if vol.shape in ("Revolved", "BeveledBox", "ExtrudedPolygon", "SweptProfile"):
            # Custom triangle solids use explicit CollisionPrimitives instead of auto-prism decomposition.
            vol.collide = False
        graph.site.elements.append(vol)
        if want_collide and vol.shape in ("Revolved", "BeveledBox", "ExtrudedPolygon", "SweptProfile"):
            graph.site.elements.append(
                CollisionPrimitive(vol.name, vol.position, vol.size, "Block", vol.rotation)
            )

    for lt in spec.lights:
        graph.lights.append(
            LightSpec(
                lt.name,
                (lt.position[0], lt.position[1] + lift_y, lt.position[2]),
                lt.color.lstrip("#").upper(),
                lt.range,
                lt.brightness,
                lt.shadows,
                lt.kind,
            )
        )

    for item in spec.interactive:
        props = {"rotation": item.rotation}
        if item.text is not None:
            props["text"] = item.text
            props["neon"] = item.neon
        if item.color is not None:
            props["color"] = item.color.lstrip("#").upper()
        if item.swing is not None:
            props["swing"] = item.swing
        if item.travel is not None:
            props["travel"] = item.travel
        graph.site.elements.append(
            InteractiveInstance(
                item.kind,
                item.name,
                (item.position[0], item.position[1] + lift_y, item.position[2]),
                item.size,
                props,
            )
        )

    return graph


class ModelGenerator:
    """First-class Forge generator adapter so declarative 3D models live right beside Blueprints."""

    title = "3D Model"
    icon = "cube"
    validated = staticmethod(parse_model)

    @staticmethod
    def defaults():
        return {
            "schema_version": "model-1.0",
            "name": "Art Deco Fountain",
            "mood": "vice_city_golden",
            "parts": [
                {
                    "name": "Basin",
                    "shape": "revolve",
                    "position": [0, 0, 0],
                    "profile": [[8.0, 0.0], [8.5, 1.8], [7.6, 2.2], [2.2, 2.3], [1.8, 6.0], [4.2, 6.4], [1.0, 6.8], [0.6, 8.6]],
                    "segments": 32,
                    "flutes": 8,
                    "color": "E8DEC8",
                    "material": "Limestone",
                    "material_id": "limestone_ashlar",
                },
                {
                    "name": "WaterPool",
                    "shape": "cylinder",
                    "position": [0, 1.8, 0],
                    "size": [0.4, 14.8, 14.8],
                    "rotation": [0, 0, 90],
                    "color": "38A3B8",
                    "material": "Glass",
                    "transparency": 0.35,
                    "collide": False,
                },
            ],
        }

    @staticmethod
    def generate(settings):
        return compile_model(settings).to_scene()


generator = ModelGenerator()
