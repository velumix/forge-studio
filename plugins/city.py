"""A mixed-use district on a two-lane street grid. Distances are in studs."""

from random import Random

from forge.core import Control, Plugin

from ._landscape import lamp, tree

PITCH = 104
ROAD = 26
GRADE = 1.3
PAVING = "B2B0A9"
IRON = "252B2D"
ALUMINUM = "9CA2A1"
PAINT = "E3DECE"
FLOOR = 11.4


def blend(a, b, f):
    return (
        bytes(
            round(v * (1 - f) + w * f)
            for v, w in zip(bytes.fromhex(a), bytes.fromhex(b), strict=True)
        )
        .hex()
        .upper()
    )


def street(s, x, z, along_z, detail):
    """Each span belongs to the grid, shared by the two adjacent lots."""

    def stripe(name, u, v, w, d, c=PAINT):
        if along_z:
            s.box(name, x - v, 0.535, z + u, d, 0.07, w, c)
        else:
            s.box(name, x + u, 0.535, z + v, w, 0.07, d, c)

    for sign in (-1, 1):
        stripe("Center line", 0, sign * 0.41, 53, 0.26, "D4AA58")
        stripe("Stop line", 27 * sign, sign * 6.35, 1, 11.1)
        for j in range(-3, 4):
            stripe("Crosswalk", 33 * sign, j * 3.48, 6.5, 1.64)
        if detail:
            stripe("Gutter", 0, sign * 12.55, 76, 0.9, "686964")
            stripe("Drain", -sign * 30, sign * 11.6, 3.7, 0.86, IRON)


def sedan(s, x, z, c):
    """Street-scale parked saloon. Raked windscreen, painted roof and wheel hubs."""

    def body(tag, dx, y, dz, w, h, d, col, material="Metal", **attrs):
        s.box(tag, x + dx, 0.5 + y, z + dz, w, h, d, col, material, **attrs)

    body("Rocker", 0, 1, 0, 14.8, 1.02, 5.55, IRON)
    body("Body", 0, 1.89, 0, 15.5, 1.74, 6, c)
    body("Cabin", -0.4, 3.52, 0, 7.4, 1.55, 5.72, "22333B", "Glass")
    body("Roof", -0.4, 4.38, 0, 7.55, 0.24, 5.8, c)
    body("Door pillars", -0.34, 3.55, 0, 0.35, 1.63, 5.87, IRON)
    for side in (-1, 1):
        body(
            "Windscreen",
            -0.4 + side * 4.28,
            3.54,
            0,
            2.38,
            0.27,
            5.72,
            "324951",
            "Glass",
            rotation=(0, 0, -side * 41),
        )
        body("Bumper", side * 7.74, 1.28, 0, 0.23, 0.34, 5.78, IRON)
        body("Headlamp", 7.75, 2.2, side * 2, 0.17, 0.48, 1.76, "F1E8D7")
        body("Tail light", -7.75, 2.2, side * 2, 0.16, 0.51, 1.75, "AD3930")
        for wheel in (-5.14, 5.04):
            body(
                "Tire",
                wheel,
                1.13,
                side * 2.79,
                0.75,
                2.26,
                2.26,
                "262724",
                "SmoothPlastic",
                shape="Cylinder",
                rotation=(0, 90, 0),
            )
            body(
                "Rim",
                wheel,
                1.13,
                side * 3.17,
                0.12,
                1.42,
                1.42,
                ALUMINUM,
                shape="Cylinder",
                rotation=(0, 90, 0),
            )


