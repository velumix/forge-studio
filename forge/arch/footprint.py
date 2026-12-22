"""Immutable XZ floor outlines. Positive Z is the street-facing (south) side."""

from dataclasses import dataclass
from math import cos, hypot, isfinite, pi, sin, tau

from shapely import Polygon as Shape
from shapely import contains_xy

Point = tuple[float, float]
Ring = tuple[Point, ...]
EPS = 1e-8


def _check(*lengths):
    for value in lengths:
        if type(value) not in (int, float) or not isfinite(value) or value <= 0:
            raise ValueError("Footprint dimensions must be positive and finite")


def edges(ring):
    return zip(ring, ring[1:] + ring[:1], strict=True)


def _area(ring):
    return 0.5 * sum(x * v - z * u for (x, z), (u, v) in edges(ring))


def _ring(raw, *, hole=False):
    pts = tuple((float(x), float(z)) for x, z in raw)
    if pts and pts[0] == pts[-1]:
        pts = pts[:-1]
    if not 3 <= len(pts) <= 512 or not all(isfinite(p) for xy in pts for p in xy):
        raise ValueError("A footprint needs 3–512 finite points per ring")
    area = _area(pts)
    if abs(area) < EPS:
        raise ValueError("A footprint needs positive area")
    if any(hypot(a[0] - b[0], a[1] - b[1]) < EPS for a, b in edges(pts)):
        raise ValueError("Zero-length footprint edge")
    return pts[::-1] if (area < 0) != hole else pts


def _inset(ring, distances):
    # Shift each directed edge to its left. Intersect adjacent offset lines to
    # obtain miter joints, including reentrant corners and clockwise holes.
    lines = []
    for (x, z), (u, v) in edges(ring):
        length = hypot(u - x, v - z)
        a, b = (z - v) / length, (u - x) / length
        dx = distances["west" if a > 0 else "east"]
        dz = distances["north" if b > 0 else "south"]
        lines.append((a, b, a * a * dx + b * b * dz))
    result = []
    for i, (x, z) in enumerate(ring):
        a, b, d = lines[i - 1]
        c, e, f = lines[i]
        det = a * e - b * c
        if abs(det) < EPS:
            if a * c + b * e < 0:
                raise ValueError("Invalid fold in footprint")
            result.append((x + d * a, z + d * b))
        else:
            result.append((x + (d * e - b * f) / det, z + (a * f - d * c) / det))
    for (a, b), (u, v) in zip(edges(ring), edges(result), strict=True):
        if (b[0] - a[0]) * (v[0] - u[0]) + (b[1] - a[1]) * (v[1] - u[1]) <= EPS:
            raise ValueError("Setback collapses a footprint edge")
    return tuple(result)


