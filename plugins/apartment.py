"""Setback apartments with a brick stair wing and a glazed corner terrace."""

from math import ceil
from random import Random

from forge.core import Control, Plugin

from ._landscape import lamp, tree

FRAME = "282929"
TRIM = "494845"
MASONRY = "6D5447"
PAVING = "B7B3A9"
WARM = "FFE1AD"
STONE = "C9C2B4"
PLINTH = 1.96
ENTRY_HEIGHT = 11.5
STORY = 10.2
SLAB = 0.9


def _mix(a, b, f):
    return (
        bytes(
            round((1 - f) * u + f * v)
            for u, v in zip(bytes.fromhex(a), bytes.fromhex(b), strict=True)
        )
        .hex()
        .upper()
    )


def _face(s, y, base, side=False):
    """Place wall components in horizontal, vertical and outward coordinates."""
    sign = 1 if base > 0 else -1

    def put(name, x, v, z, w, h, d, color, material="Concrete", **kw):
        pos = base + sign * z
        if side:
            s.box(name, pos, y + v, x, d, h, w, color, material, **kw)
        else:
            s.box(name, x, y + v, pos, w, h, d, color, material, **kw)

    return put


def _opening(
    face, r, colors, windows, left, right, bottom, top, z=0, *, door=False, lobby=False
):
    """Layer a room, curtains and panes in a recessed window frame."""
    _, _, _, glass, light = colors
    lit = r.randrange(100) < windows or door
    w = right - left
    mid = (right + left) / 2
    h = top - bottom
    y = (bottom + top) / 2
    count = 2 if door else max(2, round(w / 4.4))
    pitch = w / count
    room = (
        r.choice(("CD9868", "DBB381", "BE9164"))
        if lit
        else r.choice(("30373A", "414647", "393936", "222D33"))
    )
    back = z - (4.08 if lobby else 0.93)
    face("Room", mid, y, back, w, h, 0.85, room)
    if lobby:
        face(
            "Curtain track",
            mid,
            top - 0.08,
            z - 0.37,
            w - 0.18,
            0.16,
            0.36,
            TRIM,
            "Metal",
        )
        face("Skirting", mid, bottom + 0.33, back + 0.47, w, 0.66, 0.13, TRIM, "Wood")
        for jamb in (-1, 1):
            face(
                "Lobby return",
                mid + jamb * (w / 2 - 0.12),
                y,
                z - 1.995,
                0.24,
                h,
                3.87,
                "80705B",
                "Wood",
            )
    if lit:
        face(
            "Cove light",
            mid,
            top - 0.38,
            back + 0.5,
            w - 0.22,
            0.13,
            0.22,
            light,
            "Neon",
        )
        face("Ceiling", mid, top - 0.77, back + 0.452, w - 0.22, 0.59, 0.1, WARM)
    if not door:
        # Vary the blinds independently from the selection of illuminated rooms.
        edge = r.choice((-1, 1))
        drape = r.uniform(0.09, 0.23) * w
        center = mid + edge * (w / 2 - drape / 2 - 0.08)
        fabric = r.choice(("C9C2AA", "7E7870", "A8A398", "9DA19E"))
        face("Curtain", center, y, z - 0.385, drape, h - 0.22, 0.24, fabric, "Fabric")
        for j in range(3):
            face(
                "Pleat",
                center + (j - 1) * drape * 0.31,
                y,
                z - 0.245,
                drape * 0.15,
                h - 0.25,
                0.12,
                _mix(fabric, "655F59", 0.26),
                "Fabric",
            )
        if r.random() < 0.66:
            drop = h * r.uniform(0.1, 0.53)
            blind_x = mid - edge * (w - pitch) / 2
            face(
                "Roller blind",
                blind_x,
                top - drop / 2,
                z - 0.26,
                pitch - 0.15,
                drop,
                0.19,
                _mix(fabric, "DFD4BD", 0.24),
                "Fabric",
            )
            face(
                "Blind weight",
                blind_x,
                top - drop,
                z - 0.19,
                pitch - 0.1,
                0.075,
                0.15,
                TRIM,
                "Metal",
            )
    tint = _mix(glass, "8E7963", 0.61) if lit else _mix(glass, "263338", 0.62)
    face(
        "Window",
        mid,
        y,
        z,
        w - 0.31,
        h - 0.32,
        0.14,
        tint,
        "Glass",
        transparency=0.72 if lit else 0.45,
    )
    for edge in (bottom + 0.1, top - 0.1):
        face("Sash", mid, edge, z + 0.015, w, 0.2, 0.34, FRAME, "Metal")
    for i in range(count + 1):
        x = (
            left + 0.095
            if i == 0
            else right - 0.095
            if i == count
            else left + i * pitch
        )
        face("Mullion", x, y, z + 0.035, 0.19, h - 0.4, 0.34, FRAME, "Metal")
    if h > 8:
        face("Transom", mid, top - 1.85, z + 0.12, w, 0.14, 0.18, FRAME, "Metal")
    if door:
        for side in (-1, 1):
            x = mid + side * 0.45
            face(
                "Door pull",
                x,
                bottom + 3.78,
                z + 0.47,
                0.12,
                3.15,
                0.12,
                "CBB58A",
                "Metal",
            )
            for v in (2.36, 5.2):
                face(
                    "Pull bracket",
                    x,
                    bottom + v,
                    z + 0.24,
                    0.1,
                    0.12,
                    0.42,
                    TRIM,
                    "Metal",
                )


