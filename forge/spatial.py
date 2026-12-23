"""Spatial tape-measure and unoccupied floor-space solver for LLM scene introspection.

So the AI stops blindly dropping sofas on top of lobby doors and pretending it's "open concept".
"""

from __future__ import annotations

from shapely import box, unary_union

from .geometry import part_bounds


def _rect_dict(a: float, b: float, c: float, d: float) -> dict:
    return {
        "min_x": round(float(a), 2),
        "min_z": round(float(b), 2),
        "max_x": round(float(c), 2),
        "max_z": round(float(d), 2),
        "center": [round(float((a + c) * 0.5), 2), round(float((b + d) * 0.5), 2)],
        "size": [round(float(c - a), 2), round(float(d - b), 2)],
    }


def _largest_free_rects(room_poly, occupied_polys) -> list[dict]:
    """Return usable free floor bounding regions inside a room after subtracting obstacles."""
    if occupied_polys:
        free = room_poly.difference(unary_union(occupied_polys))
    else:
        free = room_poly
    if free.is_empty:
        return []
    geoms = list(free.geoms) if hasattr(free, "geoms") else [free]
    rects = []
    for g in sorted(geoms, key=lambda item: item.area, reverse=True)[:4]:
        if g.area < 4.0:
            continue
        a, b, c, d = g.bounds
        rects.append(_rect_dict(a, b, c, d) | {"area": round(float(g.area), 2)})
    return rects


def inspect_space(scene) -> dict:
    """Extract exact world bounds, rooms, doors, stairs, elevators, and free floor zones."""
    parts = getattr(scene, "parts", ())
    if not parts:
        return {"bounds": None, "stories": [], "rooms": [], "openings": [], "elevators": []}

    lo, hi = part_bounds(parts)
    low, high = lo.min(axis=0), hi.max(axis=0)
    summary = {
        "bounds": {
            "min": [round(float(v), 2) for v in low],
            "max": [round(float(v), 2) for v in high],
            "size": [round(float(high[i] - low[i]), 2) for i in range(3)],
        },
        "floor_elevations": [round(float(y), 2) for y in getattr(scene, "floor_elevations", ())],
        "stories": [],
        "rooms": [],
        "openings": [],
        "elevators": [],
    }

    graph = getattr(scene, "graph", None)
    if graph is None:
        return summary

    from .ir import Room, SolidVolume, Story

    seen_elev = set()
    for node in graph.nodes():
        if not isinstance(node, Story):
            continue
        sb = node.bounds
        summary["stories"].append(
            {
                "id": node.id,
                "y": round(float(node.y), 2),
                "height": round(float(node.height), 2),
                "enterable": bool(node.enterable),
                "bounds": _rect_dict(*sb) if sb else None,
            }
        )

        # Collect doorway keep-out pads on this story (3.5-stud R15 approach clearance).
        door_keepouts = []
        for o in (*node.metadata.get("openings", ()), *node.metadata.get("connections", ())):
            pos = o.get("position") or o.get("center")
            if not pos:
                continue
            x, z = float(pos[0]), float(pos[2])
            w = float(o.get("width", 4.0))
            kind = o.get("kind") or o.get("door_type", "door")
            summary["openings"].append(
                {
                    "story": node.id,
                    "kind": kind,
                    "position": [round(x, 2), round(float(node.y), 2), round(z, 2)],
                    "width": round(w, 2),
                }
            )
            if "Door" in str(kind) or "door" in str(kind) or "Arch" in str(kind):
                door_keepouts.append(box(x - 3.5, z - 3.5, x + 3.5, z + 3.5))

        for elev in node.metadata.get("elevators", ()):
            key = (tuple(round(v, 2) for v in elev["bounds"]), tuple(elev.get("levels", ())))
            if key not in seen_elev:
                seen_elev.add(key)
                summary["elevators"].append(
                    {
                        "bounds": _rect_dict(*elev["bounds"]),
                        "levels": list(elev.get("levels", ())),
                    }
                )

        # Collect furniture obstacle footprints on this story.
        furn_boxes = []
        for elem in node.walk():
            if isinstance(elem, SolidVolume) and elem.role == "furniture":
                px, pz = float(elem.position[0]), float(elem.position[2])
                hx, hz = float(elem.size[0]) * 0.5, float(elem.size[2]) * 0.5
                furn_boxes.append(box(px - hx, pz - hz, px + hx, pz + hz))

        for child in node.children:
            if not isinstance(child, Room):
                continue
            a, b, c, d = child.bounds
            # Inset 1.0 stud from walls so reported free zones never clip drywall.
            inner = box(a + 1.0, b + 1.0, c - 1.0, d - 1.0)
            free_zones = (
                _largest_free_rects(inner, [*door_keepouts, *furn_boxes])
                if inner.area > 1.0
                else []
            )
            summary["rooms"].append(
                {
                    "id": child.id,
                    "story": node.id,
                    "y": round(float(node.y), 2),
                    "height": round(float(node.height), 2),
                    "bounds": _rect_dict(a, b, c, d),
                    "free_zones": free_zones,
                }
            )

    return summary
