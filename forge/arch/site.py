"""Parcel layout, perimeter streets, cafés and service yards in world studs."""

from dataclasses import dataclass
from math import atan2, cos, degrees, floor, hypot, isfinite, radians, sin, tau
from random import Random

IRON = "334146"
BRASS = "CAA16A"
STONE = "D6CFC1"
TEAL = "185459"
GRADE = 0.96
EDGES = {"south": 0, "east": 90, "north": 180, "west": -90}


class _Kit:
    """A reusable bottom-center pivot. Positive local Z faces the street."""

    def __init__(self, node, x, y, z, yaw=0, role="kit_instance"):
        self.node = node
        self.x, self.y, self.z = x, y, z
        self.yaw, self.role = yaw, role
        self.c, self.s = cos(radians(yaw)), sin(radians(yaw))

    def point(self, x, y, z):
        return (
            self.x + x * self.c + z * self.s,
            self.y + y,
            self.z + z * self.c - x * self.s,
        )

    def at(self, x, y, z, yaw=0):
        return type(self)(self.node, *self.point(x, y, z), self.yaw + yaw, self.role)

    def box(
        self,
        name,
        x,
        y,
        z,
        w,
        h,
        d,
        color,
        material="Metal",
        *,
        rotation=(0, 0, 0),
        role=None,
        **options,
    ):
        rx, ry, rz = rotation
        return self.node.box(
            name,
            *self.point(x, y, z),
            w,
            h,
            d,
            color,
            material,
            rotation=(rx, ry + self.yaw, rz),
            role=role or self.role,
            instance_key=None if role in ("roof", "exterior_shell") else name,
            **options,
        )

    def rod(self, name, a, b, diameter, color, material="Metal"):
        return self.node.rod(
            name,
            self.point(*a),
            self.point(*b),
            diameter,
            color,
            material,
            role=self.role,
            instance_key=name,
        )

    def round(self, name, x, y, z, diameter, h, color, material="Metal"):
        return self.box(
            name,
            x,
            y,
            z,
            h,
            diameter,
            diameter,
            color,
            material,
            shape="Cylinder",
            rotation=(0, 0, 90),
        )


@dataclass(frozen=True)
class Parcel:
    name: str
    x: float
    z: float
    width: float
    depth: float

    def place(self, footprint, *, front_setback=5, side_setback=3):
        """Return the origin aligning the footprint's south edge with the setback."""
        xs, zs = zip(*footprint.points, strict=True)
        if min(front_setback, side_setback) < 0 or (
            max(xs) - min(xs) + 2 * side_setback > self.width
            or max(zs) - min(zs) + front_setback > self.depth
        ):
            raise ValueError(f"Footprint exceeds setbacks on {self.name}")
        return (
            self.x - (max(xs) + min(xs)) / 2,
            self.z + self.depth / 2 - front_setback - max(zs),
        )


def _lamp(k):
    for name, y, h, d, color in (
        ("Fluted base", 0.48, 0.96, 0.82, IRON),
        ("Brass footing", 1.03, 0.14, 0.85, BRASS),
        ("Streetlight", 6.55, 11, 0.27, IRON),
        ("Lamp collar", 12.03, 0.22, 0.43, BRASS),
        ("Lantern cup", 12.27, 0.31, 0.62, IRON),
        ("Opal globe", 13.06, 1.32, 1.01, "FFE2A3"),
        ("Lantern lid", 13.78, 0.18, 1.37, IRON),
        ("Lantern cap", 13.97, 0.21, 0.72, BRASS),
    ):
        k.round(name, 0, y, 0, d, h, color, "Neon" if name == "Opal globe" else "Metal")
    for a in (0, 90, 180, 270):
        k.at(0, 0, 0, a).box("Cage", 0, 13.09, 0.52, 0.07, 1.34, 0.07, IRON)
    k.node.light("Promenade", k.point(0, 13.05, 0), "FFE1A1", range=19, brightness=1.45)