def _punched(face, r, colors, windows, left, right, h, reach, color, material):
    """Full-depth wall returns around a punched opening and a projecting sill."""
    w = right - left
    mid = (left + right) / 2
    reveal = min(w * 0.19, 2.65)
    sill = 1.78
    head = h - 1.0
    z = (reach - 1.45) / 2
    depth = reach + 1.45
    face("Spandrel", mid, (sill - SLAB) / 2, z, w, sill + SLAB, depth, color, material)
    face("Lintel", mid, (head + h) / 2, z, w, h - head, depth, color, material)
    for side in (-1, 1):
        face(
            "Reveal",
            mid + side * (w - reveal) / 2,
            (head + sill) / 2,
            z,
            reveal,
            head - sill,
            depth,
            color,
            material,
        )
    _opening(
        face,
        r,
        colors,
        windows,
        left + reveal,
        right - reveal,
        sill,
        head,
        reach - 0.73,
    )
    face(
        "Drip sill",
        mid,
        sill - 0.04,
        reach - 0.13,
        w - 2 * reveal + 0.34,
        0.15,
        0.94,
        "99968F",
        "Metal",
    )


def _screen(face, left, right, h, reach, wood):
    w = right - left
    mid = (left + right) / 2
    face(
        "Shadow gap",
        mid,
        h / 2,
        (reach - 1.78) / 2,
        w,
        h,
        reach + 1.12,
        "40332C",
        "Wood",
    )
    count = max(5, round(w / 0.63))
    for i in range(count):
        shade = _mix(wood, "683F2C", 0.08 + 0.16 * (i * 7 % 11) / 11)
        face(
            "Cedar blade",
            left + w * (i + 0.5) / count,
            h / 2,
            reach - 0.105,
            0.29,
            h - 0.03,
            0.47,
            shade,
            "Wood",
        )


def _guard(face, left, right, reach):
    w = right - left
    mid = (left + right) / 2
    face("Base shoe", mid, 0.15, reach, w, 0.30, 0.26, TRIM, "Metal")
    face("Rail cap", mid, 3.28, reach, w, 0.19, 0.24, FRAME, "Metal")
    n = ceil(w / 5)
    for i in range(n):
        x = left + w * (i + 0.5) / n
        face(
            "Glass rail",
            x,
            1.72,
            reach,
            w / n - 0.095,
            3.02,
            0.1,
            "7F9293",
            "Glass",
            transparency=0.67,
        )
        if i:
            face(
                "Rail joint",
                x - w / n / 2,
                1.72,
                reach,
                0.095,
                3.02,
                0.175,
                TRIM,
                "Metal",
            )


def _bed(s, r, x, y, z, width, depth, height=1.25):
    """Raised trough with a stone rim, recessed base and irregular draping plants."""
    box = s.box
    box(
        "Planter foot", x, y + 0.12, z, width - 0.27, 0.26, depth - 0.27, FRAME, "Metal"
    )
    box(
        "Planter",
        x,
        y + height / 2 + 0.12,
        z,
        width,
        height - 0.24,
        depth,
        "ABA498",
        "Concrete",
    )
    box("Soil", x, y + height, z, width - 0.24, 0.11, depth - 0.24, "443930", "Ground")
    n = max(3, round(width / 0.82))
    for i in range(n):
        u = x + width * ((i + 0.5) / n - 0.5)
        d = r.uniform(0.78, 1.35)
        z0 = z + r.uniform(-0.29, 0.22)
        s.box(
            "Shrub",
            u,
            y + height + d * 0.24,
            z0,
            d,
            d,
            d,
            r.choice(("546840", "667645", "3F5637", "738354")),
            "LeafyGrass",
            shape="Ball",
        )
        if r.random() < 0.34:
            # The stem reaches over the stone lip before draping down its face.
            edge = z + depth * 0.5 + 0.16
            crown = y + height + 0.14
            tip = (u + 0.06, crown, edge)
            v = crown - r.uniform(0.54, 0.93)
            s.rod("Ivy", (u, crown, z0), tip, 0.21, "59653B", "LeafyGrass")
            s.rod("Ivy", tip, (u + 0.21, v, edge + 0.04), 0.19, "405734", "LeafyGrass")
            for j in range(3):
                d = 0.385 - 0.055 * j
                s.box(
                    "Ivy",
                    u + (-0.03 if j == 0 else 0.17),
                    crown + j * (v - crown) * 0.5,
                    edge + 0.04,
                    d,
                    d,
                    d,
                    "4C693B",
                    "LeafyGrass",
                    shape="Ball",
                )


