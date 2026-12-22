"""Pocket park with a radial stone court, cast fountain and mixed ornamental beds."""

from math import cos, degrees, hypot, sin, tan, tau
from random import Random

from forge.core import Control, Plugin

from ._landscape import lamp, tree

BRONZE = "9F8153"
IRON = "343B39"
STONE = "C9BDA6"
PAVERS = ("B9B4AA", "C7C0B5", "C3BEB3", "BFBBAF", "C7C4BA")
GROUND = 1.0
COURT = 1.22


def point(a, r, y, t=0):
    """Polar placement with an optional tangential offset."""
    return r * cos(a) - t * sin(a), y, r * sin(a) + t * cos(a)


def disc(s, name, y, radius, thickness, color, material="Concrete", transparency=0):
    s.box(
        name,
        0,
        y,
        0,
        thickness,
        2 * radius,
        2 * radius,
        color,
        material,
        shape="Cylinder",
        rotation=(0, 0, 90),
        transparency=transparency,
    )


def ball(s, name, xyz, diameter, color, material="LeafyGrass", transparency=0):
    s.box(
        name,
        *xyz,
        diameter,
        diameter,
        diameter,
        color,
        material,
        shape="Ball",
        transparency=transparency,
    )


def paving_ring(s, name, radius, depth, y, segments, colors):
    # The inner chord sets the joint spacing. The revealed backing becomes grout.
    span = 2 * (radius - depth / 2) * tan(tau / (segments * 2)) - 0.028
    for i in range(segments):
        angle = tau * i / segments
        s.box(
            name,
            *point(angle, radius, y),
            depth,
            0.12,
            span,
            colors[i % len(colors)],
            "Concrete",
            rotation=(0, -degrees(angle), 0),
        )


def plaza(s, half, radius, wall, rng):
    s.box("Subgrade", 0, 0.4, 0, half * 2, 0.8, half * 2, "777066", "Concrete")
    s.box("Lawn", 0, 0.9, 0, half * 2 - 0.38, 0.2, half * 2 - 0.38, "6F803E", "Grass")

    for i in range(4):
        angle = i * tau / 4
        rot = (0, -90 * i, 0)

        def place(
            name,
            radial,
            tangent,
            width,
            depth,
            y,
            thickness,
            color,
            *,
            a=angle,
            rotation=rot,
        ):
            s.box(
                name,
                *point(a, radial, y, tangent),
                width,
                thickness,
                depth,
                color,
                "Concrete",
                rotation=rotation,
            )

        place(
            "Perimeter coping",
            half - 0.16,
            0,
            0.32,
            2 * half - 0.64,
            0.90,
            0.24,
            "9C968D",
        )
        # Staggered sandstone paths meet the circular apron below its outer edge.
        inner = radius - 2
        reach = half - inner
        mid = (half + inner) / 2
        place("Path substrate", mid, 0, reach, 10, 0.98, 0.14, "756F63")
        for side in (-1, 1):
            place("Path border", mid, side * 4.56, reach, 0.80, 1.074, 0.10, "88837D")
            place("Paver inlay", mid, side * 4.13, reach, 0.07, 1.078, 0.1, wall)
            place("Raised edging", mid, side * 5.08, reach, 0.22, 1.065, 0.21, "969286")
        length = reach / round(reach / 2.0)
        for j in range(-1, 2):
            start = inner
            while start < half - 0.1:
                end = min(
                    start + length * (0.5 if j == 0 and start == inner else 1), half
                )
                place(
                    "Sandstone paver",
                    (start + end) / 2,
                    j * 2.72,
                    end - start - 0.04,
                    2.68,
                    1.07,
                    0.10,
                    rng.choice(PAVERS),
                )
                start = end

    disc(s, "Court footing", 1.02, radius, 0.28, "807B71")
    disc(s, "Plaza field", 1.167, radius - 1.1, 0.106, "C8BFB1")
    paving_ring(s, "Soldier course", radius - 0.65, 1.25, 1.175, 72, PAVERS)
    paving_ring(s, "Granite band", radius - 1.50, 0.38, 1.173, 72, ("756F65", "847B70"))
    paving_ring(s, "Inner band", 10.70, 0.52, 1.17, 60, ("807665", "998A77"))
    paving_ring(s, "Pool apron", 9.72, 1.37, 1.176, 60, PAVERS)
    # Fine radial stone joints run between the two dark inlays.
    for i in range(36):
        a = tau * i / 36
        depth = radius - 12.76
        s.box(
            "Stone joint",
            *point(a, 11.02 + depth / 2, 1.194),
            depth,
            0.06,
            0.06,
            "A09787",
            "Concrete",
            rotation=(0, -degrees(a), 0),
        )


