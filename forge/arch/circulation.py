"""Public library lending counter and hold shelves inside a reserved desk bay."""

from ..bevel import Bevel
from ..textures.print_atlas import CIRCULATION
from .bindings import _BOUND

OAK = "805033"
DARK = "442A1F"
GREEN = "205353"
BRASS = "CAA160"


def _volume(k, x, y, z, cell, flat=False):
    p = k.box(
        "Hold volume",
        x,
        y,
        z,
        0.24,
        1.02,
        0.76,
        "FFFFFF",
        "Plastic",
        rotation=(0, 0, 90 if flat else 0),
        material_id="print_atlas",
    )
    p.triangles = _BOUND
    p.print_cell = cell


def circulation_desk(k):
    # 9 × 7.5 reservation. Keep a staff aisle behind the lower service desk.
    k.box(
        "Hold shelf back", 0, 3.87, -3.66, 8.5, 7.74, 0.18, DARK, "Wood", collide=True
    )
    for side in (-1, 1):
        k.box("Hold case side", side * 4.14, 3.87, -3.06, 0.22, 7.74, 1.02, OAK, "Wood")
        k.box(
            "Hold case divider", side * 2.40, 5.28, -3.06, 0.14, 4.4, 1.02, OAK, "Wood"
        )
    for y in (0.16, 3.12, 7.63):
        k.box(
            "Case rail",
            0,
            y,
            -3.06,
            8.5,
            0.22,
            1.02,
            OAK,
            "Wood",
            bevel=Bevel(0.04, "x"),
        )
    for side in (-1, 1):
        for row in range(3):
            y = 3.23 + 1.40 * row
            if row:
                k.box(
                    "Holds ledge",
                    side * 3.25,
                    y - 0.08,
                    -3.06,
                    1.56,
                    0.16,
                    1.02,
                    OAK,
                    "Wood",
                )
            for n in range(3 + row):
                _volume(
                    k,
                    side * (2.68 + n * 0.264),
                    y + 0.51,
                    -3.015,
                    (n + 5 * row + 3 * side) % 16,
                )
    k.box(
        "Sign frame", 0, 5.85, -3.47, 4.54, 2.36, 0.20, BRASS, bevel=Bevel(0.055, "z")
    )
    sign = k.box(
        "Circulation sign",
        0,
        5.85,
        -3.35,
        4.42,
        2.24,
        0.05,
        "FFFFFF",
        "Plastic",
        material_id="print_atlas",
    )
    sign.print_cell = CIRCULATION
    # Varying the return height creates a clear second service point.
    for x, w, h in ((-1.21, 6.2, 3.38), (3.10, 2.32, 3.86)):
        k.box("Desk foot", x, 0.12, 2.4, w - 0.32, 0.24, 1.94, DARK, "Wood")
        k.box(
            "Lending desk",
            x,
            h / 2 + 0.12,
            2.40,
            w - 0.12,
            h - 0.24,
            2.24,
            OAK,
            "Wood",
            collide=True,
            bevel=Bevel(0.14, "y"),
        )
        k.box(
            "Counter cap",
            x,
            h + 0.095,
            2.40,
            w,
            0.19,
            2.52,
            "E3D7BE",
            "Marble",
            bevel=Bevel(0.14, "y", rim=0.04),
        )
    k.box(
        "Return plate",
        3.10,
        3.10,
        3.54,
        1.94,
        0.82,
        0.09,
        BRASS,
        bevel=Bevel(0.032, "z"),
    )
    k.box("Book return slot", 3.10, 3.11, 3.59, 1.72, 0.48, 0.028, "191E25", "Plastic")
    k.box("Return lip", 3.10, 2.86, 3.61, 1.79, 0.08, 0.22, BRASS)
    for x in (-3.08, -1.21, 0.66):
        k.box("Inlaid panel", x, 1.80, 3.54, 1.68, 2.49, 0.075, BRASS)
        k.box("Panel face", x, 1.80, 3.59, 1.57, 2.38, 0.045, GREEN, "Fabric")
    for i in range(3):
        _volume(k.at(0.81, 3.57, 2.73, 9 - i * 6), 0, 0.12 + i * 0.24, 0, 9 + i, True)
    k.box("Scanner mat", -1.16, 3.59, 2.47, 1.86, 0.04, 1.43, GREEN, "Fabric")
    k.box("Terminal base", -2.93, 3.65, 2.44, 1.22, 0.16, 0.80, DARK, "Wood")
    k.box("Terminal neck", -2.93, 3.99, 2.44, 0.21, 0.52, 0.22, BRASS)
    k.box(
        "Checkout terminal",
        -2.93,
        4.78,
        2.44,
        1.89,
        1.15,
        0.18,
        "20292F",
        "Plastic",
        bevel=Bevel(0.08, "z"),
    )