def _olive(s, r, x, y, z):
    """A clipped multi-stem olive in a turned ceramic planter."""
    s.rod("Ceramic pot", (x, y, z), (x, y + 1.55, z), 1.73, "AD8266", "Concrete")
    s.rod("Ceramic rim", (x, y + 1.31, z), (x, y + 1.64, z), 1.91, "C69C7D", "Concrete")
    s.rod("Soil", (x, y + 1.64, z), (x, y + 1.7, z), 1.67, "362D24", "Ground")
    crotch = (x, y + 2.71, z)
    s.rod("Olive trunk", (x, y + 1.69, z), crotch, 0.23, "73604D", "Wood")
    for i, (dx, dz, dh) in enumerate(
        (
            (-0.88, 0.34, 3.94),
            (0.79, -0.45, 4.14),
            (0.58, 0.38, 4.5),
            (-0.46, -0.4, 4.76),
            (0.22, 0, 5.41),
        )
    ):
        tip = (x + dx, y + dh, z + dz)
        s.rod("Olive branch", crotch, tip, 0.115, "73604D", "Wood")
        diameter = r.uniform(1.13, 1.65)
        color = ("566943", "546A43", "687F51", "657742", "829457")[i]
        s.box(
            "Olive leaves",
            *tip,
            diameter,
            diameter,
            diameter,
            color,
            "LeafyGrass",
            shape="Ball",
        )
        s.box(
            "Olive leaves",
            x + dx * 1.4,
            y + dh + 0.33,
            z + dz * 1.3,
            0.83,
            0.83,
            0.83,
            color,
            "LeafyGrass",
            shape="Ball",
        )


def _table(s, x, y, z, height, diameter):
    for name, low, high, d, color, mat in (
        ("Table foot", 0, 0.12, diameter * 0.58, FRAME, "Metal"),
        ("Pedestal", 0.12, height - 0.14, 0.18, FRAME, "Metal"),
        ("Table top", height - 0.14, height, diameter, "D0C5B8", "Marble"),
    ):
        s.rod(name, (x, y + low, z), (x, y + high, z), d, color, mat)


def _bistro(s, x, y, z, wood):
    _table(s, x, y, z, 2.55, 2.82)
    for side in (-1, 1):
        u = x + side * 2.63
        for dz in (-0.78, 0.78):
            for dx in (-0.67, 0.67):
                s.rod(
                    "Chair leg",
                    (u + dx * 1.24, y, z + dz * 1.12),
                    (u + dx, y + 1.49, z + dz),
                    0.115,
                    FRAME,
                )
            s.rod(
                "Chair upright",
                (u + 0.68 * side, y + 1.48, z + dz),
                (u + side, y + 3.12, z + dz),
                0.12,
                FRAME,
            )
        s.box("Chair seat", u, y + 1.52, z, 1.77, 0.2, 1.9, wood, "Wood")
        s.box("Seat pad", u, y + 1.69, z, 1.73, 0.17, 1.86, "DECEBA", "Fabric")
        for j in range(3):
            s.box(
                "Chair slat",
                u + side * (0.81 + 0.05 * j),
                y + 2.4 + j * 0.33,
                z,
                0.15,
                0.27,
                2.02,
                wood,
                "Wood",
                rotation=(0, 0, -side * 11),
            )


