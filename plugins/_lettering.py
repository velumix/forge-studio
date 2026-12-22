"""Monoline signs for Art Deco facades. Coordinates are measured in cap heights."""

from math import cos, hypot, radians, sin


def _arc(x, y, rx, ry, start, stop, steps):
    """Sample an elliptical bend from one tangent point to the other."""
    angles = (radians(start + (stop - start) * i / steps) for i in range(steps + 1))
    return tuple((round(x + rx * cos(t), 6), round(y + ry * sin(t), 6)) for t in angles)


# Each stroke is a polyline. Round shoulders, low crossbars and narrow counters
# keep the same rhythm in a horizontal marquee and a vertical blade sign.
_LEFT = ((0, 0), (0, 1))
_RIGHT = ((0.64, 0), (0.64, 1))
_BOWL = ((0, 1), *_arc(0.36, 0.735, 0.26, 0.265, 90, -90, 8), (0, 0.47))
_OVAL = (
    *_arc(0.32, 0.68, 0.32, 0.32, 0, 180, 8),
    *_arc(0.32, 0.32, 0.32, 0.32, 180, 360, 8),
    (0.64, 0.68),
)
_OPEN = (
    *_arc(0.32, 0.68, 0.32, 0.32, 30, 180, 7),
    *_arc(0.32, 0.32, 0.32, 0.32, 180, 330, 7),
)

_GLYPHS = {
    "A": (((0, 0), (0.32, 1), (0.64, 0)), ((0.1056, 0.33), (0.5344, 0.33))),
    "B": (
        _LEFT,
        _BOWL,
        ((0, 0.47), *_arc(0.39, 0.235, 0.25, 0.235, 90, -90, 7), (0, 0)),
    ),
    "C": (_OPEN,),
    "D": (
        (
            (0, 0),
            (0, 1),
            *_arc(0.24, 0.60, 0.4, 0.4, 90, 0, 5),
            *_arc(0.24, 0.40, 0.4, 0.4, 0, -90, 5),
            (0, 0),
        ),
    ),
    "E": (((0.64, 1), (0, 1), (0, 0), (0.64, 0)), ((0, 0.43), (0.45, 0.43))),
    "F": (((0, 0), (0, 1), (0.64, 1)), ((0, 0.43), (0.45, 0.43))),
    "G": ((*_OPEN, (0.64, 0.32), (0.64, 0.44), (0.36, 0.44)),),
    "H": (_LEFT, _RIGHT, ((0, 0.43), (0.64, 0.43))),
    "I": (((0.32, 0), (0.32, 1)), ((0.15, 1), (0.49, 1)), ((0.15, 0), (0.49, 0))),
    "J": (((0.64, 1), *_arc(0.32, 0.32, 0.32, 0.32, 0, -180, 8)),),
    "K": (_LEFT, ((0.64, 1), (0, 0.4)), ((0.232, 0.6175), (0.64, 0))),
    "L": (((0, 1), (0, 0), (0.64, 0)),),
    "M": (((0, 0), (0, 1), (0.32, 0.29), (0.64, 1), (0.64, 0)),),
    "N": (((0, 0), (0, 1), (0.64, 0), (0.64, 1)),),
    "O": (_OVAL,),
    "P": (_LEFT, _BOWL),
    "Q": (_OVAL, ((0.39, 0.275), (0.64, 0))),
    "R": (_LEFT, _BOWL, ((0.32, 0.47), (0.64, 0))),
    "S": (
        (
            *_arc(0.32, 0.765, 0.29, 0.235, 18, 246, 10),
            *_arc(0.32, 0.254, 0.32, 0.254, 68, -163, 10),
        ),
    ),
    "T": (((0, 1), (0.64, 1)), ((0.32, 1), (0.32, 0))),
    "U": (((0, 1), *_arc(0.32, 0.32, 0.32, 0.32, 180, 360, 8), (0.64, 1)),),
    "V": (((0, 1), (0.32, 0), (0.64, 1)),),
    "W": (((0, 1), (0.143, 0), (0.32, 0.65), (0.497, 0), (0.64, 1)),),
    "X": (((0, 1), (0.64, 0)), ((0, 0), (0.64, 1))),
    "Y": (((0, 1), (0.32, 0.48), (0.64, 1)), ((0.32, 0.48), (0.32, 0))),
    "Z": (((0, 1), (0.64, 1), (0, 0), (0.64, 0)),),
    " ": (),
}


def text(
    s,
    word,
    x,
    y,
    z,
    height,
    color,
    *,
    vertical=False,
    material="Neon",
    depth=0.13,
    spacing=0.24,
):
    """Center a +Z facing sign at (x, y, z). Depth is the tube diameter in studs.

    The centerline of each upright letter fits a 0.64 by 1 cell. Spacing is a
    fraction of one letter height. Allow half a tube beyond the outer edges.
    """
    word = word.upper()
    if not word.strip() or any(letter not in _GLYPHS for letter in word):
        raise ValueError("Sign lettering supports A–Z and spaces")
    if height < 0.5 or depth < 0.05 or spacing < 0:
        raise ValueError("Expected height >= 0.5, depth >= 0.05 and spacing >= 0")
    for i, letter in enumerate(word):
        offset = (i - (len(word) - 1) / 2) * height
        x0 = x - 0.32 * height + (0 if vertical else (0.64 + spacing) * offset)
        y0 = y - 0.5 * height - ((1 + spacing) * offset if vertical else 0)
        joints = set()
        for stroke in _GLYPHS[letter]:
            previous = None
            for u, v in stroke:
                point = (x0 + height * u, y0 + height * v, z)
                if previous is not None:
                    # Very small signs use fewer facets to respect the minimum part length.
                    if hypot(point[0] - previous[0], point[1] - previous[1]) < 0.05:
                        continue
                    s.rod("Sign tube", previous, point, depth, color, material)
                if point not in joints:
                    s.box(
                        "Sign bend",
                        *point,
                        depth,
                        depth,
                        depth,
                        color,
                        material,
                        shape="Ball",
                    )
                    joints.add(point)
                previous = point
