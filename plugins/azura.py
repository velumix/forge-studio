"""Hotel Azura, an original Streamline Moderne hotel for a tropical waterfront."""

from math import cos, degrees, pi, sin, tau
from random import Random

from forge.core import Control, Plugin

from ._landscape import palm
from ._lettering import text

FRONT = 18
REAR = -20
R = 8
SILL = 1.1
LEVEL = 14.6
STORY = 10.35
PEARL = "FFF6E3"
SEA = "65D4CB"
BRASS = "D8A261"
IRON = "283842"
CREAM = "FFE5AF"
PINK = "FF2778"
ICE = "28FAFA"


def disk(s, name, x, y, z, diameter, h, color, m="Concrete"):
    s.box(
        name,
        x,
        y,
        z,
        h,
        diameter,
        diameter,
        color,
        m,
        shape="Cylinder",
        rotation=(0, 0, 90),
    )


def circular_window(s, x, y, z, r):
    for tag, diam, mat, color, forward in [
        ("Porthole casting", 2 * r, "Metal", PEARL, 0.15),
        ("Brass trim", 1.76 * r, "Metal", BRASS, 0.31),
        ("Marine glass", 1.52 * r, "Glass", "204956", 0.46),
    ]:
        s.box(
            tag,
            x,
            y,
            z + forward,
            0.19,
            diam,
            diam,
            color,
            mat,
            shape="Cylinder",
            rotation=(0, 90, 0),
        )
    for j in range(8):
        a = j * tau / 8
        s.box(
            "Rivet",
            x + cos(a) * 0.94 * r,
            y + sin(a) * 0.94 * r,
            z + 0.26,
            0.116,
            0.116,
            0.116,
            BRASS,
            "Metal",
            shape="Ball",
        )


def sweeping_band(s, a, y, h, extra, color, name, mat="Concrete"):
    """Tangent straight runs and two cylindrical corners share a common radius."""
    span = a - R
    radius = R + extra
    join = FRONT - R
    s.box(name, 0, y, (join + REAR) / 2, (a + extra) * 2, h, join - REAR, color, mat)
    s.box(name, 0, y, join + radius / 2, 2 * span, h, radius, color, mat)
    for side in (-1, 1):
        disk(s, name, side * span, y, join, 2 * radius, h - 0.018, color, mat)


def ribbon(s, a, y, project, color, name, mat, h=0.15):
    """Narrow rails and glowing tubes follow the outline of the corner glass."""
    run = a - R
    d = FRONT - R
    rad = R + project
    s.box(name, 0, y, FRONT + project, run * 2, h, 0.13, color, mat)
    for sign in (-1, 1):
        s.box(
            name, sign * (a + project), y, (d + REAR) / 2, 0.13, h, d - REAR, color, mat
        )
        segments = 12
        step = pi / 2 / segments
        for j in range(segments):
            t = step * (j + 0.5)
            s.box(
                name,
                sign * (run + rad * sin(t)),
                y,
                d + rad * cos(t),
                rad * step + 0.04,
                h,
                0.13,
                color,
                mat,
                rotation=(0, sign * degrees(t), 0),
            )