def _patio(s, x, y, z, wood, *, double=False):
    """Low teak lounge, linen cushions and a stone side table."""
    box = s.box
    width = 6.03 if double else 3.43
    for dx in (-width * 0.39, width * 0.39):
        for dz in (-0.94, 0.94):
            box(
                "Lounge leg",
                x + dx,
                y + 0.41,
                z + dz,
                0.185,
                0.82,
                0.16,
                FRAME,
                "Metal",
            )
    box("Lounge frame", x, y + 0.89, z, width, 0.26, 2.49, wood, "Wood")
    box("Upholstery", x, y + 1.34, z, width - 0.05, 0.66, 2.4, "D3CABB", "Fabric")
    for dx in (-1.51, 1.51) if double else (0,):
        box(
            "Backrest",
            x + dx,
            y + 2.08,
            z - 0.89,
            3 if double else 3.37,
            1.44,
            0.49,
            "C6BEAF",
            "Fabric",
            rotation=(-9, 0, 0),
        )
        box(
            "Pillow",
            x + dx + 0.82,
            y + 2.13,
            z - 0.49,
            1.04,
            1.03,
            0.39,
            "986346" if dx >= 0 else "3F4A46",
            "Fabric",
            rotation=(-10, 0, -10),
        )
    for side in (-1, 1):
        box(
            "Armrest",
            x + side * (width * 0.5 + 0.04),
            y + 1.46,
            z,
            0.19,
            1.14,
            2.4,
            wood,
            "Wood",
        )
    _table(s, x + width * 0.5 + 1.26, y, z + 0.39, 1.69, 1.73)


def _site(s, r, a, b, greenery):
    box = s.box
    lot = 2 * a + 22
    box("Site", 0, 0.3, 4, lot, 0.6, b * 2 + 26, "706C64", "Concrete")
    box("Street", 0, 0.64, b + 14.25, lot, 0.08, 5.5, "424344", "Asphalt")
    box("Gutter", 0, 0.71, b + 11.88, lot, 0.06, 0.75, "807D76", "Concrete")
    box("Curb", 0, 0.8, b + 11.2, lot, 0.4, 0.6, STONE, "Concrete")
    box("Paving base", 0, 0.745, 0.95, lot, 0.29, 2 * b + 19.9, "595752", "Concrete")
    box("Pavement", 0, 0.945, -3.4, lot, 0.11, b * 2 + 11.2, PAVING, "Concrete")
    # Expansion joints between the precast panels of the public sidewalk.
    n = round(lot / 5.5)
    for row in range(3):
        shift = 0.5 if row == 1 else 0
        for i in range(n + (row == 1)):
            shade = r.choice(("B7B3A9", "C4BFB5", "C1BDB4", "B9B7AE"))
            x0 = max(0, i - shift) / n
            x1 = min(n, i - shift + 1) / n
            box(
                "Paver",
                lot * (0.5 * (x0 + x1) - 0.5),
                0.945,
                b + 3.65 + row * 2.9,
                lot * (x1 - x0) - 0.095,
                0.11,
                2.815,
                shade,
                "Concrete",
            )
    for side in (-1, 1):
        x = side * (a + 6.7)
        if greenery:
            box("Grass verge", x, 1.025, 0, 6.3, 0.13, 2 * b + 10, "637647", "Grass")
            for edge in (-1, 1):
                box(
                    "Garden edging",
                    x + edge * 3.23,
                    1.06,
                    0,
                    0.16,
                    0.24,
                    2 * b + 10.32,
                    "A9A79E",
                    "Concrete",
                )
                box(
                    "Garden edging",
                    x,
                    1.06,
                    edge * (b + 5.08),
                    6.3,
                    0.24,
                    0.16,
                    "A9A79E",
                    "Concrete",
                )
            tree(s, r, x, -b + 0.2, 1.09, 1.29, radius=5.7)
            tree(
                s,
                r,
                x + (2.08 if side == 1 else 0),
                b + (4 if side == -1 else -4),
                1.09,
                1.13 if side == 1 else 1.43,
                radius=4.44 if side == 1 else 5.95,
            )
            _bed(s, r, side * (a * 0.65 + 2.2), 1, b + 5.3, a * 0.58, 2.15, 1.7)
        lamp(s, side * (a + 4), b + 9.65, 1)
        x = side * (a + 5)
        box("Drain grate", x, 0.753, b + 11.88, 3.5, 0.065, 0.67, "262725", "Metal")
        for j in range(12):
            box(
                "Drain bar",
                x - 1.54 + 0.28 * j,
                0.79,
                b + 11.88,
                0.105,
                0.05,
                0.63,
                "777570",
                "Metal",
            )
        for j in range(2):
            x = side * (6.4 + j * 3.8)
            s.rod("Bollard", (x, 1, b + 9.8), (x, 3.34, b + 9.8), 0.38, FRAME)
            s.rod("Reflector", (x, 3.34, b + 9.8), (x, 3.49, b + 9.8), 0.36, "EAD9B8")
            s.rod("Bollard cap", (x, 3.49, b + 9.8), (x, 3.63, b + 9.8), 0.38, FRAME)
        box(
            "Road marking",
            side * lot * 0.33,
            0.7,
            b + 16,
            lot * 0.23,
            0.055,
            0.24,
            "D4CDB4",
        )
    box("Plinth", 0, 1.48, 0, 2 * a + 0.36, 0.96, 2 * b + 0.4, "857D70", "Concrete")
    for j in range(3):
        h = (3 - j) * 0.32
        box(
            "Entrance stair",
            0,
            1 + h / 2,
            b + 1.08 + j * 1.76,
            11.8 + j * 1.35,
            h,
            1.76,
            STONE,
            "Concrete",
        )
        box(
            "Nosing",
            0,
            1 + h - 0.035,
            b + 1.95 + j * 1.76,
            11.81 + j * 1.35,
            0.11,
            0.14,
            "CFCABE",
            "Concrete",
        )


