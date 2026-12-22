"""One shared, straight-alpha atlas of street and service-alley details."""

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import TextureSet
from .from_image import _maps

CELLS = ("oil", "crack", "manhole", "grate", "drips", "vent", "poster", "warning")
GRID = (4, 2)
OFFSET = 0.025


def _crack(rng, width):
    size = max(256, width)
    image = Image.new("L", (size, size))
    draw = ImageDraw.Draw(image)
    path = np.arange(31)
    x = 0.47 + np.sin(path * 0.31) * 0.1 + rng.normal(0, 0.022, len(path))
    y = 0.08 + path * 0.028
    draw.line(list(zip(x * size, y * size)), fill=237, width=max(2, size // 85))
    for i in (5, 13, 19, 24):
        direction = 1 if i in (13, 24) else -1
        t = np.arange(10)
        branch = x[i] + direction * t * 0.031
        rise = y[i] + t * 0.013 + rng.normal(0, 0.014, len(t))
        draw.line(
            list(zip(branch * size, rise * size)), fill=203, width=max(1, size // 152)
        )
    return (
        np.asarray(image.resize((width, width), Image.Resampling.LANCZOS), dtype="f4")
        / 255
    )


def _paper(name, n):
    # Original two-ink coastal gig print and electrical service placard.
    warning = name == "warning"
    art = Image.new("RGB", (320, 320), (232, 184, 56) if warning else (226, 204, 158))
    draw = ImageDraw.Draw(art)
    ink = (39, 56, 61)
    if warning:
        draw.rounded_rectangle((8, 8, 311, 311), 14, outline=ink, width=7)
        draw.line(
            [(160, 37), (56, 213), (264, 213), (160, 37)],
            fill=ink,
            width=10,
            joint="curve",
        )
        draw.polygon(
            [(171, 77), (124, 145), (155, 145), (140, 195), (196, 120), (158, 120)],
            fill=ink,
        )
    else:
        draw.rectangle((22, 19, 298, 213), fill=(57, 107, 114))
        draw.ellipse((96, 39, 224, 167), fill=(225, 105, 68))
        for j in range(7):
            draw.rectangle((22, 126 + j * 12, 298, 130 + j * 12), fill=(210, 174, 119))
        draw.polygon(
            [
                (22, 190),
                (97, 133),
                (166, 187),
                (241, 165),
                (298, 201),
                (298, 213),
                (22, 213),
            ],
            fill=ink,
        )
    font = ImageFont.load_default(34)
    draw.text(
        (160, 262),
        "HIGH VOLTAGE" if warning else "SURF   /   89",
        font=font,
        anchor="mm",
        fill=ink,
        stroke_width=1,
    )
    return np.asarray(art.resize((n, n), Image.Resampling.LANCZOS), dtype="f4")


def _cell(name, n, rng):
    u = (np.arange(n, dtype="f4") + 0.5) / n
    x, y = u[None, :] - 0.5, u[:, None] - 0.5
    radius = np.hypot(x, y)
    edge = 0.5 - np.maximum(abs(x), abs(y))
    grain = rng.standard_normal((n, n), dtype="f4")

    def field(width, height):
        small = Image.fromarray(rng.random((height, width), dtype="f4"))
        return np.asarray(small.resize((n, n), Image.Resampling.BICUBIC))

    cloud = field(8, 8) * 0.65 + field(29, 29) * 0.35
    metal, rough = 0, 0.76
    if name == "oil":
        thickness = (cloud - 0.28) * 0.35 + 0.18 - radius
        mask = np.clip(thickness * 16, 0, 0.85)
        pigment = (42, 39, 45)
        relief, rough = mask * 0.02, 0.13
    elif name == "crack":
        mask = _crack(rng, n)
        pigment, relief = (36, 33, 32), -0.9 * mask
    elif name == "drips":
        flow = field(46, 3) * 0.72 + 0.28 * cloud
        mask = np.clip((flow - 0.32 - (y + 0.4) * 0.39) * 1.4, 0, 0.59)
        pigment, relief = (57, 46, 38), 0.02 * mask
    elif name == "manhole":
        mask = np.clip((0.46 - radius) * n, 0, 1)
        rim = np.cos(147 * radius)
        tread = np.maximum(np.cos(74 * (x + y)), np.cos(74 * (x - y)))
        stud = np.cos(np.arctan2(y, x) * 12)
        relief = np.where(radius < 0.334, 0.53 + 0.12 * tread, 0.35 + 0.18 * rim)
        relief += 0.26 * ((abs(radius - 0.403) < 0.016) & (stud > 0.93))
        pigment = (64, 60, 57)
        rough, metal = 0.52, 0.78
    elif name in ("grate", "vent"):
        mask = np.clip((edge - 0.074) * n, 0, 1)
        if name == "grate":
            rib = (abs((x * 10) % 1 - 0.5) < 0.2) | (abs(y) < 0.022)
            relief = 0.05 + 0.54 * rib
            pigment = (56, 51, 48)
        else:
            relief = 0.08 + 0.54 * ((y * 12) % 1)
            pigment = (105, 110, 104)
        relief = np.where(edge < 0.13, 0.58, relief)
        relief += 0.16 * (np.hypot(abs(x) - 0.392, abs(y) - 0.392) < 0.013)
        rough, metal = 0.46, 0.83
    else:
        mask = np.clip((edge - 0.086 + 0.02 * cloud) * n, 0, 1)
        pigment = _paper(name, n)
        relief = 0.12 + 0.015 * cloud
    mask *= np.clip((edge - 0.036) * 28, 0, 1)
    rgba = np.empty((n, n, 4), dtype="f4")
    value = grain * 6 + cloud * 18 - 10 + metal * (relief - 0.2) * 96
    rgba[..., :3] = np.asarray(pigment, dtype="f4") + value[..., None]
    rgba[..., 3] = mask * 255
    return _maps(
        rgba,
        mask * (relief + 0.012 * grain),
        max(1, n / 58),
        1 - mask * (0.65 - relief) * 0.66,
        rough + 0.045 * grain,
        metal * mask,
    )


def bake(resolution=1024, *, seed=24):
    """Select CELLS by row-major index. Each cell covers a square decal in world space."""
    rng = np.random.default_rng(seed)
    n = resolution
    maps = [Image.new(mode, (n, n)) for mode in ("RGBA", "RGB", "RGB", "RGB")]
    for i, name in enumerate(CELLS):
        row, col = divmod(i, GRID[0])
        a, b = col * n // GRID[0], (col + 1) * n // GRID[0]
        c, d = row * n // GRID[1], (row + 1) * n // GRID[1]
        tile = _cell(name, b - a, rng)
        for atlas, layer in zip(
            maps, (tile.color, tile.normal, tile.orm, tile.emissive), strict=True
        ):
            # Straight-alpha edges keep their pigment through texture filtering.
            # Duplicate normal rows exactly to retain unit-length vectors.
            sampling = (
                Image.Resampling.NEAREST
                if layer is tile.normal
                else Image.Resampling.BILINEAR
            )
            channels = [
                channel.resize((b - a, d - c), sampling) for channel in layer.split()
            ]
            atlas.paste(Image.merge(layer.mode, channels), (a, c))
    return TextureSet(*maps)
