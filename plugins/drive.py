"""A South Beach streetscape with three independently detailed Art Deco facades."""

from math import cos, pi, sin
from random import Random

from forge.core import Control, Plugin

from . import _landscape
from ._lettering import text
from .city import blend, sedan

CREAM = "FFF6E6"
BRASS = "BC8C54"
TEAK = "98573C"
DARK = "22494E"
STEEL = "B8C9C3"
GRADE = 1.3
FRONT = -5
STEP = 11
BASE = GRADE + 14


def disc(s, name, x, y, z, d, h, color, material="Concrete"):
    s.box(
        name, x, y, z, h, d, d, color, material, shape="Cylinder", rotation=(0, 0, 90)
    )


def streamline(s, x, y, w, h, color, material="Concrete", overhang=0):
    """Full-width curved corners, with a fixed center line for every cornice."""
    radius = 7 + overhang
    depth = 43 + 2 * overhang
    front = FRONT + overhang
    side = w / 2 - 7
    s.box(
        "Wing",
        x,
        y,
        front - (depth + radius) / 2,
        w + 2 * overhang,
        h,
        depth - radius,
        color,
        material,
    )
    s.box(
        "Front band",
        x,
        y,
        front - radius / 2 - 0.05,
        2 * side,
        h - 0.02,
        radius + 0.1,
        color,
        material,
    )
    for sign in (-1, 1):
        disc(
            s,
            "Curved corner",
            x + sign * side,
            y,
            FRONT - 7,
            2 * radius,
            h - 0.04,
            color,
            material,
        )


def porthole(s, x, y, z, glass):
    for offset, diameter, color, mat in (
        (0.07, 3.4, CREAM, "Concrete"),
        (0.24, 2.86, BRASS, "Metal"),
        (0.41, 2.39, glass, "Glass"),
    ):
        s.box(
            "Porthole",
            x,
            y,
            z + offset,
            0.24,
            diameter,
            diameter,
            color,
            mat,
            shape="Cylinder",
            rotation=(0, 90, 0),
        )


def lobby(s, x, w, base, accent, glass, glow, mat):
    b = s.box
    b("Hotel lobby", x, GRADE + 7, FRONT - 22, w - 3, 14, 42, glass, "Glass")
    for sign in (-1, 1):
        for j in range(6):
            b(
                "Lobby screen",
                x + sign * (w / 2 - 1.42),
                GRADE + 7,
                FRONT - 4 - j * 7,
                0.4,
                14,
                0.58,
                accent,
                "Metal",
            )
        for j in range(3):
            tx = x + sign * (9 + (w / 2 - 11) * j / 2)
            disc(s, "Colonnade", tx, GRADE + 7, FRONT - 0.35, 1.9, 14, base)
            for dy in (0.48, 10.45, 11.03):
                disc(
                    s,
                    "Brass collar",
                    tx,
                    GRADE + dy,
                    FRONT - 0.35,
                    2.16,
                    0.24,
                    BRASS,
                    "Metal",
                )
        for j in range(7):
            u = x + sign * (9 + (w / 2 - 11) * j / 6)
            b(
                "Shop window bar",
                u,
                GRADE + 7,
                FRONT - 1,
                0.24,
                14,
                0.42,
                BRASS,
                "Metal",
            )
        b(
            "Lobby door",
            x + sign * 3.03,
            GRADE + 5.1,
            FRONT - 1,
            5.85,
            10.2,
            0.26,
            "889D95",
            "Glass",
        )
        b(
            "Handle",
            x + sign * 0.64,
            GRADE + 4.2,
            FRONT - 0.79,
            0.15,
            3.6,
            0.36,
            BRASS,
            "Metal",
        )
        b(
            "Entry pier",
            x + sign * 7.13,
            GRADE + 6,
            FRONT - 0.5,
            2.1,
            12,
            2,
            base,
            "Concrete",
        )
        for k in range(3):
            b(
                "Fluting",
                x + sign * 7.13 + (k - 1) * 0.45,
                GRADE + 5.5,
                FRONT + 0.59,
                0.16,
                10,
                0.22,
                CREAM,
                "Concrete",
            )
        s.rod(
            "Tie bar",
            (x + sign * 8, BASE, FRONT - 0.4),
            (x + sign * 8, GRADE + 12, FRONT + 8.7),
            0.16,
            BRASS,
        )
    b("Transom", x, GRADE + 10.41, FRONT - 1, w - 3, 0.56, 0.49, accent, "Metal")
    b("Door jamb", x, GRADE + 5.15, FRONT - 0.87, 0.31, 10.3, 0.32, BRASS, "Metal")
    for j, (h, l, color, m) in enumerate(
        (
            (0.33, 10, CREAM, "Concrete"),
            (0.3, 9.75, glow, mat),
            (0.62, 9.98, accent, "Metal"),
            (0.32, 10.5, CREAM, "Concrete"),
        )
    ):
        y = GRADE + (10.74, 11.055, 11.515, 11.985)[j]
        b("Marquee", x, y, FRONT + 3.8, 23, h, l, color, m)
        for sign in (-1, 1):
            disc(
                s,
                "Marquee edge",
                x + 11.5 * sign,
                y,
                FRONT + 3.8,
                l,
                h - 0.025,
                color,
                m,
            )
    for u in (-9, -6, -3, 0, 3, 6, 9):
        disc(s, "Downlight", x + u, GRADE + 10.55, FRONT + 7, 0.58, 0.14, "FFDB9A", mat)


