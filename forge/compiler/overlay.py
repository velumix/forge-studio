"""Prepare a data-only prefix for the static Studio Edit mode overlay script."""

import math
import re
from dataclasses import asdict
from pathlib import Path

import numpy as np

from ..geometry import rotations
from ..ir import CollisionPrimitive, InteractiveInstance, SceneGraph
from .textures import ATLASES, _key


def _literal(value):
    """Luau string literals use decimal byte escapes, not JSON's UTF-16 escapes."""
    if isinstance(value, str):
        escaped = re.sub(r'[\x00-\x1f"\\\x7f]', lambda m: f"\\{ord(m[0]):03d}", value)
        return f'"{escaped}"'
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "nil"
    if isinstance(value, int | float) and math.isfinite(value):
        return str(int(value)) if int(value) == value else repr(float(value))
    if isinstance(value, list | tuple):
        return "{" + ",".join(map(_literal, value)) + "}"
    if isinstance(value, dict):
        return (
            "{"
            + ",".join(f"[{_literal(k)}]={_literal(v)}" for k, v in value.items())
            + "}"
        )
    raise ValueError("Unexpected or non-finite overlay data")


def _finish(chunk):
    """Studio drops COLOR_0 on textured MeshParts. Recover one tint per batch.

    Vote by triangle area, so hundreds of tiny fillets cannot recolor a wall.
    Sign art, windows, vertex-only materials and transparent panes author their
    own colors and must never receive the substrate tint.
    """
    key = _key(chunk)
    if (
        not key
        or chunk.layer == "Glass"
        or key.startswith("signage_")
        or (key in ATLASES and key != "trim_sheet")
    ):
        return None
    colors, inverse = np.unique(chunk.rgba[:, :3], axis=0, return_inverse=True)
    if len(colors) > 1:
        a, b, c = chunk.vertices[chunk.faces].transpose(1, 0, 2)
        area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
        idx = np.bincount(inverse.ravel(), weights=area).argmax()
    else:
        idx = 0
    rgb = colors[idx].clip(0, 1)
    srgb = np.where(rgb <= 0.0031308, 12.92 * rgb, 1.055 * rgb ** (1 / 2.4) - 0.055)
    return bytes(np.rint(srgb * 255).astype("u1")).hex().upper()


def _references(chunks):
    """MeshPart origins in Forge studs, including separately transformed kit nodes."""
    for chunk in chunks:
        low, high = chunk.vertices.min(axis=0), chunk.vertices.max(axis=0)
        center = (low + high) / 2
        size = (high - low).round(5).tolist()
        tint = _finish(chunk)
        if not chunk.instances:
            yield chunk.name, center.round(5).tolist(), size, tint
            continue
        angles = rotations([v.rotation for v in chunk.instances])
        for i, (v, rot) in enumerate(zip(chunk.instances, angles, strict=True), 1):
            world = rot @ center + v.position
            yield f"{chunk.name}_{i}", world.round(5).tolist(), size, tint


def _elevators(graph: SceneGraph):
    """Deduplicate shaft metadata across stories into concrete floor-elevation specs."""
    from ..ir import Story

    story_y = {}
    shafts = {}
    for node in graph.nodes():
        if isinstance(node, Story):
            story_y[node.id] = float(node.y)
    for node in graph.nodes():
        if not isinstance(node, Story):
            continue
        for spec in node.metadata.get("elevators", ()):
            bounds = tuple(round(float(v), 4) for v in spec["bounds"])
            levels = tuple(spec.get("levels", ()))
            key = (bounds, levels)
            if key in shafts:
                continue
            floors = [
                {"id": lvl, "y": story_y[lvl]}
                for lvl in levels
                if lvl in story_y
            ]
            if len(floors) >= 2:
                shafts[key] = {
                    "bounds": list(bounds),
                    "door_width": float(spec.get("door_width", 5.0)),
                    "floors": floors,
                }
    return list(shafts.values())


def generate_overlay(
    graph: SceneGraph,
    model_name: str,
    collisions: list[CollisionPrimitive],
    *,
    chunks=(),
) -> str:
    """Return a standalone Studio Command Bar script. All units are studs."""
    rows = {
        "references": _references(chunks),
        "proxies": [
            (p.name, p.position, p.size, p.shape, p.rotation) for p in collisions
        ],
        "native": [
            asdict(n)
            for n in graph.walk()
            if isinstance(n, InteractiveInstance) and not n.properties.get("texture")
        ],
        "lights": [asdict(n) for n in graph.lights],
        "elevators": _elevators(graph),
    }
    lines = [
        "-- Run once in Studio Edit mode after Meter import at origin.",
        "local suppliedRoot = nil",
        f"local modelName = {_literal(model_name)}",
        f"local fitout = {_literal(bool(graph.metadata.get('realism', {}).get('interior_fitout')))}",
    ]
    for key, records in rows.items():
        lines.append(f"local {key} = {{")
        lines.extend("    " + _literal(row) + "," for row in records)
        lines.append("}")
    lines.append(Path(__file__).with_suffix(".luau").read_text(encoding="utf-8"))
    return "\n".join(lines)
