"""Wall-relative furniture kits. The reservation solver owns their clearances."""

from functools import lru_cache
from math import cos, radians, sin
from random import Random

from ..bevel import Bevel
from .site import _Kit

WALNUT = "805036"
ESPRESSO = "4C3126"
BRASS = "CF9E5B"
TEAL = "1D6265"
STONE = "E7D8C3"
INK = "202932"
LINEN = "F2E9DA"
COVERS = ("823D36", "324858", "36706E", "A97449", "504039", "D9B98D", "556144")


class _Furniture(_Kit):
    """Offer the same placements at both preview detail levels."""

    def box(self, *args, bevel=None, **kwargs):
        if self.node.metadata.get("interior_fitout"):
            kwargs["bevel"] = bevel
        return super().box(*args, **kwargs)


def _soft(k, name, x, y, z, w, h, d, color, material="Fabric", rake=0):
    """Keep the support's local axes and reservation while lofting the fabric."""
    if not k.node.metadata.get("interior_fitout"):
        k.box(name, x, y, z, w, h, d, color, material)
        return
    from .softgoods import padding

    piece = k.box(name, x, y, z, w, h, d, color, material)
    piece.triangles = padding(name, w, h, d, rake)
    if name == "Accent pillow":
        piece.material_id = "print_atlas"
        piece.print_cell = 25 if color == LINEN else 24


def _books(k):
    k.box("Monograph", 0, 0.095, 0, 1.25, 0.19, 0.87, "A95643", "Plastic")
    k.box(
        "Travel guide",
        0.07,
        0.245,
        0.04,
        1.02,
        0.11,
        0.8,
        TEAL,
        "Plastic",
        rotation=(0, -9, 0),
    )


def _sofa(k):
    # Stepped brass kick, recessed deck and two separate, sloping back pads.
    k = k.at(0, 0, -2.05)
    detailed = k.node.metadata.get("interior_fitout")
    fabric = "Fabric" if detailed else "Plastic"
    cloth, seat = TEAL, "367876"
    if detailed:
        cloth, seat = {
            "suite": ("335E51", "4B7265"),
            "hallway": ("294663", "395A75"),
            "lounge": ("785040", "91624C"),
            "arcade": ("793A38", "964B40"),
        }.get(k.node.program, (cloth, seat))
    k.box("Bound rug", 0, 0.035, 3.30, 6.94, 0.07, 4.69, "97644B", fabric)
    rug = k.box("Rug field", 0, 0.095, 3.30, 6.66, 0.05, 4.41, "D6B28B", fabric)
    if detailed:
        rug.material_id = "print_atlas"
        rug.print_cell = 23
    k.box("Plinth", 0, 0.24, -0.15, 6.58, 0.48, 2.20, ESPRESSO, "Wood")
    k.box("Sofa reveal", 0, 0.525, -0.04, 6.74, 0.09, 2.96, BRASS)
    k.box(
        "Upholstery",
        0,
        0.88,
        0,
        7,
        0.62,
        3.30,
        cloth,
        "Fabric",
        collide=True,
        bevel=Bevel(0.18, "y", segments=2),
    )
    if detailed:
        # The upholstered frame carries the two loose backs all the way to
        # the plinth. A single bench keeps the seat seam off the back joint.
        k.box("Sofa back", 0, 2.18, -1.494, 6.28, 2.04, 0.30, cloth, "Fabric")
        _soft(k, "Seat cushion", 0, 1.49, 0.39, 5.89, 0.66, 2.51, seat)
    for s in (-1, 1):
        _soft(
            k.at(s * 3.22, 0, 0, 90), "Rolled arm", 0, 1.79, 0, 3.28, 1.20, 0.56, cloth
        )
        if not detailed:
            _soft(k, "Seat cushion", s * 1.465, 1.5, 0.39, 2.88, 0.62, 2.44, "286B6C")
        _soft(
            k,
            "Back bolster",
            s * 1.465,
            2.27,
            -1.12,
            2.93,
            2.16,
            0.78,
            cloth,
            rake=0.18,
        )
        if detailed and k.node.metadata.get("hero_props"):
            from .pillows import pillow

            pillow(k, "Accent pillow", s)
        else:
            _soft(
                k.at(s * 2.10, 0, -0.41, 3 - s * 12),
                "Accent pillow",
                0,
                2.47,
                0,
                1.61,
                1.41,
                0.86,
                "C7784E" if s > 0 else LINEN,
                fabric,
            )
        k.box("Table base", s * 1.56, 0.81, 4.02, 0.16, 1.38, 1.53, BRASS)
    k.box(
        "Coffee table",
        0,
        1.61,
        4.02,
        4.54,
        0.22,
        2.25,
        STONE,
        "Marble",
        collide=True,
        bevel=Bevel(0.39, "y", rim=0.057),
    )
    _books(k.at(0.82, 1.72, 4.15))


