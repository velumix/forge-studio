"""Curved coconut palms with closed leaf blades for both street and hero meshes."""

from itertools import pairwise
from math import cos, pi, sin, tau
from random import Random

import numpy as np

from ..solids import _volume


def _add(root, name, faces, size, tint, finish):
    part = _volume(
        name,
        np.asarray(faces) * size,
        tint,
        finish,
        "SweptProfile",
        role="foliage",
        material_id="tree_bark" if finish == "Wood" else finish,
        instance_key=name,
        rotation=(0, root.yaw, 0),
    )
    part.position = root.point(*part.position)
    root.node.add(part)


def _join(rings):
    """Cap only the two ends. Each internal bend shares its cross-section."""
    for j in range(1, len(rings[0]) - 1):
        yield rings[0][0], rings[0][j], rings[0][j + 1]
        yield rings[-1][0], rings[-1][j + 1], rings[-1][j]
    for a, b in pairwise(rings):
        for i in range(len(a)):
            yield a[i - 1], b[i - 1], b[i]
            yield a[i - 1], b[i], a[i]


def _trunk(root, size, detail, height, yaw, lean, bend):
    c, s = cos(yaw), sin(yaw)
    sides = 12 if detail else 10
    profile = [
        (0, 0.94),
        (0.02, 0.81),
        (0.07, 0.65),
        (0.18, 0.57),
        (0.33, 0.52),
        (0.49, 0.49),
        (0.66, 0.45),
        (0.80, 0.43),
        (0.91, 0.45),
        (0.965, 0.55),
        (1, 0.48),
    ]
    if not detail:
        profile = profile[::2]
    rings = []
    for t, r in profile:
        offset = sin(pi * t)
        dx = lean * sin(pi * t / 2) + 0.68 * offset
        dz = bend * offset
        center = np.array([dx * c - dz * s, height * t, dz * c + dx * s])
        rings.append(
            [
                center + (r * cos(i * tau / sides), 0, r * sin(i * tau / sides))
                for i in range(sides)
            ]
        )
    _add(root, "Coconut trunk", list(_join(rings)), size, "98856D", "Wood")
    return center


def _rib(root, size, spine, across, color):
    rings = []
    for j, point in enumerate(spine):
        tangent = spine[min(j + 1, len(spine) - 1)] - spine[max(j - 1, 0)]
        down = np.cross(tangent, across)
        down /= np.linalg.norm(down)
        r = 0.028 + 0.125 * (1 - j / (len(spine) - 1)) ** 1.5
        seam = point - r * 0.3 * down
        rings.append([seam - r * across, seam + r * down, seam + r * across])
    _add(root, "Palm rib", list(_join(rings)), size, color, "Grass")


def _blade(base, tangent, direction, width):
    """A twisted, tapering ribbon with four faces, closed even at its tip."""
    a = base + tangent * width
    b = base - tangent * width
    tip = base + direction
    normal = np.cross(tangent, direction)
    # Cut one edge shorter so the blade ends in a fine point. A small
    # out-of-plane twist gives this wedge a positive volume.
    c = tip - direction * 0.13 + tangent * (width * 0.36)
    c += normal * (0.011 / np.linalg.norm(normal))
    d = tip - tangent * (width * 0.36)
    return [(a, c, b), (a, d, c), (b, c, d), (a, b, d)]


def _pigment(pigment, light):
    return "".join(f"{round(c * light):02X}" for c in pigment)


