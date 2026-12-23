"""Closed, crowned upholstery surfaces in the local frame of a furniture kit."""

from functools import lru_cache
from itertools import pairwise
from math import cos, sin, sqrt


def _closed_loft(start, rings, end):
    """Join consistently wound contours and close the two crowns."""
    left, right = rings[0], rings[-1]
    faces = []
    for i in range(len(left)):
        j = (i + 1) % len(left)
        faces.extend((start, left[j], left[i], end, right[i], right[j]))
        for a, b in pairwise(rings):
            faces.extend((a[i], a[j], b[i], b[i], a[j], b[j]))
    return tuple(faces)


def _cushion(toss):
    """Pinched seam around a filled pillow, with the lower edge sat flat.

    The crown falls away at the seam and the loose corners stand above the
    fill. Work in the kit's local frame so leaning cushions also turn with it.
    """
    outline = (
        (0.495, 0.03),
        (0.455, 0.33),
        (0.48, 0.48),
        (0.26, 0.445),
        (0.035, 0.41),
        (-0.25, 0.46),
        (-0.485, 0.475),
        (-0.46, 0.27),
        (-0.49, -0.055),
        (-0.47, -0.34),
        (-0.435, -0.455),
        (-0.28, -0.5),
        (0, -0.499),
        (0.285, -0.5),
        (0.435, -0.45),
        (0.45, -0.33),
    )

    # Shorten the diagonals of the filling so the corners pinch to points.
    def vertex(x, y, z):
        if toss:
            return x, y, z - 0.34 * y
        return x, z, -y

    def fill(side):
        result = []
        for x, y in outline:
            pinch = abs(x * y)
            width = 0.90 - 0.72 * pinch
            height = (0.88 if y > 0 else 0.965) - 0.77 * pinch
            depth = 0.30 - 0.52 * pinch
            result.append(vertex(x * width, y * height, side * depth))
        return result

    seam = [vertex(x, y, 0) for x, y in outline]
    return _closed_loft(
        vertex(0, 0, -0.5), (fill(-1), seam, fill(1)), vertex(0, 0, 0.5)
    )


@lru_cache(maxsize=3)
def bed_linen(name):
    """Lay closed cloth sections over the mattress and break at both edges.

    All three layers follow the same stations and folds in bed-local studs.
    At the mattress edges the underside tucks in behind the falling fabric.
    """
    from ..solids import _volume

    runner = name == "Throw"
    turn = name == "Turnback"
    if runner:
        rows = (1.88, 2.7, 3.48)
    elif turn:
        rows = (-1.81, -1.13, -0.74)
    else:
        rows = (-1.92, -0.95, -0.32, 1.15, 1.88, 3.48, 3.86, 4.09)

    # distance from center, surface, underside, outward normal
    stations = [(x, 2.16, 1.73, 0) for x in (0, 0.91, 1.78, 2.36, 3.12)]
    stations.extend(((3.34, 2.08, 1.72, 0.44), (3.48, 1.88, 1.62, 0.88)))
    if turn:
        stations.pop()
    else:
        stations.append((3.55, 1.34, 1.31, 1))
    rings = []
    for index in range(1 - len(stations), len(stations)):
        x, y, under, tilt = stations[abs(index)]
        side = 1 if index >= 0 else -1
        x *= side
        upper = []
        for j, z in enumerate(rows):
            hem = j == 0 or j == len(rows) - 1
            wave = 0.036 * sin(3.93 * x + 0.41 * z) + 0.014 * cos(7 * x - z)
            crease = 0.024 * sin(4.1 * z + x) * tilt
            if runner:
                rise = 0.065 if hem else 0.10
            elif turn:
                rise = 0.093 if hem else 0.22
            else:
                rise = -0.16 if hem else 0
            top = y + wave + (1 - tilt) * rise
            if runner and tilt == 1:
                top -= 0.2
            # The hem rolls down towards the bed. Preserve the full width
            # of the side fold so the lining stays behind the visible face.
            outside = x + side * (crease + tilt * max(0, rise))
            edge = z + 0.018 * sin(2.65 * x + z) if runner or turn else z
            upper.append((outside, top, edge))
        lower = []
        for a, b, c in (upper[-1], upper[0]):
            if runner or turn:
                lower.append((a - side * tilt * 0.065, b - 0.07, c))
            else:
                lower.append((x - side * tilt * 0.108, under, c))
        rings.append(upper + lower)

    def center(edge):
        a, b = edge[0], edge[-2]
        return tuple((p + q) / 2 for p, q in zip(a, b, strict=True))

    faces = _closed_loft(center(rings[0]), rings, center(rings[-1]))
    return _volume(
        name,
        faces,
        "286B6C" if runner else "FFF5E9" if turn else "F2E9DA",
        "Fabric",
        "SweptProfile",
        role="furniture",
        instance_key=name,
        material_id="print_atlas" if runner else "Fabric",
        print_cell=26 if runner else None,
    )


@lru_cache(maxsize=64)
def padding(name, w, h, d, rake=0):
    """Loft 12-point rounded profiles, sharing a normalized mesh between repeats.

    Each quarter of the cross-section turns through two 30-degree facets between
    the broad faces. Round the ends as well as the front edge by reducing both
    profile dimensions at the shoulders and bringing them to a central crown.
    """
    if name in ("Accent pillow", "Pillow", "Bolster"):
        return _cushion(h >= d)
    span, height, depth = w, h, d
    radius = min(height, depth) * (0.46 if name == "Rolled arm" else 0.38)
    inset, shrink = radius * 0.19, radius * 0.12

    def vertex(x, y, z):
        if name in ("Rolled arm", "Back bolster") and z:
            # Round the corners in plan as well as the cross section.
            turn = 0.42 if name == "Rolled arm" else 0.14
            x -= (1 if x > 0 else -1) * turn * abs(z)
        if name == "Seat cushion" and z < 0 and y > 0:
            # Compress the rear edge under the throw pillows.
            y *= 0.87
        # Rake the backrest toward the wall, keeping the full pad in its slot.
        z = z * (1 - abs(rake) / d) - y * rake / h
        return (x / w, y / h, z / d)

    def ring(x, reduction):
        a, b = height / 2 - reduction, depth / 2 - reduction
        r = radius - reduction
        # Intersections of consecutive tangent lines to the rounded profile.
        t = r * (sqrt(3) - 1) / 2
        arc = [(a, b - r), (a - t, b - t), (a - r, b)]
        points = []
        for sy, sz in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
            for y, z in arc if sy == sz else reversed(arc):
                points.append(vertex(x, sy * y, sz * z))
        return points

    reach = span / 2 - inset
    if name in ("Rolled arm", "Back bolster"):
        rings = (ring(-reach, 0), ring(reach, 0))
    else:
        rings = (ring(-reach, shrink), ring(0, 0), ring(reach, shrink))
    start, end = vertex(-span / 2, 0, 0), vertex(span / 2, 0, 0)
    return _closed_loft(start, rings, end)