def seat_wall(s, half, angle, side, stone, lights):
    """Low stone seating at the perimeter with illuminated entry piers."""
    length = half - 9
    offset = 7.25 + length / 2

    def block(name, position, y, depth, height, span, color, material="Concrete"):
        s.box(
            name,
            *point(angle, half - 0.96, y, side * position),
            depth,
            height,
            span,
            color,
            material,
            rotation=(0, -degrees(angle), 0),
        )

    block("Seat wall base", offset, 1.09, 1.47, 0.25, length, "726C59")
    block("Seat wall", offset, 1.58, 1.39, 0.79, length, "917963", "Brick")
    block("Seat wall reveal", offset, 2.01, 1.32, 0.12, length, "514B42", "Metal")
    count = round(length / 5.2)
    span = length / count
    for k in range(count):
        block(
            "Stone coping",
            7.25 + span * (k + 0.5),
            2.19,
            1.68,
            0.26,
            span - 0.046,
            stone,
        )
    block("Entry pier", 6.43, 1.97, 1.64, 1.98, 1.64, "756D5B")
    block(
        "Entry reveal",
        6.43,
        3.06,
        1.48,
        0.23,
        1.48,
        "FFE1A9" if lights else IRON,
        "Neon" if lights else "Metal",
    )
    block("Entry cap", 6.43, 3.28, 1.74, 0.24, 1.74, stone)
    if side > 0:
        block("Corner pier", half - 0.96, 1.72, 1.62, 1.52, 1.62, "756D5B")
        block("Pier cap", half - 0.96, 2.58, 1.78, 0.24, 1.78, stone)
        if lights:
            x, y, z = point(angle, half - 0.96, 2.70, half - 0.96)
            lamp(s, x, z, y)


def bench(s, angle, radius, wood):
    """Curved arm loops, horizontal hardwood slats, and cast metal brackets."""
    base = radius - 3.1

    def pos(u, v, t=0):
        return point(angle, base + u, COURT + v, t)

    def slat(name, u, v, t, w, h, d, c, material="Wood"):
        s.box(
            name, *pos(u, v, t), w, h, d, c, material, rotation=(0, -degrees(angle), 0)
        )

    for end in (-3.2, 3.2):
        slat("Bench foot", 0, 0.09, end, 2.12, 0.18, 0.34, IRON, "Metal")
        slat("Seat brace", 0, 1.34, end, 2.20, 0.2, 0.24, IRON, "Metal")
        for side in (-1, 1):
            s.rod(
                "Cast leg",
                pos(0.83 * side, 0.16, end),
                pos(0.54 * side, 1.35, end),
                0.19,
                IRON,
            )
        s.rod("Back support", pos(0.88, 1.29, end), pos(1.38, 3.72, end), 0.18, IRON)
        for u, v, x, y in (
            (-0.85, 1.34, -0.85, 2.08),
            (-0.85, 2.08, -0.63, 2.31),
            (-0.63, 2.31, 1.09, 2.31),
        ):
            s.rod("Armrest", pos(u, v, end), pos(x, y, end), 0.15, IRON)
    for j in range(7):
        slat("Seat slat", -1.02 + j * 0.31, 1.51, 0, 0.27, 0.16, 7.8, wood)
    for j in range(5):
        slat("Back slat", 0.85 + j * 0.083, 2 + j * 0.4, 0, 0.18, 0.34, 7.8, wood)


