"""Independent, walkable collision geometry in world studs."""

from itertools import pairwise
from math import atan2, ceil, cos, degrees, radians, sin, tan

import numpy as np
from shapely import Polygon, constrained_delaunay_triangles

from ..ir import CollisionPrimitive, SceneGraph, SolidVolume
from .csg import _rotations

_EPS = 1e-8


def _rectangles(rows):
    """Coalesce identical occupied horizontal runs across consecutive rows."""
    active = {}
    for bottom, top, spans in rows:
        # Adjacent arch courses can differ by a few ULPs. A microscopic
        # phantom strip would become a full-width obstacle on import.
        if top - bottom <= _EPS:
            continue
        current = {}
        for left, right in spans:
            if right - left <= _EPS:
                continue
            start = active.pop((left, right), bottom)
            current[left, right] = start
        for (left, right), start in active.items():
            yield left, start, right, bottom
        active = current
    for (left, right), start in active.items():
        yield left, start, right, top


def _rows(width, height, holes):
    """Subtract sorted intervals directly, avoiding a dense grid of empty cells."""
    edges = {-height / 2, height / 2}
    for _, y, _, t in holes:
        edges.update((y, t))
    holes.sort()
    for bottom, top in pairwise(sorted(edges)):
        spans = []
        cursor = -width / 2
        for x, y, r, t in holes:
            if y < top and t > bottom:
                if x > cursor:
                    spans.append((cursor, x))
                cursor = max(cursor, r)
        if cursor < width / 2:
            spans.append((cursor, width / 2))
        yield bottom, top, spans


def _boxes(v):
    # Slabs are cut on XZ and walls on XY (ZY for X-normal partitions).
    slab = any(h.kind == "StairwellCutout" for h in v.cutouts)
    u, w, n = (0, 2, 1) if slab else ((2, 1, 0) if v.size[0] < v.size[2] else (0, 1, 2))
    half = np.asarray(v.size) / 2
    depths = {-half[n], half[n]}
    cuts = []
    for hole in v.collision_cuts():
        radius = np.asarray(hole.size) / 2
        radius[n] += 0.02  # match the CSG penetration allowance
        lo = np.maximum(-half, hole.offset - radius)
        hi = np.minimum(half, hole.offset + radius)
        if np.all(hi > lo):
            depths.update((lo[n], hi[n]))
            cuts.append((lo, hi))
    basis = _rotations([v])[0][:, [u, w, n]]
    # Through openings need one layer. Recesses also preserve the back skin.
    for near, far in pairwise(sorted(depths)):
        if far - near <= _EPS:
            continue
        holes = [
            (a[u], a[w], b[u], b[w]) for a, b in cuts if a[n] < far and b[n] > near
        ]
        for x, y, right, top in _rectangles(_rows(v.size[u], v.size[w], holes)):
            center = (
                v.position + basis @ np.array([x + right, y + top, near + far]) * 0.5
            )
            size = [0.0, 0.0, 0.0]
            size[u], size[w], size[n] = (
                float(right - x),
                float(top - y),
                float(far - near),
            )
            yield CollisionPrimitive(
                v.name, tuple(center.tolist()), tuple(size), rotation=v.rotation
            )


def _slab(v):
    rings = v.polygon
    edges = [edge for ring in rings for edge in pairwise((*ring, ring[0]))]
    if any(x != a and z != b for (x, z), (a, b) in edges):
        # A diagonal slab can be represented exactly with two sideways wedges
        # per constrained triangle, including around holes and concave corners.
        for tri in constrained_delaunay_triangles(Polygon(rings[0], rings[1:])).geoms:
            points = np.array(tri.exterior.coords)
            longest = np.linalg.norm(np.diff(points, axis=0), axis=1).argmax()
            a, b, apex = np.roll(points[:3], -longest, axis=0)
            tangent = (b - a) / np.linalg.norm(b - a)
            foot = a + tangent * ((apex - a) @ tangent)
            altitude = np.linalg.norm(apex - foot)
            for base in (a, b):
                dx, dz = foot - base
                run = np.hypot(dx, dz)
                if run < 1e-8:
                    continue
                roll = 90 if (apex - foot) @ (-dz, dx) > 0 else -90
                x, z = (base + apex) / 2
                yield CollisionPrimitive(
                    v.name,
                    (float(x), v.position[1], float(z)),
                    (v.size[1], float(altitude), float(run)),
                    "Wedge",
                    (0, degrees(atan2(dx, dz)), roll),
                )
        return

    def rows():
        for z, t in pairwise(sorted({p[1] for p, _ in edges})):
            xs = sorted(x for (x, a), (_, b) in edges if min(a, b) <= z < max(a, b))
            yield z, t, zip(xs[::2], xs[1::2], strict=True)

    for x, z, r, t in _rectangles(rows()):
        yield CollisionPrimitive(
            v.name, ((x + r) / 2, v.position[1], (z + t) / 2), (r - x, v.size[1], t - z)
        )


def arc_colliders(name, center, radius, height, thickness, start=0, stop=360):
    """Chordal boxes about the XZ centerline, with angles in degrees from +X."""
    if min(radius, height, thickness) <= 0 or not 0 < abs(stop - start) <= 360:
        raise ValueError("Expected positive dimensions and an arc up to 360 degrees")
    count = ceil(abs(stop - start) / 12)
    step = radians(stop - start) / count
    distance = radius * cos(step / 2)
    width = 2 * radius * sin(abs(step) / 2) + thickness * tan(abs(step) / 2)
    x, y, z = center
    return [
        CollisionPrimitive(
            name,
            (x + distance * cos(a), y, z + distance * sin(a)),
            (width, height, thickness),
            rotation=(0, 90 - degrees(a), 0),
        )
        for a in (radians(start) + (i + 0.5) * step for i in range(count))
    ]


def build_collisions(graph: SceneGraph) -> list[CollisionPrimitive]:
    """Keep authored ramps, railings and wall chords. Never hull visual meshes."""
    result = []
    for v in graph.walk():
        if isinstance(v, CollisionPrimitive):
            result.append(v)
        elif isinstance(v, SolidVolume) and v.collide:
            if v.polygon:
                for piece in v.pieces():
                    result.extend(_slab(piece))
            elif v.shape == "BeveledBox":
                # The roundover stays inside the author-defined collision box.
                result.append(
                    CollisionPrimitive(v.name, v.position, v.size, "Block", v.rotation)
                )
            elif v.triangles:
                raise ValueError(f"{v.name} needs explicit collision primitives")
            elif v.cutouts and v.shape == "Block":
                result.extend(_boxes(v))
            else:
                result.append(
                    CollisionPrimitive(v.name, v.position, v.size, v.shape, v.rotation)
                )
    return result
