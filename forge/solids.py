"""Constrained planar caps and connected polygon rings in Y-up world space."""

import itertools
from dataclasses import replace
from functools import lru_cache
from math import ceil, cos, pi, radians, sin, tau

import numpy as np
from shapely import Polygon, box, constrained_delaunay_triangles, orient_polygons

from .ir import CollisionPrimitive, SolidVolume


def _surface(poly, lift, reverse):
    for triangle in constrained_delaunay_triangles(poly).geoms:
        ring = list(orient_polygons(triangle, exterior_cw=reverse).exterior.coords)[:-1]
        yield [lift(x, z) for x, z in ring]


def _volume(name, triangles, color, material, shape, **kwargs):
    xyz = np.asarray(triangles).reshape(-1, 3)
    lo, hi = xyz.min(axis=0), xyz.max(axis=0)
    center = (lo + hi) * 0.5
    data = tuple(map(tuple, ((xyz - center) / (hi - lo)).tolist()))
    return SolidVolume(
        name,
        tuple(center.tolist()),
        tuple((hi - lo).tolist()),
        color.lstrip("#"),
        material,
        shape,
        triangles=data,
        **kwargs,
    )


def _rings(polygon):
    return tuple(
        tuple(ring.coords[:-1]) for ring in (polygon.exterior, *polygon.interiors)
    )


def revolve(name, origin, profile, color, material, *, segments, flutes=0, **kwargs):
    """Turn a filled, axis-capped section into a single seamless Y-up mesh."""
    from manifold3d import CrossSection

    origin = np.asarray(origin, dtype="f8")
    if origin.shape != (3,) or not np.isfinite(origin).all():
        raise ValueError("Expected a finite XYZ origin for a turned profile")
    section = np.asarray(profile, dtype="f8")
    if (
        section.ndim != 2
        or section.shape[1] != 2
        or len(section) < 2
        or not np.isfinite(section).all()
        or np.any(section[:, 0] <= 0)
        or np.any(np.diff(section[:, 1]) <= 0)
    ):
        raise ValueError(
            "Use positive radii and increasing heights for a turned profile"
        )
    if type(segments) is not int or segments % 4 or not 8 <= segments <= 128:
        raise ValueError("Use a multiple of four between 8 and 128 radial segments")
    if (
        type(flutes) is not int
        or flutes < 0
        or (
            flutes
            and (
                flutes < 4
                or segments % flutes
                or segments < 5 * flutes
                or len(section) < 3
            )
        )
    ):
        raise ValueError(
            "Flutes need an interior ring and at least five equal segments per groove"
        )
    contour = np.vstack(((0, section[0, 1]), section, (0, section[-1, 1])))
    mesh = CrossSection([contour]).revolve(segments).rotate((-90, 0, 0)).to_mesh64()
    # Preserve identical local coordinates for instancing at distant origins.
    vertices = mesh.vert_properties[:, :3]
    if not len(vertices):
        raise ValueError("Turned profile is too small to resolve")
    if flutes:
        # Keep both bearing faces perfectly circular. Between them, recess a
        # shallow parabolic flute with one flat fillet separating each pair.
        vertices = vertices.copy()
        per = segments // flutes
        angle = np.arctan2(vertices[:, 2], vertices[:, 0])
        step = np.rint(angle * segments / (2 * np.pi)) % per
        t = step / (per - 1)
        inside = (vertices[:, 1] > vertices[:, 1].min()) & (
            vertices[:, 1] < vertices[:, 1].max()
        )
        scale = 1 - inside * (0.95 / flutes) * (4 * t * (1 - t))
        vertices[:, ::2] *= scale[:, None]
    volume = _volume(
        name, vertices[mesh.tri_verts], color, material, "Revolved", **kwargs
    )
    return replace(volume, position=tuple((origin + volume.position).tolist()))


def prism(name, points, y, height, color, material="Concrete", *, holes=(), **kwargs):
    poly = orient_polygons(Polygon(points, holes))
    if height <= 0 or not poly.is_valid or poly.is_empty:
        raise ValueError("Extrusions require a valid polygon and positive height")
    triangles = list(_surface(poly, lambda x, z: (x, y, z), False))
    triangles.extend(_surface(poly, lambda x, z: (x, y + height, z), True))
    rings = _rings(poly)
    for ring in rings:
        for (x, z), (u, v) in zip(ring, ring[1:] + ring[:1], strict=True):
            a, b, c, d = (x, y, z), (x, y + height, z), (u, y + height, v), (u, y, v)
            triangles.extend([(a, b, c), (c, d, a)])
    return _volume(
        name, triangles, color, material, "ExtrudedPolygon", polygon=rings, **kwargs
    )