def _lamp(k):
    detailed = k.node.metadata.get("interior_fitout")
    k.box(
        "Lamp foot",
        0,
        0.07,
        0,
        0.70,
        0.14,
        0.70,
        BRASS,
        bevel=Bevel(0.12, "y", segments=2),
    )
    k.box("Lamp stem", 0, 0.70, 0, 0.14, 1.12, 0.14, BRASS)
    if detailed:
        k.node.revolve(
            "Lamp shade",
            k.point(0, 1.26, 0),
            ((0.69, 0), (0.465, 1.06)),
            "FFE3AF",
            "Neon",
            segments=12,
            role=k.role,
            instance_key="Lamp shade",
        )
    else:
        k.round("Lamp shade", 0, 1.79, 0, 1.28, 1.06, "FFE3AF", "Neon")
    k.round("Lamp rim", 0, 2.36, 0, 0.94 if detailed else 1.26, 0.08, BRASS, "Plastic")


def _bed(k):
    # Full-width upholstered millwork behind the mattress, with paired lamps.
    detailed = k.node.metadata.get("interior_fitout")
    fabric = "Fabric" if detailed else "Plastic"
    k.box("Bed rug", 0, 0.035, 1.67, 9.34, 0.07, 4.66, "B38966", fabric)
    k.box("Recessed foot", 0, 0.33, 0.33, 6.13, 0.52, 6.79, ESPRESSO, "Wood")
    k.box("Bed frame", 0, 0.82, 0.16, 6.86, 0.46, 7.88, WALNUT, "Wood", collide=True)
    k.box("Headboard", 0, 2.30, -3.94, 10.77, 4.60, 0.32, WALNUT, "Wood")
    k.box("Capping rail", 0, 4.65, -3.91, 10.78, 0.10, 0.38, BRASS)
    for i in range(-3, 4):
        k.box(
            "Channel panel",
            i,
            2.87,
            -3.68,
            0.96,
            2.98,
            0.20,
            TEAL,
            "Fabric",
            bevel=Bevel(0.093, "y", segments=1),
        )
    k.box(
        "Mattress",
        0,
        1.4,
        0.26,
        6.61,
        0.70,
        7.64,
        LINEN,
        fabric,
        collide=True,
        bevel=Bevel(0.19, "y", segments=2),
    )
    if detailed:
        from dataclasses import replace

        from .softgoods import bed_linen

        for name in ("Duvet", "Turnback", "Throw"):
            layer = bed_linen(name)
            k.node.add(
                replace(
                    layer, position=k.point(*layer.position), rotation=(0, k.yaw, 0)
                )
            )
    else:
        k.box("Duvet", 0, 1.98, 1.13, 6.84, 0.46, 5.86, LINEN, "Plastic")
        k.box("Turnback", 0, 2.32, -1.25, 6.78, 0.22, 1.06, "FFF5E9", "Plastic")
        k.box("Throw", 0, 2.29, 2.68, 6.88, 0.16, 1.60, TEAL, "Fabric")
    for s in (-1, 1):
        if detailed and k.node.metadata.get("hero_props"):
            from .pillows import pillow

            pillow(k, "Pillow", s)
            if s == 1:
                pillow(k, "Bolster", 0)
        elif detailed:
            _soft(k, "Pillow", s * 1.58, 2.65, -3.03, 3.16, 1.92, 1.01, "FFF5E9")
            _soft(k, "Bolster", s * 1.47, 2.30, -2.27, 2.35, 1.21, 0.8, TEAL)
        else:
            k.box(
                "Runner braid",
                0,
                2.395,
                2.68 + s * 0.61,
                6.84,
                0.05,
                0.08,
                "D7BE8D",
                "Plastic",
            )
            k.box(
                "Pillow", s * 1.58, 2.08, -2.74, 2.99, 0.66, 1.59, "FFF5E9", "Plastic"
            )
            k.box("Bolster", s * 1.50, 2.62, -2.55, 2.63, 0.42, 0.90, TEAL, "Fabric")
        side = k.at(s * 4.46, 0, -2.79)
        side.box(
            "Nightstand",
            0,
            0.96,
            0,
            1.66,
            1.92,
            1.69,
            WALNUT,
            "Wood",
            collide=True,
            bevel=Bevel(0.11, "y"),
        )
        side.box("Drawer front", 0, 1.49, 0.895, 1.56, 0.61, 0.10, "996044", "Wood")
        side.box("Drawer pull", 0, 1.49, 1, 0.61, 0.09, 0.11, BRASS)
        side.box(
            "Stone cap",
            0,
            2.01,
            0,
            1.76,
            0.18,
            1.82,
            STONE,
            "Marble",
            bevel=Bevel(0.16, "y", rim=0.04),
        )
        _lamp(side.at(0, 2.10, 0))
        if s == 1 and k.node.metadata.get("bedside_lights"):
            from ..ir import Node

            # Offset toward the bed, just below the shade and clear of the stem.
            k.node.add(Node("Bedside lighting")).light(
                "Bedside lamp",
                side.point(-0.29, 3.31, 0.08),
                "FFDB9F",
                range=13,
                brightness=1.18,
            )