def streetscape(s, r, x, z, greenery, detail, index):
    box = s.box
    box("Curb", x, 0.86, z, 78, 0.72, 78, "898984", "Concrete")
    box("Sidewalk", x, 1.24, z, 76.5, 0.12, 76.5, PAVING, "Pavement")
    if detail:
        for k in (-30, -20, -10, 0, 10, 20, 30):
            box("Joint", x + k, 1.29, z, 0.085, 0.07, 76.5, "898A84", "Concrete")
            box("Joint", x, 1.29, z + k, 76.5, 0.07, 0.085, "898A84", "Concrete")
        for side in (-1, 1):
            box(
                "Tactile strip",
                x + side * 33,
                1.31,
                z + 37,
                6,
                0.08,
                2,
                "CA9F5D",
                "Concrete",
            )
    # Choose the vehicle before planting so the greenery switch only affects trees.
    car_x = x + r.uniform(-11, 11)
    paint = r.choice(("D6D6D0", "697B87", "3B4448", "AD5637", "F1E6D2"))
    if greenery:
        for sign in (1, -1) if detail == 2 else (1,):
            tx, tz = x + 17 * sign, z + 34.6 * sign
            box("Tree surround", tx, 1.4, tz, 7, 0.2, 6, "686B63", "Concrete")
            box("Tree pit", tx, 1.52, tz, 6.1, 0.15, 5.1, "564531", "Ground")
            tree(s, r, tx, tz, 1.595, 1.15, radius=4.65)
        if detail:
            box(
                "Planting bed", x + 34, 1.78, z + 7, 6.6, 0.96, 22, "887D70", "Concrete"
            )
            box(
                "Planting soil", x + 34, 2.27, z + 7, 5.56, 0.15, 21, "584533", "Ground"
            )
            for k in range(8):
                diameter = r.uniform(2.51, 3.23)
                box(
                    "Boxwood",
                    x + 34.84,
                    2.95,
                    z - 1.8 + k * 2.48,
                    diameter,
                    diameter,
                    diameter,
                    r.choice(("3F5936", "536C43", "557837")),
                    "LeafyGrass",
                    shape="Ball",
                )
            if detail == 2:
                tree(s, r, x + 32.9, z + 7, 2.34, 1.11, radius=4.27)
    lamp(s, x - 25, z + 35, GRADE)
    if detail:
        lamp(s, x + 35, z - 17, GRADE)
    # A signal at the approach to each intersection.
    sx, sz = x + 36, z + 35
    s.rod("Signal mast", (sx, GRADE, sz), (sx, 15, sz), 0.4, IRON)
    box("Traffic light", sx, 12.9, sz + 0.53, 1.46, 4.55, 1, IRON, "Metal")
    for k, c in enumerate(("327457", "976539", "963630")):
        on = k == (2 if index % 3 else 0)
        box(
            "Signal",
            sx,
            11.57 + 1.32 * k,
            sz + 1.05,
            0.21,
            0.89,
            0.89,
            ("7AECA6" if k == 0 else "FF6245") if on else blend(c, IRON, 0.68),
            "Neon" if on else "SmoothPlastic",
            shape="Cylinder",
            rotation=(0, 90, 0),
        )
    if detail and index % 3 != 1:
        sedan(s, car_x, z + 45, paint)