def _bollard(k, color=IRON):
    k.round("Bollard foot", 0, 0.1, 0, 0.8, 0.2, IRON)
    k.round("Bollard", 0, 1.56, 0, 0.52, 2.82, color)
    k.round("Safety band", 0, 2.61, 0, 0.56, 0.21, BRASS if color == IRON else IRON)
    k.round("Bollard cap", 0, 3.03, 0, 0.61, 0.16, IRON)


def _hydrant(k):
    red = "B53921"
    for y, d, h in [
        (0.12, 1.29, 0.24),
        (1.35, 0.85, 2.46),
        (2.57, 1.13, 0.17),
        (2.76, 0.8, 0.23),
        (2.96, 0.33, 0.17),
    ]:
        k.round("Hydrant", 0, y, 0, d, h, red)
    for a in (0, 90, -90):
        port = k.at(0, 1.7, 0, a)
        port.rod("Hydrant port", (0, 0, 0.28), (0, 0, 0.71), 0.59, red)
        port.rod("Capscrew", (0, 0, 0.71), (0, 0, 0.87), 0.24, "8B281D")


def _bench(k):
    for x in (-2.75, 2.75):
        k.box("Bench leg", x, 1, 0, 0.25, 2, 1.55, IRON)
        k.box("Bench upright", x, 2.57, -0.87, 0.22, 2.62, 0.23, IRON)

    # Ease only the edges facing the sitter. A six-point section adds
    # eight triangles per board and leaves both mounting faces flat.
    def slat(name, y, z, profile, color):
        k.node.sweep(
            name,
            profile,
            [k.point(x, y, z) for x in (-3.3, 3.3)],
            color,
            "Wood",
            role=k.role,
            instance_key=name,
        )

    seat = [(-0.2, 0), (0.2, 0), (0.2, 0.16), (0.16, 0.2), (-0.16, 0.2), (-0.2, 0.16)]
    back = [
        (-0.075, 0.04),
        (-0.035, 0),
        (0.075, 0),
        (0.075, 0.44),
        (-0.035, 0.44),
        (-0.075, 0.4),
    ]
    for i in range(4):
        slat(
            "Slatted seat",
            1.96,
            -0.69 + i * 0.46,
            seat,
            "996342" if i % 2 else "A06945",
        )
    for i in range(3):
        slat(
            "Slatted back",
            2.34 + i * 0.5,
            -0.73,
            back,
            "B0774E" if i != 1 else "A76D46",
        )
    # Seat.LookVector is -Z. The board kit faces +Z away from the backrest.
    k.node.interactive(
        "Seat",
        "Promenade bench",
        k.point(0, 2.15, 0),
        (5.8, 0.18, 1.6),
        yaw=(k.yaw + 180) % 360,
    )


def _planter(k, rng, width):
    from .planters import stone_planter

    stone_planter(k, rng, width)


def _parasol_panel(k, cloth):
    """Pitch both faces of the canvas from the edge to a common ridge point."""
    from ..solids import _volume

    span, rise = 4.45, 0.64
    hem = (span * cos(tau / 12), 0, span * sin(tau / 12))
    base = [(0, rise, 0), (span, 0, 0), hem]
    top = [(x, y + 0.067, z) for x, y, z in base]
    faces = [base, top[::-1]]
    for i in range(3):
        a, b, c, d = base[i - 1], top[i - 1], top[i], base[i]
        faces.extend([(a, b, c), (c, d, a)])
    panel = _volume(
        "Parasol panel",
        faces,
        cloth,
        "Fabric",
        "SweptProfile",
        role=k.role,
        rotation=(0, k.yaw, 0),
        instance_key="Parasol panel",
    )
    panel.position = k.point(*panel.position)
    k.node.add(panel)
    k.box(
        "Parasol rib",
        span / 2,
        rise / 2 - 0.027,
        0,
        hypot(span, rise),
        0.075,
        0.07,
        BRASS,
        rotation=(0, 0, -degrees(atan2(rise, span))),
    )