def room(s, r, x, y, z, w, glass, frame, windows, light, mat):
    """A recessed window with side drapes, sill, transom and overhead sunscreen."""
    b = s.box
    lit = r.randrange(100) < windows
    pane = (
        blend(glass, light, r.uniform(0.48, 0.84))
        if lit
        else blend(glass, "185266", r.random() * 0.52)
    )
    b("Window reveal", x, y, z + 0.10, w + 0.63, 7.21, 0.29, DARK, "Metal")
    b("Window", x, y, z + 0.28, w, 6.65, 0.2, pane, "Glass")
    for sign in (-1, 1):
        b(
            "Drape",
            x + sign * w * 0.389,
            y,
            z + 0.42,
            w * 0.171,
            6.55,
            0.13,
            blend(pane, CREAM, 0.41),
            "Fabric",
        )
    b("Frame", x, y, z + 0.46, 0.21, 6.73, 0.24, frame, "Metal")
    b("Transom", x, y + 1.86, z + 0.46, w, 0.22, 0.23, frame, "Metal")
    b("Sill", x, y - 3.65, z + 0.46, w + 0.8, 0.32, 1.1, CREAM, "Concrete")
    if lit:
        b("Room light", x, y + 2.82, z + 0.435, w * 0.47, 0.22, 0.12, light, mat)


