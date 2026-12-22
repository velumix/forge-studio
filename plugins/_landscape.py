"""Shared site furniture, branching deciduous trees and coastal palms."""

from math import asin, atan2, cos, degrees, hypot, sin, tau
from random import Random

# Bark, shaded foliage, midtone, sunlit shoots. Each tree uses one species.
SPECIES = (
    ("554C3B", "39502A", "576C2E", "899247"),
    ("665B4E", "46552F", "64793C", "90A75E"),
    ("5E5144", "254435", "3D6042", "63834D"),
    ("554C43", "30462B", "476334", "6F874A"),
    ("705D48", "555C2A", "837636", "A89A45"),
)


def _blade(s, name, root, tip, width, thickness, tone, tangent=None):
    """Orient a thin blade along its length, with its width following the parent rib."""
    a, b, c = (q - p for p, q in zip(root, tip, strict=True))
    length = hypot(a, b, c)
    a, b, c = a / length, b / length, c / length
    if tangent is None:
        rotation = (0, degrees(atan2(-c, a)), degrees(atan2(b, hypot(a, c))))
        length *= 1.055  # Overlap compact segments at the bends.
    else:
        # Project the parent rib onto the blade's normal plane. Convert the
        # resulting orthonormal basis into XYZ angles for the Luau exporter.
        u, v, w = tangent
        dot = a * u + b * v + c * w
        u, v, w = u - a * dot, v - b * dot, w - c * dot
        norm = hypot(u, v, w)
        u, v, w = u / norm, v / norm, w / norm
        rotation = (
            degrees(atan2(-v, w)),
            degrees(asin(max(-1, min(1, u)))),
            degrees(atan2(b * w - c * v, a)),
        )
    middle = tuple((p + q) * 0.5 for p, q in zip(root, tip, strict=True))
    s.box(
        name,
        *middle,
        length,
        max(0.05, thickness),
        max(0.05, width),
        tone,
        "Grass",
        rotation=rotation,
    )


def _frond(s, rng, center, angle, span, rise, drop, curl, scale, colors, detail):
    """Arch a five-piece rachis and distribute swept, pendant pinnae on its two sides."""
    dx, dz = cos(angle), sin(angle)

    def spine(t):
        reach = span * (0.17 * t + 0.83 * sin(t * tau / 4))
        level = drop * t + 4 * rise * t * (1 - t)
        return (
            center[0] + scale * (dx * reach - dz * curl * t * t),
            center[1] + scale * level,
            center[2] + scale * (dz * reach + dx * curl * t * t),
        )

    spine_points = [spine(k / 5) for k in range(6)]
    for k in range(5):
        start, end = spine_points[k : k + 2]
        if detail:
            s.rod(
                "Palm rib",
                start,
                end,
                max(0.06, scale * (0.245 - 0.044 * k)),
                "80803B" if not k else colors[1],
                "Grass",
            )
        else:
            _blade(
                s,
                "Palm frond",
                start,
                end,
                scale * (1.25, 2.32, 2.06, 1.46, 0.55)[k],
                0.17 * scale,
                colors[k % 3],
            )
    if not detail:
        return
    for side in (-1, 1):
        for n in range(16):
            t = (n + 0.73 + side * 0.16 + rng.uniform(-0.10, 0.10)) / 16.8
            k = int(t * 5)
            start, end = spine_points[k : k + 2]
            tangent = tuple(b - a for a, b in zip(start, end, strict=True))
            length = hypot(*tangent)
            root = tuple(
                a + b * (t * 5 - k) for a, b in zip(start, tangent, strict=True)
            )
            # Outer leaflets sweep forward/down with the curved rib. Shorter
            # terminal leaflets taper both the width and the density of the tip.
            taper = sin(t * tau / 2) ** 0.68
            lateral = side * (0.26 + 1.76 * taper) * rng.uniform(0.83, 1.08)
            sag = (0.34 + 1.15 * taper) * rng.uniform(0.67, 1.24)
            sweep = (0.71 + 0.90 * taper) * rng.uniform(0.76, 1.17)
            tip = (
                root[0] + scale * (sweep * tangent[0] / length - lateral * dz),
                root[1] + scale * (sweep * tangent[1] / length - sag),
                root[2] + scale * (sweep * tangent[2] / length + lateral * dx),
            )
            _blade(
                s,
                "Palm leaflet",
                root,
                tip,
                length * (0.118 + 0.125 * taper),
                0.064 * scale,
                rng.choice(colors),
                tangent,
            )