def _cafe(k, rng, color):
    from .tableware import espresso

    k.round("Café stand", 0, 0.11, 0, 1.72, 0.22, IRON)
    k.round("Pedestal", 0, 1.46, 0, 0.28, 2.51, IRON)
    k.round("Café bistro table", 0, 2.8, 0, 3, 0.2, "F2E4C9", "Limestone")
    k.round("Parasol mast", 0, 5.77, 0, 0.135, 5.74, BRASS)
    # Alternating triangular fabric panels meet at a raised brass boss.
    for i in range(12):
        cloth = color if i % 2 else "FFF4DA"
        _parasol_panel(k.at(0, 7.97, 0, -30 * i), cloth)
        k.at(0, 0, 0, 75 - 30 * i).box(
            "Striped valance", 0, 7.84, 4.29, 2.31, 0.46, 0.096, cloth, "Fabric"
        )
    k.round("Parasol boss", 0, 8.65, 0, 0.53, 0.38, BRASS)
    for a in (-90, 90):
        chair = k.at(2.82 if a < 0 else -2.82, 0, 0, a + rng.uniform(-5, 5))
        for x in (-0.71, 0.71):
            chair.box("Chair front leg", x, 0.94, 0.66, 0.14, 1.88, 0.14, IRON)
            chair.box("Chair back leg", x, 1.81, -0.66, 0.14, 3.62, 0.14, IRON)
        chair.box("Rattan seat", 0, 1.94, 0, 1.76, 0.21, 1.64, "BE8C59", "Wood")
        for y in (2.81, 3.39):
            chair.box("Café backrest", 0, y, -0.69, 1.7, 0.4, 0.15, "BF9463", "Wood")
    for x in (-0.73, 0.75):
        espresso(k.at(x, 2.9, 0.33, -23 if x > 0 else 164))


def _service(k, opening=None):
    k.box(
        "Delivery stoop",
        0,
        0.16,
        1.46,
        7.7,
        0.32,
        2.92,
        "A6A196",
        "Concrete",
        collide=True,
    )
    if not opening:
        k.box("Service door", 0, 4.63, 0.16, 4.64, 8.62, 0.28, "4B6569")
        k.box("Door lintel", 0, 9.31, 0.2, 5.05, 0.22, 0.43, IRON)
        k.box("Kick plate", 0, 1, 0.35, 4.38, 1.18, 0.09, "929896")
        k.box("Lever", -1.67, 4.2, 0.48, 0.67, 0.14, 0.31, "C1BAB0")
    # When a door already exists the facade owns its leaf, frame and hinge.
    for side in (-1, 1):
        if not opening:
            k.box("Steel door frame", 2.41 * side, 4.77, 0.22, 0.21, 8.92, 0.47, IRON)
        _bollard(k.at(4.58 * side, 0, 2.63), "E7AD38")
    k.box("Rain hood", 0, 9.81, 1.24, 6.7, 0.19, 2.48, "526467")
    k.box("Security lamp", 0, 9.47, 0.8, 1.32, 0.42, 0.46, "FFE5BF", "Neon")
    for i in range(-2, 3):
        k.box("Security cage", i * 0.29, 9.47, 1.06, 0.073, 0.57, 0.09, IRON)
    k.node.light("Delivery bay", k.point(0, 9.28, 1.1), "FFCD88", range=12)
    for i in range(3):
        meter = k.at(6.3 + i * 1.66, 0, 0)
        meter.box("Electrical meter", 0, 5, 0.44, 1.46, 2.13, 0.81, "788889")
        meter.rod("Meter dial", (0, 5, 0.84), (0, 5, 1.15), 0.91, "C7CEBA")
        meter.box("Meter index", 0, 5.09, 1.17, 0.54, 0.16, 0.07, IRON)
        for start, end in ((0.17, 3.95), (6, 11.3)):
            meter.rod("Conduit", (0, start, 0.22), (0, end, 0.22), 0.21, "748084")
    k.box("Electrical trunk", 7.96, 11.4, 0.25, 5.4, 0.35, 0.49, "677678")