@dataclass(frozen=True)
class Footprint:
    """Outer boundary counterclockwise in XZ with clockwise courtyard rings."""

    points: Ring
    holes: tuple[Ring, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "points", _ring(self.points))
        object.__setattr__(
            self, "holes", tuple(_ring(h, hole=True) for h in self.holes)
        )
        if not self._polygon.is_valid:
            raise ValueError(
                "A footprint must be simple with disjoint interior courtyards"
            )

    @property
    def _polygon(self):
        return Shape(self.points, self.holes)

    @property
    def bounds(self):
        x, z = zip(*self.points, strict=True)
        return min(x), min(z), max(x), max(z)

    @property
    def width(self):
        return self.bounds[2] - self.bounds[0]

    @property
    def depth(self):
        return self.bounds[3] - self.bounds[1]

    @property
    def center(self):
        x, z, u, v = self.bounds
        return (x + u) / 2, (z + v) / 2

    @property
    def area(self):
        return _area(self.points) + sum(map(_area, self.holes))

    def contains(self, x, z):
        return bool(contains_xy(self._polygon, x, z))

    def translated(self, dx, dz):
        def shift(ring):
            return tuple((x + dx, z + dz) for x, z in ring)

        return Footprint(shift(self.points), tuple(map(shift, self.holes)))

    def inset(self, distance):
        if isinstance(distance, dict):
            return self.setback(**distance)
        return self.setback(distance)

    def setback(self, distance=0, **sides):
        offsets = dict.fromkeys(("north", "south", "east", "west"), distance)
        if sides.keys() - offsets.keys():
            raise ValueError("Setback sides must be north, south, east or west")
        offsets.update(sides)
        if not all(type(v) in (int, float) and isfinite(v) for v in offsets.values()):
            raise ValueError("Setbacks must be finite")
        if not any(offsets.values()):
            return self
        if len(set(offsets.values())) == 1:
            # A uniform inset can legitimately swallow a small corner chamfer.
            polygon = self._polygon.buffer(-offsets["north"], join_style="mitre")
            if polygon.is_empty or not isinstance(polygon, Shape):
                raise ValueError("Setback collapses or splits the footprint")
            return Footprint(
                polygon.exterior.coords, tuple(h.coords for h in polygon.interiors)
            )
        return Footprint(
            _inset(self.points, offsets), tuple(_inset(h, offsets) for h in self.holes)
        )

    def attach(self, parent, edge, align="center", overlap=0, offset=0):
        """Place this wing against a parent. Offset is along +X or +Z."""
        parent = getattr(parent, "footprint", parent)
        if edge not in ("north", "south", "east", "west", "top"):
            raise ValueError(f"Unknown attachment edge {edge!r}")
        if align not in ("center", "front", "back", "left", "right"):
            raise ValueError(f"Unknown alignment {align!r}")
        if not isfinite(overlap) or overlap < 0 or not isfinite(offset):
            raise ValueError("Expected finite offset and nonnegative overlap")
        delta = [a - b for a, b in zip(parent.center, self.center, strict=True)]
        if align != "center":
            i = {"left": 0, "back": 1, "right": 2, "front": 3}[align]
            delta[i % 2] = parent.bounds[i] - self.bounds[i]
        axis = int(edge in ("north", "south", "top"))
        delta[1 - axis] += offset
        if edge != "top":
            sign = 1 if edge in ("south", "east") else -1
            # First contact is the maximum separation between two linear
            # edge profiles on their common span. This also fits chamfers.
            gap = _contact(parent.points, self.points, axis, sign, delta[1 - axis])
            delta[axis] = sign * (gap - overlap)
        return self.translated(*delta)

    @staticmethod
    def rect(width, depth):
        _check(width, depth)
        x, z = width / 2, depth / 2
        return Footprint(((-x, -z), (x, -z), (x, z), (-x, z)))

    @staticmethod
    def rounded_rect(width, depth, corner_radius=4, corner_segments=4):
        _check(width, depth, corner_radius)
        if type(corner_segments) is not int or not 1 <= corner_segments <= 127:
            raise ValueError("Expected 1–127 segments per corner")
        x, z = width / 2 - corner_radius, depth / 2 - corner_radius
        if min(x, z) < 0:
            raise ValueError("Corner radius exceeds half the shortest edge")
        points = []
        for i, (cx, cz) in enumerate(((x, z), (-x, z), (-x, -z), (x, -z))):
            for j in range(corner_segments + 1):
                angle = (i + j / corner_segments) * pi / 2
                p = (
                    cx + corner_radius * round(cos(angle), 14),
                    cz + corner_radius * round(sin(angle), 14),
                )
                if not points or points[-1] != p:
                    points.append(p)
        return Footprint(tuple(points))

    @staticmethod
    def chamfer_rect(width, depth, chamfer=4):
        return Footprint.rounded_rect(width, depth, chamfer, 1)

    @staticmethod
    def l_shape(width, depth, wing_depth):
        _check(width - wing_depth, depth - wing_depth, wing_depth)
        x, z, d = width / 2, depth / 2, wing_depth
        return Footprint(
            ((-x, -z), (x, -z), (x, d - z), (d - x, d - z), (d - x, z), (-x, z))
        )

    @staticmethod
    def u_shape(width, depth, wing_depth):
        _check(width - 2 * wing_depth, depth - wing_depth, wing_depth)
        x, z, d = width / 2, depth / 2, wing_depth
        return Footprint(
            (
                (-x, -z),
                (x, -z),
                (x, z),
                (x - d, z),
                (x - d, d - z),
                (d - x, d - z),
                (d - x, z),
                (-x, z),
            )
        )

    @staticmethod
    def h_shape(width, depth, wing_depth):
        _check(width - 2 * wing_depth, depth - wing_depth, wing_depth)
        x, z, d = width / 2, depth / 2, wing_depth
        k = d / 2
        return Footprint(
            (
                (-x, -z),
                (d - x, -z),
                (d - x, -k),
                (x - d, -k),
                (x - d, -z),
                (x, -z),
                (x, z),
                (x - d, z),
                (x - d, k),
                (d - x, k),
                (d - x, z),
                (-x, z),
            )
        )

    @staticmethod
    def courtyard(width, depth, wing_depth):
        _check(wing_depth)
        inner = Footprint.rect(width - 2 * wing_depth, depth - 2 * wing_depth)
        return Footprint(Footprint.rect(width, depth).points, (inner.points,))

    @staticmethod
    def ellipse(width, depth, segments=24):
        _check(width, depth)
        if type(segments) is not int or not 3 <= segments <= 512:
            raise ValueError("Expected 3–512 ellipse segments")
        return Footprint(
            tuple(
                (
                    width / 2 * cos(i * tau / segments),
                    depth / 2 * sin(i * tau / segments),
                )
                for i in range(segments)
            )
        )

    @staticmethod
    def circle(radius, segments=16):
        return Footprint.ellipse(radius * 2, radius * 2, segments)

    @staticmethod
    def octagon(radius):
        return Footprint.circle(radius, 8)

    @staticmethod
    def polygon(points, holes=()):
        return Footprint(points, holes)


def _contact(parent, child, axis, sign, offset):
    def segments(ring, shift):
        for a, b in edges(ring):
            lo, hi = a[1 - axis] + shift, b[1 - axis] + shift
            if abs(hi - lo) > EPS:
                m = sign * (b[axis] - a[axis]) / (hi - lo)
                yield min(lo, hi), max(lo, hi), m, sign * a[axis] - m * lo

    best = None
    for a, b, m, c in segments(parent, 0):
        for u, v, n, d in segments(child, offset):
            lo, hi = max(a, u), min(b, v)
            if hi <= lo:
                continue
            gap = max((m - n) * lo, (m - n) * hi) + c - d
            best = gap if best is None else max(best, gap)
    if best is None:
        raise ValueError("Offset leaves no common span between the two wings")
    return best


Rect = Footprint.rect
RoundedRect = Footprint.rounded_rect
ChamferRect = Footprint.chamfer_rect
LShape = Footprint.l_shape
UShape = Footprint.u_shape
HShape = Footprint.h_shape
Courtyard = Footprint.courtyard
Circle = Footprint.circle
Ellipse = Footprint.ellipse
Octagon = Footprint.octagon
Polygon = Footprint.polygon
attach = Footprint.attach
