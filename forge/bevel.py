"""Convex edge profiles measured in local studs, before instance rotation."""

from dataclasses import dataclass
from functools import lru_cache
from math import isfinite
from typing import Literal

import numpy as np


@dataclass(frozen=True)
class Bevel:
    """Round every edge, or just edges parallel to one local axis.

    An axial profile may also have a 45-degree rim at both ends. This lets a
    thin countertop have a large plan radius and a much smaller eased edge.
    """

    radius: float
    axis: Literal["x", "y", "z"] | None = None
    rim: float = 0
    segments: int = 3

    def __post_init__(self):
        if not isfinite(self.radius) or self.radius <= 0:
            raise ValueError("Bevel radius must be positive and finite")
        if self.axis not in (None, "x", "y", "z"):
            raise ValueError("Expected a local bevel axis of x, y or z")
        if type(self.segments) is not int or not 1 <= self.segments <= 8:
            raise ValueError("Use 1 to 8 bevel segments per quarter circle")
        if not 0 <= self.rim < self.radius or (self.rim and not self.axis):
            raise ValueError(
                "Rim needs an axial bevel and must be smaller than its radius"
            )

    def triangles(self, size):
        """Return normalized mesh corners for a box with physical dimensions."""
        return _triangles(self, tuple(size))


@lru_cache(maxsize=256)
def _triangles(profile: Bevel, size):
    from manifold3d import Manifold

    half = np.asarray(size, dtype="f8") / 2
    if half.shape != (3,) or not np.isfinite(half).all() or np.any(half <= 0):
        raise ValueError("Expected three positive finite dimensions")
    r = profile.radius
    if profile.axis is None:
        if r >= min(half):
            raise ValueError("Bevel diameter must be smaller than the box")
        core = Manifold.cube(2 * (half - r), True)
        solid = core.minkowski_sum(Manifold.sphere(r, profile.segments * 4))
    else:
        i = "xyz".index(profile.axis)
        u, v = (i + 1) % 3, (i + 2) % 3
        if r >= min(half[u], half[v]) or profile.rim >= half[i]:
            raise ValueError("Bevel or rim is too large for the profile")
        # Insets follow concentric arcs. Joining two offset contours gives
        # a continuous edge even where a straight run meets a corner.
        angles = np.linspace(0, np.pi / 2, profile.segments + 1)
        arc = np.column_stack((np.cos(angles), np.sin(angles)))
        centers = half[[u, v]] - r
        signs = np.array([[-1, -1], [-1, 1], [1, -1], [1, 1]])
        rings = []
        for inset in (0, profile.rim) if profile.rim else (0,):
            plane = half[i] - profile.rim + inset
            xy = ((centers + (r - inset) * arc)[:, None] * signs).reshape(-1, 2)
            for y in (-plane, plane):
                ring = np.empty((len(xy), 3))
                ring[:, [u, v]] = xy
                ring[:, i] = y
                rings.append(ring)
        solid = Manifold.hull_points(np.vstack(rings))
    if solid.is_empty():
        raise ValueError("Bevel produced an empty solid")
    mesh = solid.to_mesh64()
    points = mesh.vert_properties[:, :3] / (2 * half)
    vertices = tuple(map(tuple, points.tolist()))
    return tuple(vertices[index] for index in mesh.tri_verts.ravel())
