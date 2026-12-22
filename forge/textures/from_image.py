"""Convert seamless source artwork into calibrated, co-registered PBR maps."""

import numpy as np
from PIL import Image, ImageFilter

from . import TextureSet


def _normal(height, strength):
    """Wrapped Scharr derivative. Image rows increase down, OpenGL green points up."""
    h = np.asarray(height, dtype="f4")

    def gradient(axis):
        d = np.roll(h, -1, axis) - np.roll(h, 1, axis)
        return (10 * d + 3 * (np.roll(d, 1, 1 - axis) + np.roll(d, -1, 1 - axis))) * (
            strength / 32
        )

    x, y = -gradient(1), gradient(0)
    scale = 127.5 / np.sqrt(1 + x * x + y * y)
    return Image.fromarray(
        np.stack((128 + x * scale, 128 + y * scale, 128 + scale), axis=-1).astype("u1")
    )


def _maps(color, height, strength, ao, roughness, metalness, emissive=None):
    """Shared atlas encoder. Albedo and emission are sRGB bytes, scalar maps linear 0–1."""
    rgb = np.asarray(color)
    albedo = Image.fromarray(rgb[..., :3].clip(32, 235).astype("u1"))
    if rgb.shape[-1] == 4:
        albedo.putalpha(Image.fromarray(rgb[..., 3].clip(0, 255).astype("u1")))
    orm = np.empty((*rgb.shape[:2], 3), dtype="u1")
    for i, channel in enumerate((ao, roughness, metalness)):
        orm[..., i] = np.rint(np.clip(channel, 0, 1) * 255)
    glow = (
        Image.new("RGB", albedo.size)
        if emissive is None
        else Image.fromarray(emissive.clip(0, 255).astype("u1"))
    )
    normal = (
        Image.new("RGB", albedo.size, (128, 128, 255))
        if height is None
        else _normal(height, strength)
    )
    return TextureSet(albedo, normal, Image.fromarray(orm), glow)


def _blur(gray, radius):
    # Filter through the opposite edges instead of extending the border texel.
    pad = int(radius * 4) + 1
    wrapped = Image.fromarray(np.pad(gray, pad, mode="wrap"))
    blurred = wrapped.filter(ImageFilter.GaussianBlur(radius))
    return np.asarray(blurred, dtype="f4")[pad:-pad, pad:-pad] / 255


def bake(image, metalness=0, *, roughness=0.58, strength=3.0):
    """Infer relief from luminance, preserving input dimensions and optional alpha.

    Brighter elements protrude. Metalness is a material choice, so retain the
    caller's value exactly instead of treating bright dielectric paint as metal.
    """
    if not (0 <= metalness <= 1 and 0 <= roughness <= 1 and 0 <= strength <= 100):
        raise ValueError("Use unit roughness and metalness, and strength from 0 to 100")
    if not isinstance(image, Image.Image):
        with Image.open(image) as source:
            return bake(source, metalness, roughness=roughness, strength=strength)
    color = image.convert("RGBA" if image.has_transparency_data else "RGB")
    gray = np.asarray(color.convert("L"))
    luminance = gray.astype("f4") / 255
    fine = _blur(gray, 1.1)
    broad = _blur(gray, max(3, min(gray.shape) / 90))
    relief = 0.55 * luminance + 0.32 * fine + 0.13 * broad
    cavities = np.maximum(0, 0.65 * fine + 0.35 * broad - luminance)
    rough = roughness + 0.25 * (broad - fine) + 0.32 * np.abs(luminance - fine)
    return _maps(color, relief, strength, 1 - cavities * 0.75, rough, metalness)
