"""Vectorized periodic material kernel. Small overlapping bands bound peak memory."""

from math import tau

import numpy as np
from PIL import Image

from . import TextureSet


def _smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _hash(x, y, seed):
    h = x.astype("u4") * 1597334677 ^ y.astype("u4") * 3812015801 ^ seed
    h = (h ^ (h >> 16)) * 2246822519
    return (h ^ (h >> 13)).astype("f4") / 4294967296.0


def _noise(x, y, n, m, seed):
    u, v = x * n, y * m
    a, b = np.floor(u), np.floor(v)
    s, t = _smooth(0, 1, u - a), _smooth(0, 1, v - b)
    a, b = a % n, b % m
    c, d = (a + 1) % n, (b + 1) % m
    lo = _hash(a, b, seed) * (1 - s) + _hash(c, b, seed) * s
    hi = _hash(a, d, seed) * (1 - s) + _hash(c, d, seed) * s
    return lo * (1 - t) + hi * t


def _edge(x):
    return np.abs((x + 0.5) % 1 - 0.5)


def _timber(mode, u, v, grid, fine, seed):
    """Get plank joints and local axes. Veneer is a continuous vertical cut."""
    gx, gy = grid
    p, q = u * gx, v * gy
    if mode == "veneer":
        return v, u, 1.0, 0.0
    if mode == "chevron":
        # Mirror a 45-degree grain direction at every miter.
        q = q + (2 * gy / gx) * np.abs((p * 0.5) % 1 - 0.5)
    if mode == "wood":
        p = p + 0.5 * (np.floor(q) % 2)
    d = np.minimum(_edge(p) / gx, _edge(q) / gy)
    joint = _smooth(0.0007, 0.0032, d + 0.0003 * fine)
    board = _hash(np.floor(p) % gx, np.floor(q) % gy, seed) - 0.5
    s, t = (v, u) if mode == "char" else (u, q / gy)
    return s, t + 0.35 * board, joint, board


def _aggregate(u, v, grain, fine, seed):
    """Scattered broken marble chips, each with its own orientation and tint."""
    x, y = u * 38, v * 38
    i, j = np.floor(x), np.floor(y)
    shade = _hash(i, j, seed)
    angle = tau * _hash(j, i, seed)
    aux = _hash(i + 7, j + 11, seed)
    x = x - i - 0.5 + 0.35 * (aux - 0.5)
    y = y - j - 0.5 + 0.35 * (shade - 0.5)
    c, s = np.cos(angle), np.sin(angle)
    a, b = x * c - y * s, x * s + y * c
    dist = np.maximum(np.abs(a) + 0.36 * b, np.abs(b * 1.4) - 0.4 * a)
    dist += 0.06 * grain + 0.03 * fine - 0.19 * aux
    chip = 1 - _smooth(0.09, 0.16, dist)
    grit = _noise(u, v, 116, 116, seed)
    detail = (
        1 - 0.36 * _smooth(0.71, 0.83, grit) + 0.16 * (1 - _smooth(0.14, 0.26, grit))
    )
    return detail + chip * (0.77 * shade - 0.54), chip


def _normal(height, gain):
    # Scharr derivative, with one wrapped halo sample on every side.
    # Pillow's rows grow down so tangent +Y is opposite increasing row.
    a, b, c = height[:-2], height[1:-1], height[2:]
    x = 3 * (a[:, :-2] - a[:, 2:] + c[:, :-2] - c[:, 2:]) + 10 * (b[:, :-2] - b[:, 2:])
    y = 3 * (c[:, :-2] - a[:, :-2] + c[:, 2:] - a[:, 2:]) + 10 * (
        c[:, 1:-1] - a[:, 1:-1]
    )
    x *= gain
    y *= gain
    z = 1 / np.sqrt(1 + x * x + y * y)
    return np.stack((x * z, y * z, z), axis=-1) * 0.5 + 0.5