def crescent(s, r, x, w, floors, style, wall, accent, glass, glow, windows, light, mat):
    """Horizontal ribbon windows on the mint palace and round-ended nautical wing."""
    b = s.box
    lobby(s, x, w, wall, accent, glass, glow, mat)
    for i in range(floors - 1):
        y = BASE + i * STEP
        streamline(s, x, y + 2, w, 4, wall)
        streamline(s, x, y + 7.5, w, 7, glass, "Glass", -0.21)
        streamline(s, x, y + 10.63, w, 0.74, CREAM, "Concrete", 1.85)
        streamline(s, x, y + 10.15, w, 0.23, glow, mat, 1.64)
        streamline(s, x, y + 3.89, w, 0.44, CREAM, "Concrete", 0.55)
        if style == 0:
            streamline(s, x, y + 0.75, w, 0.34, accent, "Metal", 0.08)
        for sign in (-1, 1):
            for k in range(5):
                t = k * pi / 10
                b(
                    "Corner glazing bar",
                    x + sign * (w / 2 - 7 + 6.83 * sin(t)),
                    y + 7.19,
                    FRONT - 7 + 6.83 * cos(t),
                    0.24,
                    6.51,
                    0.27,
                    STEEL,
                    "Metal",
                    rotation=(0, sign * k * 18, 0),
                )
            for k in range(10):
                b(
                    "Side mullion",
                    x + sign * (w / 2 - 0.21),
                    y + 7.19,
                    FRONT - 7 - 3.92 * k,
                    0.42,
                    6.52,
                    0.29,
                    CREAM,
                    "Metal",
                )
        for j in range(-5, 6):
            u = x + j * (w - 14) / 10
            b("Glazing bar", u, y + 7.19, FRONT - 0.21, 0.31, 6.52, 0.4, CREAM, "Metal")
            if j < 5:
                c = (
                    blend(glass, light, r.uniform(0.38, 0.75))
                    if r.randrange(100) < windows
                    else blend(glass, DARK, r.random() * 0.56)
                )
                b(
                    "Glazing",
                    u + (w - 14) / 20,
                    y + 7.15,
                    FRONT - 0.1,
                    (w - 14) / 10 - 0.24,
                    6.04,
                    0.24,
                    c,
                    "Glass",
                )
        b("Transom", x, y + 8.62, FRONT - 0.04, w - 14, 0.19, 0.19, STEEL, "Metal")
        b("Rear", x, y + 7.46, FRONT - 42.66, w - 0.8, 7.11, 0.68, wall, "Concrete")
        for k in range(5):
            b(
                "Rear window",
                x + (k - 2) * 9,
                y + 7.24,
                FRONT - 43,
                5.9,
                5.41,
                0.19,
                glass,
                "Glass",
            )
    roof = BASE + (floors - 1) * STEP
    streamline(s, x, roof + 1.41, w, 2.82, wall)
    streamline(s, x, roof + 2.83, w, 0.38, CREAM, "Concrete", 0.69)
    b("Penthouse", x, roof + 5.25, FRONT - 23, w - 12, 5.1, 24, CREAM, "Concrete")
    b(
        "Penthouse glass",
        x,
        roof + 5.24,
        FRONT - 10.94,
        w - 15,
        4,
        0.23,
        glass,
        "Glass",
    )
    b("Sun deck", x, roof + 7.9, FRONT - 23, w - 9, 0.67, 27, wall, "Concrete")
    if style == 0:
        tower = x - 8
        b(
            "Mint stair tower",
            tower,
            (BASE + roof) / 2 + 5,
            FRONT + 0.3,
            11,
            roof - BASE + 10,
            4.13,
            wall,
            "Concrete",
        )
        for sign in (-1, 1):
            b(
                "Stepped fin",
                tower + sign * 5.42,
                (BASE + roof) / 2 + 3.6,
                FRONT + 1.22,
                2.14,
                roof - BASE + 7.2,
                3.81,
                CREAM,
                "Concrete",
            )
            b(
                "Neon fin",
                tower + sign * 5.42,
                (BASE + roof) / 2 + 3.6,
                FRONT + 3.18,
                0.28,
                roof - BASE + 7.2,
                0.23,
                glow,
                mat,
            )
        b(
            "Blade",
            tower,
            (BASE + roof) / 2 + 5.6,
            FRONT + 3,
            7.6,
            roof - BASE + 11.2,
            2.05,
            accent,
            "Metal",
        )

        text(
            s,
            "LUNA",
            tower,
            (BASE + roof) / 2 + 5.6,
            FRONT + 4.06,
            6.06,
            glow,
            vertical=True,
            material=mat,
            depth=0.27,
        )
    else:
        for sign in (-1, 1):
            b(
                "Bridge pier",
                x + sign * 10,
                (BASE + roof) / 2 + 1,
                FRONT + 1,
                5.12,
                roof - BASE + 2,
                2.7,
                wall,
                "Concrete",
            )
            for j in range(floors - 1):
                porthole(s, x + sign * 10, BASE + j * STEP + 6.5, FRONT + 2.36, glass)
        b("Crown", x, roof + 5, FRONT - 0.42, 24, 7.45, 2.65, accent, "Metal")

        text(s, "SOL", x, roof + 5, FRONT + 1.01, 5.06, glow, material=mat, depth=0.25)
        for sign in (-1, 1):
            for j in range(3):
                b(
                    "Winglet",
                    x + sign * (16.3 - j * 0.61),
                    roof + 4.26 + j * 0.96,
                    FRONT + 0.06,
                    9.7 - j * 1.2,
                    0.37,
                    1.2,
                    CREAM,
                    "Metal",
                )
        for k in range(3):
            s.rod(
                "Flagstaff",
                (x + 5 * k - 5, roof + 8, FRONT - 0.52),
                (x + 5 * k - 5, roof + (18 if k == 1 else 15), FRONT - 0.52),
                0.22,
                STEEL,
            )