def sweep(name, profile, path, color, material="Concrete", **kwargs):
    """Miter a closed local (lateral, height) profile along an open plan path."""
    poly = orient_polygons(Polygon(profile))
    if not poly.is_valid or len(path) < 2:
        raise ValueError("Invalid sweep")
    line = np.asarray(path, dtype=float)
    tangents = np.diff(line[:, [0, 2]], axis=0)
    lengths = np.linalg.norm(tangents, axis=1, keepdims=True)
    if (lengths < 1e-6).any():
        raise ValueError("Provide a non-vertical path without duplicate points")
    tangents /= lengths
    across = np.column_stack((tangents[:, 1], np.zeros(len(tangents)), -tangents[:, 0]))
    frames = []
    for i, p in enumerate(line):
        a, b = across[max(i - 1, 0)], across[min(i, len(across) - 1)]
        if 1 + a @ b < 1e-5:
            raise ValueError("Cannot miter a reversing path")
        frames.append((p, (a + b) / (1 + a @ b)))

    def lift(i, x, y):
        p, side = frames[i]
        return p + side * x + (0, y, 0)

    tris = list(_surface(poly, lambda x, y: lift(0, x, y), True))
    tris.extend(_surface(poly, lambda x, y: lift(-1, x, y), False))
    for i in range(len(path) - 1):
        ring = poly.exterior.coords
        for p, q in itertools.pairwise(ring):
            a, b, c, d = lift(i, *p), lift(i, *q), lift(i + 1, *q), lift(i + 1, *p)
            tris.extend([(a, b, c), (c, d, a)])
    return _volume(name, tris, color, material, "SweptProfile", **kwargs)


@lru_cache(maxsize=128)
def arch_solid(width, height, depth, rise):
    """A centered XY arch extruded through Z. Match the molding's 24 spans."""
    from manifold3d import CrossSection

    rx = width / 2
    spring = height / 2 - rise
    arc = [(rx * cos(i * pi / 24), spring + rise * sin(i * pi / 24)) for i in range(25)]
    ring = [(-rx, -height / 2), (rx, -height / 2), *arc]
    return CrossSection([ring]).extrude(depth).translate((0, 0, -depth / 2))


@lru_cache(maxsize=128)
def arched_pane(size, rise):
    raw = arch_solid(*size, rise).to_mesh64()
    vertices = raw.vert_properties[:, :3] / size
    return tuple(map(tuple, vertices[raw.tri_verts.ravel()].tolist()))


def arch_bead(name, origin, rx, ry, radius, color, *, yaw=0, role="trim"):
    """Sweep a round molding up and over the spring line of an elliptical arch."""
    # Keep the inside of a shallow arch from folding back over its neighbours.
    radius = min(radius, 0.86 * min(rx, ry) ** 2 / max(rx, ry))
    section = [
        (radius * cos(i * tau / 10), radius * sin(i * tau / 10)) for i in range(10)
    ]
    # Work in plan then stand the complete arch upright. Adjacent spans share
    # a ring of vertices rather than overlapping at individual cylinder caps.
    arc = [(rx * cos(i * pi / 24), 0, -ry * sin(i * pi / 24)) for i in range(25)]
    bead = sweep(
        name,
        section,
        arc,
        color,
        "Metal",
        role=role,
        rotation=(90, 0, -yaw),
        instance_key=name,
    )
    u, depth, v = bead.position
    c, s = cos(radians(yaw)), sin(radians(yaw))
    x, y, z = origin
    bead.position = x + u * c + depth * s, y - v, z + depth * c - u * s
    return bead


def cut_prism(v):
    if not v.polygon or any(v.rotation):
        raise ValueError("Cutouts require an upright extruded slab")
    poly = Polygon(v.polygon[0], v.polygon[1:])
    for h in v.cutouts:
        x, y, z = np.add(v.position, h.offset)
        w, t, d = np.multiply(h.size, 0.5)
        if abs(y - v.position[1]) < t + v.size[1] / 2:
            poly = poly.difference(box(x - w, z - d, x + w, z + d))
    for region in getattr(poly, "geoms", [poly]):
        if not region.is_empty and region.area > 0.001:
            rings = _rings(region)
            part = prism(
                v.name,
                rings[0],
                v.position[1] - v.size[1] / 2,
                v.size[1],
                v.color,
                holes=rings[1:],
            )
            yield replace(
                v,
                position=part.position,
                size=part.size,
                triangles=part.triangles,
                polygon=rings,
                cutouts=[],
            )


def prism_collisions(v):
    """Exact rectangular corridors. Inscribe narrow strips at diagonal edges."""
    if not v.polygon:
        raise ValueError("A swept profile needs explicit collision primitives")
    poly = Polygon(v.polygon[0], v.polygon[1:])
    zs = sorted({z for ring in v.polygon for x, z in ring})
    lo, _, hi, _ = poly.bounds
    for a, b in itertools.pairwise(zs):
        pieces = poly.intersection(box(lo - 1, a, hi + 1, b))
        for p in getattr(pieces, "geoms", [pieces]):
            if p.area < 0.0025:
                continue
            steps = 1 if p.equals(p.envelope) else ceil((b - a) / 0.5)
            for u, t in np.lib.stride_tricks.sliding_window_view(
                np.linspace(a, b, steps + 1), 2
            ):
                q = p.intersection(box(lo - 1, u, hi + 1, t))
                sides = []
                for z in (u, t):
                    edge = q.intersection(box(lo - 1, z - 1e-7, hi + 1, z + 1e-7))
                    sides.append(edge.bounds)
                left, right = max(s[0] for s in sides), min(s[2] for s in sides)
                if right - left >= 0.05 and t - u >= 0.05:
                    yield CollisionPrimitive(
                        v.name,
                        ((left + right) * 0.5, v.position[1], (u + t) * 0.5),
                        (right - left, v.size[1], t - u),
                    )