def _band(mat, n, rgb, seed, wear, wet, mask, start, stop):
    x = (np.arange(-1, n + 1, dtype="f4") % (n - 1))[None, :]
    y = (np.arange(start - 1, stop + 1, dtype="f4") % (n - 1))[:, None]
    u, v = x / (n - 1), y / (n - 1)
    macro = _noise(u, v, 4, 3, seed)
    grain = _noise(u, v, 42, 33, seed) - 0.5
    fine = _hash(x, y, seed) - 0.5
    streak = _noise(u, v, 87, 3, seed)
    micro = 0.44 * grain + 0.56 * fine
    r, m, a = mat.roughness, mat.metalness, mat.alpha
    color = np.asarray(rgb, dtype="f4")
    face = np.ones_like(macro)
    detail = 1.0
    h = 0.6 * micro
    gx, gy = mat.grid
    p, q = u * gx, v * gy
    line = _edge(p)
    mode = mat.pattern
    if mode in ("wood", "char", "chevron", "veneer"):
        s, t, bevel, board = _timber(mode, u, v, mat.grid, fine, seed)
        face *= bevel
        # Growth rings follow a slowly bending cut, with finer open pores in latewood.
        flow = _noise(s, t, 3, 8, seed) - 0.5
        warp = t + 0.063 * flow + 0.005 * (_noise(s, t, 9, 26, seed) - 0.5)
        ring = _edge(34 * warp + 0.23 * _noise(s, t, 4, 59, seed))
        late = 1 - _smooth(0.02, 0.21, ring)
        fiber = _noise(s, warp, 8, 178, seed) - 0.5
        pores = _smooth(0.62, 0.88, _noise(s, warp, 39, 273, seed)) * (0.55 + late)
        detail = (
            1.04
            + 0.31 * board
            + 0.17 * flow
            + 0.28 * fiber
            - 0.16 * late
            - 0.23 * pores
        )
        detail *= 0.54 + 0.46 * face
        h = 0.81 * face + 0.13 * fiber - 0.21 * pores - 0.06 * late
        r += 0.08 * board + 0.12 * pores + 0.06 * late + 0.17 * (1 - face)
    elif mode in ("ashlar", "formed"):
        # The 12-stud field spans 3.36 m. A roughly 10 mm bed joint has a
        # narrow recessed center and slightly broken edges, even before aging.
        if mode == "ashlar":
            p = p + 0.5 * (np.floor(q) % 2)
        block = _hash(np.floor(p) % gx, np.floor(q) % gy, seed) - 0.5
        distance = np.minimum(_edge(p) / gx, _edge(q) / gy)
        broken = (0.0005 + 0.0012 * wear) * grain + 0.00028 * fine
        face = _smooth(0.00055, 0.00255, distance + broken)
        if mode == "ashlar":
            # Fossil beds change phase where the next course was sawn.
            bed = v + 0.19 * block + 0.021 * macro + 0.002 * grain
            calcite = _noise(u, bed, 7, 68, seed) - 0.5
            detail = 1 + 0.10 * block + 0.065 * calcite
            h = 0.77 * face + 0.09 * calcite + 0.06 * micro
            r += 0.065 * block - 0.08 * calcite
        else:
            tie = np.hypot(
                (np.abs(p % 1 - 0.5) - 0.37) / gx, (np.abs(q % 1 - 0.5) - 0.37) / gy
            )
            pit = 1 - _smooth(0.0019, 0.0055, tie)
            face *= 1 - 0.7 * pit
            detail = 1 + 0.10 * block - 0.09 * pit
            h = 0.52 * face - 0.54 * pit + 0.12 * micro
        color = color * (0.87 + 0.13 * face[..., None])
        r = 0.88 + (r - 0.88) * face
    elif mode in ("bond", "flemish", "tile"):
        if mode in ("bond", "flemish"):
            p = p + 0.5 * (np.floor(q) % 2)
        distance = np.minimum(_edge(p) / gx, _edge(q) / gy)
        if mode == "flemish":
            distance = np.minimum(distance, _edge(p - 0.667) / gx)
        face = _smooth(0.0018, 0.0048, distance + wear * 0.0012 * grain)
        detail = 1 + 0.23 * (_hash(np.floor(p) % gx, np.floor(q) % gy, seed) - 0.5)
        h = 0.92 * face + 0.12 * micro
        mortar = np.array([0.68, 0.64, 0.565], "f4")
        color = mortar + (color - mortar) * face[..., None]
        r = 0.89 + (r - 0.89) * face
    elif mode == "flute":
        h = np.maximum(0, 0.5 - 0.5 * np.cos(tau * p)) ** 0.45
        detail = 0.84 + 0.18 * h
    elif mode in ("siding", "barrel"):
        h = (q % 1) * 0.48 + (
            0.52 * np.sin(np.pi * (p % 1)) if mode == "barrel" else 0.08 * grain
        )
        detail = 0.88 + 0.2 * h
        face = _smooth(0, 0.04, q % 1) + macro * 0
    elif mode in ("seam", "copper"):
        h = 1 - _smooth(0.01, 0.045, line) + 0.04 * grain
        if mode == "copper":
            rust = _smooth(0.34, 0.72, 0.65 * macro + 0.35 * streak + 0.3 * grain)
            color = (
                color + (np.array([0.25, 0.57, 0.51], "f4") - color) * rust[..., None]
            )
            m = m + (0.15 - m) * rust
            r = r + (0.74 - r) * rust
    elif mode == "road":
        fissure = 1 - _smooth(0.002, 0.009, np.abs(macro + 0.11 * grain - 0.48))
        detail = 0.91 + 0.25 * micro + 0.07 * np.cos(tau * p) - 0.19 * fissure
        h -= 0.4 * fissure
    elif mode == "chips":
        detail, chip = _aggregate(u, v, grain, fine, seed)
        divider = 1 - _smooth(0.003, 0.006, np.minimum(line, _edge(q)))
        m = 0.9 * divider
        h = 0.12 * micro + 0.055 * chip + 0.09 * divider
        r += 0.23 * chip + 0.065 * divider
    elif mode == "brush":
        # Satin rolling marks and fine polishing scratches run across the grain.
        satin = _noise(u, v, 3, 69, seed) - 0.5
        brush = _noise(u, v, gx, gy, seed) - 0.5
        scratch = _smooth(0.73, 0.9, _noise(u, v, 19, 478, seed))
        detail = 1 + 0.095 * satin + 0.16 * brush - 0.13 * scratch
        h = brush + 0.3 * satin - 0.52 * scratch + 0.09 * fine
        r += 0.12 * satin + 0.14 * brush + 0.07 * scratch
    elif mode == "stone":
        strata = v + 0.028 * (macro - 0.5) + 0.003 * grain
        bands = _noise(u, strata, 4, 26, seed) - 0.5
        bed = _noise(u, strata, gx, gy, seed) - 0.5
        # In filled, honed travertine only the more porous layers show voids.
        open_bed = 1 - _smooth(-0.32, 0.10, bands + 0.5 * bed)
        pits = open_bed * _smooth(0.72, 0.94, _noise(u, strata, 72, 202, seed))
        detail = 1 + 0.13 * bands + 0.09 * bed - 0.17 * pits
        h = 0.12 * bed + 0.075 * micro - 0.49 * pits
        r += 0.08 * bed + 0.19 * pits
    elif mode == "stucco":
        trowel = _noise(u + 0.022 * grain, v + 0.07 * macro, gx, gy, seed) - 0.5
        sand = _noise(u, v, 161, 171, seed) - 0.5
        pore = _smooth(0.29, 0.48, sand + 0.25 * fine)
        h = 0.50 * trowel + 0.38 * sand + 0.13 * fine - 0.48 * pore
        detail = 1 + 0.085 * trowel + 0.035 * sand - 0.06 * pore
        r += 0.078 * trowel + 0.085 * pore
    elif mode == "marble":
        # Brecciated veins fork into thin inclusions deep inside polished slabs.
        cloud = _noise(u, v, 11, 9, seed) - 0.5
        drift = _noise(u, v, 21, 18, seed) - 0.5
        crystal = _noise(u + v, v, 123, 72, seed) - 0.5
        vein = (
            p
            + q
            + 0.75 * macro
            + 0.36 * cloud
            + 0.24 * drift
            + 0.12 * grain
            + 0.055 * crystal
            + 0.012 * fine
        )
        center = _edge(vein)
        density = _smooth(0.11, 0.71, macro + 0.62 * cloud)
        fissure = np.exp(-center * 35) * density
        branch = np.exp(-_edge(vein + 0.72 * cloud + 0.15 * grain) * 52)
        haze = np.exp(-center * 9) * (0.63 + density)
        detail = (
            0.99
            + 0.14 * cloud
            + 0.06 * drift
            + 0.035 * crystal
            - 0.12 * haze
            - 0.32 * fissure
            - 0.22 * branch
        )
        h = 0.1 * grain - 0.07 * branch - 0.15 * fissure
        r += 0.055 * cloud + 0.065 * haze + 0.1 * fissure
    elif mode == "weave":
        warp = np.cos(tau * (p + 0.16 * grain))
        weft = np.cos(tau * (q + 0.16 * grain))
        over = 0.5 + 0.5 * np.cos((p + q) * np.pi)
        slub = _noise(u, v, 9, 158, seed) - 0.5
        h = 0.51 * (warp + (weft - warp) * over) + 0.23 * fine
        detail = 1 + 0.15 * h + 0.16 * slub + 0.045 * (over - 0.5)
        r += 0.045 * h
    elif mode == "leaded":
        face = _smooth(0.025, 0.065, np.minimum(_edge(p + q), _edge(p - q)))
        jewel = 0.49 + 0.34 * np.cos(
            np.array([0, 2, 4], "f4") + tau * np.floor(p + q)[..., None] * 0.25
        )
        color = 0.25 + (jewel - 0.25) * face[..., None]
        h = 1 - face
        m = 0.85 * h
        r = 0.1 + 0.35 * h
        a = 1 + (a - 1) * face
    elif mode == "dichroic":
        color = 0.57 + 0.27 * np.cos(
            np.array([0, 2, 4], "f4") + tau * (u + macro)[..., None]
        )
        h = macro
    elif mode == "water":
        h = (
            np.sin(tau * (p + macro)) * 0.26
            + np.sin(tau * (q + macro + 0.22 * grain)) * 0.26
        )
        detail = 1 + 0.72 * np.exp(-np.abs(h) * 47)
    elif mode == "glass":
        h = macro
    # Mineral finishes use patchy abrasion and deposits. Keep splashback at
    # world ground level instead of painting a tide mark on every tiled story.
    exposure = 0 if mat.sheltered else wear * (1 - 0.8 * mat.metalness)
    if mode in ("ashlar", "formed", "stone", "stucco") or (
        mode == "flute" and mat.metalness == 0 and mat.alpha == 1
    ):
        micro *= 0.42
        deposits = _smooth(0.55, 0.83, macro + 0.28 * grain)
        bloom = exposure * deposits * (0.5 + 0.5 * streak)
        detail = detail + 0.10 * bloom
        r += 0.11 * bloom
        dirt = exposure * (1 - face) * (0.08 + 0.11 * streak)
        rain = exposure * _smooth(0.62, 0.94, streak) * (1 - deposits)
    else:
        dirt = exposure * (1 - _smooth(0, 0.2, _edge(v))) * (0.13 + 0.22 * streak)
        rain = (
            exposure
            * _smooth(0.58, 0.9, streak)
            * _smooth(0.03, 0.22, v)
            * (1 - _smooth(0.4, 0.97, v))
        )
    ao = 0.76 + 0.24 * face
    pond = wet * _smooth(0.25, 0.65, macro + 0.15 * grain)
    detail = detail * (
        1 + wear * (macro - 0.5) * 0.2 + 0.085 * micro - dirt - 0.21 * rain
    )
    if mode == "stucco" and mat.sheltered:
        # Painted plaster retains roller relief beneath a uniform color coat.
        detail = 1 + 0.28 * (detail - 1)
    detail *= (0.78 + 0.22 * ao) * (1 - 0.42 * pond)
    if mask:
        color = (0.64 + 0.145 * face[..., None]) * np.ones(3, "f4")
        a = face
        if mode in ("ashlar", "formed"):
            # Keep mineral grout partially tinted. Importers premultiplying
            # zero alpha would otherwise obliterate its color entirely.
            a = 0.58 + 0.42 * face
            color = (0.69 + 0.095 * face[..., None]) * np.ones(3, "f4")
    if mode == "chips":
        # Leave the polished brass untinted, even on a colored cement matrix.
        color = (
            color + (np.array([0.78, 0.55, 0.25], "f4") - color) * divider[..., None]
        )
        if mask:
            a = 1 - divider
    color = np.clip(color * detail[..., None], 32 / 255, 235 / 255)
    r = r + np.minimum(0.14, r * 0.48) * micro + 0.11 * dirt + 0.07 * rain
    r = np.clip(r, 0.04, 0.98) * (1 - pond) + 0.065 * pond
    normal = _normal(h * (1 - 0.95 * pond), mat.relief * (n - 1) / (32 * mat.tile))
    orm = np.stack(np.broadcast_arrays(ao, r, m), axis=-1)[1:-1, 1:-1]
    rgba = np.concatenate((color, np.broadcast_to(a, ao.shape)[..., None]), axis=-1)[
        1:-1, 1:-1
    ]
    emit = color * 0.18 * face[..., None] if mode == "leaded" else np.zeros_like(color)
    return rgba, normal, orm, emit[1:-1, 1:-1]


def render(mat, n, rgb, seed, weathering, wetness, tint_mask):
    images = [Image.new(mode, (n, n)) for mode in ("RGBA", "RGB", "RGB", "RGB")]
    rows = max(32, min(n, 262144 // n))
    for start in range(0, n, rows):
        band = _band(
            mat,
            n,
            rgb,
            seed,
            weathering,
            wetness,
            tint_mask,
            start,
            min(n, start + rows),
        )
        for image, data in zip(images, band, strict=True):
            image.paste(Image.fromarray(np.rint(data * 255).astype("u1")), (0, start))
    return TextureSet(*images)