def _frond(root, size, rng, detail, base, angle, age):
    """A folded spear unfurls outwards, then hangs under its own weight."""
    out = np.array([cos(angle), 0, sin(angle)])
    across = np.array([-out[2], 0, out[0]])
    up = np.array([0.0, 1.0, 0.0])
    spread = sin(0.84 * pi * age) ** 0.8
    span = (1.84 + 8.36 * spread - 1.86 * age**6) * rng.uniform(0.92, 1.08)
    rise = 7.8 - 15.5 * age
    if not detail:
        # Pull the street crown in a little to keep a dense silhouette with
        # fewer, more widely separated ribs.
        span *= 0.78
        rise *= 0.82
    arch = (0.90 + 2.58 * sin(pi * age) ** 0.7) * rng.uniform(0.84, 1.12)
    curl = rng.uniform(-1.93, 1.93) * spread
    # A young spear leans away from vertical late, a mature frond bows
    # progressively downward. The crown flares from a short overlapping sheath.
    base = base + out * 0.24 - up * 0.47 * age
    spine = np.array(
        [
            base
            + out * span * (t + (1.5 * age - 0.26) * t * (1 - t))
            + up * (rise * t + arch * 4 * t * (1 - t))
            + across * curl * t * t
            for t in np.linspace(0, 1, 8 if detail else 5)
        ]
    )
    # Lime emerging spear, deep green mature leaf and a drying ochre skirt.
    fresh = max(0, 1 - age * 2.8)
    dry = max(0, 1 - (1 - age) * 6)
    pigment = (60 + 58 * fresh + 55 * dry, 101 + 48 * fresh - 6 * dry, 47 - 11 * dry)
    _rib(root, size, spine, across, _pigment(pigment, 1.37))
    steps = np.diff(spine, axis=0)
    lengths = np.linalg.norm(steps, axis=1)
    marks = np.r_[0.0, np.cumsum(lengths)]
    count = 24 if detail else (9 if 1 / 3 <= age < 2 / 3 else 8)
    spacing = 0.92 * marks[-1] / count
    bank = rng.uniform(-0.47, 0.47)
    phase = rng.uniform(0, tau)
    light = rng.uniform(0.85, 1.12)
    # Stagger opposing leaflets along arc length. Roots follow the physical
    # segments exactly. Blend their directions at the joints to avoid kinks.
    blades = []
    for j in range(count):
        for side in (-1, 1):
            t = (
                0.075
                + 0.92 * (j + 0.45 + 0.13 * side + rng.uniform(-0.08, 0.08)) / count
            )
            distance = t * marks[-1]
            k = marks.searchsorted(distance) - 1
            tangent = steps[k] / lengths[k]
            leaf = spine[k] + tangent * (distance - marks[k])
            s = (distance - marks[k]) / lengths[k]
            neighbor = max(0, k - 1) if s < 0.5 else min(len(steps) - 1, k + 1)
            tangent += abs(s - 0.5) * (steps[neighbor] / lengths[neighbor] - tangent)
            tangent /= np.linalg.norm(tangent)
            taper = sin(pi * t) ** 0.62
            # Neighbouring blades fall together in uneven locks. Bank each
            # side around the local rib, with stronger twist nearer the tip.
            wave = sin(phase + j * 1.38 + side)
            tilt = bank * t + wave * 0.26
            wing = across * cos(tilt) + np.cross(tangent, across) * sin(tilt)
            width = spacing * (0.18 + 0.29 * taper) * rng.uniform(0.75, 1.12)
            reach = (0.26 + 2.27 * taper) * rng.uniform(0.77, 1.1)
            sag = (0.12 + 2.22 * taper) * rng.uniform(0.78, 1.23)
            sweep = (0.85 + 1.41 * taper + 0.53 * wave) * rng.uniform(0.84, 1.18)
            vector = (
                tangent * sweep
                + wing * side * reach * (1 - 0.37 * fresh)
                - up * sag * (1 - 0.9 * fresh)
            )
            blades.extend(_blade(leaf, tangent, vector, width))
        # Group the four small pairs at either end into one preview object.
        # At street distance two bands per rib preserve the gradient.
        if detail:
            if not (3 <= j < count - 4 or j == count - 1):
                continue
            tone = (0.81 + 0.38 * t) * rng.uniform(0.87, 1.12)
        else:
            if j not in (count // 2 - 1, count - 1):
                continue
            tone = 0.85 if j < count // 2 else 1.13
        color = _pigment(pigment, tone * light)
        _add(root, "Palm leaflet", blades, size, color, "Grass")
        blades.clear()


def plant_palm(root, rng, size, detail):
    """Match the six site draws in plugins._landscape.palm at either detail level."""
    height = rng.uniform(24, 34)
    yaw = rng.uniform(0, tau)
    lean = rng.uniform(1.7, 3.3)
    bend = rng.uniform(-1.45, 1.45)
    phase = rng.uniform(0, tau)
    leaves = Random(rng.getrandbits(64))
    base = _trunk(root, size, detail, height, yaw, lean, bend)
    for i in range(3 if detail else 1):
        direction = phase + i * 2.4
        x, y, z = (base + (0.54 * cos(direction), -0.45, 0.54 * sin(direction))) * size
        diameter = leaves.uniform(0.58, 0.82) * size
        root.box(
            "Coconut",
            x,
            y,
            z,
            diameter,
            diameter * 1.15,
            diameter,
            "84853A",
            "Wood",
            shape="Ball",
            material_id="tree_bark",
        )
    # A golden-angle turn between successive leaves keeps upright spears
    # separate from the older, much heavier fronds below them.
    count = 17 if detail else 9
    for i in range(count):
        age = (i + leaves.uniform(0.15, 0.85)) / count
        angle = phase + 2.39996 * i + leaves.uniform(-0.16, 0.16)
        _frond(root, size, leaves, detail, base, angle, age)
