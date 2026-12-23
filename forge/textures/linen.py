"""Cotton shams, woven botanical cushions and a braid-trimmed velvet lumbar."""

from math import cos, pi, sin

import numpy as np
from PIL import Image, ImageDraw

from . import TextureSet


def _palm(draw, origin, length, angle, ink):
    """Embroidered pinnate sprays with alternating short and long stitches."""

    def point(t, width):
        along = length * t
        off = length * (width + 0.14 * t * t)
        return (
            origin[0] + along * sin(angle) + off * cos(angle),
            origin[1] - along * cos(angle) + off * sin(angle),
        )

    draw.line([point(t, 0) for t in np.linspace(0, 1, 30)], ink, 3)
    for i in range(16):
        for sign in (1, -1):
            t = 0.12 + i * 0.05 + sign * 0.012
            w = sign * 0.20 * sin(t * pi) ** 0.6
            draw.polygon(
                (
                    point(t, 0),
                    point(t + 0.115, w * 0.88),
                    point(t + 0.18, w),
                    point(t + 0.112, w * 0.60),
                    point(t + 0.055, 0),
                ),
                ink,
            )


def _pattern(cell, size):
    w, h = (v * 2 for v in size)
    fabric = Image.new("L", (w, h))
    d = ImageDraw.Draw(fabric)
    if cell == 38:
        # A fan medallion and twin selvedges on the lumbar panel.
        for sign in (-1, 1):
            for stripe, thickness in ((0.31, 3), (0.324, 8), (0.344, 2)):
                x = w * (0.5 + stripe * sign)
                d.line((x, 0, x, h), 230, thickness)
            for shift in (0, 8):
                d.line(
                    (
                        w * 0.5 + sign * 68,
                        h * 0.6 + shift,
                        w * 0.5 + sign * 146,
                        h * 0.6 + shift,
                    ),
                    202,
                    2,
                )
        for i in range(-8, 9):
            a = i * pi / 19

            def ray(r, a=a):
                return (w / 2 + r * sin(a), h * 0.66 - r * cos(a))

            d.line((ray(15), ray(65 - abs(i) * 2)), 235, 4)
        d.arc((w / 2 - 68, h * 0.66 - 68, w / 2 + 68, h * 0.66 + 68), 198, 342, 255, 3)
        d.line((w / 2 - 62, h * 0.66, w / 2 + 62, h * 0.66), 230, 3)
    elif cell == 44:
        for dx, length, a, color in (
            (-0.16, 0.52, -0.88, 128),
            (-0.055, 0.77, -0.27, 237),
            (0, 0.73, 0.59, 180),
            (0.02, 0.52, 1.10, 255),
        ):
            _palm(d, (w * (0.46 + dx), h * 0.92), h * length, a, color)
    elif cell == 45:
        # Yarn-dyed stripes and subtle diamond jacquard.
        for side in (-1, 1):
            for shift, width in ((0.198, 3), (0.219, 13), (0.249, 4), (0.27, 5)):
                x = w * (0.5 + side * shift)
                d.line((x, 0, x, h), 218, width)
        for offset in range(-64, h + 64, 32):
            for x in range(-32, w + 32, 64):
                x += offset % 64
                d.polygon(
                    [
                        (x - 15, offset),
                        (x, offset - 18),
                        (x + 15, offset),
                        (x, offset + 18),
                    ],
                    outline=85,
                    width=3,
                )
    return np.asarray(fabric.resize(size, Image.Resampling.LANCZOS), dtype="f4") / 255


def textile(cell, size):
    cloth, thread, edging = {
        37: ((246, 240, 226), (255, 253, 249), (185, 157, 122)),
        38: ((25, 78, 76), (246, 203, 132), (126, 139, 108)),
        44: ((171, 76, 49), (255, 217, 156), (246, 169, 100)),
        45: ((231, 213, 178), (39, 93, 89), (59, 99, 89)),
    }[cell]
    u, v = np.meshgrid(np.arange(size[0]), np.arange(size[1]))
    x = (u - 1.5) / (size[0] - 4) * 2 - 1
    y = (v - 1.5) / (size[1] - 4) * 2 - 1
    # Measure along the sewn pattern, independent of how far it has inflated.
    dist = np.minimum((1 - abs(x)) * (size[0] - 4), (1 - abs(y)) * (size[1] - 4)) * 0.5
    edge = np.exp(-(((dist - 1.0) / 1.2) ** 2))
    stitch = np.exp(-(((dist - 4.0) / 0.8) ** 2)) * ((u + v) % 4 < 3)
    crease = np.exp(-(((dist - 2.7) / 1.3) ** 2))
    motif = _pattern(cell, size) * np.clip((dist - 6) * 0.33, 0, 1)
    weave = (
        np.cos(pi * u) * np.cos(pi * v / 2) + np.sin(pi * v / 2) * np.sin(pi * u / 2)
    ) * 0.5
    # Taper folds inwards from distinct stress points along the four seams.
    # A raised shoulder beside each valley catches grazing light.
    fold = np.zeros_like(x)
    rng = np.random.default_rng(cell)
    for a, b in ((x, y), (-x, y), (y, x), (-y, x)):
        along = (1 - a) / 2
        for start in (-0.84, -0.72, -0.31, 0.25, 0.68, 0.81):
            length = rng.uniform(0.065, 0.18)
            axis = (
                start
                + rng.uniform(-0.12, 0.12)
                - along * (start + rng.uniform(-0.36, 0.36))
            )
            q = (b - axis - 0.018 * np.sin(18 * along)) / (0.014 + 0.10 * along)
            fold += np.exp(-(((along - 0.025) / length) ** 2)) * (
                0.58 * np.exp(-(((q + 1.25) * 0.8) ** 2)) - np.exp(-q * q)
            )
    shade = 1 + 0.071 * weave + 0.13 * fold - 0.17 * crease - 0.07 * stitch
    shade -= 0.10 * np.exp(-((dist / 15) ** 2))
    rgb = np.array(cloth) + (np.subtract(thread, cloth) * motif[..., None])
    rgb += (edging - rgb) * edge[..., None]
    color = np.clip(rgb * shade[..., None], 0, 255).astype("u1")
    height = 0.14 * weave + 0.36 * motif + 0.34 * edge - 0.14 * crease + 0.77 * fold
    dy, dx = np.gradient(height)
    n = np.dstack((-dx, dy, np.ones_like(dx)))
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    normal = np.rint((n + 1) * 127.5).astype("u1")
    orm = np.zeros_like(normal)
    orm[..., 0] = 253 - 28 * crease
    orm[..., 1] = 218 - 48 * motif - 34 * edge + 10 * weave
    return TextureSet(
        Image.fromarray(color),
        Image.fromarray(normal),
        Image.fromarray(orm),
        Image.new("RGB", size),
    )
