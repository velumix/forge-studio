"""Upright coin-op cabinets. Side elevations are in local (height, depth) studs."""

from functools import lru_cache
from math import asin, atan2, cos, degrees, hypot, sin, tau

from ..bevel import Bevel
from ..solids import prism, sweep
from .controls import coin_door, upright_controls

_TRIM = ("BB6449", "5DA89F", "CC914B", "759BB3", "B36B8C")
_VINYL = ("3C2531", "19343B", "252E40", "212E48", "35243F")


def _rotation(k, c, s):
    # Compose cabinet yaw with local rake in the IR's Rx Ry Rz order.
    return (
        degrees(atan2(s, k.c * c)),
        degrees(asin(k.s * c)),
        degrees(atan2(-k.s * s, k.c)),
    )


class _Panel:
    """Fit panels to a profile segment. Depth is measured out from the face."""

    def __init__(self, k, start, end):
        y, z = start
        dy, dz = end[0] - y, end[1] - z
        self.k = k.at(0, y + dy / 2, z + dz / 2)
        self.height = hypot(dy, dz)
        self.c, self.s = dy / self.height, dz / self.height
        self.rotation = _rotation(k, self.c, self.s)

    def seat(self, part, offset):
        """Turn a Y-up control normal to the slanted deck, retaining its roll."""
        x, h, z = part.position
        pitch, yaw, roll = _rotation(self.k, -self.s, self.c)
        part.rotation = (pitch, yaw, roll + part.rotation[2])
        h += offset
        part.position = self.k.point(
            x, -self.c * z - self.s * h, -self.s * z + self.c * h
        )

    def face(
        self,
        name,
        v,
        depth,
        width,
        height,
        thickness,
        tint,
        material="Plastic",
        **options,
    ):
        n = depth + thickness / 2
        part = self.k.box(
            name,
            0,
            self.c * v - self.s * n,
            self.s * v + self.c * n,
            width,
            height,
            thickness,
            tint,
            material,
            **options,
        )
        part.rotation = self.rotation
        return part


def _side(k, item):
    # Stand the XZ extrusion on its edge. Its original Y axis now spans the case.
    u, x, z = item.position
    item.position = k.point(x, -u, z)
    item.rotation = (0, k.yaw, -90)
    k.node.add(item)


def _sheet(k, name, profile, x, width, tint):
    _side(
        k,
        prism(
            name,
            [(-y, z) for y, z in profile],
            x - width / 2,
            width,
            tint,
            "Plastic",
            role=k.role,
            instance_key=name,
        ),
    )


def _molding(k, line, x, tint):
    # D-section vinyl T-molding runs continuously from the toe to the roof.
    section = (
        (0, -0.06),
        (0.024, -0.06),
        (0.043, 0),
        (0.024, 0.06),
        (0, 0.06),
    )
    _side(
        k,
        sweep(
            "T-molding",
            section,
            [(-y, x, z) for y, z in line],
            tint,
            "Plastic",
            role=k.role,
            instance_key="T-molding",
        ),
    )