def lobby(s, x, z, w, d, trim, accent, detail):
    """Double-height storefront glazing set back behind the colonnade."""
    box = s.box
    top = GRADE + 14
    box("Retail glass", x, GRADE + 6.65, z, w - 2, 13.3, d - 2, "36454A", "Glass")
    box("Podium fascia", x, top - 0.38, z, w + 1.6, 0.76, d + 1.6, trim, "Concrete")
    box("Transom", x, GRADE + 9.6, z, w - 1.4, 0.4, d - 1.4, IRON, "Metal")
    for sign in (-1, 1):
        for k in range(-2, 3):
            box(
                "Pier",
                x + k * (w - 2) / 4,
                GRADE + 6.62,
                z + sign * (d / 2 - 0.7),
                1.45,
                13.24,
                1.9,
                trim,
                "Concrete",
            )
            if abs(k) < 2:
                box(
                    "Pier",
                    x + sign * (w / 2 - 0.7),
                    GRADE + 6.62,
                    z + k * (d - 2) / 4,
                    1.9,
                    13.24,
                    1.45,
                    trim,
                    "Concrete",
                )
        if detail:
            for k in (-1.5, -0.5, 0.5, 1.5):
                box(
                    "Shopfront frame",
                    x + k * (w - 2) / 4,
                    GRADE + 6.62,
                    z + sign * (d / 2 - 0.85),
                    0.31,
                    13.24,
                    0.35,
                    IRON,
                    "Metal",
                )
                box(
                    "Shopfront frame",
                    x + sign * (w / 2 - 0.85),
                    GRADE + 6.62,
                    z + k * (d - 2) / 4,
                    0.35,
                    13.24,
                    0.31,
                    IRON,
                    "Metal",
                )
            box(
                "Shop awning",
                x + sign * (w * 0.365),
                GRADE + 9.2,
                z + d / 2 + 0.52,
                w * 0.21,
                0.43,
                4.2,
                accent,
                "Metal",
            )
            box(
                "Shop lighting",
                x + sign * (w * 0.365),
                GRADE + 8.91,
                z + d / 2 + 1.8,
                w * 0.201,
                0.16,
                0.31,
                "FFD69C",
                "Neon",
            )
    front = z + d * 0.5
    box("Entrance", x, GRADE + 4.6, front, 11.3, 9.2, 2.2, IRON, "Metal")
    box("Entry doors", x, GRADE + 4.35, front + 1.1, 10.4, 8.7, 0.26, "607578", "Glass")
    box("Door frame", x, GRADE + 4.4, front + 1.25, 0.23, 8.8, 0.2, IRON, "Metal")
    box("Marquee", x, GRADE + 9.4, front + 2.5, 18, 0.74, 7, accent, "Metal")
    box(
        "Soffit lighting",
        x,
        GRADE + 8.96,
        front + 5.46,
        17,
        0.15,
        0.28,
        "FFE0AF",
        "Neon",
    )
    if detail:
        for side in (-7, 7):
            s.rod(
                "Stay",
                (x + side, top - 0.6, front + 0.6),
                (x + side, GRADE + 9.5, front + 5.7),
                0.13,
                IRON,
            )
    return top