def create_fountain(s, palette, rng):
    stone, _, metal, glass, _ = palette
    # From grade upwards, including dark reveals and bronze waterline trim.
    for name, y, rad, h, color, mat in (
        ("Plinth", 1.33, 9.05, 0.26, "777570", "Concrete"),
        ("Basin", 1.96, 8.85, 1.04, STONE, "Marble"),
        ("Basin reveal", 2.46, 8.89, 0.12, metal, "Metal"),
        ("Coping", 2.64, 9.0, 0.30, "807867", "Marble"),
        ("Pool liner", 2.75, 7.93, 0.16, "336962", "Marble"),
        ("Spindle foot", 3.12, 2.25, 0.68, metal, "Metal"),
        ("Spindle ring", 3.54, 1.94, 0.19, BRONZE, "Metal"),
        ("Pedestal", 4.75, 1.47, 2.28, metal, "Metal"),
        ("Capital", 5.95, 1.92, 0.23, BRONZE, "Metal"),
        ("Saucer foot", 6.17, 2.53, 0.24, STONE, "Marble"),
        ("Saucer", 6.40, 3.08, 0.24, STONE, "Marble"),
        ("Saucer lip", 6.58, 3.24, 0.17, BRONZE, "Metal"),
        ("Spout", 6.91, 0.57, 0.64, metal, "Metal"),
        ("Spout collar", 7.28, 0.63, 0.12, BRONZE, "Metal"),
    ):
        disc(s, name, y, rad, h, color, mat)
    paving_ring(s, "Pool lip", 8.48, 1.10, 2.83, 56, (stone, stone, STONE))
    disc(s, "Water", 2.82, 7.91, 0.09, "4E9D99", "Glass", 0.16)
    disc(s, "Water", 6.68, 3.18, 0.13, glass, "Glass", 0.22)
    for j in range(24):
        a = tau * j / 24
        s.rod("Fluting", point(a, 1.48, 3.61), point(a, 1.48, 5.91), 0.14, BRONZE)

    def jet(angle, start, end, peak, width, steps, name):
        # Uniform horizontal speed and constant gravitational acceleration.
        r0, y0 = start
        r1, y1 = end
        prev = point(angle, r0, y0)
        for k in range(1, steps + 1):
            t = k / steps
            pt = point(
                angle, r0 + (r1 - r0) * t, y0 + (y1 - y0) * t + 4 * peak * t * (1 - t)
            )
            s.rod(
                name,
                prev,
                pt,
                width * (1.0 - 0.29 * t),
                "B1E3EA",
                "Glass",
                transparency=0.22,
            )
            prev = pt
        for _ in range(5):
            pt = point(
                angle,
                r1 + rng.uniform(-0.4, 0.4),
                y1 + rng.uniform(0.02, 0.48),
                rng.uniform(-0.34, 0.34),
            )
            ball(s, "Spray", pt, rng.uniform(0.072, 0.19), "D9F1E9", "Glass", 0.23)

    for j in range(10):
        a = tau * j / 10
        s.rod("Jet nozzle", point(a, 7.21, 2.81), point(a, 7.11, 3.18), 0.29, BRONZE)
        jet(a, (7.11, 3.16), (3.98, 2.86), 3.23, 0.148, 14, "Jet")
    for j in range(20):
        jet(tau * (j + 0.5) / 20, (3.17, 6.69), (4.26, 2.86), 0.82, 0.18, 6, "Cascade")
    for j in range(7):
        jet(tau * j / 7, (0.33, 7.33), (2.31, 6.74), 2.69, 0.15, 12, "Jet")


def planted_border(s, angle, start, end, side, rng):
    """Massed boxwood, clumps of ornamental grass and irregular flowering drifts."""
    span = end - start
    mid = (start + end) / 2
    yaw = -degrees(angle)

    def pos(u, y, t):
        return point(angle, u, y, t * side)

    def frame(name, u, y, t, length, height, width, color, material):
        s.box(
            name,
            *pos(u, y, t),
            length,
            height,
            width,
            color,
            material,
            rotation=(0, yaw, 0),
        )

    frame("Planting soil", mid, 1.14, 6.75, span, 0.42, 2.92, "4D3A2D", "Ground")
    for t in (5.29, 8.21):
        frame("Steel edging", mid, 1.19, t, span, 0.48, 0.12, "3C4341", "Metal")
    for u in (start, end):
        frame("Steel edging", u, 1.19, 6.75, 0.13, 0.48, 2.82, "3C4341", "Metal")
    count = max(5, round(span / 1.25))
    petals = rng.choice(
        (("F1D6B1", "F5EEE4"), ("B54469", "D484A7"), ("D0583C", "F0A85E"))
    )
    for i in range(count):
        u = start + (i + 0.5 + rng.uniform(-0.1, 0.1)) * span / count
        green = rng.choice(("485B28", "3A5426", "698340", "5B763D"))
        diameter = rng.uniform(1.35, 2.0)
        ball(s, "Evergreen", pos(u, 1.27 + diameter * 0.29, 7.14), diameter, green)
        ball(s, "Groundcover", pos(u, 1.53, 6.0), rng.uniform(0.80, 1.07), "708847")
        if i % 4 == 0:
            # Compact grass tussocks form a vertical contrast with the clipped shrubs.
            for k in range(7):
                a = tau * k / 7
                s.rod(
                    "Sedge",
                    pos(u, 1.43, 5.98),
                    pos(
                        u + 0.47 * sin(a), rng.uniform(2.17, 2.94), 5.98 + 0.4 * cos(a)
                    ),
                    0.075,
                    "9F9F55",
                    "Grass",
                )
        else:
            stalk = rng.uniform(2.12, 2.51)
            s.rod(
                "Flower stem",
                pos(u, 1.53, 6),
                pos(u, stalk, 6),
                0.085,
                "547237",
                "Grass",
            )
            for _ in range(4):
                pt = pos(
                    u + rng.uniform(-0.21, 0.21),
                    stalk + rng.uniform(-0.14, 0.14),
                    rng.uniform(5.84, 6.16),
                )
                ball(
                    s,
                    "Bloom",
                    pt,
                    rng.uniform(0.30, 0.44),
                    rng.choice(petals),
                    "Fabric",
                )