def grand(s, r, floors, wall, trim, glass, glow, windows, light, mat):

    b = s.box
    w = 64
    lobby(s, 0, w, wall, trim, glass, glow, mat)
    roof = BASE + (floors - 1) * STEP
    b(
        "Coral pavilion",
        0,
        (BASE + roof) / 2,
        FRONT - 23,
        w,
        roof - BASE,
        46,
        wall,
        "Concrete",
    )
    for sign in (-1, 1):
        for x in (9.25, 20, 30.73):
            b(
                "Pilaster",
                sign * x,
                (BASE + roof) / 2 + 1,
                FRONT + 0.74,
                2.2,
                roof - BASE + 2,
                1.77,
                CREAM,
                "Concrete",
            )
        for j in range(floors - 1):
            y = BASE + j * STEP
            for x in (14.75, 25.25):
                room(
                    s,
                    r,
                    x * sign,
                    y + 5.6,
                    FRONT,
                    7.32,
                    glass,
                    trim,
                    windows,
                    light,
                    mat,
                )
            b(
                "Eyebrow",
                sign * 20,
                y + 9.64,
                FRONT + 0.98,
                24.5,
                0.54,
                2.65,
                CREAM,
                "Concrete",
            )
            b(
                "Coral trim",
                sign * 20,
                y + 9.61,
                FRONT + 2.31,
                24.39,
                0.23,
                0.12,
                glow,
                mat,
            )
            for k in range(5):
                b(
                    "Side window",
                    sign * 32,
                    y + 5.5,
                    FRONT - 5 - k * 9,
                    0.35,
                    6.56,
                    6.21,
                    glass,
                    "Glass",
                )
                b(
                    "Side transom",
                    sign * 32.26,
                    y + 7,
                    FRONT - 5 - k * 9,
                    0.19,
                    0.24,
                    6.25,
                    STEEL,
                    "Metal",
                )
                b(
                    "Rear window",
                    sign * (3 + k * 6),
                    y + 5.5,
                    FRONT - 46,
                    4.6,
                    6,
                    0.35,
                    glass,
                    "Glass",
                )
            b(
                "Side brow",
                sign * 32.38,
                y + 9.59,
                FRONT - 22,
                1.19,
                0.51,
                44.1,
                CREAM,
                "Concrete",
            )
    for k, (width, extra, c) in enumerate(
        ((64, 2, CREAM), (53, 4, wall), (39, 6.3, CREAM), (27, 9, wall))
    ):
        b(
            "Stepped parapet",
            0,
            roof + extra / 2,
            FRONT - 23 - k * 0.16,
            width,
            extra,
            46 - k * 0.45,
            c,
            "Concrete",
        )
        b(
            "Parapet cap",
            0,
            roof + extra + 0.23,
            FRONT - 23 - k * 0.16,
            width + 0.9,
            0.46,
            47 - k * 0.45,
            CREAM,
            "Concrete",
        )
    # Deep profiled tower, a vertical electric sign and a brass sunburst.
    for k, (width, extra, c) in enumerate(
        ((16.2, 12, CREAM), (11.9, 15, wall), (8.5, 18, trim))
    ):
        b(
            "Spine",
            0,
            (BASE + roof + extra) / 2,
            FRONT + 1.5 + k,
            width,
            roof + extra - BASE,
            3.8,
            c,
            "Concrete",
        )
        for sign in (-1, 1):
            b(
                "Electric spine",
                sign * (width / 2 - 0.34),
                (BASE + roof + extra) / 2,
                FRONT + 3.49 + k,
                0.3,
                roof + extra - BASE - 0.3,
                0.21,
                glow,
                mat,
            )
    text(
        s,
        "OASIS",
        0,
        (BASE + roof) / 2 + 4,
        FRONT + 5.54,
        6.22,
        "FFDA9B",
        vertical=True,
        material=mat,
        depth=0.34,
    )
    disc_y = roof + 9.32
    for k in range(-4, 5):
        t = k * pi / 9
        s.rod(
            "Ray",
            (0, disc_y, FRONT + 5.475),
            (3.4 * sin(t), disc_y + 3.4 * cos(t), FRONT + 5.475),
            0.21,
            glow,
            mat,
        )
    b(
        "Sun",
        0,
        disc_y,
        FRONT + 5.64,
        0.34,
        2.61,
        2.61,
        "FFC560",
        mat,
        shape="Cylinder",
        rotation=(0, 90, 0),
    )
    for x in (-8, 8):
        b("Sun-deck vent", x, roof + 10.71, FRONT - 19, 6.5, 2.95, 8, "C29C83", "Metal")
        disc(s, "Fan", x, roof + 12.25, FRONT - 19, 5.3, 0.22, DARK, "Metal")
        for u in range(-2, 3):
            b(
                "Grille",
                x + u,
                roof + 12.41,
                FRONT - 19,
                0.19,
                0.16,
                5 - u * u * 0.42,
                STEEL,
                "Metal",
            )


