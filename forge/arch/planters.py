"""Recessed stone troughs, trailing myrtle and cupped tropical flowers."""

from itertools import pairwise
from math import asin, atan2, cos, degrees, sin, tan, tau
from random import Random

from .. import sprays
from ..bevel import Bevel
from ..ir import SolidVolume
from ..solids import _volume
from .botany import _branch, _emit, _loft, _radial


def _coping(k, width):
    # Follow the stone section from the outer heel over the eased lip
    # and back down the inner wall, leaving a genuine opening for soil.
    rings = []
    for inset, y in (
        (0, 1.50),
        (0, 1.70),
        (0.04, 1.74),
        (0.225, 1.74),
        (0.26, 1.705),
        (0.26, 1.50),
    ):
        points = []
        for i in range(4):
            for j in range(3):
                a = (i + j / 2) * tau / 4
                r = 0.34 - inset
                x = (width / 2 - 0.215) * (1 if i in (0, 3) else -1)
                z = 1.075 * (1 if i < 2 else -1)
                points.append((x + r * cos(a), y, z + r * sin(a)))
        rings.append(points)
    faces = []
    for a, b in pairwise([*rings, rings[0]]):
        for i in range(len(a)):
            faces.extend(((a[i - 1], b[i - 1], b[i]), (a[i - 1], b[i], a[i])))
    name = "Planter coping"
    rim = _volume(
        name,
        faces,
        "E3D7C0",
        "Limestone",
        "SweptProfile",
        rotation=(0, k.yaw, 0),
        role=k.role,
        instance_key=name,
    )
    rim.position = k.point(*rim.position)
    k.node.add(rim)


def _myrtle(k, d, tone, rear, index):
    rng = Random(f"{d}/{tone}")
    if rear and index == 0:
        # Only the very base needs an opaque core. Leave gaps for light
        # higher up and use the other faces for the lower crossing shoots.
        heart = [_radial(i * tau / 4, 0.19 * d, 0.18 * d) for i in range(4)]
        _emit(k, "Wax myrtle", _loft((0, 0, 0), [heart], (0, d * 0.33, 0)), "21391F")
    else:
        low = Random(f"low/{tone}/{d}")
        _branch(
            k.at(0, 0, 0.37 if not rear else 0, low.uniform(-32, 32)),
            "Low myrtle",
            sprays.MYRTLE,
            d * (0.57 if not rear else 1.02),
            d * 1.08,
            0.32 if not rear else 0.43,
            low.uniform(-0.32, 0.32),
            "E9FAB9",
        )
    phase = rng.uniform(0, 360)
    for i in range(5 if rear else 4):
        _branch(
            k.at(0, 0, 0, phase + i * 137.51),
            "Myrtle branch",
            sprays.MYRTLE,
            d * rng.uniform(0.91, 1.16),
            d * rng.uniform(0.82, 1.09),
            rng.uniform(-0.08, 0.30) if i < 2 else rng.uniform(0.62, 1.06),
            rng.uniform(-0.38, 0.38),
            rng.choice(("F7EFC8", "C4DDBA", "D2EACF", "EFFBD6")),
        )
    if not rear:
        # One low, outward shoot crosses the coping. Its tip turns down
        # outside the stone so the vine has a continuous path to the soil.
        shoot = k.at(rng.uniform(-0.42, 0.42), 0, 0.21, rng.uniform(-23, 23))
        lean = rng.uniform(1.03, 1.25)
        _branch(shoot, "Myrtle runner", sprays.MYRTLE, 1.48, 1.37, lean, 0, "F6F9AD")
        _branch(
            shoot.at(0, 1.09 / tan(lean), 1.09, rng.uniform(-26, 26)),
            "Trailing myrtle",
            sprays.MYRTLE,
            (0.96, 1.49, 1.15)[index % 3] * rng.uniform(0.89, 1.07),
            rng.uniform(0.82, 1.28),
            rng.uniform(2.73, 3.07),
            rng.uniform(-0.38, 0.38),
            rng.choice(("F7EA9B", "E8FEC9", "D5F8A6")),
        )