def _interior(s, face, a, b, y, h, wood):
    """A narrow front-of-house bay with a lounge and concierge behind the glass."""
    for side in (-1, 1):
        center = side * (a + 7.7) / 2
        span = a - 7.85
        # Two spun-brass pendants, offset in height, above each furniture group.
        for j in range(2):
            x = center + side * ((j - 0.5) * 2.48 - 0.5)
            z = b - 2.34
            bottom = y + 6.6 + j * 0.72
            s.rod("Drop cord", (x, y + h, z), (x, bottom, z), 0.062, FRAME)
            s.rod("Brass shade", (x, bottom, z), (x, bottom - 0.54, z), 1.16, "876849")
            s.rod(
                "Diffuser",
                (x, bottom - 0.54, z),
                (x, bottom - 0.67, z),
                1.06,
                WARM,
                "Neon",
            )
        length = min(span * 0.56, 8)
        u = center - side * span * 0.13
        if side == 1:
            face("Desk", u, 1.52, -2.47, length, 3.04, 1.57, "694937", "Wood")
            face(
                "Marble counter",
                u,
                3.17,
                -2.47,
                length + 0.38,
                0.28,
                1.92,
                STONE,
                "Marble",
            )
            count = round(length / 0.43)
            for i in range(count):
                face(
                    "Oak fluting",
                    u + length * ((i + 0.5) / count - 0.5),
                    1.62,
                    -1.65,
                    0.18,
                    2.78,
                    0.19,
                    wood,
                    "Wood",
                )
            face("Monitor", u - 0.5, 4.04, -2.64, 1.89, 1.05, 0.15, FRAME, "Metal")
            face(
                "Monitor support",
                u - 0.5,
                3.45,
                -2.65,
                0.22,
                0.39,
                0.14,
                FRAME,
                "Metal",
            )
        else:
            face("Settee", u, 0.56, -2.62, length, 1.12, 2.14, "564233", "Wood")
            face("Cushion", u, 1.32, -2.62, length, 0.44, 2.21, "BFB3A1", "Fabric")
            face("Back", u, 2.11, -3.49, length, 1.31, 0.39, "A09384", "Fabric")
        x = side * (a - 2.15)
        z = b - 2.1
        s.rod("Vase", (x, y, z), (x, y + 1.9, z), 1.5, "584D42", "Concrete")
        for i in range(5):
            tip = (
                x + (i - 2) * 0.46,
                y + 4.5 - 0.58 * abs(i - 2),
                z + (0.25 if i % 2 else -0.26),
            )
            s.rod("Stem", (x, y + 1.85, z), tip, 0.095, "44502F", "Wood")
            s.box(
                "Leaves", *tip, 1.05, 1.05, 1.05, "456044", "LeafyGrass", shape="Ball"
            )
    # The inner doors of the vestibule sit beyond the pair of outer pulls.
    face("Vestibule", 0, 3.86, -3.56, 4.32, 7.71, 0.24, "3D3732", "Metal")
    for side in (-1, 1):
        face("Entry panel", side * 1.03, 3.97, -3.39, 1.93, 7.4, 0.17, "94724E", "Wood")
        face("Latch", side * 0.33, 3.65, -3.25, 0.11, 1.35, 0.14, "D3B07A", "Metal")