def roof(s, x, y, z, w, d, trim, style, detail):
    """Membrane, edge flashing, lift overrun and rooftop plant."""
    box = s.box
    box("Roof slab", x, y + 0.35, z, w + 0.9, 0.7, d + 0.9, trim, "Concrete")
    y += 0.7
    box("Membrane", x, y + 0.1, z, w - 0.4, 0.2, d - 0.4, "666D70", "Concrete")
    for side in (-1, 1):
        box(
            "Parapet",
            x,
            y + 0.69,
            z + side * d * 0.5,
            w + 0.7,
            1.38,
            0.72,
            trim,
            "Concrete",
        )
        box(
            "Parapet",
            x + side * w * 0.5,
            y + 0.69,
            z,
            0.72,
            1.38,
            d - 0.72,
            trim,
            "Concrete",
        )
    y += 0.2
    if style == 3:
        # Inhabited terrace with a sheltered timber deck, stair head and shade canopy.
        box("Deck", x, y + 0.16, z, w - 2, 0.32, d - 2, "AD8263", "WoodPlanks")
        box(
            "Stair head",
            x - w * 0.22,
            y + 4.9,
            z - d * 0.19,
            11,
            9.16,
            14,
            trim,
            "Concrete",
        )
        box(
            "Roof access",
            x - w * 0.22,
            y + 4.52,
            z - d * 0.19 + 7,
            5.6,
            8.4,
            0.4,
            IRON,
            "Metal",
        )
        box(
            "Coping",
            x - w * 0.22,
            y + 9.63,
            z - d * 0.19,
            12,
            0.34,
            15,
            "746F69",
            "Metal",
        )
        for side in (-1, 1):
            for offset in (-1, 1):
                box(
                    "Pergola post",
                    x + w * 0.19 + 6 * side,
                    y + 4.84,
                    z + d * 0.12 + 9 * offset,
                    0.6,
                    9.04,
                    0.6,
                    "725345",
                    "Wood",
                )
            box(
                "Beam",
                x + w * 0.19 + 6 * side,
                y + 9.56,
                z + d * 0.12,
                0.76,
                0.68,
                21,
                "775B48",
                "Wood",
            )
        for k in range(-5, 6):
            box(
                "Sun shade",
                x + w * 0.19,
                y + 10.1,
                z + d * 0.12 + 2 * k,
                15,
                0.4,
                1.07,
                "B9875E",
                "Wood",
            )
        return
    if style == 1:
        # Clerestory and banks of rooftop solar modules.
        box(
            "Service room",
            x,
            y + 3.45,
            z - d * 0.22,
            w * 0.68,
            6.9,
            d * 0.29,
            "968D81",
            "Concrete",
        )
        box(
            "Clerestory",
            x,
            y + 7.76,
            z - d * 0.22,
            w * 0.65,
            1.8,
            d * 0.27,
            "445A61",
            "Glass",
        )
        box("Coping", x, y + 8.77, z - d * 0.22, w * 0.7, 0.32, d * 0.31, trim, "Metal")
        for row in (0, 1):
            pz = z + 3.7 + row * 8.2
            box("Array frame", x, y + 0.76, pz, w * 0.78, 1.52, 5.7, IRON, "Metal")
            for col in range(-2, 3):
                box(
                    "Solar collector",
                    x + col * w * 0.158,
                    y + 2.05,
                    pz,
                    w * 0.148,
                    0.26,
                    6.5,
                    "25384F",
                    "Glass",
                    rotation=(11, 0, 0),
                )
        return
    hx, hz = x - w * 0.15, z - d * 0.12
    box("Lift overrun", hx, y + 3.4, hz, w * 0.4, 6.8, d * 0.45, "787D7A", "Metal")
    box("Flashing", hx, y + 6.95, hz, w * 0.41, 0.33, d * 0.46, "B8B9B2", "Metal")
    if detail:
        for k in range(5):
            box(
                "Louvre",
                hx,
                y + 1.28 + k * 1.04,
                hz + d * 0.225,
                w * 0.36,
                0.44,
                0.35,
                "454D4E",
                "Metal",
            )
        box("Duct", x + 0.115 * w, y + 0.75, z - 1, w * 0.15, 1.5, 4, "9FA7A8", "Metal")
    for side in (-1, 1):
        tx, tz = x + w * 0.246, z + side * 5
        box("Cooling unit", tx, y + 1.38, tz, 7.4, 2.76, 8.6, "ADB1AB", "Metal")
        box(
            "Fan well",
            tx,
            y + 2.8,
            tz,
            0.24,
            5.8,
            5.8,
            "3E4545",
            "Metal",
            shape="Cylinder",
            rotation=(0, 0, 90),
        )
        if detail:
            for k in range(-2, 3):
                box(
                    "Fan guard",
                    tx + k,
                    y + 2.98,
                    tz,
                    0.17,
                    0.17,
                    5.25 - 0.35 * k * k,
                    "838D8E",
                    "Metal",
                )
    if style == 0:
        box("Crown", hx, y + 9.5, hz, w * 0.37, 5.1, d * 0.42, "516271", "Glass")
        box("Crown trim", hx, y + 12.2, hz, w * 0.4, 0.47, d * 0.47, ALUMINUM, "Metal")
        for delta, height in ((-2, 25), (2, 19)):
            s.rod(
                "Aerial",
                (hx + delta, y + 12, hz),
                (hx + delta, y + height, hz),
                0.49,
                IRON,
            )
            box(
                "Beacon",
                hx + delta,
                y + height,
                hz,
                0.7,
                0.7,
                0.7,
                "FF6253",
                "Neon",
                shape="Ball",
            )
    elif style == 2:
        # Rooftop water cistern on a small steel trestle.
        tx, tz = x - w * 0.17, z + d * 0.285
        for u in (-2.8, 2.8):
            for v in (-2.8, 2.8):
                box("Trestle", tx + u, y + 1.4, tz + v, 0.44, 2.8, 0.44, IRON, "Metal")
        for level, h, diameter, shade in (
            (7.6, 9.6, 9.5, "865B43"),
            (3.5, 0.35, 9.8, IRON),
            (9.9, 0.35, 9.8, IRON),
            (12.55, 0.3, 10, IRON),
        ):
            box(
                "Cistern",
                tx,
                y + level,
                tz,
                h,
                diameter,
                diameter,
                shade,
                "Wood" if h > 1 else "Metal",
                shape="Cylinder",
                rotation=(0, 0, 90),
            )