def groves(s, seed, half, radius, density, scale):
    # Place each grove independently. A best-candidate sampler avoids planted grids.
    for i in (-1, 1):
        for j in (-1, 1):
            rng = Random(f"grove-{seed}-{i}-{j}")
            plants = []
            for _ in range(density):
                candidates = []
                for _ in range(28):
                    x = rng.uniform(10.8, half - 4.25)
                    z = rng.uniform(10.8, half - 4.25)
                    if hypot(x, z) < radius + 6:
                        continue
                    clearance = min(
                        (hypot(x - u, z - v) for u, v in plants), default=half
                    )
                    candidates.append((clearance, x, z))
                if candidates:
                    _, x, z = max(candidates)
                else:
                    x = z = half - 4.25
                plants.append((x, z))
            for k, (x, z) in enumerate(plants):
                nearest = min(
                    (hypot(x - u, z - v) for n, (u, v) in enumerate(plants) if n != k),
                    default=half,
                )
                crown = max(
                    1.52, min(half - 0.4 - max(x, z), min(x, z) - 7.5, nearest * 0.71)
                )
                # Leave an open view from the southern entrance over lower understory.
                stature = 0.62 if i == 1 and j == 1 else 1.0
                tree(s, rng, i * x, j * z, GROUND, scale * 0.01 * stature, radius=crown)
                bed = Random(f"planting-{seed}-{i}-{j}-{k}")
                a = bed.random() * tau
                for _ in range(7):
                    a += bed.uniform(0.31, 0.63)
                    reach = bed.uniform(0.75, 1.62)
                    diameter = bed.uniform(1.2, 2.1)
                    ball(
                        s,
                        "Understory",
                        (
                            i * x + cos(a) * reach,
                            GROUND + 0.31 * diameter,
                            j * z + sin(a) * reach,
                        ),
                        diameter,
                        bed.choice(("50662F", "667E46", "35562C")),
                    )
                x0, z0 = i * x + cos(a) * 2.09, j * z + sin(a) * 2.09
                for n in range(9):
                    dr = 0.74 * cos(tau * n / 9)
                    dt = 0.74 * sin(tau * n / 9)
                    s.rod(
                        "Reed",
                        (x0, GROUND, z0),
                        (x0 + dr, GROUND + bed.uniform(1.1, 2.13), z0 + dt),
                        0.081,
                        "A49F53",
                        "Grass",
                    )


def build(s, p, *, seed, size, density, scale, fountain, lights):
    half = size * 0.5
    radius = min(21.5, max(14.4, half * 0.45))
    plaza(s, half, radius, p[0], Random(seed))
    for i in range(4):
        angle = (i + 0.5) * tau / 4
        bench(s, angle, radius, p[1])
        rng = Random(f"border-{i}-{seed}")
        for side in (-1, 1):
            seat_wall(s, half, i * tau / 4, side, p[0], lights)
            if lights and side < 0:
                x, _, z = point(angle + side * 0.36, radius - 2.3, 0)
                lamp(s, x, z, COURT)
            planted_border(s, i * tau / 4, radius + 1.0, half - 2.53, side, rng)
        # Low boxwood crescent protects the bench back and frames the path.
        for k in range(12):
            a = angle + (k - 5.5) * 0.079
            diameter = rng.uniform(1.64, 2.43)
            ball(
                s,
                "Hedge",
                point(a, radius + 1.16, GROUND + 0.32 * diameter),
                diameter,
                rng.choice(("3A552C", "48622C", "63783C")),
            )
        for k in range(10):
            a = angle + (k - 4.5) * 0.087
            ball(
                s,
                "Shrub",
                point(a, radius + 2.65, GROUND + 0.58),
                rng.uniform(1.8, 2.6),
                rng.choice(("698049", "86924D", "526634")),
            )
    groves(s, seed, half, radius, density, scale)
    if fountain:
        create_fountain(s, p, Random(f"water-{seed}"))
    else:
        paving_ring(s, "Medallion", 5.3, 0.42, 1.175, 40, ("918273",))
        disc(s, "Mosaic surround", 1.217, 3.92, 0.06, p[2])
        disc(s, "Mosaic center", 1.24, 3.49, 0.07, p[0], "Marble")


plugin = Plugin(
    "Pocket park",
    "tree",
    {
        "size": Control("Park size", 76, 54, 144),
        "density": Control("Trees per grove", 6, 1, 16),
        "scale": Control("Tree size (%)", 120, 70, 200),
        "fountain": Control("Fountain", True),
        "lights": Control("Path lights", True),
    },
    build,
)
