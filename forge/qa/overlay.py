"""Resolve architectural QA findings into glowing 3D viewport marker volumes."""

from __future__ import annotations

import re

from ..core import Part
from ..geometry import part_bounds

ERROR_COLOR = "FF3B30"
WARNING_COLOR = "FFAE00"
_COORD_RE = re.compile(r"\(\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\)")


def _scene_bounds(scene):
    parts = getattr(scene, "parts", ())
    if not parts:
        return (0.0, 0.0, 0.0), (10.0, 10.0, 10.0)
    lo, hi = part_bounds(parts)
    low, high = lo.min(axis=0), hi.max(axis=0)
    return tuple(float(v) for v in low), tuple(float(v) for v in high)


def _node_box(scene, node_label: str):
    """Find a world-space (center, size) box for a QA node path or part name."""
    graph = getattr(scene, "graph", None)
    tokens = [t.strip() for t in str(node_label).split("/") if t.strip()]
    leaf = tokens[-1] if tokens else ""

    if graph is not None:
        from ..ir import Room, SolidVolume, Story

        # 1. Exact Room match (carrying floor elevation from its parent Story).
        for story in graph.nodes():
            if not isinstance(story, Story):
                continue
            for room in story.children:
                if isinstance(room, Room) and (
                    room.id == leaf or room.id == node_label
                ):
                    a, b, c, d = room.bounds
                    h = max(4.0, float(story.height))
                    cx, cy, cz = (a + c) * 0.5, float(story.y) + h * 0.5, (b + d) * 0.5
                    sx, sz = max(2.0, c - a), max(2.0, d - b)
                    return (cx, cy, cz), (sx, h, sz)

        # 2. Match any named graph node (Story, Wing, Building) by aggregating its volumes.
        for node in graph.nodes():
            nid = getattr(node, "id", "")
            if nid and (nid == leaf or nid == node_label):
                vols = [v for v in node.walk() if isinstance(v, SolidVolume)]
                if vols:
                    lo, hi = part_bounds(vols)
                    low, high = lo.min(axis=0), hi.max(axis=0)
                    center = tuple(float((low[i] + high[i]) * 0.5) for i in range(3))
                    size = tuple(max(1.5, float(high[i] - low[i])) for i in range(3))
                    return center, size

        # 3. Match a SolidVolume by name.
        for vol in graph.walk():
            if isinstance(vol, SolidVolume) and (
                vol.name == leaf or vol.name == node_label
            ):
                return (
                    tuple(float(v) for v in vol.position),
                    tuple(max(1.5, float(v) + 0.35) for v in vol.size),
                )

    # 4. Fallback to matching legacy scene parts by name.
    matched = [
        p
        for p in getattr(scene, "parts", ())
        if p.name == leaf or p.name == node_label
    ]
    if matched:
        lo, hi = part_bounds(matched)
        low, high = lo.min(axis=0), hi.max(axis=0)
        center = tuple(float((low[i] + high[i]) * 0.5) for i in range(3))
        size = tuple(max(1.5, float(high[i] - low[i]) + 0.35) for i in range(3))
        return center, size

    return None


def _story_elevation(scene, node_label: str, default_y: float) -> float:
    graph = getattr(scene, "graph", None)
    if graph is None:
        return default_y
    from ..ir import Story

    tokens = {t.strip() for t in str(node_label).split("/") if t.strip()}
    for node in graph.nodes():
        if isinstance(node, Story) and node.id in tokens:
            return float(node.y)
    return default_y


def qa_markers(scene, report: dict | None) -> list[Part]:
    """Convert QA errors and warnings into semi-transparent glowing 3D preview parts."""
    if not report:
        return []
    errors = report.get("errors", ())
    warnings = report.get("warnings", ())
    if not errors and not warnings:
        return []

    low, high = _scene_bounds(scene)
    roof_x = (low[0] + high[0]) * 0.5
    roof_y = high[1]
    roof_z = (low[2] + high[2]) * 0.5
    fallback_idx = 0

    markers: list[Part] = []
    for severity, items in (("error", errors), ("warning", warnings)):
        color = ERROR_COLOR if severity == "error" else WARNING_COLOR
        alpha = 0.44 if severity == "error" else 0.58
        for item in items:
            code = item.get("code", "QA")
            node = item.get("node", "")
            message = item.get("message", "")
            box = None

            # Prefer explicit (x, z) coordinates when reported (doorways, obstructions).
            match = _COORD_RE.search(message)
            if match:
                x, z = float(match.group(1)), float(match.group(2))
                base_y = _story_elevation(scene, node, max(0.0, low[1]))
                box = ((x, base_y + 3.5, z), (4.4, 7.2, 4.4))
            else:
                box = _node_box(scene, node)

            if box is None:
                # Global metric finding: place a tidy beacon above the roofline.
                offset = (fallback_idx % 5 - 2) * 4.5
                fallback_idx += 1
                box = ((roof_x + offset, roof_y + 4.5, roof_z), (3.2, 3.2, 3.2))

            center, size = box
            markers.append(
                Part(
                    name=f"QA {severity.upper()} · {code}",
                    position=center,
                    size=size,
                    color=color,
                    material="Neon",
                    transparency=alpha,
                    preview_only=True,
                )
            )
            if severity == "error":
                # Add a slim vertical beacon pole so errors stand out in dense blocks.
                beacon_h = 12.0
                beacon_y = center[1] + size[1] * 0.5 + beacon_h * 0.5
                markers.append(
                    Part(
                        name=f"QA BEACON · {code}",
                        position=(center[0], beacon_y, center[2]),
                        size=(0.55, beacon_h, 0.55),
                        color=color,
                        material="Neon",
                        transparency=0.25,
                        preview_only=True,
                    )
                )
    return markers