@lru_cache(maxsize=4)
def _stile(side, direction):
    """A square mortise under the upholstery tapers to a splayed foot."""
    from ..geometry import cube

    mortise, foot, rake = 0.16, 0.105, 0.08
    span = (mortise + foot) / 2 + rake
    center = (span - mortise) / 2
    corners = []
    for x, y, z in cube()[:, :3].tolist():
        width, spread = (foot, rake) if y < 0 else (mortise, 0)
        corners.append(
            (
                (x * width + side * (spread - center)) / span,
                y,
                (z * width + direction * (spread - center)) / span,
            )
        )
    return center, span, tuple(corners)


def _chair(k):
    detailed = k.node.metadata.get("interior_fitout")
    for sign in (-1, 1):
        if detailed:
            for name, h, offset, direction in (
                ("Front stile", 1.52, 0.64, 1),
                ("Back stile", 3.44, -0.70, -1),
            ):
                center, span, corners = _stile(sign, direction)
                leg = k.box(
                    name,
                    sign * (0.68 + center),
                    h / 2,
                    offset + direction * center,
                    span,
                    h,
                    span,
                    WALNUT,
                    "Wood",
                )
                leg.triangles = corners
        else:
            k.box(
                "Front stile", sign * 0.69, 0.76, 0.64, 0.14, 1.52, 0.14, WALNUT, "Wood"
            )
            k.box(
                "Back stile", sign * 0.69, 1.75, -0.70, 0.14, 3.50, 0.14, WALNUT, "Wood"
            )
    k.box(
        "Chair pad",
        0,
        1.72,
        0.12,
        1.74,
        0.40,
        1.48,
        TEAL,
        "Fabric",
        collide=True,
        bevel=Bevel(0.26, "y", rim=0.086, segments=2),
    )
    if detailed:
        k.box("Chair seat rail", 0, 1.545, -0.586, 1.42, 0.15, 0.316, WALNUT, "Wood")
        # Bow the upholstered back toward both shoulders. Tuck its ends into
        # the stiles while retaining the chair's original walking envelope.
        k.node.sweep(
            "Chair back",
            [
                (-0.095, -0.34),
                (-0.035, -0.41),
                (0.068, -0.34),
                (0.068, 0.34),
                (-0.035, 0.41),
                (-0.095, 0.34),
            ],
            [
                k.point(x, 3.1, -0.79 + 0.285 * x * x)
                for x in (-0.85, -0.425, 0, 0.425, 0.85)
            ],
            TEAL,
            "Fabric",
            role=k.role,
            instance_key="Chair back",
        )
        return
    k.box(
        "Chair back",
        0,
        3.10,
        -0.82,
        1.82,
        0.82,
        0.10,
        TEAL,
        "Fabric",
    )


def _table(k):
    reading = k.node.program == "reading_room"
    detailed = k.node.metadata.get("interior_fitout")
    k.box(
        "Table foot",
        0,
        0.09,
        0,
        1.70,
        0.18,
        1.70,
        BRASS,
        bevel=Bevel(0.42, "y", segments=2),
    )
    if detailed:
        k.node.revolve(
            "Pedestal",
            k.point(0, 0.18, 0),
            ((0.365, 0), (0.185, 0.135), (0.142, 2.38), (0.37, 2.56)),
            BRASS,
            segments=8,
            role=k.role,
            instance_key="Pedestal",
        )
    else:
        k.box("Pedestal", 0, 1.46, 0, 0.32, 2.56, 0.32, BRASS)
    k.box(
        "Bistro top",
        0,
        2.87,
        0,
        2.94,
        0.26,
        3.20,
        STONE,
        "Marble",
        collide=True,
        bevel=Bevel(0.62, "y", rim=0.062, segments=5),
    )
    if not reading and detailed:
        from .tableware import place_setting

        place_setting(k.at(0, 3, 0))
    elif not reading:  # Library tables carry reading mats and a task light.
        k.round("Saucer", -0.64, 3.05, 0.27, 0.80, 0.1, LINEN, "Marble")
        k.round("Demitasse", -0.64, 3.30, 0.27, 0.51, 0.40, LINEN, "Marble")
        k.round("Coffee", -0.64, 3.53, 0.27, 0.42, 0.06, "48291D", "Plastic")
        k.box(
            "Menu",
            0.66,
            3.035,
            0.24,
            0.84,
            0.07,
            1.24,
            "BD704F",
            "Plastic",
            rotation=(0, 8, 0),
        )
    for s in (-1, 1):
        _chair(k.at(s * 2.66, 0, 0, -s * 90))