def facade(s, a, p, y, r, windows, *, lobby=False):
    ivory, _coral, teal, glass, _ = p
    left = 11.6
    right = a - R
    wy = 7.18 if lobby else y + 5.68
    wh = 10.65 if lobby else 6.05
    # Recessed ribbons with curtains, casements and dark transoms in a continuous reveal.
    sweeping_band(s, a, wy, wh + 0.08, -0.93, IRON, "Window recess")

    def bay(x, z, angle, w, lit):
        sn, cs = sin(angle), cos(angle)

        def panel(name, u, v, o, width, height, depth, c, m="Metal", **kw):
            s.box(
                name,
                x + cs * u + sn * o,
                wy + v,
                z - sn * u + cs * o,
                width,
                height,
                depth,
                c,
                m,
                rotation=(0, degrees(angle), 0),
                **kw,
            )

        center_color = (
            r.choice(("F4AD71", "E8BB82", "D9855B", "FAB77C"))
            if lit
            else r.choice(("1A414F", "204055", "315364", "1D4651"))
        )
        panel("Room", 0, 0, -0.58, w + 0.03, wh, 0.24, center_color, "Concrete")
        if not lobby and w > 1.6:
            side = r.choice([-1, 1])
            panel(
                "Curtain",
                side * w * 0.35,
                0,
                -0.325,
                w * 0.22,
                wh - 0.1,
                0.13,
                r.choice(("BBAE99", "A9B5B7", "978E80")),
                "Fabric",
            )
            if r.random() < 0.37:
                drop = r.uniform(0.16, 0.56) * wh
                panel(
                    "Roller blind",
                    0,
                    (wh - drop) * 0.5,
                    -0.23,
                    w - 0.2,
                    drop,
                    0.1,
                    "E6D3BC",
                    "Fabric",
                )
        panel(
            "Window",
            0,
            0,
            -0.08,
            w - 0.06,
            wh,
            0.13,
            glass,
            "Glass",
            transparency=0.76 if lit else 0.43,
        )
        panel("Mullion", -w / 2, 0, 0.045, 0.19, wh + 0.12, 0.25, teal)
        panel("Vent", 0, wh / 2 - 1.24, 0.051, w, 0.134, 0.19, teal)
        if w > 4.2:
            panel("Stile", 0, 0, 0.045, 0.12, wh, 0.19, teal)
        if lobby:
            panel("Kickplate", 0, -wh * 0.5 + 0.52, 0.066, w, 1.04, 0.21, teal)
            panel("Brass rail", 0, -wh * 0.5 + 1.13, 0.088, w, 0.11, 0.24, BRASS)

    for side in (-1, 1):
        n = max(3, round((right - left) / 4.45))
        pitch = (right - left) / n
        for j in range(n):
            bay(
                side * (left + (j + 0.5) * pitch),
                FRONT,
                0,
                pitch,
                lobby or r.randrange(100) < windows,
            )
        step = pi / 16
        corner_lit = lobby or r.randrange(100) < windows
        for j in range(8):
            t = step * (j + 0.5)
            bay(
                side * (right + R * sin(t)),
                FRONT - R + R * cos(t),
                t * side,
                R * step + 0.05,
                corner_lit,
            )
        for j in range(6):
            bay(
                side * a,
                FRONT - R - (j + 0.5) * 5,
                side * pi / 2,
                5,
                lobby or r.randrange(100) < windows,
            )
        # Substantial piers divide the horizontal ribbons into suites.
        for z in (-19.6, -10, 0, 10):
            s.box(
                "Return pier",
                side * (a - 0.09),
                wy,
                z,
                0.72,
                wh,
                1.02,
                ivory,
                "Concrete",
            )
        for xx in (left + 0.2, right):
            s.box(
                "Pier", side * xx, wy, FRONT - 0.16, 0.87, wh, 0.91, ivory, "Concrete"
            )
        for j in range(4):
            x = side * (j + 0.5) * a / 4
            s.box(
                "Rear casement",
                x,
                wy,
                REAR - 0.11,
                a / 4 - 2,
                wh - 0.15,
                0.3,
                glass,
                "Glass",
            )
            s.box(
                "Rear frame", x, wy, REAR - 0.33, 0.23, wh - 0.12, 0.14, PEARL, "Metal"
            )
            s.box(
                "Rear shade",
                x,
                wy + wh / 2,
                REAR - 0.42,
                a / 4 - 0.65,
                0.3,
                1,
                ivory,
                "Concrete",
            )
    s.box("Rear wall", 0, wy, REAR + 0.21, 2 * a, wh, 0.44, ivory, "Concrete")


def floor(s, a, y, p, r, windows, glow, index):
    ivory, coral, teal, _, _ = p
    sweeping_band(
        s, a, y + 1.325, 2.66, 0, coral if index == 0 else ivory, "Stucco belt"
    )
    sweeping_band(s, a, y + 9.525, 1.66, 0, ivory, "Spandrel")
    facade(s, a, p, y, r, windows)
    sweeping_band(s, a, y + 2.54, 0.32, 0.45, PEARL, "Terrazzo sill")
    sweeping_band(s, a, y + 8.96, 0.55, 1.88, ivory, "Eyebrow")
    ribbon(
        s, a, y + 8.95, 1.91, ICE if index % 2 == 0 else PINK, "Neon reveal", glow, 0.17
    )
    for i in range(3):
        ribbon(
            s,
            a,
            y + 0.46 + i * 0.49,
            0.014,
            teal if index == 0 else coral,
            "Speed line",
            "SmoothPlastic",
            0.13,
        )
    # Oyster-coloured flutes and portholes on each side of the entrance.
    for sign in (-1, 1):
        s.box(
            "Gallery blade",
            sign * 9,
            y + STORY / 2,
            FRONT + 0.67,
            5.4,
            STORY,
            2.3,
            coral,
            "Concrete",
        )
        circular_window(s, sign * 9, y + 5.5, FRONT + 1.85, 1.61)
        for j in (-1, 1):
            s.box(
                "Fluted pilaster",
                sign * (9 + 2.24 * j),
                y + STORY / 2,
                FRONT + 1.92,
                0.39,
                STORY,
                0.58,
                ivory,
                "Concrete",
            )