def palm(s, r, x, z, y=1, size=1, *, detail=True):
    """Coconut palm with a sun-seeking curved trunk and three ages of fronds.

    The detailed form has 506 parts, the street form 64. Both consume the same
    random state so changing detail does not move neighboring trees.
    """
    height = r.uniform(24, 34) * size
    yaw = r.uniform(0, tau)
    lean = r.uniform(1.7, 3.3) * size
    bend = r.uniform(-1.45, 1.45) * size
    phase = r.uniform(0, tau)
    # Keep leaf-level perturbations independent of the site layout.
    rng = Random(r.getrandbits(64))

    def trunk(t):
        forward = lean * sin(t * tau / 4) + 0.68 * size * sin(t * tau / 2)
        across = bend * sin(t * tau / 2)
        return (
            x + forward * cos(yaw) - across * sin(yaw),
            y + height * t,
            z + forward * sin(yaw) + across * cos(yaw),
        )

    base = (x, y, z)
    for i, diameter in enumerate(
        (1.78, 1.48, 1.31, 1.18, 1.08, 1.01, 0.95, 0.91, 0.88, 0.94, 1.15)
    ):
        end = (x, y + 0.64 * size, z) if i == 0 else trunk(i / 10)
        tone = (
            rng.choice(("796650", "87725A", "83715D", "8F7C62")) if i < 10 else "65633A"
        )
        s.rod("Coconut trunk", base, end, diameter * size, tone, "Wood")
        if detail and i:
            fraction = max(0.056, 0.051 / (end[1] - base[1]))
            band = tuple(a + (b - a) * fraction for a, b in zip(base, end, strict=True))
            s.rod(
                "Palm leaf scar",
                base,
                band,
                (diameter + 0.085) * size,
                "69543D",
                "Wood",
            )
        base = end
    for i in range(4 if detail else 3):
        a = phase + i * tau / (4 if detail else 3)
        diameter = rng.uniform(0.67, 0.95) * size
        s.box(
            "Coconut",
            base[0] + 0.62 * cos(a) * size,
            base[1] - rng.uniform(0.29, 0.91) * size,
            base[2] + 0.62 * sin(a) * size,
            diameter,
            diameter,
            diameter,
            rng.choice(("B08F46", "86722B", "9B883D")),
            "Wood",
            shape="Ball",
        )
    # Older, heavier leaves hang below the crown. Younger fronds sit more upright.
    tiers = (
        (
            6 if detail else 4,
            8.7,
            10.7,
            -6.8,
            -4.1,
            ("375624", "425F24", "567229", "627E32"),
        ),
        (4, 10.3, 11.8, -2.5, 0.1, ("2D582D", "43752C", "578A37", "789D42")),
        (
            3 if detail else 2,
            6.2,
            8.7,
            2.8,
            5.1,
            ("4D7330", "60883D", "839F39", "92A740"),
        ),
    )
    for tier, (count, near, far, low, high, colors) in enumerate(tiers):
        for i in range(count):
            angle = phase + tier * 0.61 + tau * i / count + rng.uniform(-0.16, 0.16)
            _frond(
                s,
                rng,
                base,
                angle,
                rng.uniform(near, far),
                rng.uniform(2.6, 3.5) + tier * 0.41,
                rng.uniform(low, high),
                rng.uniform(-1.7, 1.7),
                size,
                colors,
                detail,
            )


