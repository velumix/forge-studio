"""Prepare a data-only prefix for the static Studio Edit mode overlay script."""

import math
import re
from dataclasses import asdict
from pathlib import Path

from ..ir import CollisionPrimitive, InteractiveInstance, SceneGraph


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


def generate_overlay(
    graph: SceneGraph, model_name: str, collisions: list[CollisionPrimitive]
) -> str:
    """Return a standalone Studio Command Bar script. All units are studs."""
    rows = {
        "proxies": [
            (p.name, p.position, p.size, p.shape, p.rotation) for p in collisions
        ],
        "native": [
            asdict(n)
            for n in graph.walk()
            if isinstance(n, InteractiveInstance) and not n.properties.get("texture")
        ],
        "lights": [asdict(n) for n in graph.lights],
    }
    lines = [
        "-- Run once in Studio Edit mode after Meter import at origin.",
        "local suppliedRoot = nil",
        f"local modelName = {_literal(model_name)}",
    ]
    for key, records in rows.items():
        lines.append(f"local {key} = {{")
        lines.extend("    " + _literal(row) + "," for row in records)
        lines.append("}")
    lines.append(Path(__file__).with_suffix(".luau").read_text(encoding="utf-8"))
    return "\n".join(lines)
