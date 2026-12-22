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
    if mode in ("bond", "flemish", "formed", "tile", "wood", "char", "chevron"):
        if mode == "chevron":
            q = q + 4 * np.abs((p * 0.5) % 1 - 0.5)
        if mode in ("bond", "wood", "flemish"):
            p = p + 0.5 * (np.floor(q) % 2)
        distance = np.minimum(_edge(p) / gx, _edge(q) / gy)
        if mode == "flemish":
            distance = np.minimum(distance, _edge(p - 0.667) / gx)
        face = _smooth(0.0018, 0.0048, distance + wear * 0.0012 * grain)
        detail = 1 + 0.23 * (_hash(np.floor(p) % gx, np.floor(q) % gy, seed) - 0.5)
        h = 0.92 * face + 0.12 * micro
        if mode == "formed":
            tie = np.hypot(
                (np.abs(p % 1 - 0.5) - 0.37) / gx, (np.abs(q % 1 - 0.5) - 0.37) / gy
            )
            pit = 1 - _smooth(0.004, 0.009, tie)
            face *= 1 - pit
            h -= 0.8 * pit
        if mode in ("wood", "char", "chevron"):
            s, t = (v, u) if mode == "char" else (u, q / gy)
            fiber = _noise(s + macro * 0.018, t + macro * 0.018, 15, 250, seed) - 0.5
            detail += fiber * 0.4
            h += fiber * 0.28
            color = color * (0.5 + 0.5 * face[..., None])
        else:
            mortar = (
                color * 0.65
                if mode == "formed"
                else np.array([0.68, 0.64, 0.565], "f4")
            )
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
        chip = _noise(u, v, 108, 108, seed)
        detail = 1 - 0.37 * (chip > 0.74) + 0.15 * (chip < 0.25)
        divider = 1 - _smooth(0.003, 0.006, np.minimum(line, _edge(q)))
        m = 0.9 * divider
        color = (
            color + (np.array([0.72, 0.52, 0.22], "f4") - color) * divider[..., None]
        )
    elif mode in ("brush", "stone", "stucco"):
        h = _noise(u, v, gx, gy, seed) - 0.5 + 0.18 * micro
        detail = 1 + h * (0.28 if mode == "stone" else 0.12)
    elif mode == "marble":
        vein = _edge(p + q + 1.45 * macro + 0.14 * grain + 0.012 * fine)
        detail = 1 - 0.43 * np.exp(-vein * 29) - 0.1 * macro
        h = 0.12 * grain - 0.25 * np.exp(-vein * 70)
    elif mode == "weave":
        h = np.sin(tau * p) * np.sin(tau * q) * 0.5
        detail = 1 + h * 0.2 + 0.1 * np.cos((p + q) * tau / 8)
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
    dirt = wear * (1 - _smooth(0, 0.2, _edge(v))) * (0.13 + 0.22 * streak)
    rain = (
        wear
        * _smooth(0.58, 0.9, streak)
        * _smooth(0.03, 0.22, v)
        * (1 - _smooth(0.4, 0.97, v))
    )
    ao = 0.76 + 0.24 * face
    pond = wet * _smooth(0.25, 0.65, macro + 0.15 * grain)
    detail = detail * (
        1 + wear * (macro - 0.5) * 0.2 + 0.085 * micro - dirt - 0.21 * rain
    )
    detail *= (0.78 + 0.22 * ao) * (1 - 0.42 * pond)
    if mask:
        color = (0.64 + 0.145 * face[..., None]) * np.ones(3, "f4")
        a = face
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