def crown(s, a, p, top, glow):
    ivory, coral, teal, _, _ = p
    sweeping_band(s, a, top + 0.73, 1.48, 0.12, coral, "Crown")
    sweeping_band(s, a, top + 1.53, 0.3, 1.12, ivory, "Coping")
    ribbon(s, a, top + 1.51, 1.15, PINK, "Cornice light", glow, 0.15)
    # A building-height porcelain sign with a stepped sunburst crest.
    height = top + 10
    start = LEVEL - 0.4
    for i, (width, high, z, col) in enumerate(
        (
            (23.5, top + 2.4, 18.66, ivory),
            (18, top + 4.2, 19.2, coral),
            (14, top + 6.5, 19.67, ivory),
            (9.8, height, 20.08, teal),
        )
    ):
        s.box(
            "Stepped parapet",
            0,
            (high + start) / 2,
            z - 2.2,
            width,
            high - start,
            5.4,
            col,
            "Concrete",
        )
        s.box(
            "Crest",
            0,
            high + 0.14,
            z - 2.23,
            width + 0.33,
            0.29,
            5.74,
            PEARL,
            "Concrete",
        )
    for side in (-1, 1):
        for j in range(3):
            hi = height - 1.6 - j * 1.42
            x = side * (4.65 + j * 0.72)
            s.box(
                "Chrome fin",
                x,
                (hi + start) / 2,
                20.72,
                0.66,
                hi - start,
                1.36,
                ivory,
                "Concrete",
            )
            s.box(
                "Tube",
                x,
                (hi + start) / 2,
                21.43,
                0.16,
                hi - start - 0.54,
                0.12,
                ICE,
                glow,
            )
        for j in range(3):
            s.box(
                "Crown rib",
                side * 8,
                top + 2.26 + j * 0.49,
                20.23,
                2.03,
                0.18,
                0.26,
                coral,
                "Concrete",
            )
    s.box(
        "Enamel",
        0,
        (height + start) / 2,
        20.88,
        8.22,
        height - start - 0.5,
        0.62,
        "123541",
        "Metal",
    )
    for side in (-1, 1):
        s.box(
            "Gold fillet",
            side * 3.94,
            (height + start) / 2,
            21.25,
            0.12,
            height - start - 1,
            0.17,
            BRASS,
            "Metal",
        )
    cap = min(5.65, (height - start - 5.5) / 5.96)
    text(
        s,
        "AZURA",
        0,
        (height + start) / 2 - 0.9,
        21.41,
        cap,
        PINK,
        vertical=True,
        material=glow,
        depth=0.295,
    )
    for j in range(3):
        s.box(
            "Diadem",
            0,
            height - 1.25 - j * 0.58,
            21.36,
            1.94 + j * 0.91,
            0.17,
            0.22,
            ICE,
            glow,
        )
    for j in (-1, 0, 1):
        s.rod(
            "Chrome aerial",
            (j * 1.39, height + 0.23, 19.8),
            (j * 1.39, height + 4.7 - abs(j) * 2, 19.8),
            0.19,
            BRASS,
        )
    # Roof access, louvres and sun deck behind the cornice.
    s.box("Service house", 0, top + 4.4, -7, 22, 5.48, 14, ivory, "Concrete")
    s.box("Coping", 0, top + 7.3, -7, 23, 0.44, 15, coral, "Concrete")
    for j in range(8):
        s.box("Louver", 0, top + 2.5 + j * 0.5, 0.05, 17, 0.23, 0.33, teal, "Metal")
    for sign in (-1, 1):
        for j in range(3):
            x = sign * (a - 9)
            z = -12 + 8 * j
            s.box("Condenser", x, top + 2.8, z, 6.5, 2.3, 5.2, "85969A", "Metal")
            disk(s, "Cooling fan", x, top + 4, z, 4.1, 0.26, IRON, "Metal")
            for m in range(5):
                s.box(
                    "Vent",
                    x,
                    top + 4.16,
                    z,
                    4.13,
                    0.09,
                    0.15,
                    "AABABC",
                    "Metal",
                    rotation=(0, m * 36, 0),
                )