def terrace(s, x, z, color):
    b = s.box
    disc(s, "Bistro base", x, GRADE + 0.18, z, 2, 0.36, DARK, "Metal")
    disc(s, "Cafe table", x, GRADE + 2.7, z, 4, 0.35, CREAM)
    disc(s, "Flowerpot", x + 0.85, GRADE + 3.25, z, 0.63, 0.75, TEAK)
    b(
        "Flowers",
        x + 0.85,
        GRADE + 3.81,
        z,
        0.78,
        0.78,
        0.78,
        "FF5572",
        "LeafyGrass",
        shape="Ball",
    )
    s.rod("Parasol pole", (x, GRADE + 0.29, z), (x, GRADE + 10, z), 0.21, BRASS)
    for i in range(6):
        disc(
            s,
            "Parasol",
            x,
            GRADE + 8.1 + i * 0.32,
            z,
            10.6 - 1.7 * i,
            0.34,
            color if i % 3 else CREAM,
            "Fabric",
        )
    for side in (-1, 1):
        u = x + side * 3.4
        b("Seat", u, GRADE + 1.71, z, 1.92, 0.24, 1.93, TEAK, "Wood")
        b("Backrest", u + side * 0.92, GRADE + 2.71, z, 0.24, 2, 1.94, color, "Wood")
        for k in (-0.7, 0.7):
            for j in (-0.7, 0.7):
                b("Leg", u + k, GRADE + 0.82, z + j, 0.13, 1.64, 0.13, DARK, "Metal")


def promenade(s):
    """A low boardwalk edge with slatted teak benches, planters and path lights."""
    b = s.box
    for x in (-67, -24, 25, 67):
        for sign in (-1, 1):
            b(
                "Seat support",
                x + sign * 3.1,
                GRADE + 0.87,
                53,
                0.49,
                1.74,
                2.27,
                DARK,
                "Metal",
            )
            b(
                "Back support",
                x + sign * 3.1,
                GRADE + 2.31,
                54.01,
                0.39,
                3.23,
                0.25,
                DARK,
                "Metal",
            )
        for j in range(4):
            b("Slat", x, GRADE + 1.85, 52.16 + j * 0.52, 8.5, 0.28, 0.43, TEAK, "Wood")
            b("Back", x, GRADE + 2.29 + j * 0.49, 54.19, 8.5, 0.42, 0.27, TEAK, "Wood")
        disc(s, "Planter", x - 7, GRADE + 1.1, 53, 3.44, 2.2, "BF7452")
        disc(s, "Pot rim", x - 7, GRADE + 2.15, 53, 3.7, 0.38, CREAM)
        for j in range(5):
            a = j * 2 * pi / 5
            s.rod(
                "Agave",
                (x - 7, GRADE + 2.16, 53),
                (x - 7 + 1.63 * sin(a), GRADE + 3.75, 53 + 1.63 * cos(a)),
                0.69,
                "3E7250",
                "LeafyGrass",
            )
        disc(s, "Bollard", x + 7, GRADE + 1.61, 53, 0.91, 3.22, DARK, "Metal")
        disc(s, "Diffuser", x + 7, GRADE + 3.39, 53, 0.86, 0.42, "FFEAC0", "Neon")
        disc(s, "Cap", x + 7, GRADE + 3.68, 53, 1, 0.16, DARK, "Metal")


