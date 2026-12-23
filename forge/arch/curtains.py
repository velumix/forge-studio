"""Gathered curtain pairs on recessed tracks beneath the suite cornice."""

from functools import lru_cache
from itertools import pairwise

from .interior import _overlaps


@lru_cache(maxsize=2)
def _pleats(side):
    """Loft the same pleated cross section from the hem to the heading.

    Flat lining at the glass closes the two side returns. The lower edge
    spreads out under gravity, with a small rise in the troughs of the folds.
    """
    from shapely import Polygon

    from ..solids import _surface

    outline = (
        (0, 0),
        (1, 0),
        (1, 0.42),
        (0.88, 0.92),
        (0.76, 0.95),
        (0.59, 0.33),
        (0.43, 1),
        (0.29, 0.98),
        (0.14, 0.31),
        (0.04, 0.73),
    )

    def hem(x, z):
        return (x, 0.006 * (1 - z), z)

    def waist(x, z):
        return (0.025 + x * 0.74, 0.39, 0.12 + z * 0.68)

    def heading(x, z):
        return (0.01 + x * 0.95, 1, 0.25 + z * 0.50)

    poly = Polygon(outline)
    faces = list(_surface(poly, hem, False))
    faces.extend(_surface(poly, heading, True))
    for lower, upper in pairwise((hem, waist, heading)):
        for a, b in pairwise(outline + outline[:1]):
            faces.append((lower(*a), upper(*a), upper(*b)))
            faces.append((upper(*b), lower(*b), lower(*a)))
    return tuple(
        (side * (x - 0.5), y - 0.5, z - 0.5)
        for face in faces
        for x, y, z in face[::side]
    )


def suite_curtains(node, room, plan, bounds, height):
    """Dress the outer jambs of each window bank, leaving the view open."""
    # The cornice drops 0.66 studs. Stay in front of the 0.36-stud interior
    # window stools, with the hem just clear of the finished floor.
    top = plan.story.y + height - 0.66
    length = height - 0.66 - 0.13 - 0.07
    openings = plan.story.metadata.get("openings", ())
    keep_clear = [f["bounds"] for f in room.metadata.get("furniture", ())]
    # Account for door swings around either corner, including internal links.
    for link in (*plan.connections, *openings):
        if link.get("kind", "DoorOpening") != "DoorOpening":
            continue
        x, _, z = link.get("center") or link["position"]
        radius = link["width"] / 2 + 0.4
        keep_clear.append((x - radius, z - radius, x + radius, z + radius))
    for side, (label, yaw) in enumerate(
        (("west", 90), ("north", 0), ("east", -90), ("south", 180))
    ):
        if plan.bounds[side] != bounds[side]:
            continue
        along = 1 - side % 2
        lo, hi = bounds[along], bounds[along + 2]
        windows = []
        for op in openings:
            if op["side"] != label:
                continue
            center = op["position"][2 * along]
            a, b = max(lo, center - op["width"] / 2), min(hi, center + op["width"] / 2)
            if a >= b:
                continue
            if op["kind"] != "WindowOpening" or op["sill"] < 0.65:
                # Never carry a curtain run over an exterior door.
                windows.clear()
                break
            windows.append((a, b))
        if not windows:
            continue
        # North/south tracks run through at corners. Stop perpendicular
        # tracks short of those returns so neither set of folds intersects.
        left, right = min(windows), max(windows)
        corner = 1.02 if along else 0.42
        start = max(lo + (corner if lo == plan.bounds[along] else 0.22), left[0] - 1.36)
        stop = min(
            hi - (corner if hi == plan.bounds[along + 2] else 0.22),
            right[1] + 1.36,
        )
        if stop - start < 5:
            continue
        plane = bounds[side] + (0.63 if side < 2 else -0.63)

        def point(u, y, plane=plane, along=along):
            return (plane, y, u) if along else (u, y, plane)

        panels = []
        for direction, end, window in ((1, start, left), (-1, stop, right)):
            # Panels can cover part of an outer pane, but never fill a small
            # window split by an interior partition.
            a, b = window
            margin = a - end if direction > 0 else end - b
            width = min(2.18, (b - a) * 0.42 + margin - 0.08)
            if width < 0.66:
                break
            center = end + direction * (width / 2 + 0.08)
            x, _, z = point(center, 0)
            dx, dz = (0.26, width / 2) if along else (width / 2, 0.26)
            footprint = (x - dx, z - dz, x + dx, z + dz)
            if any(_overlaps(area, footprint) for area in keep_clear):
                break
            panels.append((center, width, direction))
        if len(panels) != 2:
            continue
        node.box(
            "Curtain track",
            *point((start + stop) / 2, top - 0.065),
            stop - start,
            0.13,
            0.27,
            "C99857",
            "Metal",
            material_id="brushed_brass",
            role="trim",
            merge_group="Interior",
            rotation=(0, yaw, 0),
        )
        for center, width, direction in panels:
            panel = node.box(
                "Gathered curtain",
                *point(center, top - 0.13 - length / 2),
                width,
                length,
                0.44,
                "D8B98D",
                "Fabric",
                role="trim",
                merge_group="Interior",
                rotation=(0, yaw, 0),
            )
            panel.triangles = _pleats(direction if yaw in (0, -90) else -direction)