def _bookcase(k):
    from .bindings import shelve

    k.box("Library case", 0, 3.30, -0.61, 5, 6.6, 0.18, ESPRESSO, "Wood", collide=True)
    for s in (-1, 1):
        k.box("End panel", s * 2.39, 3.30, 0.09, 0.22, 6.6, 1.22, WALNUT, "Wood")
    k.box("Recessed plinth", 0, 0.07, -0.02, 4.56, 0.14, 1, ESPRESSO, "Wood")
    rng = Random(f"{k.x:.2f}:{k.y:.2f}:{k.z:.2f}")
    stack, lean = rng.sample(range(4), 2)
    for row in range(5):
        y = 0.23 + row * 1.565
        k.box(
            "Shelf",
            0,
            y,
            0.09,
            4.56,
            0.18,
            1.22,
            WALNUT,
            "Wood",
            bevel=Bevel(0.034, "x"),
        )
        if row == 4:
            break
        shelve(k.at(0, y + 0.09, 0), rng, COVERS, stack=row == stack, lean=row == lean)
    k.box("Cornice fillet", 0, 6.62, 0, 4.98, 0.04, 1.38, BRASS)
    k.box("Shelf cornice", 0, 6.70, 0, 5, 0.12, 1.40, WALNUT, "Wood")


def _desk(k):
    k = k.at(0, 0, -1.40)
    k.box(
        "Desk top",
        0,
        2.89,
        0,
        6,
        0.22,
        3,
        WALNUT,
        "Wood",
        collide=True,
        bevel=Bevel(0.21, "y", rim=0.044),
    )
    k.box("Desk leg", -2.74, 1.39, 0, 0.20, 2.78, 2.74, WALNUT, "Wood")
    k.box("Drawer unit", 1.95, 1.39, 0, 1.70, 2.78, 2.74, WALNUT, "Wood", collide=True)
    for y in (0.56, 1.45, 2.34):
        k.box("Desk pull", 1.95, y, 1.45, 0.78, 0.12, 0.16, BRASS)
    _chair(k.at(-0.55, 0, 3.12, 180))
    k.box("Blotter", -0.38, 3.03, 0.36, 2.63, 0.06, 1.71, "35564F", "Plastic")
    k.box(
        "Stationery",
        -0.35,
        3.095,
        0.34,
        0.98,
        0.07,
        1.22,
        LINEN,
        "Plastic",
        rotation=(0, -8, 0),
    )
    _lamp(k.at(2.04, 3, -0.41))
    _books(k.at(-2.27, 3, -0.55))


def _sideboard(k):
    k.box("Buffet plinth", 0, 0.19, 0, 6.18, 0.38, 1.88, BRASS)
    k.box(
        "Credenza",
        0,
        1.57,
        0,
        6.6,
        2.38,
        2.15,
        WALNUT,
        "Wood",
        collide=True,
        bevel=Bevel(0.20, "y"),
    )
    for x in (-2.42, -0.82, 0.82, 2.42):
        k.box("Inlaid front", x, 1.57, 1.125, 1.52, 2.22, 0.1, "633A2C", "Wood")
    k.box(
        "Console stone",
        0,
        2.86,
        0,
        6.80,
        0.20,
        2.40,
        STONE,
        "Marble",
        bevel=Bevel(0.3, "y", rim=0.05),
    )
    _lamp(k.at(-2.30, 2.96, 0))
    _books(k.at(1.48, 2.96, 0.22))