def tower(s, r, x, z, floors, style, windows, p, detail):
    wall, wood, steel, glaze, light = p
    # A district shares a palette, but not every building has the same finish.
    trim = blend(("C4CBC8", "D5CDBD", "935847", "DFDED7", "4C5459")[style], wall, 0.23)
    frame = blend(
        ("5E686A", "93775B", "553E39", "485257", "202729")[style], steel, 0.22
    )
    glass = blend(
        ("43606D", "4E5C5C", "354447", "527078", "3A505D")[style], glaze, 0.29
    )
    material = "Brick" if style == 2 else "Concrete"
    w, d = r.randrange(49, 56), r.randrange(45, 53)
    y = lobby(s, x, z, w, d, trim, blend(wood, frame, 0.6), detail)

    def facade(name, side, u, h, depth, width, height, thickness, color, mat):
        if side < 2:
            s.box(
                name,
                x + u,
                h,
                z + (d / 2 + depth) * (1 if side == 0 else -1),
                width,
                height,
                thickness,
                color,
                mat,
            )
        else:
            s.box(
                name,
                x + (w / 2 + depth) * (1 if side == 2 else -1),
                h,
                z + u,
                thickness,
                height,
                width,
                color,
                mat,
            )

    # Storeys are grouped into continuous vertical runs of mullions and piers.
    remaining = floors - 1
    setback = style in (0, 1, 3) and floors >= 5
    crown = max(1, remaining // 3) if setback else 0
    for upper, count in enumerate((remaining - crown, crown)):
        if not count:
            continue
        if upper:
            s.box("Setback", x, y + 0.16, z, w + 0.8, 0.32, d + 0.8, trim, "Concrete")
            # A recessed roof walk with a continuous parapet and coping.
            for sign in (-1, 1):
                s.box(
                    "Roof walk",
                    x,
                    y + 1.69,
                    z + sign * d / 2,
                    w + 0.62,
                    2.74,
                    0.58,
                    trim,
                    "Concrete",
                )
                s.box(
                    "Roof walk",
                    x + sign * w / 2,
                    y + 1.69,
                    z,
                    0.58,
                    2.74,
                    d - 0.58,
                    trim,
                    "Concrete",
                )
                if detail:
                    s.box(
                        "Coping",
                        x,
                        y + 3.15,
                        z + sign * d / 2,
                        w + 0.9,
                        0.18,
                        0.87,
                        frame,
                        "Metal",
                    )
                    s.box(
                        "Coping",
                        x + sign * w / 2,
                        y + 3.15,
                        z,
                        0.87,
                        0.18,
                        d - 0.87,
                        frame,
                        "Metal",
                    )
            x -= 2.4
            z -= 2.8
            w -= 10
            d -= 10
            y += 0.32
        span = count * FLOOR
        bays = (9, 6, 7, 5, 8)[style]
        pier = (0.56, 1.82, 2.9, 0.72, 0.69)[style]
        reveal = (0.71, 1.31, 1.11, 0.7, 1.43)[style]
        opening = (9.1, 8.2, 7.05, 8.4, 9.7)[style]

        for side in range(4):
            length = w if side < 2 else d
            bay = length / bays
            for k in range(bays + 1):
                u = k * bay - length / 2
                if k == 0 or k == bays:
                    if side < 2:
                        size = max(pier, reveal)
                        facade(
                            "Corner pier",
                            side,
                            u,
                            y + span / 2,
                            0,
                            size,
                            span,
                            size,
                            trim,
                            material,
                        )
                else:
                    masonry = style in (1, 2)
                    facade(
                        "Pilaster" if masonry else "Mullion",
                        side,
                        u,
                        y + span / 2,
                        reveal * 0.29,
                        pier,
                        span,
                        reveal,
                        trim if masonry else frame,
                        material if masonry else "Metal",
                    )
            if detail:
                for k in range(bays):
                    facade(
                        "Glazing bar",
                        side,
                        (k + 0.5) * bay - length / 2,
                        y + span / 2,
                        0.25,
                        0.23,
                        span,
                        0.55,
                        frame,
                        "Metal",
                    )
            if style == 0 and side in (0, 2):
                facade(
                    "Blade",
                    side,
                    -length * 0.32,
                    y + span * 0.5 + 1,
                    0.8,
                    1.81,
                    span + 2,
                    2.1,
                    trim,
                    "Metal",
                )
            if style == 4 and side in (0, 2):
                # Diagonal bracing on the two public elevations.
                run = length * 0.86
                for sign in (-1, 1):
                    facade(
                        "Frame",
                        side,
                        sign * run / 2,
                        y + span / 2,
                        0.67,
                        1.02,
                        span,
                        1.64,
                        frame,
                        "Metal",
                    )
                steps = max(1, round(count / 4))
                for k in range(steps):
                    for u, v in ((-run / 2, run / 2), (run / 2, -run / 2)):
                        start, end = y + span * k / steps, y + span * (k + 1) / steps
                        if side == 0:
                            endpoints = (
                                (x + u, start, z + d / 2 + 1.18),
                                (x + v, end, z + d / 2 + 1.18),
                            )
                        else:
                            endpoints = (
                                (x + w / 2 + 1.18, start, z + u),
                                (x + w / 2 + 1.18, end, z + v),
                            )
                        s.rod("Cross brace", *endpoints, 1.15, ALUMINUM)

        for _ in range(count):
            base = FLOOR - opening
            s.box(
                "Spandrel",
                x,
                y + base / 2,
                z,
                w,
                base,
                d,
                trim if style in (1, 2, 3) else frame,
                material,
            )
            mid = y + base + opening / 2
            s.box(
                "Window",
                x,
                mid,
                z,
                w,
                opening,
                d,
                blend(glass, "A9B6BD", r.uniform(0, 0.11)),
                "Glass",
            )
            if detail or style in (2, 3):
                s.box(
                    "Sill",
                    x,
                    y + base,
                    z,
                    w + 1.24,
                    0.36,
                    d + 1.24,
                    trim if style != 2 else "B29C83",
                    "Concrete",
                )
            if detail and style == 3:
                s.box(
                    "Balcony",
                    x,
                    y + 0.53,
                    z + d / 2 + 1.8,
                    w - 1.4,
                    1,
                    4,
                    trim,
                    "Concrete",
                )
                s.box(
                    "Balustrade",
                    x,
                    y + 2.64,
                    z + d / 2 + 3.54,
                    w - 2.1,
                    3.24,
                    0.21,
                    "748D92",
                    "Glass",
                    transparency=0.4,
                )
                s.box(
                    "Handrail",
                    x,
                    y + 4.32,
                    z + d / 2 + 3.54,
                    w - 1.8,
                    0.2,
                    0.28,
                    frame,
                    "Metal",
                )
                for sign in (-1, 1):
                    s.box(
                        "Return",
                        x + sign * (w / 2 - 1),
                        y + 2.635,
                        z + d / 2 + 1.77,
                        0.18,
                        3.23,
                        3.54,
                        "748D92",
                        "Glass",
                        transparency=0.4,
                    )
            for side in range(4):
                length = w if side < 2 else d
                bay = length / bays
                # Windows on a single office lease light as one continuous run.
                # The full-height structural grid splits them into individual bays.
                amount = round(bays * windows / 100 + r.uniform(-0.49, 0.49))
                first = int(r.random() * (bays - amount + 1))
                tint = blend(glass, blend(light, "F1BE89", 0.43), r.uniform(0.38, 0.84))
                blind = r.randrange(bays)
                if amount:
                    u = (first + amount * 0.5) * bay - length * 0.5
                    facade(
                        "Office light",
                        side,
                        u,
                        mid,
                        0.085,
                        amount * bay - pier * 0.68,
                        opening - 0.65,
                        0.2,
                        tint,
                        "Glass",
                    )
                    if detail == 2:
                        facade(
                            "Ceiling light",
                            side,
                            u,
                            mid + opening * 0.37,
                            0.188,
                            amount * bay - pier * 0.86,
                            0.16,
                            0.07,
                            blend(light, "FFC489", 0.51),
                            "Neon",
                        )
                if detail and side in (0, 2):
                    shade = blend(glass, "C9B99A", r.uniform(0.22, 0.58))
                    facade(
                        "Roller shade",
                        side,
                        (blind + 0.5) * bay - length / 2,
                        mid + opening * 0.265,
                        0.16,
                        bay - pier * 0.91,
                        opening * 0.41,
                        0.34,
                        shade,
                        "Fabric",
                    )
            y += FLOOR
    roof(s, x, y, z, w, d, trim, style, detail)


def build(s, p, *, seed, rows, columns, height, windows, greenery):
    s.floor_elevations = (GRADE,) + tuple(
        GRADE + 14 + i * FLOOR for i in range(height - 1)
    )
    count = rows * columns
    # Tier by footprint only. Changing floors or occupancy never removes
    # streetscape elements. A full 5x5 has a budget of 400 parts per lot.
    detail = 2 if count <= 12 else 1 if count <= 16 else 0
    s.box(
        "Asphalt",
        0,
        0.25,
        0,
        columns * PITCH + ROAD,
        0.5,
        rows * PITCH + ROAD,
        "464A4C",
        "Asphalt",
    )
    for i in range(columns + 1):
        for j in range(rows + 1):
            x, z = (i - columns / 2) * PITCH, (j - rows / 2) * PITCH
            if i < columns:
                street(s, x + PITCH / 2, z, False, detail)
            if j < rows:
                street(s, x, z + PITCH / 2, True, detail)
            if i == columns or j == rows:
                continue
            x += PITCH / 2
            z += PITCH / 2
            r = Random(f"tower:{seed}:{i}:{j}")
            index = i * rows + j
            style = (i * 2 - j + seed + 2) % 5
            if (i, j) == ((columns - 1) // 2, (rows - 1) // 2):
                style, floors = 0, height
            else:
                # Lower the near skyline so the interior blocks stay visible.
                density = (0.87, 0.68, 0.48, 0.58, 0.84)[style] + r.uniform(-0.12, 0.12)
                near = (i + j + 1) / (columns + rows)
                floors = max(
                    3, min(height, round(height * (density + 0.42 * (0.5 - near))))
                )
            tower(s, r, x, z, floors, style, windows, p, detail)
            streetscape(
                s, Random(f"street:{seed}:{i}:{j}"), x, z, greenery, detail, index
            )


plugin = Plugin(
    "City block",
    "squares-four",
    {
        "rows": Control("Rows", 3, 1, 5),
        "columns": Control("Columns", 3, 1, 5),
        "height": Control("Max floors", 10, 3, 18),
        "windows": Control("Lit windows (%)", 25, 0, 100),
        "greenery": Control("Street trees", True),
    },
    build,
)
