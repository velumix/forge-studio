"""Seeded plant atlas. Stems, veins, petals and normal maps share one cutout."""

from functools import lru_cache
from math import cos, hypot, sin, tau
from random import Random

import numpy as np
from PIL import Image, ImageFilter

from ..sprays import BLOOM, CYPRESS, OAK
from . import TextureSet
from .from_image import _maps


class _Branch:
    """Work in one cell, drawing from the root upwards in botanical coordinates."""

    def __init__(self, cell, seed):
        self.rng = Random(f"{cell}/{seed}")
        self.cell = cell
        self.n = 512
        self.rgb = np.zeros((self.n, self.n, 4), "f4")
        self.relief = np.zeros((self.n, self.n), "f4")

    def blade(self, x, y, angle, length, width, pigment, kind="leaf"):
        # In the local basis u runs from the petiole to the tip, v across it.
        c, s = cos(angle), sin(angle)
        n = self.n
        x0, y0 = x * n, (1 - y) * n
        dx, dy = length * n * c, -length * n * s
        pad = width * n * 1.55 + 2
        x1, x2 = max(0, int(x0 + min(0, dx) - pad)), min(n, int(x0 + max(0, dx) + pad))
        y1, y2 = max(0, int(y0 + min(0, dy) - pad)), min(n, int(y0 + max(0, dy) + pad))
        if x2 <= x1 or y2 <= y1:
            return
        xx = np.arange(x1, x2, dtype="f4") - x0
        yy = y0 - np.arange(y1, y2, dtype="f4")[:, None]
        u = (xx * c + yy * s) / (length * n)
        v = (yy * c - xx * s) / (width * n)
        shape = np.clip(4 * u * (1 - u), 0, 1)
        r = self.rng
        if kind == "twig":
            extent = 1 - 0.58 * u
            lum = 1 - 0.27 * abs(v)
        elif kind == "needle":
            extent = (1 - 0.86 * u) * (1 + 0.17 * np.sin(34 * u))
            lum = 0.74 + 0.48 * u - 0.22 * abs(v)
        else:
            v += r.uniform(-0.34, 0.34) * shape
            vein = np.exp(-abs(v) * 32)
            # A slightly toothed edge and pairs of curved secondary veins.
            # Vary the tilt of each blade independently around the midrib.
            ribs = 6.5 * u - abs(v) * (1.68 - 0.38 * u)
            extent = shape**0.73 * (1 + 0.032 * np.sin(86 * u) + 0.044 * np.sin(26 * u))
            rib = np.maximum(0, np.cos(tau * ribs)) ** 8
            lum = 0.82 + 0.25 * u + 0.32 * vein + 0.15 * rib - 0.12 * abs(v)
            lum += np.sign(v) * r.uniform(-0.18, 0.18)
            lum += 0.038 * np.sin(151 * u + 39 * v) * np.sin(117 * v)
        inside = (u >= 0) & (u <= 1) & (abs(v) < extent)
        ii, jj = np.nonzero(inside)
        dst = ii + y1, jj + x1
        self.rgb[dst] = np.column_stack(
            (
                lum[inside, None] * np.asarray(pigment),
                np.full(len(ii), 255),
            )
        )
        self.relief[dst] = (
            0.19 + 0.48 * (extent[inside] - abs(v[inside])) + 0.15 * lum[inside]
        )

    def twig(self, a, b, width=0.006):
        dx, dy = b[0] - a[0], b[1] - a[1]
        self.blade(*a, np.arctan2(dy, dx), hypot(dx, dy), width, (112, 99, 51), "twig")

    def flower(self):
        """One full cell per blossom, with five spiralling, overlapping petals."""
        axis = (np.arange(self.n, dtype="f4") + 0.5) / self.n - 0.5
        x, y = axis[None, :], -axis[:, None]
        radius = np.hypot(x, y)
        angle = np.arctan2(y, x)
        # Build each petal in polar coordinates. Offset the seam with radius
        # so the lips curl over one another, including at the last join.
        phase = self.rng.uniform(0, tau)
        sector = (angle - phase + 1.12 * radius) * (5 / tau)
        side = (sector + 0.5) % 1 - 0.5
        pleat = np.cos(
            tau * (side * 3 + radius * 0.28 + 0.10 * np.sin(15 * radius + 4 * angle))
        )
        crease = np.cos(tau * (side * 16 + 0.3 * np.sin(17 * radius + angle)))
        edge = 0.414 - 0.136 * (2 * abs(side)) ** 4
        edge += 0.018 * np.sin(3 * angle + phase) + 0.011 * pleat + 0.005 * crease
        t = radius / edge
        inside = t < 1
        fold = np.exp(-24 * (side + 0.5))
        veins = np.maximum(0, crease) ** 7
        # A dark eye, radiating ribs, and sunlit outer margins. Instance
        # tints shift the same albedo from apricot to deep carmine.
        throat = np.exp(-((radius / 0.162) ** 3))
        base = np.array([255, 149, 115]) - throat[..., None] * (127, 129, 68)
        lit = 1.05 + 0.083 * pleat + 0.048 * crease - 0.42 * fold - 0.09 * veins
        lit += 0.21 * side + 0.38 * np.exp(-abs(1 - t) * 23)
        self.rgb[inside, :3] = base[inside] * lit[inside, None]
        self.rgb[inside, 3] = 255
        height = 0.33 + 0.37 * t + 0.18 * pleat + 0.066 * crease - 0.26 * fold
        self.relief[inside] = height[inside]

    def broadleaf(self):
        oak = self.cell == OAK
        r = self.rng
        tips = [
            (0.18, 0.37),
            (0.79, 0.39),
            (0.16, 0.56),
            (0.85, 0.64),
            (0.25, 0.76),
            (0.67, 0.80),
            (0.48, 0.85),
        ]
        if oak:
            tips.extend(
                [(0.32, 0.39), (0.66, 0.56), (0.41, 0.65), (0.61, 0.77), (0.44, 0.87)]
            )
        root = (0.5, 0.03)
        self.twig(root, (0.49, 0.81), 0.012)
        for x, y in tips:
            start = (0.495, 0.09 + 0.39 * (y - 0.34) * 1.8)
            end = (x + r.uniform(-0.035, 0.035), y + r.uniform(-0.025, 0.025))
            dx, dy = end[0] - start[0], end[1] - start[1]
            self.twig(start, end, 0.008)
            theta = np.arctan2(dy, dx)
            for j in range(15 if oak else 10):
                t = (j + 1) / (15 if oak else 10)
                angle = theta + r.uniform(0.65, 1.48) * (-1 if j % 2 else 1)
                if t == 1:
                    angle = theta
                a, b = start[0] + dx * t, start[1] + dy * t
                length = r.uniform(0.062, 0.117) if oak else r.uniform(0.108, 0.186)
                length = min(
                    length,
                    (0.96 - a) / max(0.01, cos(angle)),
                    (a - 0.04) / max(0.01, -cos(angle)),
                    (0.957 - b) / max(0.01, sin(angle)),
                )
                if length < 0.02:
                    continue
                brightness = (0.7 + 0.38 * t + 0.20 * b) * r.uniform(0.77, 1.18)
                tone = (r.uniform(63, 106), r.uniform(114, 146), r.uniform(44, 77))
                if oak:
                    tone = (r.uniform(81, 123), r.uniform(117, 154), r.uniform(53, 79))
                self.blade(
                    a,
                    b,
                    angle,
                    length,
                    length * r.uniform(0.19, 0.34),
                    np.asarray(tone) * brightness,
                )

    def cypress(self):
        r = self.rng
        self.twig((0.5, 0.03), (0.49, 0.91), 0.015)
        for i in range(29):
            t = i / 29
            base = (0.50 + r.uniform(-0.02, 0.02), 0.06 + t * 0.72)
            side = 1 if i % 2 else -1
            reach = (0.38 - 0.21 * t) * r.uniform(0.64, 1.08)
            dx = side * reach
            dy = min(r.uniform(0.19, 0.39), 0.91 - base[1])
            self.twig(base, (base[0] + dx, base[1] + dy), 0.009)
            tone = np.array([r.uniform(59, 97), r.uniform(93, 138), r.uniform(55, 86)])
            for j in range(11):
                along = (j + 1) / 11
                x = base[0] + dx * along
                y = base[1] + dy * along
                theta = np.arctan2(dy, dx) + r.uniform(-0.58, 0.58)
                length = min(0.956 - y, r.uniform(0.055, 0.139))
                for a in (-0.46, 0, 0.46):
                    self.blade(
                        x,
                        y,
                        theta + a,
                        length * r.uniform(0.62, 1),
                        0.012,
                        tone * (0.83 + 0.34 * along) * r.uniform(0.76, 1.19),
                        "needle",
                    )

    def render(self):
        if self.cell == BLOOM:
            self.flower()
        elif self.cell == CYPRESS:
            self.cypress()
        else:
            self.broadleaf()
        # A clear border avoids leaking adjacent species under mip filtering.
        coverage = self.rgb[:, :, 3]
        coverage[:12] = coverage[-12:] = 0
        coverage[:, :12] = coverage[:, -12:] = 0
        shade = (
            np.asarray(
                Image.fromarray(coverage.astype("u1")).filter(
                    ImageFilter.GaussianBlur(9)
                ),
                dtype="f4",
            )
            / 255
        )
        value = self.rgb
        occlusion = 0.08 if self.cell == BLOOM else 0.16
        value[:, :, :3] *= (1 - occlusion * shade)[:, :, None]
        h = self.relief
        maps = _maps(value, h, 2.15, 0.99 - 0.25 * shade, 0.69 - 0.20 * h, 0)
        # Keep the color of a leaf all the way to its alpha edge and into
        # the gutter. Otherwise mip filtering gives every twig a dark outline.
        rgba = np.array(maps.color)
        mask = rgba[:, :, 3] > 0
        for _ in range(3):
            for axis in (0, 1):
                for shift in (-1, 1):
                    grow = np.roll(mask, shift, axis) & ~mask
                    rgba[grow, :3] = np.roll(rgba, shift, axis)[grow, :3]
                    mask |= grow
        rgba[~mask, :3] = [54, 90, 41]
        return Image.fromarray(rgba), maps.normal, maps.orm, maps.emissive


@lru_cache(maxsize=6)
def bake(size=512, seed=42):
    if not 64 <= size <= 1024 or size % 2:
        raise ValueError("Use an even branch atlas size from 64 through 1024")
    side = size // 2
    images = [Image.new(mode, (size, size)) for mode in ("RGBA", "RGB", "RGB", "RGB")]
    for cell in range(4):
        for image, tile in zip(images, _Branch(cell, seed).render(), strict=True):
            channels = [
                p.resize((side, side), Image.Resampling.LANCZOS) for p in tile.split()
            ]
            image.paste(
                Image.merge(image.mode, channels), (cell % 2 * side, cell // 2 * side)
            )
    return TextureSet(*images)