@lru_cache(maxsize=1)
def _tube():
    """Closed barrel-distorted phosphor surface with a flush perimeter seal."""
    perimeter = []
    for i in range(32):
        # Concentrate samples at the corners so the tube can round off
        # without clipping the score line across the top of the display.
        u = (i % 8 - 4) / 4
        a = tau * (i // 8 + 0.5 + u * (0.22 + 0.28 * abs(u))) / 4
        x, y = cos(a), sin(a)
        r = 0.5 / (abs(x) ** 6 + abs(y) ** 6) ** (1 / 6)
        perimeter.append((x * r, y * r))

    def ring(radius, z):
        return [(x * radius, y * radius, z) for x, y in perimeter]

    back = ring(1, -0.5)
    edge = ring(1, -0.32)
    lens = ring(0.57, 0.26)
    vertices = []
    for i in range(len(back)):
        j = (i + 1) % len(back)
        vertices.extend(((0, 0, -0.5), back[j], back[i], (0, 0, 0.5), lens[i], lens[j]))
        for a, b in ((back, edge), (edge, lens)):
            vertices.extend((a[i], a[j], b[j], a[i], b[j], b[i]))
    return tuple(vertices)


def _monitor(k, start, end, variant):
    screen = _Panel(k, start, end)
    screen.face(
        "Screen bezel",
        0.022,
        0,
        2.59,
        1.96,
        0.11,
        "383F45",
        bevel=Bevel(0.22, "z", rim=0.042, segments=2),
    )
    screen.face(
        "Tube gasket",
        0.022,
        0.11,
        2.40,
        1.82,
        0.041,
        "0A0C13",
        bevel=Bevel(0.32, "z", segments=2),
    )
    glass = screen.face(
        "Arcade glass",
        0.022,
        0.151,
        2.30,
        1.725,
        0.116,
        "FFFFFF",
        material_id="print_atlas",
    )
    glass.triangles = _tube()
    glass.print_cell = 18 + variant


def _header(k, throat, brow, lip, variant):
    grille = _Panel(k, throat, brow)
    grille.face("Speaker grille", 0.08, 0, 2.31, 0.51, 0.018, "090D13")
    for i in range(6):
        grille.face(
            "Speaker slat",
            0.08 + (i - 2.5) * 0.082,
            0.018,
            2.30,
            0.046,
            0.033,
            "47505B",
            "Metal",
        )
    header = _Panel(k, brow, lip)
    title = header.face(
        "Game title", 0, 0, 2.64, 0.66, 0.036, "FFFFFF", material_id="print_atlas"
    )
    title.print_cell = 31 + variant
    for sign in (-1, 1):
        header.face(
            "Marquee channel", sign * 0.359, 0, 2.70, 0.058, 0.066, "929699", "Metal"
        )


def upright(k, variant):
    """Two cabinet profiles share a display, control hardware and coin service."""
    deep = variant in (0, 2, 4)
    heel = (3.39, 0.35)
    throat = (5.44, -0.29 if deep else -0.05)
    brow = (5.75, 1.06) if deep else (5.91, 0.94)
    lip = (brow[0] + 0.78, brow[1] + (0.115 if deep else 0.18))
    roof = (lip[0] + 0.10, lip[1] - 0.10)
    rear = (roof[0], -1.23 if deep else -0.96)
    back = (6.10, -1.50)
    shell = [
        (2.55, 0.83),
        (2.94, 1.51),
        (3.20, 1.51),
        heel,
        throat,
        brow,
        lip,
        roof,
        rear,
        back,
        (2.55, -1.50),
    ]

    k.box(
        "Cabinet base",
        0,
        1.275,
        -0.335,
        2.70,
        2.55,
        2.33,
        "222832",
        "Plastic",
        collide=True,
    )
    _sheet(k, "Monitor housing", shell, 0, 2.70, "191F28")

    knee = (
        [(2.46, 0.92), (2.97, 1.574)]
        if deep
        else [(2.01, 0.92), (2.30, 1.00), (2.78, 1.50), (3.00, 1.574)]
    )
    shoulder = (
        [(3.285, 1.574), (3.52, 0.83), (3.68, 0.71), (5.27, 0.23), (5.46, 0.38)]
        if deep
        else [(3.285, 1.574), (3.58, 0.92), (5.16, 0.62), (5.54, 0.72)]
    )
    edge = [
        (0.045, 0.78),
        (0.22, 0.92),
        *knee,
        *shoulder,
        (brow[0] - 0.05, brow[1] + 0.08),
        (lip[0], lip[1] + 0.08),
        (roof[0] + 0.045, roof[1]),
        (rear[0] + 0.045, rear[1]),
    ]
    sides = [*edge, (6.10, -1.56), (0.045, -1.56)]
    for sign in (-1, 1):
        _sheet(k, "Cabinet cheek", sides, sign * 1.41, 0.12, _VINYL[variant])
        _molding(k, edge, sign * 1.41, _TRIM[variant])

    _monitor(k, heel, throat, variant)
    _header(k, throat, brow, lip, variant)
    upright_controls(k, _Panel(k, shell[2], heel), _TRIM[variant])
    coin_door(k.at(0, 1.96, 0.83), twin=True)
    art = k.box(
        "Cabinet graphic",
        0,
        0.90,
        0.841,
        2.68,
        0.76,
        0.022,
        "FFFFFF",
        "Plastic",
        material_id="print_atlas",
    )
    art.print_cell = 39 + variant
    k.box(
        "Kick plate",
        0,
        0.31,
        0.858,
        2.68,
        0.37,
        0.056,
        "788089",
        "Metal",
        bevel=Bevel(0.04, "z", rim=0.013, segments=1),
    )
    k.box("Toe bumper", 0, 0.08, 0.846, 2.66, 0.09, 0.032, "10141A", "Plastic")
    for sign in (-1, 1):
        side = k.at(sign * 1.47, 2.76, -0.54, sign * 90)
        print_panel = side.box(
            "Cabinet side print",
            0,
            0,
            0.006,
            1.82,
            3.64,
            0.012,
            "FFFFFF",
            "Plastic",
            material_id="print_atlas",
        )
        print_panel.print_cell = 46 + variant
