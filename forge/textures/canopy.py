"""Seamless bark and broadleaf surfaces for the solid parts of trees."""

from functools import lru_cache
from math import cos, pi, sin

import numpy as np
from PIL import Image

from . import TextureSet
from .from_image import _maps

TILE_STUDS = 3.6
BARK_STUDS = 5.6


def _close_tile(image):
    # The wrapped normal filter works on the distinct texels. Duplicate the
    # seam only afterwards, like the other architectural material maps.
    return Image.fromarray(np.pad(np.asarray(image), ((0, 1), (0, 1), (0, 0)), "wrap"))


@lru_cache(maxsize=6)
def bark(size=512, seed=42):
    """Vertical fibres, old leaf scars and patches of sun-bleached bark."""
    from .cpu_baker import _edge, _noise

    n = size - 1
    y, x = np.mgrid[:n, :n].astype("f4") / n

    def grain(u, v, offset):
        return _noise(x, y, u, v, np.uint32((seed + offset) & 0xFFFFFFFF)) - 0.5

    patches = grain(9, 12, 3)
    fibres = grain(147, 17, 7) + 0.56 * grain(82, 6, 19)
    pores = grain(232, 182, 4)
    # Uneven growth between scars prevents a stack of perfectly level bands.
    step = 12 * y + 0.43 * grain(2, 7, 5) + 0.115 * grain(11, 18, 1) + 0.052 * fibres
    groove = np.exp(-((_edge(step) / 0.051) ** 2)) * (0.8 + 0.52 * patches)
    lip = np.exp(-((_edge(step - 0.069) / 0.075) ** 2))
    split = np.maximum(fibres - 0.39, 0) * 3.4
    h = (
        0.50
        + 0.08 * fibres
        + 0.062 * pores
        + 0.11 * patches
        - 0.18 * groove
        + 0.055 * lip
        - 0.09 * split
    )
    pale = (
        188
        + 37 * patches
        + 29 * fibres
        + 24 * pores
        - 59 * groove
        + 19 * lip
        - 32 * split
    )
    rgb = np.stack(
        (pale + 2, pale, pale - 6 - 11 * patches, np.full_like(pale, 255)), axis=-1
    )
    maps = _maps(
        rgb,
        h,
        n * 0.008,
        0.97 - 0.26 * groove - 0.12 * split,
        0.81 + 0.09 * patches + 0.08 * groove,
        0,
    )
    return TextureSet(
        *(_close_tile(im) for im in (maps.color, maps.normal, maps.orm, maps.emissive))
    )


@lru_cache(maxsize=8)
def bake(size=512, seed=42):
    """Layer curved leaves in little sprays with one shared, tintable canopy map."""
    if not 32 <= size <= 1024:
        raise ValueError("Canopy maps use 32 to 1024 pixels per side")
    rng = np.random.default_rng(seed)
    n = size - 1
    height = np.zeros((n, n), "f4")
    brightness = np.full_like(height, 0.49)
    warmth = np.zeros_like(height)
    # Deposit loose whorls at different depths. Work only in a small region
    # around each leaf, wrapping into the tile across all four boundaries.
    radius = int(np.ceil(n * 0.069))
    dy, dx = np.mgrid[-radius : radius + 1, -radius : radius + 1]
    u, v = dx.astype("f4") / n, dy.astype("f4") / n
    for _ in range(158):
        x, y = rng.random(2)
        rotation, depth, hue = (
            rng.uniform(-pi, pi),
            rng.uniform(0.08, 0.72),
            rng.uniform(-1, 1),
        )
        for blade in range(6):
            angle = rotation + blade * 2.4 + rng.uniform(-0.28, 0.28)
            c, s = cos(angle), sin(angle)
            length = rng.uniform(0.031, 0.059)
            width = length * rng.uniform(0.31, 0.54)
            along = (c * u + s * v) / length
            side = (c * v - s * u) / width + rng.uniform(-0.24, 0.24) * (1 - along**2)
            shape = 1 - along**2 - abs(side) ** 1.32
            relief = depth + 0.18 * shape + 0.08 * along
            i = (dy + round((y + s * length) * n)) % n
            j = (dx + round((x + c * length) * n)) % n
            keep = (shape > 0) & (relief > height[i, j])
            pixels = i[keep], j[keep]
            midrib = np.maximum(0, 1 - 12 * abs(side[keep]))
            height[pixels] = relief[keep] + 0.024 * midrib
            brightness[pixels] = (
                0.66
                + 0.48 * relief[keep]
                + 0.11 * midrib
                + rng.uniform(-0.15, 0.15) * side[keep]
                + 0.045 * along[keep]
            )
            warmth[pixels] = hue
    value = 204 * brightness
    color = np.stack(
        (
            value * (1 + 0.08 * warmth),
            value,
            value * (0.94 - 0.14 * warmth),
            np.full_like(value, 255),
        ),
        axis=-1,
    )
    maps = _maps(color, height, n * 0.014, 0.72 + 0.3 * height, 0.82 - 0.32 * height, 0)
    return TextureSet(
        *(_close_tile(im) for im in (maps.color, maps.normal, maps.orm, maps.emissive))
    )