def _dumpster(k):
    for side in (-1, 1):
        k.box("Enclosure wing", side * 5, 2, 0, 0.52, 4, 6.75, "AC9279", "Concrete")
        k.box(
            "Enclosure cap", side * 5, 4.12, 0, 0.68, 0.24, 6.91, "B6AB9A", "Concrete"
        )
        for z in (-1.59, 1.59):
            k.round("Caster", side * 3.05, 0.28, z, 0.58, 0.56, IRON)
    k.box("Dumpster", 0, 2.22, 0, 7.7, 3.4, 4.17, "34665A", collide=True)
    k.box("Dumpster rim", 0, 4.03, 0, 7.97, 0.22, 4.43, "285447")
    for x in (-1.99, 1.99):
        k.box("Dumpster lid", x, 4.3, 0, 3.95, 0.32, 4.48, IRON)
        for i in range(-2, 3):
            k.box("Lid rib", x + i * 0.72, 4.5, 0, 0.13, 0.13, 4.25, "455054")
    for i in range(-2, 3):
        k.box("Pressed steel", i * 1.76, 2.22, 2.11, 0.14, 3.3, 0.18, "397A67")
    k.box(
        "Waste label",
        0,
        2.53,
        2.22,
        2.1,
        0.75,
        0.06,
        "E3DABC",
        "SmoothPlastic",
        role="decal",
    )