def build(s, p, *, seed, height, windows, palms, neon, traffic):
    s.floor_elevations = (GRADE,) + tuple(BASE + i * STEP for i in range(height - 1))
    wall, coral, trim, glass, light = p
    mat = "Neon" if neon else "Metal"
    b = s.box
    b("Boulevard", 0, 0.25, 0, 196, 0.5, 114, "46464A", "Asphalt")
    for pos, d in ((-20, 74), (53, 8)):
        b("Curb", 0, 0.86, pos, 196, 0.72, d, "CEBDAB", "Concrete")
        b("Terrazzo", 0, 1.25, pos, 195.94, 0.1, d - 0.25, "E1CFB7", "Pavement")
    for k in range(-9, 10):
        b("Joint", k * 10, 1.3, 7, 0.08, 0.07, 18, "978574", "Concrete")
        if abs(k) <= 8 and k % 2 == 0:
            b("Parking bay", k * 10, 0.54, 21, 0.22, 0.08, 7.61, "ECE5D6")
    for sign in (-1, 1):
        b("Centerline", 0, 0.54, 33 + 0.45 * sign, 160, 0.08, 0.28, "E4AD63")
        b("Edge line", 0, 0.54, 33 + 8.44 * sign, 159, 0.08, 0.25, "ECE5D6")
        for j in range(9):
            b("Crosswalk", sign * 87, 0.54, 19 + j * 3.48, 9, 0.08, 1.87, "EFE7D9")
        b("Stop bar", sign * 78, 0.54, 33 + 4.56 * sign, 1, 0.08, 7.19, "EFE7D9")
    crescent(
        s,
        Random(seed),
        -64,
        56,
        height - 1,
        0,
        blend("86D2C1", wall, 0.21),
        blend(trim, "13635F", 0.5),
        glass,
        "FFA4C8",
        windows,
        light,
        mat,
    )
    grand(
        s,
        Random(seed + 1),
        height,
        blend(coral, "FFD2BB", 0.48),
        blend("823A4F", trim, 0.22),
        glass,
        "FF7A9B",
        windows,
        light,
        mat,
    )
    crescent(
        s,
        Random(seed + 2),
        64,
        56,
        max(3, height - 2),
        1,
        blend("77C3DE", wall, 0.29),
        blend("14618E", trim, 0.53),
        glass,
        "FFDE9A",
        windows,
        light,
        mat,
    )
    promenade(s)
    for j, x in enumerate((-83, -45, -20, 20, 45, 83)):
        terrace(
            s, x, 5, ("D4567A", "228675", "CE6241", "239392", "F1A43E", "D6436D")[j]
        )
    if traffic:
        for x, z, col in (
            (-51, 21.1, "CB6E67"),
            (-10, 21.1, "F1E4D1"),
            (70, 21.1, "78908B"),
            (34, 38, "27B3BA"),
        ):
            sedan(s, x, z, col)
    if palms:
        r = Random(seed + 8)
        for x in (-91, -51, -35, -17, 17, 35, 47, 91):
            disc(s, "Tree grate", x, 1.35, 13.42, 5.8, 0.16, BRASS, "Metal")
            disc(s, "Tree well", x, 1.43, 13.42, 4.97, 0.16, "57412B", "Ground")
            _landscape.palm(
                s,
                r,
                x,
                13.42,
                1.51,
                size=r.uniform(0.92, 1.17),
                detail=True,
            )
    for x in (-81, -59, -25, 25, 57, 81):
        _landscape.lamp(s, x, 14.2, GRADE)


plugin = Plugin(
    "Ocean Drive",
    "sun",
    {
        "height": Control("Hotel floors", 5, 4, 7),
        "windows": Control("Lit windows (%)", 38, 0, 100),
        "palms": Control("Street palms", True),
        "neon": Control("Neon trim", True),
        "traffic": Control("Cars", True),
    },
    build,
    palette="South Beach",
)
