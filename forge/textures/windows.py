"""Four by four inhabited-room atlas for opaque upper-story glazing."""

import numpy as np

from .from_image import _maps

GRID = 4


def _room(x, y, light, rng):
    """Paint room depth behind one perfectly flat, low-roughness glass plane."""
    # Back wall, ceiling soffit, standing lamp, sofa and a narrow sill.
    center = rng.uniform(0.3, 0.72)
    curtain_l, curtain_r = rng.uniform(0.06, 0.32, 2)
    drop = rng.choice([0, 0.24, 0.48, 0.72, 0.96])
    ceiling = y < 0.155 - 0.28 * np.maximum(0, abs(x - 0.5) - 0.33)
    wall = 0.55 + 0.18 * (1 - y) + 0.12 * np.cos(5 * x + 1)
    depth = np.where(ceiling, 0.29 + y, 0.62 * wall)
    lamp = abs(x - center)
    glow = np.exp(-((lamp * 4) ** 2 + ((y - 0.51) * 4) ** 2))
    depth += glow * 0.54
    depth = np.where((lamp < 0.009) & (y > 0.52), 0.12, depth)
    shade = (lamp < 0.071 + 0.22 * (y - 0.39)) & (y > 0.39) & (y < 0.55)
    depth = np.where(shade, 1.12 - 0.2 * np.sin(158 * x) ** 2, depth)
    depth = np.where(
        (y > 0.79) & (abs(x - (1 - center)) < 0.26), 0.16 + 0.042 * (y < 0.82), depth
    )
    if light == 2:
        ceiling_strip = (y > 0.065) & (y < 0.104) & (abs(x - 0.5) < 0.31 + 0.6 * y)
        depth = np.where(ceiling_strip, 1.24, depth)
    fold = x + 0.017 * np.sin(y * 2 + x * 11)
    drape = (x < curtain_l + 0.035 * np.cos(5 * y)) | (
        x > 1 - curtain_r - 0.026 * np.cos(5 * y)
    )
    cloth = 0.42 + 0.12 * np.cos(92 * fold) + 0.058 * np.cos(193 * fold) + 0.22 * glow
    depth = np.where(drape, cloth, depth)
    slat = (y * 23) % 1
    depth = np.where((y < drop) & (slat < 0.86), 0.32 + 0.29 * slat, depth)
    depth = np.where((y < drop) & (abs(abs(x - 0.5) - 0.305) < 0.005), 0.2, depth)
    # Framing is visible behind the glass and casts no physical normal discontinuity.
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    trim = np.clip((edge - 0.023) * 55, 0, 1)
    transmittance = trim * (0.62 + 0.38 * np.clip(edge * 6, 0, 1))
    intensity = depth * transmittance
    warm = (249, 163, 82)
    tint = np.array(((57, 83, 104), warm, (156, 206, 235))[light], dtype="f4")
    reflection = 0.72 + trim * (0.33 * (1 - y) + 0.04 * np.cos(11 * x + 3 * y))
    color = (
        reflection[..., None] * np.array((42, 61, 74), "f4")
        + intensity[..., None] * tint * 0.61
    )
    emissive = intensity[..., None] * tint * 0.91 if light else 0
    return color, emissive


def bake(resolution=1024, *, seed=28):
    """Use UV cell (column / 4, row / 4) and inset by a texel at each edge."""
    n = resolution
    rng = np.random.default_rng(seed)
    modes = rng.permutation([0] * 7 + [1] * 6 + [2] * 3)
    color = np.empty((n, n, 3), dtype="f4")
    emissive = np.empty_like(color)
    for i, mode in enumerate(modes):
        row, col = divmod(i, GRID)
        left, right = col * n // GRID, (col + 1) * n // GRID
        top, bottom = row * n // GRID, (row + 1) * n // GRID
        x = (np.arange(right - left, dtype="f4")[None, :] + 0.5) / (right - left)
        y = (np.arange(bottom - top, dtype="f4")[:, None] + 0.5) / (bottom - top)
        rgb, glow = _room(x, y, mode, rng)
        color[top:bottom, left:right] = rgb
        emissive[top:bottom, left:right] = glow
    return _maps(color, None, 0, 1, 0.08, 0.05, emissive)
