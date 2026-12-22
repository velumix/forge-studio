"""Six U-periodic profiles. Alpha is a Roblox TintMask, never opacity."""

import numpy as np

from .from_image import _maps

BANDS = {
    "plinth": (0, 0.18),
    "cornice": (0.18, 0.36),
    "mullion": (0.36, 0.52),
    "louver": (0.52, 0.68),
    "frieze": (0.68, 0.84),
    "flashing": (0.84, 1),
}


def _profile(name, u, v):
    """Return height, baked value, roughness and metalness for one cross section."""

    def ramp(*points):
        return np.interp(v, *zip(*points)).astype("f4")

    def bead(center, width):
        return np.sqrt(np.clip(1 - ((v - center) / width) ** 2, 0, 1))

    # Each profile begins and ends in a recessed neutral joint.
    frame = np.clip((np.minimum(v, 1 - v) - 0.024) * 24, 0, 1)
    if name == "plinth":
        curb = ramp(
            (0, 0),
            (0.08, 0.96),
            (0.22, 0.96),
            (0.26, 0.61),
            (0.32, 0.54),
            (0.91, 0.54),
            (1, 0),
        )
        joint = np.clip((abs((u * 4 + 0.5) % 1 - 0.5) - 0.007) * 56, 0, 1)
        return curb * joint, 184, 0.74, 0
    if name == "cornice":
        ogee = np.cos(np.pi * np.clip((v - 0.2) / 0.34, 0, 1))
        dentils = np.clip((0.35 - abs((u * 24) % 1 - 0.5)) * 14, 0, 1) * bead(
            0.77, 0.12
        )
        return (
            frame
            * (
                0.27
                + 0.2 * ogee
                + 0.27 * bead(0.14, 0.08)
                + 0.39 * bead(0.54, 0.056)
                + 0.6 * dentils
                + 0.31 * bead(0.91, 0.032)
            ),
            201,
            0.65,
            0,
        )
    if name == "mullion":
        section = ramp(
            (0, 0),
            (0.1, 0.47),
            (0.16, 0.47),
            (0.19, 0.04),
            (0.24, 0.65),
            (0.31, 0.77),
            (0.69, 0.77),
            (0.76, 0.65),
            (0.81, 0.04),
            (0.84, 0.47),
            (0.9, 0.47),
            (1, 0),
        )
        screw = np.hypot(abs((u * 8) % 1 - 0.5) * 0.78, v - 0.5)
        head = 0.13 * (screw < 0.052) - 0.09 * (screw < 0.021)
        return section + head, 182, 0.27, 0.95
    if name == "louver":
        slat = (v * 6) % 1
        blade = np.interp(
            slat, [0, 0.14, 0.78, 0.87, 1], [0, 0.11, 0.55, 0.61, 0]
        ).astype("f4")
        clip = np.clip((0.043 - abs((u * 4) % 1 - 0.5)) * 80, 0, 1)
        return frame * (blade * (1 - clip) + 0.83 * clip), 148, 0.4, 0.86
    if name == "frieze":
        # Stepped sunbursts, ribbed fans and a raised brass reveal.
        x = ((u * 7) % 1 - 0.5) * 0.9
        z = 0.78 - v
        angle = np.arctan2(x, z)
        radius = np.hypot(x, z)
        fan = (radius < 0.58 + 0.04 * np.cos(12 * angle)) & (z > 0)
        flute = (0.48 + 0.21 * np.cos(24 * angle)) * fan
        rim = 0.36 * (bead(0.13, 0.031) + bead(0.86, 0.031))
        height = frame * (0.16 + flute + rim + 0.22 * (radius < 0.108))
        return height, 175 + 19 * fan, 0.37, 0.84
    cap = ramp(
        (0, 0),
        (0.13, 0.64),
        (0.22, 0.73),
        (0.63, 0.7),
        (0.74, 0.49),
        (0.83, 0.66),
        (0.92, 0.34),
        (1, 0),
    )
    seam = np.clip((0.034 - abs((u * 3) % 1 - 0.5)) * 68, 0, 1)
    return cap * (1 + 0.33 * seam), 173, 0.32, 0.9


def bake(resolution=1024, *, weathering=0.35, wetness=0, seed=47):
    """Master sheet in glTF UV order, with top image row at V=0."""
    n = resolution
    rng = np.random.default_rng(seed)
    u = np.arange(n, dtype="f4")[None, :] / n
    panels = np.zeros((5, n, n), dtype="f4")
    streak = rng.random((1, n), dtype="f4")
    for name, (start, stop) in BANDS.items():
        a, b = round(start * n), round(stop * n)
        v = (np.arange(b - a, dtype="f4")[:, None] + 0.5) / (b - a)
        h, base, rough, metal = _profile(name, u, v)
        grain = rng.standard_normal((b - a, n), dtype="f4")
        stain = weathering * ((1 - v) ** 3 * streak + (v**4 if name == "plinth" else 0))
        wear = grain * (0.016 if name in ("plinth", "cornice") else 0.006)
        panels[0, a:b] = h + wear
        panels[1, a:b] = base + 54 * (h - 0.48) + wear * 360 - stain * 60
        panels[2, a:b] = np.clip((h - 0.07) * 9, 0, 1)
        panels[3, a:b] = rough + wear * 2 + stain * 0.19 - wetness * 0.12
        panels[4, a:b] = metal
    height, gray, tint, rough, metal = panels
    rgba = np.stack((gray, gray, gray, tint * 255), axis=-1)
    result = _maps(rgba, height, max(1, n / 140), 0.65 + 0.35 * tint, rough, metal)
    for image in (result.color, result.orm, result.normal):
        image.paste(image.crop((0, 0, 1, n)), (n - 1, 0))
    return result