def _desk_bell(k):
    if not k.node.metadata.get("interior_fitout"):
        k.round("Bell base", 0.45, 3.78, 0.74, 0.78, 0.20, ESPRESSO, "Wood")
        k.box("Desk bell", 0.45, 4.10, 0.74, 0.52, 0.52, 0.52, BRASS, shape="Ball")
        k.round("Bell button", 0.45, 4.40, 0.74, 0.2, 0.08, BRASS)
        return

    origin = k.point(0.45, 3.68, 0.74)
    k.node.revolve(
        "Bell base",
        origin,
        ((0.38, 0), (0.40, 0.025), (0.40, 0.075), (0.37, 0.11), (0.34, 0.12)),
        ESPRESSO,
        "Wood",
        segments=16,
        role=k.role,
        instance_key="Bell base",
    )
    # Rolled skirt, domed brass shell, plunger and thumb pad share one profile.
    k.node.revolve(
        "Desk bell",
        origin,
        (
            (0.315, 0.12),
            (0.34, 0.135),
            (0.34, 0.165),
            (0.31, 0.18),
            (0.29, 0.3),
            (0.24, 0.38),
            (0.16, 0.435),
            (0.045, 0.46),
            (0.045, 0.54),
            (0.115, 0.56),
            (0.115, 0.595),
            (0.09, 0.615),
        ),
        BRASS,
        segments=16,
        role=k.role,
        instance_key="Desk bell",
    )


def _counter(k, bar=False):
    w = 8 if bar else 9
    detailed = k.node.metadata.get("interior_fitout")
    kick = 0.26 if detailed else 0.42
    k.box(
        "Counter kick",
        0,
        kick / 2,
        0,
        w - 0.70,
        kick,
        2.22,
        ESPRESSO,
        "Wood",
        bevel=Bevel(0.48, "y", segments=5),
    )
    k.box(
        "Counter carcass",
        0,
        1.84,
        0,
        w - (0.60 if detailed else 0.35),
        2.84,
        2.5,
        WALNUT,
        "Wood",
        collide=True,
        bevel=Bevel(0.55, "y", segments=6),
    )
    # Keep the carcass, reed centers and both brass rails concentric.
    # Match the straight spacing to the three reeds per quarter turn.
    run = w / 2 - (0.85 if detailed else 0.80)
    count = round(run / (0.60 * radians(30))) if detailed else 8
    for i in range(-count, count + 1):
        k.box(
            "Reeded face",
            i * run / count,
            1.84,
            1.30 if detailed else 1.33,
            0.21,
            2.84,
            0.16,
            "986448",
            "Wood",
            bevel=Bevel(0.067, "y"),
        )
    band = Bevel(0.73, "y", rim=0.025, segments=6)
    if detailed:
        for side in (-1, 1):
            for angle in (30, 60, 90):
                arc = radians(angle)
                x = side * (run + 0.60 * sin(arc))
                z = 0.70 + 0.60 * cos(arc)
                k.box(
                    "Curved return reed",
                    x,
                    1.84,
                    z,
                    0.21,
                    2.84,
                    0.16,
                    "986448",
                    "Wood",
                    rotation=(0, side * angle, 0),
                    bevel=Bevel(0.067, "y"),
                )
        k.box("Kick rail", 0, 0.34, 0, w - 0.24, 0.16, 2.86, BRASS, bevel=band)
    else:
        k.box("Kick rail", 0, 0.34, 1.27, w - 1.48, 0.16, 0.32, BRASS)
    k.box("Counter band", 0, 3.34, 0, w - 0.24, 0.16, 2.86, BRASS, bevel=band)
    k.box(
        "Countertop",
        0,
        3.55,
        0,
        w,
        0.26,
        3,
        STONE,
        "Marble",
        bevel=Bevel(0.81, "y", rim=0.065, segments=7),
    )
    if bar:
        k.box("Bottle tray", 0, 3.74, 0, 3.60, 0.12, 1.52, BRASS)
        for x, shade in zip(
            (-1.04, 0, 1.04), ("4C6953", "A0523D", "355B59"), strict=True
        ):
            k.round("Bottle", x, 4.36, 0, 0.55, 1.12, shade, "Plastic")
            k.round("Bottle neck", x, 5.13, 0, 0.25, 0.42, shade, "Plastic")
        for x in (-2.55, 0, 2.55):
            k.round("Stool foot", x, 0.10, 3.03, 1.39, 0.20, BRASS)
            k.box("Stool pedestal", x, 1.36, 3.03, 0.21, 2.32, 0.21, BRASS)
            k.round(
                "Stool seat", x, 2.73, 3.03, 1.66, 0.42, TEAL, "Fabric"
            ).collide = True
    else:
        k.box("Monitor base", -2.12, 3.75, -0.55, 1.20, 0.14, 0.72, INK, "Plastic")
        k.box("Monitor stem", -2.12, 4.06, -0.55, 0.20, 0.48, 0.20, INK, "Plastic")
        k.box(
            "Terminal",
            -2.12,
            4.92,
            -0.55,
            2.08,
            1.24,
            0.19,
            INK,
            "Plastic",
            bevel=Bevel(0.095, "z", rim=0.027),
        )
        k.box("Display", -2.12, 4.92, -0.68, 1.91, 1.07, 0.07, "336071", "Plastic")
        if detailed:
            # Keep the sign-in pad beside the bell, clear of the shade and screen.
            pad = k.at(1.75, 3.68, 0.32, -10)
            pad.box(
                "Check-in folio",
                0,
                0.028,
                0,
                1.13,
                0.056,
                1.42,
                TEAL,
                "Plastic",
                bevel=Bevel(0.074, "y", segments=2),
            )
            pad.box(
                "Registration card",
                -0.069,
                0.062,
                0.018,
                0.80,
                0.014,
                1.14,
                LINEN,
                "Plastic",
            )
            pad.box(
                "Stationery header",
                -0.07,
                0.072,
                -0.436,
                0.36,
                0.009,
                0.062,
                "A97542",
                "Plastic",
            )
            for row in range(4):
                pad.box(
                    "Form rule",
                    -0.07,
                    0.072,
                    -0.14 + row * 0.152,
                    0.64,
                    0.008,
                    0.014,
                    "977965",
                    "Plastic",
                )
            pad.box(
                "Pen barrel", 0.433, 0.083, 0.025, 0.061, 0.054, 0.86, INK, "Plastic"
            )
            pad.box("Pen cap", 0.433, 0.089, -0.302, 0.073, 0.066, 0.23, BRASS)
        _desk_bell(k)
        _lamp(k.at(3.34, 3.68, -0.24))