def _lobby(s, r, p, a, b, h, windows):
    y = PLINTH
    wall, wood, *_ = p
    face = _face(s, y, b)
    _opening(face, r, p, windows, -3.9, 3.9, 0, h, door=True, lobby=True)
    _interior(s, face, a, b, y, h, wood)
    for side in (-1, 1):
        l, rgt = (7.7, a - 0.15) if side > 0 else (-a + 0.15, -7.7)
        _opening(face, r, p, windows, l, rgt, 0, h, -0.4, lobby=True)
        face("Stone pier", side * 5.8, h / 2, -0.13, 3.8, h, 2.65, TRIM, "Slate")
        face("Sconce", side * 4.61, 6, 1.28, 0.23, 1.88, 0.19, FRAME, "Metal")
        face("Lamp", side * 4.61, 6, 1.385, 0.14, 1.58, 0.08, WARM, "Neon")
        for z in (-b, b):
            s.rod(
                "Pilotis",
                (side * (a - 0.55), y, z * 0.94),
                (side * (a - 0.55), y + h, z * 0.94),
                1.08,
                wall,
                "Concrete",
            )
        end = _face(s, y, side * a, True)
        _opening(end, r, p, windows, -0.19 * b, b - 0.5, 0, h, -0.46)
        _punched(end, r, p, windows, -b, -0.19 * b, h, 0.14, TRIM, "Slate")
        _punched(
            _face(s, y, -b),
            r,
            p,
            windows,
            *sorted((0, side * a)),
            h,
            0.23,
            TRIM,
            "Slate",
        )
    # Metal entry canopy and stainless suspension ties.
    face("Canopy", 0, 8.6, 3.21, 12.86, 0.32, 6.42, FRAME, "Metal")
    face("Soffit", 0, 8.36, 3.68, 12.4, 0.16, 5.1, wood, "WoodPlanks")
    for side in (-1, 1):
        s.rod(
            "Tie",
            (side * 5.6, y + h - 0.1, b + 1.1),
            (side * 5.6, y + 8.7, b + 5.65),
            0.1,
            "A7A29A",
        )
        face(
            "Canopy light",
            0,
            8.275,
            3.66 + side * 1.92,
            10.67,
            0.06,
            0.085,
            WARM,
            "Neon",
        )
    # A built-up bronze 42, seated directly against the right-hand masonry pier.
    for x, v, w, height in (
        (5.23, 5.82, 0.11, 0.76),
        (5.91, 5.55, 0.11, 1.3),
        (5.57, 5.46, 0.77, 0.11),
        (6.87, 6.15, 0.75, 0.11),
        (7.19, 5.84, 0.11, 0.67),
        (6.87, 5.55, 0.75, 0.11),
        (6.55, 5.25, 0.11, 0.67),
        (6.87, 4.95, 0.75, 0.11),
    ):
        face("House number", x, v, 1.24, w, height, 0.12, "E1C295", "Metal")
    # Fixed slats and pavement supports for a small public bench.
    x = -a * 0.65 - 1.25
    for j in range(6):
        face(
            "Bench slat",
            x,
            -0.96 + 1.51,
            7.15 + j * 0.27,
            6.34,
            0.22,
            0.215,
            wood,
            "Wood",
        )
    for side in (-1, 1):
        face(
            "Bench end",
            x + side * 2.39,
            -0.96 + 0.71,
            7.83,
            0.22,
            1.42,
            1.73,
            FRAME,
            "Metal",
        )


