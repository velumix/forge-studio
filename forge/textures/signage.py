"""A single marquee face. UV (0,0) is the upper left of the sign."""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .from_image import _maps


def _typeface(text, size, font):
    if font is not None:
        return ImageFont.truetype(font, size)
    # Pillow packages a FreeType Aileron face. Try system CJK/symbol faces
    # when needed, or pass a specific font for reproducible multilingual work.
    if not text.isascii():
        for name in (
            "malgunbd.ttf",
            "NotoSansCJK-Regular.ttc",
            "DejaVuSans.ttf",
            "seguisb.ttf",
        ):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
    return ImageFont.load_default(size)


def _lettering(text, resolution, aspect, font):
    if aspect < 0.7 and "\n" not in text:
        text = "\n".join(text)
    size = min(256, max(22, 8192 // len(text)))
    face = _typeface(text, size, font)
    style = {
        "font": face,
        "align": "center",
        "spacing": max(1, size // 8),
        "stroke_width": max(1, size // 65),
    }
    left, top, right, bottom = ImageDraw.Draw(
        Image.new("L", (1, 1))
    ).multiline_textbbox((0, 0), text, **style)
    width, height = max(1, math.ceil(right - left)), max(1, math.ceil(bottom - top))
    # Preserve proportions in physical space, even when the UV tile is square.
    factor = min(0.84 * aspect / width, 0.64 / height) * resolution
    w, h = max(1, round(width * factor / aspect)), max(1, round(height * factor))
    ink = Image.new("L", (width, height))
    ImageDraw.Draw(ink).multiline_text((-left, -top), text, fill=255, **style)
    mask = Image.new("L", (resolution, resolution))
    mask.paste(
        ink.resize((w, h), Image.Resampling.LANCZOS),
        ((resolution - w) // 2, (resolution - h) // 2),
    )
    return mask


def bake(text, resolution=1024, *, aspect=4, neon=True, font=None):
    """Bake a full-tile channel-letter sign at physical width / height = aspect."""
    if not text.strip() or len(text) > 256 or not math.isfinite(aspect) or aspect <= 0:
        raise ValueError(
            "Use 1–256 visible sign characters and a positive aspect ratio"
        )
    ink = _lettering(text, resolution, aspect, font)
    sx, sy = min(1, 1 / aspect) * resolution, min(1, aspect) * resolution

    def blur(distance):
        return (
            np.asarray(
                ink.filter(ImageFilter.GaussianBlur((sx * distance, sy * distance))),
                dtype="f4",
            )
            / 255
        )

    face = np.asarray(ink, dtype="f4") / 255
    edge = blur(0.007)
    halo = blur(0.046)
    drop = np.roll(edge, (round(sy * 0.018), round(sx * 0.008)), (0, 1))
    # Dual brass pinstripes and inset corner lozenges around a deep teal enamel panel.
    u = np.abs(np.arange(resolution, dtype="f4") - (resolution - 1) / 2)
    x, y = (0.5 * resolution - u) / sx, (0.5 * resolution - u[:, None]) / sy
    d = np.minimum(x, y)
    trim = (
        (abs(d - 0.043) < 0.009)
        | (abs(d - 0.079) < 0.003)
        | ((abs(x - 0.105) + abs(y - 0.105)) < 0.032)
    ).astype("f4")
    panel = np.array((34, 63, 70), "f4") + (12 * d - 25 * drop)[..., None]
    plate = panel + trim[..., None] * (np.array((198, 149, 87), "f4") - panel)
    color = plate + face[..., None] * (np.array((235, 214, 174), "f4") - plate)
    height = 0.15 * trim + 0.8 * edge + 0.05 * face
    metal = 0.08 + 0.84 * trim + 0.69 * face
    glow = None
    if neon:
        glow = face[..., None] * np.array((246, 196, 145), "f4")
        glow += (0.5 * edge + 1.45 * halo)[..., None] * np.array((250, 68, 41), "f4")
    return _maps(
        color,
        height,
        max(1, min(sx, sy) * 0.074),
        1 - 0.25 * drop,
        0.49 - 0.24 * metal,
        metal,
        glow,
    )