def _wardrobe(k):
    k.box("Wardrobe", 0, 3.82, -0.13, 5.68, 7.64, 2.30, WALNUT, "Wood", collide=True)
    k.box("Cabinet crown", 0, 7.74, -0.10, 5.8, 0.20, 2.46, ESPRESSO, "Wood")
    for s in (-1, 1):
        k.box(
            "Wardrobe door",
            s * 1.40,
            3.96,
            1.09,
            2.74,
            7.20,
            0.14,
            "95603C",
            "Wood",
            bevel=Bevel(0.12, "z", rim=0.04),
        )
        k.box(
            "Recessed panel", s * 1.40, 3.96, 1.19, 2.33, 6.76, 0.06, ESPRESSO, "Wood"
        )
        k.box("Wardrobe pull", s * 0.16, 3.56, 1.25, 0.09, 1.66, 0.18, BRASS)


def _palm(k):
    """Fold each leaf along its central rib and arch it away from the root."""
    k.round("Stone urn", 0, 0.89, 0, 1.85, 1.78, STONE, "Marble").collide = True
    detailed = k.node.metadata.get("interior_fitout")
    if detailed:
        _parlor_fronds(k)
        return
    k.round("Urn lip", 0, 1.85, 0, 2, 0.14, ESPRESSO, "Wood")
    for i in range(13):
        blade = k.at(0, 1.90, 0, i * 137.5)
        length = 1.69 - i * 0.073
        rise = 1.85 + i * 0.22
        shade = ("3F673C", "6B883F", "275D43", "557D4C")[i % 4]
        path = [
            blade.point(length * u, rise * v, 0)
            for u, v in ((0, 0), (0.42, 0.88), (0.72, 1), (1, 0.83 + i * 0.01))
        ]
        k.node.sweep(
            "Palm frond",
            [(-0.23, 0), (0.23, 0), (0, 0.11)],
            path,
            shade,
            "Plastic",
            role="furniture",
            instance_key="frond",
        )


def _parlor_fronds(k):
    """A clump of offset stems, from low spreading fronds to new upright ones."""
    from math import tau

    from manifold3d import CrossSection

    from .botany import _loft

    # The folded brass rim returns into the pot. The soil sits below its lip.
    rim = CrossSection([[(0.97, 1.71), (1.005, 1.97), (0.855, 1.97), (0.842, 1.71)]])
    mesh = rim.revolve(12).rotate((-90, 0, 0)).to_mesh64()
    _plant_mesh(k, "Urn lip", mesh.vert_properties[mesh.tri_verts, :3], BRASS)
    ring = [
        (0.90 * cos(i * tau / 12), 1.796, 0.90 * sin(i * tau / 12)) for i in range(12)
    ]
    soil = _loft((0, 1.72, 0), [ring], (0, 1.91, 0))
    _plant_mesh(k, "Potting soil", soil, "36271C")
    rng = Random(f"palm:{k.x:.2f}:{k.z:.2f}")
    phase = rng.uniform(0, 360)
    palette = (
        "365A22",
        "275734",
        "507530",
        "42843F",
        "316643",
        "689630",
        "537C31",
        "90A932",
    )
    for i, color in enumerate(palette):
        blade = k.at(0, 1.85, 0, phase + i * 142 + rng.uniform(-14, 14))
        span = 1.29 - 0.009 * i**2
        rise = 1.56 + i * 0.266 + rng.uniform(-0.11, 0.11)
        _arched_leaf(blade, rng, span, rise, color)