def _balcony(s, r, p, a, b, y, level, step, greenery):
    wall, wood, *_ = p
    face = _face(s, y, b)
    end = _face(s, y, a, True)
    start = 0.30 * a
    front = 5.2 + (level % 2) * 0.7
    side = 3.65 + (level % 2) * 0.55
    wrap = 0.14 * b
    # Continuous fascia around the laminated-glass corner. One recessed drip groove.
    face(
        "Corner slab",
        (start + a + side) / 2,
        -SLAB / 2,
        front / 2,
        a + side - start,
        SLAB,
        front,
        wall,
    )
    end("Return slab", (b + wrap) / 2, -SLAB / 2, side / 2, b - wrap, SLAB, side, wall)
    face(
        "Fascia trim",
        (start + a + side) / 2,
        -0.18,
        front,
        a + side - start - 0.09,
        0.085,
        0.06,
        STONE,
        "Metal",
    )
    end(
        "Fascia trim",
        (b + front + wrap) / 2,
        -0.18,
        side,
        b + front - wrap - 0.09,
        0.085,
        0.06,
        STONE,
        "Metal",
    )
    _guard(face, start, a + side - 0.21, front - 0.22)
    _guard(end, wrap, b + front - 0.22, side - 0.21)
    # Return guards and opaque dividers terminate against the adjacent wall.
    _guard(
        _face(s, y, start, True), b + (0.0 if not step else -4), b + front - 0.22, 0.08
    )
    _guard(_face(s, y, wrap), a + (0.0 if not step else -2.8), a + side - 0.21, 0.09)
    # Different homes keep different arrangements along the shared facade.
    layout = level % 4
    if greenery:
        if layout == 2:
            _olive(s, r, a + side - 1.96, y, b + front - 1.85)
        else:
            length = (a + side - start) * 0.55 if layout == 3 else 4.17
            _bed(
                s,
                r,
                a + side - 0.42 - length / 2,
                y,
                b + front - 1.42,
                length,
                1.84,
                1.33,
            )
            if layout == 3:
                _olive(s, r, start + 2.15, y, b + 2.32)
    if layout == 2:
        _bistro(s, start + 5.23, y, b + 2.47, wood)
    elif layout != 3:
        _patio(
            s,
            start + (3.69 if layout == 0 else 2.31),
            y,
            b + 2.15,
            wood,
            double=layout == 0,
        )
    if not step:
        # Small outer bedroom balcony with fine black pickets and deep troughs.
        left, right = -0.5 * a, 0.04 * a
        span = right - left
        m = (left + right) / 2
        face("Juliet balcony", m, -0.45, 1.46, span, 0.9, 2.92, wall)
        face("Juliet rail", m, 3.22, 2.74, span, 0.15, 0.16, FRAME, "Metal")
        n = ceil(span / 0.56)
        for i in range(n + 1):
            face(
                "Picket",
                left + 0.07 + (span - 0.14) * i / n,
                1.6,
                2.74,
                0.09,
                3.2,
                0.12,
                FRAME,
                "Metal",
            )
        for x in (left + 0.07, right - 0.07):
            face("Return rail", x, 3.22, 1.37, 0.14, 0.15, 2.74, FRAME, "Metal")
            for j in range(5):
                face("Picket", x, 1.6, 0.13 + j * 0.53, 0.09, 3.2, 0.12, FRAME, "Metal")
        if greenery and level % 3 != 2:
            _bed(s, r, m + 0.09 * span, y, b + 1.64, span * 0.64, 1.45, 1.68)
    else:
        _guard(face, -a + 0.18, start, -0.18)
        _guard(_face(s, y, -a, True), -b + 0.18, b - 0.18, -0.18)
        _guard(_face(s, y, -b), -a + 0.18, a - 0.18, -0.18)
        _guard(end, -b + 0.18, wrap, -0.18)
        if greenery:
            _bed(s, r, -a * 0.47, y, b - 1.44, a * 0.57, 1.87)
            _olive(s, r, -a + 2.01, y, b - 2.04)


def _roof(s, r, p, a, b, y, z, greenery):
    wall, wood, *_ = p
    box = s.box
    # A recessed rooftop service house, return-air grilles and fan units.
    for side in (-1, 1):
        _guard(_face(s, y + 0.5, z + side * (b - 0.18)), -a, a, 0)
        _guard(
            _face(s, y + 0.5, side * (a - 0.18), True), z - b + 0.18, z + b - 0.18, 0
        )
        box(
            "Roof coping",
            0,
            y + 0.25,
            z + side * (b - 0.18),
            2 * a,
            0.5,
            0.36,
            wall,
            "Concrete",
        )
        box(
            "Roof coping",
            side * (a - 0.18),
            y + 0.25,
            z,
            0.36,
            0.5,
            2 * b - 0.72,
            wall,
            "Concrete",
        )
    x = -a * 0.43
    back = z - b * 0.27
    box("Lift overrun", x, y + 2.29, back, 10.2, 4.58, 6.8, FRAME, "Metal")
    box("Roof capping", x, y + 4.7, back, 10.64, 0.3, 7.22, TRIM, "Metal")
    for k in range(11):
        box(
            "Vent louver",
            x,
            y + 0.4 + k * 0.37,
            back + 3.49,
            9.37,
            0.1,
            0.29,
            "706F69",
            "Metal",
        )
    for i in range(2):
        x = 2 + i * 4.7
        box("Condenser", x, y + 1.14, back, 4, 2.28, 4, "969997", "Metal")
        s.rod("Fan", (x, y + 2.28, back), (x, y + 2.38, back), 3.45, FRAME)
        for j in range(6):
            box(
                "Fan grill",
                x,
                y + 2.4,
                back,
                3.57,
                0.09,
                0.08,
                "818383",
                "Metal",
                rotation=(0, j * 30, 0),
            )
    z += b * 0.58
    x = a * 0.18
    box("Sun deck", x, y + 0.1, z, 16, 0.2, 6.75, wood, "WoodPlanks")
    for dx in (-7.55, 7.55):
        for dz in (-2.92, 2.92):
            box(
                "Pergola column",
                x + dx,
                y + 3.31,
                z + dz,
                0.21,
                6.22,
                0.21,
                FRAME,
                "Metal",
            )
    for dz in (-2.92, 2.92):
        box("Pergola beam", x, y + 6.5, z + dz, 15.82, 0.33, 0.29, FRAME, "Metal")
    for j in range(21):
        box(
            "Pergola", x - 7.86 + j * 0.786, y + 6.92, z, 0.25, 0.56, 6.91, wood, "Wood"
        )
    _patio(s, x - 0.72, y + 0.2, z, wood)
    if greenery:
        _bed(s, r, x - 4.79, y + 0.2, z + 1.61, 4.28, 1.8)


