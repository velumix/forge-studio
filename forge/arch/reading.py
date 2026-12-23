"""Fittings for the two-sided reading tables in the civic library."""

from math import atan2, cos, degrees, pi, sin

from ..bevel import Bevel
from .site import BRASS


def _folio(k, side):
    # The reader faces along X. Both signatures rise gently out of the gutter.
    x = side * 0.86
    k.box(
        "Reading mat",
        x,
        3.035,
        0.15,
        0.93,
        0.07,
        1.40,
        "304D49",
        "Fabric",
        bevel=Bevel(0.09, "y", segments=2),
    )
    k.box(
        "Leather binding",
        x,
        3.09,
        0.15,
        0.79,
        0.04,
        1.23,
        "863D2F" if side < 0 else "284560",
        "Fabric",
    )
    profile = [
        (-0.58, 0),
        (0.58, 0),
        (0.58, 0.052),
        (0.41, 0.086),
        (0.15, 0.097),
        (0.055, 0.059),
        (0, 0.025),
        (-0.055, 0.059),
        (-0.15, 0.097),
        (-0.41, 0.086),
        (-0.58, 0.052),
    ]
    k.node.sweep(
        "Open folio",
        profile,
        [k.point(x + u, 3.11, 0.15) for u in (-0.37, 0.37)],
        "F7E8C8",
        "Plastic",
        role=k.role,
    )
    # Keep every line on the central facet of its page. Tilt the length
    # before applying table yaw so the ink stays flush in every orientation.
    (a, high), (b, low) = profile[4], profile[3]
    pitch = degrees(atan2(high - low, b - a))
    for leaf in (-1, 1):
        for row, width in enumerate((0.156, 0.24, 0.231, 0.215, 0.243, 0.239, 0.171)):
            k.box(
                "Printed lines",
                x + side * (row - 3) * 0.091,
                3.11 + (high + low) / 2,
                0.15 + leaf * (a + b) / 2,
                width,
                0.005,
                0.016,
                "7F6954" if row else "9C4431",
                "Plastic",
                rotation=(0, 90, leaf * pitch),
            )
    k.box(
        "Bookmark", x + side * 0.43, 3.112, 0.15, 0.15, 0.012, 0.066, "AF4635", "Fabric"
    )


def reading_table(k):
    for side in (-1, 1):
        _folio(k, side)
    # A flared foot, spindle and two brass arms support the hollow green hood.
    k = k.at(0, 3, -0.53)
    k.node.revolve(
        "Lamp plinth",
        k.point(0, 0, 0),
        [(0.295, 0), (0.32, 0.035), (0.32, 0.085), (0.22, 0.14), (0.08, 0.19)],
        BRASS,
        segments=12,
        role=k.role,
    )
    k.round("Reading light", 0, 0.43, 0, 0.13, 0.50, BRASS)
    for side in (-1, 1):
        k.rod("Lamp yoke", (0, 0.66, 0), (0, 1.27, 0.68 * side), 0.068, BRASS)
        k.rod(
            "Shade pivot", (0, 1.27, 0.57 * side), (0, 1.27, 0.74 * side), 0.127, BRASS
        )
    angles = [pi * i / 12 for i in range(13)]
    arch = [(0.391 * cos(a), 0.338 * sin(a)) for a in angles]
    lining = [(0.344 * cos(a), 0.291 * sin(a)) for a in reversed(angles)]

    # Matching elliptical caps close the shell at the pivots. The table's
    # low-roughness PBR map gives the green enamel a polished highlight.
    def hood(name, profile, start, end):
        k.node.sweep(
            name,
            profile,
            [k.point(0, 1.21, z) for z in (start, end)],
            "126148",
            "Plastic",
            material_id="Marble",
            role=k.role,
        )

    hood("Banker shade", arch + lining, -0.58, 0.58)
    for side in (-1, 1):
        hood("Shade end", arch, 0.60 * side - 0.02, 0.60 * side + 0.02)
    k.rod("Reading bulb", (0, 1.31, -0.58), (0, 1.31, 0.58), 0.195, "FFE5B2", "Neon")