def _plant_mesh(k, name, faces, shade):
    from ..solids import _volume

    part = _volume(
        name,
        list(faces),
        shade,
        "Plastic",
        "SweptProfile",
        role=k.role,
        rotation=(0, k.yaw, 0),
        instance_key=name,
    )
    part.position = k.point(*part.position)
    k.node.add(part)


def _arched_leaf(k, rng, length, rise, shade):
    """Grow opposed pairs of lanceolate leaflets on a curved, tapering stem."""
    import numpy as np

    from .botany import _loft

    base = rng.uniform(0.055, 0.135)
    lean = rng.uniform(-0.09, 0.09)
    # Young central shoots are upright. Lower ones spread horizontally and
    # their older leaflets fall below the crest of the arch.
    upright = (rise - 1.4) / 2.3
    spine = np.array(
        [
            (base, -1.20, 0),
            (base + 0.12 * length, 0.78 * rise, lean * 0.35),
            (base + 0.47 * length, rise, lean * 0.72),
            (base + 0.87 * length, rise - 0.33 + 0.56 * upright, lean),
        ]
    )
    rings = []
    for p, w in zip(spine[1:-1], (0.057, 0.022), strict=True):
        # Keep the ring's centroid on the spine for solid leaflet joins.
        rings.append(
            [
                p + (w * 0.35, -w * 0.35, w),
                p + (-w * 0.70, w * 0.70, 0),
                p + (w * 0.35, -w * 0.35, -w),
            ]
        )
    stem = _loft(spine[0], rings, spine[-1])
    _plant_mesh(k, "Palm stem", stem, "67813C")

    leaves = []
    for j in range(8 if rise < 1.95 else 9):
        side = 1 if j % 2 else -1
        t = 0.90 + j * 0.25 + rng.uniform(-0.035, 0.035)
        a = int(t)
        root = spine[a] + (spine[a + 1] - spine[a]) * (t - a)
        age = j / 8
        reach = (1.02 - 0.34 * age**2) * rng.uniform(0.88, 1)
        slope = 0.71 + 0.48 * upright - 1.54 * age
        tangent = np.array([cos(slope), sin(slope), 0])
        up = np.array([-sin(slope), cos(slope), 0])
        if j == 8:
            tip = root + tangent * 0.48 + (0, 0.76 * upright - 0.35, 0.075)
            margin = np.array([0, 0, 0.08])
        else:
            sweep = 0.46 + age * 0.25
            sag = 0.27 + 0.48 * age - 0.34 * upright + rng.uniform(-0.11, 0.11)
            tip = root + reach * (
                tangent * sweep + (0, -sag, side * (0.95 - 0.33 * age))
            )
            margin = (tangent + (0, 0, -side * sweep)) * rng.uniform(0.089, 0.118)
        # A raised pair of shoulders gives the thin blade a highlight along
        # its fold. Both ends are pointed, with an air gap to the next blade.
        elbow = root * 0.60 + tip * 0.40 + up * 0.072
        margin += (tip - root) * rng.uniform(-0.12, 0.12)
        f, g = elbow - margin, elbow + margin
        faces = [(root, f, tip), (root, tip, g), (root, g, f), (tip, f, g)]
        if np.linalg.det([f - root, tip - root, g - root]) > 0:
            faces = [face[::-1] for face in faces]
        leaves.extend(faces)
    _plant_mesh(k, "Palm frond", leaves, shade)