def build(s, p, *, seed, floors, width, depth, windows, balconies, greenery, rooftop):
    r = Random(seed)
    site = Random(f"site-{seed}")
    a, b = width / 2, depth / 2
    wall, wood, steel, _, _ = p
    brick = _mix(MASONRY, steel, 0.3)
    _site(s, site, a, b, greenery)
    slab_y = PLINTH
    for level in range(floors):
        s.floor_elevations += (slab_y,)
        upper = level > 0
        step = level == floors - 1 and floors >= 4
        h = (STORY if upper else ENTRY_HEIGHT) - SLAB
        left, right = (-a + 2.8, a - 2.8) if step else (-a, a)
        front, back = (b - 4, -b + 1.5) if step else (b, -b)
        z = (back + front) / 2
        w, d = right - left, front - back
        recess = 0 if upper else 3.49
        s.box(
            "Building core",
            0,
            slab_y + h / 2,
            z - recess / 2,
            w - 2.58,
            h,
            d - 2.58 - recess,
            FRAME,
            "Concrete",
        )
        if upper:
            s.box(
                "Post-tensioned slab",
                0,
                slab_y - SLAB / 2,
                0,
                width,
                SLAB,
                depth,
                wall,
                "Concrete",
            )
            f = _face(s, slab_y, front)
            x1, x2, x3 = -right * 0.5, right * 0.04, right * 0.3
            _punched(
                f, r, p, windows, left, x1, h, 0.28 if step else 2.16, brick, "Brick"
            )
            _opening(f, r, p, windows, x1, x2, 0, h)
            _screen(f, x2, x3, h, 0.28 if step else 1.63, wood)
            _opening(f, r, p, windows, x3, right, 0, h)
            end = _face(s, slab_y, right, True)
            split = front - 0.43 * d
            _opening(end, r, p, windows, split, front, 0, h)
            _screen(end, split - 0.16 * d, split, h, 0.58, wood)
            _punched(
                end, r, p, windows, back, split - 0.16 * d, h, 0.88, brick, "Brick"
            )
            far = _face(s, slab_y, left, True)
            _punched(far, r, p, windows, back, z, h, 0.47, wall, "Concrete")
            _punched(far, r, p, windows, z, front, h, 0.63, brick, "Brick")
            rear = _face(s, slab_y, back)
            _punched(
                rear, r, p, windows, left, -0.13 * right, h, 0.48, wall, "Concrete"
            )
            _screen(rear, -0.13 * right, 0.13 * right, h, 0.52, wood)
            _punched(
                rear, r, p, windows, 0.13 * right, right, h, 0.58, wall, "Concrete"
            )
            if balconies:
                _balcony(s, site, p, a, b, slab_y, level, step, greenery)
            if not step:
                for x0, x4 in ((x1, x2), (x3, right)):
                    f(
                        "Soffit light",
                        (x0 + x4) / 2,
                        h - 0.13,
                        0.15,
                        x4 - x0 - 0.38,
                        0.085,
                        0.16,
                        WARM,
                        "Neon",
                    )
                f(
                    "Brow",
                    0.65 * a,
                    h - 0.17,
                    0.51,
                    0.7 * a,
                    0.34,
                    1.02,
                    wood,
                    "WoodPlanks",
                )
        else:
            _lobby(s, r, p, a, b, h, windows)
        slab_y += h + SLAB
    # The roof follows the setback of the final occupied level.
    s.box(
        "Roof fascia",
        0,
        slab_y - SLAB / 2,
        z,
        w + 2.4,
        SLAB,
        d + 2.58,
        wall,
        "Concrete",
    )
    s.box(
        "Roof membrane",
        0,
        slab_y + 0.06,
        z,
        w + 0.2,
        0.12,
        d + 0.19,
        "817F79",
        "Concrete",
    )
    if rooftop:
        _roof(s, site, p, right, d / 2, slab_y + 0.12, z, greenery)


plugin = Plugin(
    "Apartment",
    "buildings",
    {
        "floors": Control("Floors", 5, 1, 16),
        "width": Control("Width", 48, 32, 84),
        "depth": Control("Depth", 32, 24, 64),
        "windows": Control("Lit windows (%)", 32, 0, 100),
        "balconies": Control("Balconies", True),
        "greenery": Control("Landscaping", True),
        "rooftop": Control("Rooftop details", True),
    },
    build,
)
