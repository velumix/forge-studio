"""Sewn, pressure-shaped cushion panels. The simulation is baked offline."""

from functools import lru_cache
from math import asin, atan2, cos, degrees, radians, sin, tau
from pathlib import Path
from random import Random

import numpy as np

from ..geometry import rotations

COVERS = {37: "sham", 38: "lumbar", 44: "square", 45: "square"}


@lru_cache(maxsize=3)
def _pattern(kind):
    """Keep the two cloth panels welded at their shared, uninflated seam."""
    with np.load(Path(__file__).with_name("cloth.npz")) as patterns:
        panels = patterns[kind].astype("f8") / 32000
    _, h, w, _ = panels.shape
    indices = np.arange(2 * h * w).reshape(2, h, w)
    faces = []
    for page, grid in enumerate(indices):
        for row in range(h - 1):
            for col in range(w - 1):
                a, b = grid[row, col : col + 2]
                d, c = grid[row + 1, col : col + 2]
                # From each corner run the diagonal to an interior point. The
                # alternative would put the same seam triangle on both sides.
                if (col < (w - 1) / 2) == (row < (h - 1) / 2):
                    pair = ((a, b, c), (a, c, d))
                else:
                    pair = ((a, b, d), (b, c, d))
                for tri in pair:
                    faces.extend(tri[::-1] if page else tri)

    def line(n):
        t = np.linspace(0, 1, n)
        return t - 0.073 * np.sin(tau * t)

    # UVs are laid out on the pattern before inflation and gravity.
    flat = np.stack(np.meshgrid(line(w), 1 - line(h)), axis=-1)
    uv = np.tile(flat.reshape(-1, 2), (2, 1))[faces]
    return panels, np.array(faces), uv


def panel_uv(cell, corners):
    """Material coordinates in triangle order, with support for older snapshots."""
    if cell not in COVERS:
        return None
    coords = _pattern(COVERS[cell])[2]
    return coords if len(coords) == corners else None


@lru_cache(maxsize=32)
def _shell(kind, variant):
    base, faces, _ = _pattern(kind)
    fabric = base.copy()
    x, y, z = np.moveaxis(fabric, -1, 0)
    phase = variant * tau / 9
    # A little give at the corners softens the tips pulled out by the solver.
    # The fill pools just below the center of the fabric envelope.
    x *= 1 - 0.09 * (2 * abs(y)) ** 5
    y *= 1 - 0.14 * (2 * abs(x)) ** 5
    offset = 0.09 * sin(phase)
    tuck = np.exp(-(((x - offset) / 0.12) ** 2))
    y -= (0.062 if kind == "square" else 0.026) * tuck * np.maximum(y * 2, 0) ** 2
    y += 0.012 * np.sin(x * 8 + phase) * np.maximum(y * 2, 0)
    z += 0.045 * np.sin(5 * x + phase) * (y * 2) ** 2
    z -= 0.045 * tuck * np.maximum(2 * y, 0) ** 2
    z *= 1 - 0.18 * y
    # Low-poly sampling can turn a wrinkle into a sharp notch. Relax only the
    # seam loop, preserving the volume and the matched front and back edges.
    h, w = fabric.shape[1:3]
    grid = np.arange(h * w).reshape(h, w)
    loop = np.concatenate(
        (grid[0, :-1], grid[:-1, -1], grid[-1, :0:-1], grid[:0:-1, 0])
    )
    flat = fabric.reshape(2, -1, 3)
    seam = flat[:, loop]
    flat[:, loop] = 0.54 * seam + 0.23 * (np.roll(seam, 1, 1) + np.roll(seam, -1, 1))
    # Filter high-frequency folds before normal generation. The interior stays
    # continuous under the same crease threshold as the rest of the furniture.
    inside = fabric[:, 1:-1, 1:-1]
    inside += 0.085 * (
        fabric[:, :-2, 1:-1]
        + fabric[:, 2:, 1:-1]
        + fabric[:, 1:-1, :-2]
        + fabric[:, 1:-1, 2:]
        - 4 * inside
    )
    # Keep all authored positions within the reservation.
    for axis in (x, y, z):
        axis -= (axis.max() + axis.min()) / 2
        axis /= np.ptp(axis)
    return tuple(map(tuple, fabric.reshape(-1, 3)[faces].tolist()))


def _settle(points, axes, size, depth):
    """Compress in gravity space after rotation, keeping a nonzero seam thickness."""
    y = points[:, 1]
    heel = y.min() + depth
    pressed = np.maximum(0, heel - y)
    y += 0.91 * pressed
    points[:, 2] += 0.22 * pressed * np.tanh(points[:, 2] * 8)
    local = points @ axes / size
    return tuple(map(tuple, local.tolist()))


def _pose(yaw, pitch, roll):
    """Apply local pitch and roll before the furniture yaw in XYZ Euler form."""
    a, b, c = map(radians, (yaw, pitch, roll))
    return (
        degrees(atan2(sin(b), cos(a) * cos(b))),
        degrees(asin(sin(a) * cos(b))),
        degrees(
            atan2(
                cos(a) * sin(c) - sin(a) * sin(b) * cos(c),
                cos(a) * cos(c) + sin(a) * sin(b) * sin(c),
            )
        ),
    )


def pillow(k, name, side):
    """Settle each pillow onto its supporting plane in the local kit frame."""
    rng = Random(f"{k.x:.2f}/{k.y:.2f}/{k.z:.2f}/{name}/{side}")
    accent = name == "Accent pillow"
    if accent:
        size = (1.64, 1.66, 0.76)
        color, cell = ("C7784E", 44) if side > 0 else ("F2E9DA", 45)
        x = side * rng.uniform(1.94, 2.05)
        yaw = -side * rng.uniform(9, 16)
        pitch = rng.uniform(-27, -19)
        roll = -side * rng.uniform(5, 9)
        support = 1.70
    elif name == "Pillow":
        size = (3.23, 2.12, 1.06)
        color, cell = "FFF5E9", 37
        x = side * 1.51
        yaw = -side * rng.uniform(2.1, 4.5)
        pitch = rng.uniform(-28, -21)
        roll = -side * rng.uniform(0.1, 3.5)
        support = 1.70
    else:
        size = (3.45, 1.29, 0.93)
        color, cell = "1D6265", 38
        x = rng.uniform(-0.07, 0.07)
        yaw = rng.uniform(-1.2, 1.2)
        pitch = rng.uniform(-15, -11)
        roll = rng.uniform(-1.5, 1.5)
        support = 1.97

    corners = _shell(COVERS[cell], rng.randrange(9))
    axes = rotations([_pose(yaw, pitch, roll)])[0]
    points = (np.asarray(corners) * size) @ axes.T
    corners = _settle(points, axes, size, 0.19 if accent else 0.12 if side else 0.08)
    y = float(support - points[:, 1].min())
    if accent:
        # Match the slope of the upholstered sofa back, pressing the rear
        # slightly into the cushion rather than balancing on one vertex.
        distance = points[:, 2] + (points[:, 1] + y - 2.27) * (0.18 / 2.16)
        z = float(-0.884 - distance.min())
    else:
        z = float((-3.61 if side else -2.59) - points[:, 2].min())
    piece = k.node.box(
        name,
        *k.point(x, y, z),
        *size,
        color,
        "Fabric",
        role=k.role,
        material_id="print_atlas",
        instance_key=name,
        rotation=_pose(k.yaw + yaw, pitch, roll),
    )
    piece.print_cell = cell
    piece.triangles = corners