def _concierge(k):
    if k.node.metadata.get("library_desk"):
        from .circulation import circulation_desk

        circulation_desk(k)
        return
    # The back bar and the customer counter enclose a clear staff aisle.
    _counter(k.at(0, 0, 2.25))
    k.box("Key cabinet", 0, 4.15, -3.45, 8.54, 8.30, 0.60, WALNUT, "Wood", collide=True)
    k.box("Key cabinet cap", 0, 8.38, -3.36, 8.85, 0.16, 0.78, BRASS)
    for s in (-1, 1):
        k.box("Mail cubby", s * 3.4, 5.51, -3.08, 1.43, 4.88, 0.14, "3D271F", "Plastic")
        for i in range(6):
            y = 3.06 + i * 0.98
            k.box("Mail shelf", s * 3.4, y, -2.87, 1.49, 0.11, 0.28, WALNUT, "Wood")
            k.box("Key label", s * 3.4, y, -2.70, 0.42, 0.15, 0.06, BRASS, "Plastic")
            if k.node.metadata.get("interior_fitout") and (i + s) % 3 and i < 5:
                # A few addressed envelopes on the shelf leave empty pigeonholes.
                k.box(
                    "Guest mail",
                    s * 3.42,
                    y + 0.34,
                    -2.90,
                    1.04,
                    0.58,
                    0.063,
                    LINEN,
                    "Plastic",
                )
                k.box(
                    "Postage stamp",
                    s * 3.42 + 0.37,
                    y + 0.49,
                    -2.86,
                    0.153,
                    0.16,
                    0.024,
                    "A34632",
                    "Plastic",
                )
                k.box(
                    "Address line",
                    s * 3.42,
                    y + 0.31,
                    -2.864,
                    0.452,
                    0.03,
                    0.012,
                    "614537",
                    "Plastic",
                )
    k.box("Marquetry frame", 0, 5.48, -3.09, 4.84, 5, 0.12, BRASS)
    k.box("Sunburst relief", 0, 5.48, -2.99, 4.58, 4.73, 0.08, TEAL, "Fabric")
    for angle in range(-75, 76, 15):
        u = radians(angle)
        k.box(
            "Gilded ray",
            1.44 * sin(u),
            5.25 + 1.44 * cos(u),
            -2.91,
            0.08,
            1.25,
            0.08,
            BRASS,
            rotation=(0, 0, -angle),
        )
    k.box(
        "Sun disc",
        0,
        5.25,
        -2.88,
        0.14,
        1.31,
        1.31,
        "F4875F",
        "Plastic",
        shape="Cylinder",
        rotation=(0, 90, 0),
    )
    for i in range(5):
        k.box(
            "Water ripple",
            0,
            4.50 - i * 0.24,
            -2.91,
            3.98 - i * 0.57,
            0.08,
            0.08,
            BRASS,
        )


def _arcade(k):
    from .controls import coin_door, control_panel

    variant = round((k.x + k.z) / 3.5) % 5
    if k.node.metadata.get("hero_props"):
        from .cabinet import upright

        return upright(k, variant)
    accent = ("F9676E", "36C3C3", "F8AB45", "658EDA", "D96A9A")[variant]
    k.box(
        "Cabinet base",
        0,
        1.61,
        -0.23,
        3,
        3.22,
        2.80,
        INK,
        "Plastic",
        collide=True,
        bevel=Bevel(0.14, "y"),
    )
    # The deck and header cap the case. Spend the rounding on exposed edges.
    k.box(
        "CRT case",
        0,
        4.47,
        -0.42,
        3,
        2.50,
        2.26,
        INK,
        "Plastic",
        bevel=Bevel(0.13, "y", segments=1),
    )
    k.box(
        "Screen bezel",
        0,
        4.59,
        0.77,
        2.6,
        1.82,
        0.12,
        "102236",
        "Plastic",
        bevel=Bevel(0.22, "z", rim=0.048, segments=2),
    )
    # Glass and the shorter marquee crop use the same original display art.
    for name, y, z, w, h, cell in (
        ("Arcade glass", 4.59, 0.837, 2.31, 1.56, 18),
        ("Game title", 6, 1.33, 2.65, 0.44, 31),
    ):
        display = k.box(
            name, 0, y, z, w, h, 0.028, "FFFFFF", "Plastic", material_id="print_atlas"
        )
        display.print_cell = cell + variant
    for x in (-0.65, 0.65):
        k.box(
            "Cabinet stripe", x * 2.07, 1.61, 1.21, 0.16, 3.22, 0.08, accent, "Plastic"
        )
        k.box(
            "Cabinet cheek",
            x * 2.16,
            4.6,
            0.89,
            0.16,
            2.24,
            0.42,
            INK,
            "Plastic",
            bevel=Bevel(0.065, "x", segments=1),
        )
        k.box("Edge band", x * 2.16, 4.6, 1.106, 0.085, 2.20, 0.02, accent, "Plastic")
    control_panel(k.at(0, 3.22, 1.18), accent)
    k.box("Marquee", 0, 6, -0.15, 3.16, 0.56, 2.94, INK, "Plastic")
    k.box("Marquee lamp", 0, 5.72, 1.13, 2.63, 0.045, 0.14, accent, "Neon")
    coin_door(k.at(0, 2.05, 1.17))


def dress(room, preset, x, y, z, yaw):
    k = _Furniture(room, x, y, z, yaw, role="furniture")
    if preset == "bar":
        _counter(k.at(0, 0, -1.4), bar=True)
    else:
        {
            "desk": _desk,
            "reception_desk": _counter,
            "bed": _bed,
            "bookcase": _bookcase,
            "sofa": _sofa,
            "cafe_table": _table,
            "arcade": _arcade,
            "sideboard": _sideboard,
            "wardrobe": _wardrobe,
            "concierge": _concierge,
            "parlor_palm": _palm,
        }[preset](k)