class Site:
    """A buildable pad at grade. Perimeter roads extend outside its dimensions."""

    def __init__(self, graph, width, depth, *, seed=None):
        if not all(isfinite(d) and 1 <= d <= 2048 for d in (width, depth)):
            raise ValueError("Invalid site dimensions")
        self.width, self.depth = width, depth
        self.graph, self.node = graph, graph.site
        self.rng = Random(graph.seed if seed is None else seed)
        self.parcels = {}
        self.roads = {}
        self._palm_wells = []
        self._street_space = []
        self.node.box(
            "Terrain pad",
            0,
            GRADE / 2,
            0,
            width,
            GRADE,
            depth,
            "A69F95",
            "Pavement",
            collide=True,
        )

    def add_parcel(self, name, x, z, width, depth):
        if not name or name in self.parcels:
            raise ValueError("Parcel names must be non-empty and distinct")
        if not (
            width > 0
            and depth > 0
            and 2 * abs(x) + width <= self.width + 0.0001
            and 2 * abs(z) + depth <= self.depth + 0.0001
        ):
            raise ValueError(f"Parcel {name} lies outside the site")
        if any(
            2 * abs(p.x - x) < p.width + width - 0.0001
            and 2 * abs(p.z - z) < p.depth + depth - 0.0001
            for p in self.parcels.values()
        ):
            raise ValueError("Parcels overlap")
        self.parcels[name] = Parcel(name, x, z, width, depth)
        return self

    def grid(self, columns, rows, *, gap=8):
        """Divide a district into named, non-overlapping building parcels."""
        if not all(type(n) is int and n >= 1 for n in (columns, rows)) or gap < 0:
            raise ValueError("Expected positive grid dimensions and non-negative gap")
        w = (self.width - gap * (columns - 1)) / columns
        d = (self.depth - gap * (rows - 1)) / rows
        for i in range(rows):
            for j in range(columns):
                self.add_parcel(
                    f"{i + 1}-{j + 1}",
                    (j - (columns - 1) / 2) * (w + gap),
                    (i - (rows - 1) / 2) * (d + gap),
                    w,
                    d,
                )
        return self

    def place(self, name, footprint, **setbacks):
        return self.parcels[name].place(footprint, **setbacks)

    def _reserve(self, x, z, w, d, clear):
        """Keep curb furniture clear of earlier props and all entrance paths."""
        if 2 * abs(x) + w > self.width or 2 * abs(z) + d > self.depth:
            return False
        if clear is not None and not clear(x, z, w, d):
            return False
        if any(
            2 * abs(x - a) < w + width and 2 * abs(z - b) < d + depth
            for a, b, width, depth in self._street_space
        ):
            return False
        self._street_space.append((x, z, w, d))
        return True

    def add_road(
        self,
        side="south",
        *,
        width=24,
        sidewalk=8,
        lamps=True,
        crosswalks=True,
        clear=None,
    ):
        if side not in EDGES or side in self.roads:
            raise ValueError("Choose an unoccupied site edge")
        lateral = side in ("east", "west")
        length, span = (self.depth, self.width) if lateral else (self.width, self.depth)
        if not (8 <= width <= 2048 and 1 <= sidewalk <= span and length >= 12):
            raise ValueError("Insufficient street or sidewalk width")
        # A local XZ street simplifies cardinal road placement, including the
        # corners where perpendicular streets share one square intersection.
        row = _Kit(self.node, 0, 0, 0, EDGES[side]).at(0, 0, span / 2)
        row.box(
            "Road",
            0,
            0.25,
            width / 2,
            length,
            0.5,
            width,
            "42434A",
            "Asphalt",
            role="exterior_shell",
            collide=True,
        )
        for other, road_width in self.roads.items():
            if (other in ("east", "west")) != lateral:
                sign = round(sin(radians(EDGES[other] - EDGES[side])))
                row.box(
                    "Intersection",
                    sign * (length + road_width) / 2,
                    0.25,
                    width / 2,
                    road_width,
                    0.5,
                    width,
                    "42434A",
                    "Asphalt",
                    role="exterior_shell",
                    collide=True,
                )
        self.roads[side] = width
        walk = min(sidewalk, span / 2)
        # Leave adjacent paving a slight kerb reveal where two sidewalks meet.
        row.box(
            "Sidewalk",
            0,
            0.97 if lateral else 0.98,
            -walk / 2,
            length,
            0.08,
            walk,
            STONE,
            "Pavement",
        )
        stripe = length - 20 if crosswalks and length >= 32 else length
        for s in (-1, 1):
            row.box(
                "Double yellow",
                0,
                0.525,
                width / 2 + 0.26 * s,
                stripe,
                0.05,
                0.145,
                "E8BA57",
                "SmoothPlastic",
                role="decal",
            )
            for x in range(0, int(stripe / 2) - 5, 12):
                for sign in (-1, 1):
                    row.box(
                        "Lane dash",
                        sign * (x + 4),
                        0.525,
                        width * (0.5 + 0.29 * s),
                        4,
                        0.05,
                        0.14,
                        "E8E3D5",
                        role="decal",
                    )
        if crosswalks and length >= 32:
            # Protect the full width of each curb ramp and its approach.
            for sign in (-1, 1):
                ramp = row.at(sign * (length / 2 - 5.8), 0, -1.75)
                w, d = (3.5, 7) if lateral else (7, 3.5)
                self._street_space.append((ramp.x, ramp.z, w, d))
        if lamps:
            for i in range(max(1, round((length - 16) / 66))):
                for sign in (-1, 1):
                    along = min(max(3, length / 2 - 10.5), 16.5 + 33 * i)
                    for shift in (0, 6, -6, 10, -10):
                        if not 2 <= along + shift <= length / 2 - 2:
                            continue
                        lamp = row.at(sign * (along + shift), 1.02, -1.56)
                        if self._reserve(lamp.x, lamp.z, 1.5, 1.5, clear):
                            _lamp(lamp)
                            break
        gaps = []
        if crosswalks and length >= 32:
            for sign in (-1, 1):
                x = sign * (length / 2 - 5.8)
                gaps.append((x - 3.5, x + 3.5))
                row.box(
                    "Curb ramp",
                    x,
                    0.76,
                    1.5,
                    7,
                    0.52,
                    3,
                    STONE,
                    "Concrete",
                    shape="Wedge",
                    rotation=(0, 180, 0),
                    collide=True,
                )
                for i in range(1, int(width / 2) - 1):
                    row.box(
                        "Crosswalk",
                        x,
                        0.53,
                        2 * i + 2,
                        6.75,
                        0.06,
                        1.16,
                        "EAE5DB",
                        "SmoothPlastic",
                        role="decal",
                    )
                row.box("Tactile panel", x, 1.05, -0.8, 6.76, 0.07, 1.53, "D6A24E")
        start = -length / 2
        for end, nxt in [*gaps, (length / 2, length / 2)]:
            row.box(
                "Curb",
                (start + end) / 2,
                0.775,
                0.35,
                end - start,
                0.55,
                0.7,
                "C6BBAF",
                "Concrete",
                collide=True,
            )
            start = nxt
        for i in range(max(1, int(length // 38))):
            x = ((i + 0.5) / max(1, int(length // 38)) - 0.5) * length
            row.box("Storm grate", x, 0.53, 1.5, 3.5, 0.061, 1.18, IRON, role="decal")
            for j in range(-4, 5):
                row.box(
                    "Grate fin",
                    x + j * 0.36,
                    0.573,
                    1.5,
                    0.1,
                    0.05,
                    1,
                    "6E7573",
                    role="decal",
                )
        return self

    def add_plaza(self, *, steps=2, x=0, z=0, width=None, depth=None, benches=True):
        w, d = width or self.width * 0.6, depth or self.depth * 0.52
        if type(steps) is not int or not 0 <= steps <= 12 or min(w, d) <= 2.5 * steps:
            raise ValueError("Plaza is too small for those steps")
        for i in range(steps + 1):
            self.node.box(
                "Plaza",
                x,
                GRADE + 0.25 + 0.5 * i,
                z,
                w - 2.5 * i,
                0.5,
                d - 2.5 * i,
                STONE,
                "Limestone",
                collide=True,
            )
        if benches and w - 2.5 * steps > 14 and d - 2.5 * steps > 8:
            for s in (-1, 1):
                _bench(
                    _Kit(
                        self.node,
                        x + s * (w / 2 - 1.25 * steps - 2),
                        GRADE + 0.5 * (steps + 1),
                        z,
                        -s * 90,
                    )
                )
        return self

    def add_tree(self, x, z, kind="palm", *, size=1, y=GRADE, detail=False):
        from .botany import plant

        root = _Kit(self.node, x, y, z, role="foliage")
        plant(root, self.rng, kind, size, detail)
        if kind in ("palm", "oak", "cypress", "hedge") and y == GRADE:
            well = _Kit(self.node, x, y, z)
            width = max(0.5, min(4.6, 3.6 * size))
            depth = width
            if kind == "hedge":
                width, depth = max(0.5, 6.3 * size), max(0.5, 2.3 * size)

            def contour(inset):
                u, v = width / 2 - inset, depth / 2 - inset
                return [(x - u, z - v), (x + u, z - v), (x + u, z + v), (x - u, z + v)]

            self.node.extrude(
                "Tree well",
                contour(0),
                y,
                0.166,
                IRON,
                "Metal",
                holes=(contour(0.135),),
                role=well.role,
                instance_key="Tree well",
            )
            well.box(
                "Mulch",
                0,
                0.055,
                0,
                width - 0.27,
                0.11,
                depth - 0.27,
                "493428",
                "Ground",
            )
        return self

    def add_sign(
        self, text, x, y, z, *, width=12, height=3, yaw=0, kind="fascia_sign", neon=True
    ):
        from plugins._lettering import text as tubes

        if not text.strip() or kind not in (
            "vertical_blade",
            "marquee",
            "fascia_sign",
            "monument_sign",
            "billboard",
        ):
            raise ValueError("Unknown sign frame")
        sign = _Kit(self.node, x, y, z, yaw)
        depth = 4 if kind == "marquee" else 0.6
        index = self.node.metadata.get("signs", 0)
        self.node.metadata["signs"] = index + 1
        material = f"signage_{index}"
        sign.box(
            "Sign cabinet",
            0,
            0,
            -depth / 2,
            width,
            height,
            depth,
            TEAL,
            material_id=material,
        )
        for s in (-1, 1):
            sign.box(
                "Brass molding", 0, s * height / 2, 0, width + 0.18, 0.13, 0.19, BRASS
            )
            sign.box(
                "Brass return",
                s * width / 2,
                0,
                0,
                0.13,
                max(0.05, height - 0.13),
                0.19,
                BRASS,
            )
            if kind in ("billboard", "monument_sign"):
                h = y - height / 2 - GRADE
                if h > 0.1:
                    sign.box(
                        "Sign support",
                        s * width * 0.32,
                        -height / 2 - h / 2,
                        -depth / 2,
                        0.42,
                        h,
                        0.42,
                        IRON,
                    )
        self.node.interactive(
            "SurfaceGui",
            kind,
            (x, y, z),
            (width, height, 0.1),
            text=text,
            texture=material,
            yaw=yaw,
            neon=neon,
        )
        if kind == "vertical_blade":
            for side in (-1, 1):
                sign.box(
                    "Blade fin",
                    side * (width / 2 + 0.24),
                    0,
                    -0.24,
                    0.33,
                    height + 0.38,
                    0.71,
                    TEAL,
                )
                sign.box(
                    "Blade light",
                    side * (width / 2 + 0.24),
                    0,
                    0.15,
                    0.11,
                    height,
                    0.09,
                    "62DAD7",
                    "Neon",
                )
                for i in range(3):
                    sign.box(
                        "Blade step",
                        0,
                        side * (height / 2 + 0.49 + i * 0.71),
                        -0.28,
                        width * (0.92 - 0.23 * i),
                        0.72,
                        0.66,
                        TEAL,
                    )
                    sign.box(
                        "Blade bead",
                        0,
                        side * (height / 2 + 0.72 + i * 0.71),
                        0.095,
                        width * (0.95 - 0.23 * i),
                        0.11,
                        0.11,
                        BRASS,
                    )
                sign.box(
                    "Blade anchor",
                    0,
                    side * height * 0.33,
                    -1.83,
                    width * 0.68,
                    0.42,
                    2.47,
                    IRON,
                )
        vertical = kind == "vertical_blade"
        scale = (
            min(width / 1.1, height / (1.4 * len(text)))
            if vertical
            else min(height * 0.63, width / (len(text) + 1))
        )
        if (
            neon
            and scale >= 0.5
            and set(text.upper()) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ ")
        ):
            first = len(self.node.elements)
            tubes(
                sign,
                text,
                0,
                0,
                0.2,
                scale,
                "FF9975",
                vertical=vertical,
                depth=min(0.22, 0.13 * scale),
            )
            for part in self.node.elements[first:]:
                part.preview_only = True
                part.material_id = material
        return self

    def dress(self, wing, *, palms=True, cafe=True, detail=False, clear=None):
        """Leave a clear central approach, with café seating off to either side."""

        def free(x, z, width, depth):
            return clear is None or clear(x, z, width, depth)

        x0, rear, x1, front = wing.base.bounds
        center = (x0 + x1) / 2
        curb = self.depth / 2
        grade = 1.02 if "south" in self.roads else GRADE

        def fixture(build, x, inset, w, d, *, facing=0, approach=0):
            # Try the design position first, then nearby sidewalk slots.
            # A bench faces the buildings and needs knee and stand-up room.
            for shift in (0, -2, 2, -5, 5, -8, 8):
                at = x + shift
                if abs(at - center) < 4 + w / 2:
                    continue
                z = curb - inset
                if self._reserve(at, z - approach / 2, w, d + approach, clear):
                    build(_Kit(self.node, at, grade, z, facing))
                    return

        if curb - front < 4 or x1 - x0 < 16:
            raise ValueError("Insufficient space for the storefront apron")
        for sign in (-1, 1):
            if palms and curb - front >= 10:
                # Set tall palms beyond the corner piers so blade signs and
                # balconies stay legible from across the road.
                margin = self.width / 2 - abs(center) - (x1 - x0) / 2
                x = center + sign * min(
                    (x1 - x0) / 2 + 9, self.width / 2 - abs(center) - 3
                )
                z = min(front + 4.9, curb - 5.4)
                if free(x, z, 5, 5) and all(
                    (x - a) ** 2 + (z - b) ** 2 >= 13**2 for a, b in self._palm_wells
                ):
                    self._palm_wells.append((x, z))
                    self._street_space.append((x, z, 5, 5))
                    ring = _Kit(self.node, x, GRADE, z)
                    ring.round(
                        "Palm well", 0, 0.11, 0, 4.62, 0.22, "DAC9AD", "Concrete"
                    )
                    ring.round("Mulch", 0, 0.24, 0, 4.16, 0.08, "493428", "Ground")
                    self.add_tree(
                        x,
                        z,
                        y=GRADE + 0.28,
                        size=self.rng.uniform(0.86, 1.08),
                        detail=detail,
                    )
                if (
                    margin >= 12
                    and front - rear >= 24
                    and free(x, (front + rear) / 2, 6, 30)
                ):
                    for i in (-1, 1):
                        _planter(
                            _Kit(self.node, x, GRADE, (front + rear) / 2 + i * 10, 90),
                            self.rng,
                            9,
                        )
                    self.add_tree(x, (front + rear) / 2, "cypress", size=1.45)
            if cafe and curb - front >= 12 and x1 - x0 >= 46:
                for factor in (0.215, 0.365) if x1 - x0 > 61 else (0.31,):
                    x = center + sign * (x1 - x0) * factor
                    if not free(x, front + 5.53, 9, 9):
                        continue
                    self._street_space.append((x, front + 5.53, 8, 3.5))
                    _cafe(
                        _Kit(
                            self.node, x, GRADE, front + 5.53, self.rng.uniform(-5, 5)
                        ),
                        self.rng,
                        "159396" if factor > 0.3 else "EA5943",
                    )
            if x1 - x0 >= 32:
                if free(center + sign * 8.7, front + 2.28, 5.2, 3):
                    self._street_space.append(
                        (center + sign * 8.7, front + 2.28, 5.2, 3)
                    )
                    _planter(
                        _Kit(self.node, center + sign * 8.7, GRADE, front + 2.28),
                        self.rng,
                        5,
                    )
                for offset in (5.4, 10.8):
                    fixture(_bollard, center + sign * offset, 1.43, 1.1, 1.1)
            if x1 - x0 >= 46:
                fixture(
                    _bench,
                    center + sign * 21.5,
                    2.02,
                    7.6,
                    2.6,
                    facing=180,
                    approach=2.8,
                )
        fixture(_hydrant, x1 + 0.35, 1.6, 2, 2, facing=13)
        self.node.box(
            "Welcome mat",
            center,
            0.993,
            front + 1.86,
            8,
            0.061,
            3.7,
            "2F5551",
            "Fabric",
            role="decal",
        )
        return self

    def rear_alley(self, wing, *, door_x=None):
        x0, rear, x1, _ = wing.base.bounds
        width = x1 - x0
        depth = rear + self.depth / 2
        if depth < 4 or width < 18:
            raise ValueError("Insufficient space for a service alley")
        center = (x0 + x1) / 2
        self.node.box(
            "Service alley",
            center,
            0.985,
            rear - depth / 2,
            width,
            0.05,
            depth,
            "615F5A",
            "Asphalt",
            role="trim",
        )
        openings = wing.stories[0].metadata.get("openings", []) if wing.stories else ()
        opening = next(
            (
                o
                for o in openings
                if o["kind"] == "DoorOpening"
                and o["side"] == "north"
                and (door_x is None or abs(door_x - o["position"][0]) < 0.1)
            ),
            None,
        )
        door_x = (
            opening["position"][0] if opening else center if door_x is None else door_x
        )
        _service(_Kit(self.node, door_x, 1.01, rear, 180), opening)
        if width > 38 and depth >= 9:
            _dumpster(_Kit(self.node, x1 - 7, 1.01, rear - 5, 180))
        for n in range(1, floor(width / 10)):
            self.node.box(
                "Loading stripes",
                x0 + 10 * n,
                1.035,
                rear - depth * 0.75,
                0.14,
                0.05,
                depth * 0.45,
                "DBAF5B",
                role="decal",
                rotation=(0, -28, 0),
            )
        return self