def lobby(s, p, glow):
    ivory, coral, teal, glass, _ = p
    for sign in (-1, 1):
        s.box(
            "Entrance pier",
            sign * 9,
            7.3,
            FRONT + 0.3,
            5.1,
            12.4,
            3.74,
            ivory,
            "Concrete",
        )
        for j in range(4):
            s.box(
                "Reed",
                sign * (7.84 + j * 0.76),
                7,
                20.25,
                0.35,
                11.5,
                0.47,
                coral,
                "Concrete",
            )
        disk(s, "Portico column", sign * 9, 6.35, 25.95, 1.38, 10.5, teal)
        for y in (1.36, 2, 10.78, 11.43):
            disk(s, "Collar", sign * 9, y, 25.95, 1.62, 0.24, BRASS, "Metal")
        s.box(
            "Door glass",
            sign * 3,
            6.18,
            18.3,
            5.87,
            10.16,
            0.22,
            glass,
            "Glass",
            transparency=0.64,
        )
        for x in (0, 5.94):
            s.box(
                "Door stile",
                sign * (x + 0.09),
                6.18,
                18.46,
                0.18,
                10.2,
                0.27,
                BRASS,
                "Metal",
            )
        s.rod(
            "Door pull", (sign * 0.72, 4.5, 18.86), (sign * 0.72, 7, 18.86), 0.2, BRASS
        )
        for y in (4.5, 7):
            s.rod(
                "Bracket", (sign * 0.72, y, 18.4), (sign * 0.72, y, 18.86), 0.12, BRASS
            )
        for y in (1.5, 9.35):
            s.box("Transom", sign * 3, y, 18.43, 6, 0.24, 0.27, teal, "Metal")
        s.box("Sconce", sign * 6.95, 6.9, 20.39, 0.4, 3.6, 0.45, CREAM, glow)
    s.box("Reception wall", 0, 6.25, 17.26, 13, 10.32, 0.31, "E7A05F", "Wood")
    s.box("Desk", 0, 2.84, 17.75, 8, 3.48, 0.53, teal, "Wood")
    s.box("Marble", 0, 4.7, 17.76, 8.6, 0.24, 0.71, PEARL, "Marble")
    # Curved entrance marquee.
    for y, h, dx, dz, c, mat in [
        (11.69, 0.42, 0, 0, PEARL, "Concrete"),
        (13.14, 2.61, 0, 0, teal, "Metal"),
        (14.63, 0.48, 0.39, 0.39, ivory, "Concrete"),
        (14.38, 0.18, 0.43, 0.43, PINK, glow),
        (11.99, 0.19, 0.22, 0.22, ICE, glow),
    ]:
        s.box("Marquee", 0, y, 22.5 + dz * 0.5, 21 + dx, h, 13 + dz, c, mat)
        for sign in (-1, 1):
            disk(
                s,
                "Marquee return",
                sign * 10.48,
                y,
                25.95,
                6.08 + dz * 2,
                h - 0.02,
                c,
                mat,
            )
    text(
        s,
        "HOTEL",
        0,
        13.16,
        29.21,
        1.95,
        "FFDEC2",
        material=glow,
        depth=0.166,
        spacing=0.57,
    )
    for side in (-1, 1):
        for j in range(3):
            s.box(
                "Winged badge",
                side * 8.16,
                12.66 + j * 0.5,
                29.14,
                2.35 + j * 0.46,
                0.145,
                0.16,
                coral,
                "Metal",
            )
        for j in range(4):
            disk(
                s,
                "Canopy light",
                side * (2 + j * 2.05),
                11.45,
                25,
                0.66,
                0.13,
                CREAM,
                glow,
            )
    s.box("Entrance runner", 0, 1.152, 24, 11.4, 0.105, 11.5, "1B6B71", "Fabric")
    for side in (-1, 1):
        s.box("Gold edging", side * 5.45, 1.22, 24, 0.17, 0.05, 11.5, BRASS, "Metal")


def cafe(s, x, z, c):
    # A scalloped canvas parasol over a bronze cafe table.
    disk(s, "Pedestal", x, 1.27, z, 2.32, 0.34, IRON, "Metal")
    s.rod("Umbrella mast", (x, 1.31, z), (x, 10.05, z), 0.19, BRASS)
    disk(s, "Bistro table", x, 3.92, z, 4.4, 0.32, PEARL, "Marble")
    for i in range(20):
        a = tau * i / 20
        m = PEARL if i % 4 < 2 else c
        for j in range(6):
            r = 0.35 + j * 0.7
            s.box(
                "Canvas",
                x + r * sin(a),
                9.66 - 0.415 * r,
                z + r * cos(a),
                r * 0.32 + 0.17,
                0.35,
                0.85,
                m,
                "Fabric",
                rotation=(0, degrees(a), 0),
            )
        s.box(
            "Scallop",
            x + 4.12 * sin(a),
            7.72,
            z + 4.12 * cos(a),
            1.39,
            0.82,
            0.15,
            m,
            "Fabric",
            rotation=(0, degrees(a), 0),
        )
    for sign in (-1, 1):
        cx = x + sign * 3.19
        disk(s, "Seat", cx, 2.9, z, 2.33, 0.35, c, "Fabric")
        for i in (-1, 1):
            for k in (-1, 1):
                s.rod(
                    "Chair leg",
                    (cx + i * 0.8, 1.1, z + k * 0.8),
                    (cx + i * 0.6, 2.8, z + k * 0.6),
                    0.13,
                    IRON,
                )
            s.rod(
                "Chair back",
                (cx + sign * 0.86, 2.83, z + 0.76 * i),
                (cx + sign * 1.03, 5.03, z + 0.76 * i),
                0.13,
                BRASS,
            )
        s.box("Backrest", cx + sign, 4.53, z, 0.24, 1.04, 1.79, c, "Wood")