def tree(s, r, x, z, y=1, size=1, *, radius=None):
    """Scatter forks around a tapering leader. Keep crowns inside the planting radius."""
    height = r.uniform(15, 21) * size
    spread = height * r.uniform(0.33, 0.40)
    if radius is not None:
        spread = min(spread, radius)
        height = min(height, 5.55 * spread)
    bark, dark, mid, bright = r.choice(SPECIES)
    heading = r.random() * tau

    def point(angle, distance, level):
        return (
            x + cos(angle) * distance * spread,
            y + level * height,
            z + sin(angle) * distance * spread,
        )

    def leaves(position, diameter, color):
        s.box(
            "Canopy",
            *position,
            diameter,
            diameter,
            diameter,
            color,
            "LeafyGrass",
            shape="Ball",
        )

    # Each arm grows from a trunk joint. The crown wanders slightly away from vertical.
    base = (x, y, z)
    joints = [
        base,
        point(heading, 0.10, r.uniform(0.23, 0.32)),
        point(heading + 0.9, 0.14, 0.47),
        point(heading - 0.2, 0.17, 0.64),
        point(heading + 0.3, 0.21, 0.83),
    ]
    for i, thickness in enumerate((0.038, 0.029, 0.021, 0.013)):
        s.rod("Trunk", joints[i], joints[i + 1], height * thickness, bark, "Wood")

    # Golden-angle branching prevents aligned tiers and regular radial silhouettes.
    for i, joint in enumerate((1, 1, 1, 2, 2, 3, 3)):
        a = heading + 2.39996 * i + r.uniform(-0.21, 0.21)
        level = 0.54 + i * 0.046 + r.uniform(-0.048, 0.048)
        reach = (0.69 if i < 5 else 0.51) * r.uniform(0.84, 1.0)
        fork = point(a, reach * 0.68, level - 0.12)
        s.rod("Bough", joints[joint], fork, height * (0.019 - i * 0.0014), bark, "Wood")
        # Alternating large and small masses leave gaps for light and branch silhouettes.
        for side in (-1, 1):
            tip = point(a + side * r.uniform(0.21, 0.53), reach, level + side * 0.037)
            s.rod("Branch", fork, tip, max(0.056, height * 0.008), bark, "Wood")
            diameter = spread * r.uniform(0.37, 0.61)
            leaves(
                tip,
                diameter,
                r.choice((dark, mid))
                if i < 4 and side < 0
                else r.choice((mid, mid, bright)),
            )
        leaves(
            point(a, reach * 0.77, level),
            spread * r.uniform(0.58, 0.84),
            mid if i > 3 else dark,
        )

    for i in range(5):
        a = heading + i * tau / 5
        tip = point(a, r.uniform(0.16, 0.36), r.uniform(0.80, 0.89))
        leaves(tip, spread * r.uniform(0.60, 0.84), r.choice((mid, bright)))


def lamp(s, x, z, y=1):
    """Turned blackened-steel post with a brass collar and a shielded diffuser."""
    # Heights accumulate so every step rests on the previous one.
    for name, h, d, color, material in (
        ("Footing", 0.18, 0.96, "353937", "Metal"),
        ("Pedestal", 0.62, 0.65, "292F30", "Metal"),
        ("Post band", 0.11, 0.68, "96764B", "Metal"),
        ("Post", 8.2, 0.235, "303435", "Metal"),
        ("Shoulder", 0.23, 0.39, "282E2F", "Metal"),
        ("Lantern support", 0.24, 0.27, "96764B", "Metal"),
        ("Diffuser", 0.55, 0.56, "FFE5B5", "Neon"),
        ("Reflector", 0.17, 1.25, "EEDED0", "Metal"),
        ("Shade", 0.22, 1.6, "303435", "Metal"),
        ("Cap", 0.14, 0.9, "373D3E", "Metal"),
    ):
        s.box(
            name,
            x,
            y + h / 2,
            z,
            h,
            d,
            d,
            color,
            material,
            shape="Cylinder",
            rotation=(0, 0, 90),
        )
        y += h