def _spindle(*profile):
    """Closed tapered stem along the local X axis of the kit's rod."""
    rings = [[_radial(i * tau / 3, r, y) for i in range(3)] for y, r in profile]
    return tuple(
        (y, z, x)
        for face in _loft((0, -0.5, 0), rings, (0, 0.5, 0))
        for x, y, z in face
    )


_STEM = _spindle((0, 0.5))
_STAMEN = _spindle((-0.43, 0.21), (0.36, 0.5))


def _hibiscus(k, color, high):
    rng = Random(f"{color}/{k.x:.2f}/{k.z:.2f}")
    yaw = rng.uniform(-1.02, 1.02)
    tilt = rng.uniform(0.16, 0.86)
    diameter = rng.uniform(0.46, 0.77)
    depth = diameter * 0.205
    # In local planter space +Z faces the street. Vary both height and
    # petal roll while keeping each filament centered in its own flower.
    x = rng.uniform(-0.13, 0.13)
    y = rng.uniform(1.54, 2.01) if high else rng.uniform(0.91, 1.47)
    z = rng.uniform(-0.06, 0.21) if high else rng.uniform(0.47, 0.64)

    def axial(t):
        return (
            x + t * cos(tilt) * sin(yaw),
            y + t * sin(tilt),
            z + t * cos(tilt) * cos(yaw),
        )

    head = k.at(0, 0, 0, degrees(yaw))
    rotation = (
        degrees(atan2(-sin(tilt), head.c * cos(tilt))),
        degrees(asin(head.s * cos(tilt))),
        rng.uniform(-180, 180),
    )
    tints = {"FF9C6A": "FFFFCA", "DD3856": "F672B0", "F0556B": "FFACDB"}
    k.node.add(
        SolidVolume(
            "Hibiscus",
            k.point(x, y, z),
            (diameter, diameter, depth),
            tints[color],
            "Grass",
            "SweptProfile",
            rotation=rotation,
            role="foliage",
            material_id="spray_atlas",
            triangles=sprays.MESHES[sprays.BLOOM],
            instance_key="Hibiscus",
            spray_cell=sprays.BLOOM,
        )
    )
    for name, start, end, w, tint, profile in (
        ("Flower stem", (0, 0, 0), axial(-0.36 * depth), 0.055, "497032", _STEM),
        ("Stamen", axial(-0.45 * depth), axial(1.44 * depth), 0.041, "FFCE56", _STAMEN),
    ):
        part = k.rod(name, start, end, w, tint, "Grass")
        part.shape = "SweptProfile"
        part.triangles = profile
        part.role = "foliage"


def stone_planter(k, rng, width):
    k.box(
        "Stone planter",
        0,
        0.73,
        0,
        width,
        1.46,
        2.6,
        "C7B7A3",
        "Limestone",
        bevel=Bevel(0.18, "y", segments=2),
    )
    k.box(
        "Coping reveal",
        0,
        1.48,
        0,
        width - 0.06,
        0.04,
        2.54,
        "735333",
        "Metal",
        bevel=Bevel(0.18, "y", segments=1),
    )
    _coping(k, width)
    k.box(
        "Bark mulch",
        0,
        1.55,
        0,
        width - 0.25,
        0.13,
        2.33,
        "493529",
        "Ground",
    )
    n = max(2, int(width / 1.35))
    # Keep the site RNG consumption stable for the rest of the street.
    for i in range(n):
        x = width * ((i + 0.5) / n - 0.5)
        for z in (-0.44, 0.46):
            d = rng.uniform(1.45, 2.05)
            tone = rng.choice(("387442", "649442", "306847", "80A832"))
            _myrtle(k.at(x, 1.60, z), d, tone, z < 0, i)
        buds = [
            (rng.random(), rng.choice(("DD3856", "FF9C6A", "F0556B"))) for _ in range(2)
        ]
        high = int(buds[1][0] > buds[0][0])
        for j, (_, color) in enumerate(buds):
            _hibiscus(k.at(x + (j - 0.5) * 0.72, 1.60, 0.72), color, j == high)