def build(s, p, *, seed, floors, width, windows, palms, neon, terrace):
    s.floor_elevations = (SILL,) + tuple(LEVEL + i * STORY for i in range(floors - 1))
    a = width / 2
    r = Random(seed)
    ivory, coral, teal, _glass, _light = p
    glow = "Neon" if neon else "SmoothPlastic"
    # Fixed footprints, with a curb and a full two-lane boulevard.
    s.box("Site", 0, 0.25, 16, width + 24, 0.5, 84, "414553", "Asphalt")
    s.box("Promenade", 0, 0.76, 4, width + 24, 0.52, 60, "D9CDBA", "Pavement")
    s.box("Terrazzo", 0, 1.05, 2, width + 20, 0.10, 58, "E9D7C6", "Concrete")
    s.box("Curb", 0, 0.79, 34, width + 24, 0.56, 0.64, "CCC6B3", "Concrete")
    for x in range(-int(a + 8), int(a + 10), 14):
        s.box("Lane dash", x, 0.53, 36, 6, 0.06, 0.19, PEARL)
    for z in (45, 45.57):
        s.box("Center stripe", 0, 0.536, z, width + 24, 0.07, 0.18, "E7B056")
    for sign in (-1, 1):
        for j in range(4):
            s.box(
                "Terrazzo inlay",
                sign * (14 + j * 0.69),
                1.14,
                24.5,
                0.22,
                0.08,
                13,
                teal,
                "Marble",
            )
        s.box(
            "Linear planter",
            sign * (a - 9),
            1.98,
            30.2,
            13.8,
            1.76,
            2.2,
            ivory,
            "Concrete",
        )
        s.box("Trim", sign * (a - 9), 2.78, 30.2, 14.1, 0.19, 2.44, coral, "Metal")
        for i in range(16):
            d = r.uniform(1.1, 1.94)
            s.box(
                "Bromeliad",
                sign * (a - 15 + i * 0.81),
                3.06,
                30.2,
                d,
                d,
                d,
                r.choice(("588C51", "3F733A", "73924B")),
                "LeafyGrass",
                shape="Ball",
            )
        if palms:
            x = sign * (a + 3.2)
            disk(s, "Palm grate", x, 1.13, 26, 5.54, 0.21, IRON, "Metal")
            palm(
                s,
                Random(f"hero-{sign}-{seed}"),
                x,
                26,
                1.21,
                1.29 if sign == 1 else 1.04,
            )
            palm(s, Random(f"rear-{sign}-{seed}"), sign * (a + 6), -9, 1.1, 1.26)
        if terrace:
            cafe(s, sign * (a * 0.548), 24, coral)
    sweeping_band(s, a, 1.47, 0.74, 0, teal, "Base course")
    facade(s, a, p, 0, r, windows, lobby=True)
    sweeping_band(s, a, 13.52, 2.16, 0.12, ivory, "Lintel")
    sweeping_band(s, a, 12.8, 0.54, 2.14, ivory, "Arcade roof")
    ribbon(s, a, 12.78, 2.19, PINK, "Channel light", glow, 0.22)
    lobby(s, p, glow)
    for i in range(floors - 1):
        floor(s, a, LEVEL + STORY * i, p, r, windows, glow, i)
    crown(s, a, p, LEVEL + STORY * (floors - 1), glow)


plugin = Plugin(
    "Miami hotel",
    "buildings",
    {
        "floors": Control("Floors", 4, 3, 7),
        "width": Control("Width", 76, 62, 98),
        "windows": Control("Lit windows (%)", 43, 0, 100),
        "palms": Control("Coconut palms", True),
        "neon": Control("Neon signs", True),
        "terrace": Control("Sidewalk café", True),
    },
    build,
    palette="South Beach",
)
