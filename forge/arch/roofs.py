"""Roof profiles and site-aware mechanical equipment over a wing's roof deck."""

from dataclasses import dataclass
from itertools import pairwise
from math import acos, atan2, ceil, cos, degrees, hypot, isfinite, pi, sin

from shapely import Polygon, box, prepare

from ..bevel import Bevel
from ..solids import arch_bead
from .footprint import edges
from .site import BRASS, IRON, STONE, TEAL, _Kit


@dataclass(frozen=True, kw_only=True)
class RoofSpec:
    color: str = "477D79"
    material: str = "patina_copper"
    height: float = 8

    def __post_init__(self):
        if not isfinite(self.height) or self.height <= 0:
            raise ValueError("Roof height must be positive")


@dataclass(frozen=True, kw_only=True)
class FlatParapet(RoofSpec):
    height: float = 3.7
    color: str = "F3E7D0"
    material: str = "smooth_plaster"
    access: tuple[float, float] | None = None
    hvac_units: int = 2
    skylights: int = 0
    vents: int = 3
    water_tower: bool = False
    solar_array: bool = False
    railing: bool = False
    pergola: bool = False

    def __post_init__(self):
        super().__post_init__()
        for count in (self.vents, self.skylights, self.hvac_units):
            if type(count) is not int or not 0 <= count <= 32:
                raise ValueError("Specify an equipment count from 0 through 32")
        if self.access is not None and (
            len(self.access) != 2 or not all(map(isfinite, self.access))
        ):
            raise ValueError("Roof access needs a world-space XZ pair")


@dataclass(frozen=True, kw_only=True)
class TerraceParapet(FlatParapet):
    railing: bool = True
    pergola: bool = True


@dataclass(frozen=True, kw_only=True)
class SteppedCrown(FlatParapet):
    tiers: int = 3
    spire: bool = True

    def __post_init__(self):
        super().__post_init__()
        if type(self.tiers) is not int or not 1 <= self.tiers <= 12:
            raise ValueError("Choose 1–12 crown tiers")


@dataclass(frozen=True, kw_only=True)
class Gable(RoofSpec):
    overhang: float = 1

    def __post_init__(self):
        super().__post_init__()
        if not isfinite(self.overhang) or self.overhang < 0:
            raise ValueError("Invalid roof overhang")


class Hip(Gable):
    """Four slopes meeting at a ridge or a single apex."""


class Mansard(Gable):
    """Four steep slopes surrounding a low, flat roof."""


class Shed(Gable):
    """Single slope rising southward."""


@dataclass(frozen=True, kw_only=True)
class Sawtooth(Gable):
    bays: int = 4

    def __post_init__(self):
        super().__post_init__()
        if type(self.bays) is not int or not 1 <= self.bays <= 32:
            raise ValueError("Choose 1–32 sawtooth bays")


@dataclass(frozen=True, kw_only=True)
class Dome(RoofSpec):
    lantern: bool = True


class BarrelVault(RoofSpec):
    """An elliptical vault with its barrel axis parallel to X."""


class Roof:
    flat_parapet = FlatParapet
    terrace_parapet = TerraceParapet
    gable = Gable
    hip = Hip
    mansard = Mansard
    shed = Shed
    stepped_crown = SteppedCrown
    dome = Dome
    barrel_vault = BarrelVault
    sawtooth_skylight = Sawtooth
    sawtooth_industrial = Sawtooth


def from_dict(spec):
    settings = dict(spec)
    kind = settings.pop("type", "flat_parapet")
    cls = vars(Roof).get(kind)
    if cls is None or kind.startswith("_"):
        raise ValueError(f"Unknown roof: {kind}")
    return cls(**settings)


def _parapet(node, fp, y, spec):
    for ring in (fp.points, *fp.holes):
        for (a, b), (u, v) in edges(ring):
            length = hypot(u - a, v - b)
            angle = degrees(atan2(b - v, u - a))
            h = spec.height if not spec.railing else spec.height * 0.38
            x, z = (a + u) / 2, (b + v) / 2
            node.box(
                "Parapet",
                x,
                y + h / 2,
                z,
                length + 0.12,
                h,
                0.83,
                spec.color,
                "Concrete",
                material_id=spec.material,
                rotation=(0, angle, 0),
                role="roof",
                collide=True,
            )
            # The shadow reveal under the projecting cornice separates the
            # upper facade from the lighter stepped coping above it.
            for label, level, height, depth, color, mat in (
                ("Shadow line", -0.32, 0.18, 1.47, TEAL, "Metal"),
                ("Crown cornice", 0.01, 0.48, 2.68, spec.color, "Limestone"),
                ("Coping seat", h - 0.04, 0.24, 1.17, spec.color, "Limestone"),
                ("Coping cap", h + 0.165, 0.17, 1.05, BRASS, "Metal"),
            ):
                node.box(
                    label,
                    x,
                    y + level,
                    z,
                    length + 0.18,
                    height,
                    depth,
                    color,
                    mat,
                    rotation=(0, angle, 0),
                    role="trim",
                )
            if spec.railing:
                rail = _Kit(node, x, y, z, angle)
                for rise in (0.9, 1.6, 2.25):
                    rail.box(
                        "Terrace rail", 0, h + rise, 0, length + 0.08, 0.14, 0.16, TEAL
                    )
                n = ceil(length / 4)
                for i in range(n):
                    rail.box(
                        "Rail post",
                        length * (i / n - 0.5),
                        h + 1.17,
                        0,
                        0.18,
                        2.3,
                        0.18,
                        TEAL,
                    )
                node.collider(
                    "Guardrail",
                    (x, y + h + 1.15, z),
                    (length, 2.3, 0.17),
                    rotation=(0, angle, 0),
                )


def _crown(k, spec, w, d):
    top = spec.height
    detailed = k.node.metadata.get("exterior_bevels")
    for i in range(spec.tiers):
        ratio = 1 - 0.61 * i / spec.tiers
        span, depth = w * ratio, d * ratio
        radius = min(0.77, span * 0.14, depth * 0.22) if detailed else 0
        k.box(
            "Stepped crown",
            0,
            top + 1.17,
            0,
            span,
            2.34,
            depth,
            spec.color,
            "Concrete",
            role="roof",
            bevel=Bevel(radius, "y", segments=5) if detailed else None,
        )
        k.box(
            "Crown stringcourse",
            0,
            top + 2.14,
            0,
            span + 0.57,
            0.32,
            depth + 0.38,
            TEAL,
            bevel=Bevel(radius + 0.19, "y", segments=5) if detailed else None,
        )
        k.box(
            "Crown coping",
            0,
            top + 2.33,
            0,
            span + 0.33,
            0.09,
            depth + 0.25,
            BRASS,
            bevel=Bevel(radius + 0.125, "y", segments=5) if detailed else None,
        )
        k.box(
            "Neon crown line",
            0,
            top + 2.15,
            depth / 2 + 0.23,
            span - 2 * radius if detailed else span + 0.39,
            0.13,
            0.11,
            "5DFFEE",
            "Neon",
        )
        for side in (-1, 1):
            for j in range(3):
                k.box(
                    "Reeded fin",
                    side * span * (0.32 + 0.063 * j),
                    top + 1,
                    depth / 2,
                    0.22,
                    2.01,
                    0.23,
                    BRASS,
                )
        top += 2.34
    k.box("Finial plinth", 0, top + 0.29, 0, w * 0.37, 0.58, d * 0.36, BRASS)
    if spec.spire:
        for n, (height, diameter) in enumerate(
            ((3.4, 1.42), (3.1, 0.79), (4.45, 0.27))
        ):
            k.round(
                "Spire",
                0,
                top + height / 2,
                0,
                diameter,
                height,
                TEAL if n == 0 else BRASS,
            )
            top += height
        k.box(
            "Aviation lamp", 0, top, 0, 0.51, 0.51, 0.51, "FF482D", "Neon", shape="Ball"
        )


def _access(k, spec):
    k.box(
        "Stair bulkhead",
        0,
        4.8,
        0,
        10,
        9.6,
        10,
        spec.color,
        "Concrete",
        role="roof",
        collide=True,
    )
    k.box("Access coping", 0, 9.77, 0, 10.66, 0.34, 10.66, TEAL)
    k.box("Access cap", 0, 10, 0, 10.32, 0.15, 10.32, "A19E8D")
    k.box("Roof access door", 0, 4, 5.09, 4.6, 8, 0.18, "657980")
    k.box("Roof lock", 1.66, 3.91, 5.27, 0.77, 0.17, 0.24, BRASS)
    k.box("Access awning", 0, 8.53, 5.8, 5.83, 0.27, 1.72, TEAL)
    k.box("Access light", 0, 8.3, 5.4, 1.24, 0.2, 0.39, "FFDCA2", "Neon")
    for side in (-1, 1):
        k.box("Door jamb", side * 2.47, 4.1, 5.19, 0.24, 8.2, 0.39, IRON)
        k.box("Roof grille", side * 5.04, 5.9, 0, 0.16, 2.72, 5.4, IRON)
        for i in range(6):
            k.box(
                "Grille louver",
                side * 5.14,
                4.8 + i * 0.45,
                0,
                0.18,
                0.12,
                5.2,
                "9DA094",
            )


def _chiller(k):
    k.box("Chiller curb", 0, 0.28, 0, 5.64, 0.56, 4.41, IRON)
    k.box("HVAC unit", 0, 2.1, 0, 6, 3.1, 4.67, "A7B4AF", collide=True)
    k.box("Chiller top", 0, 3.75, 0, 6.16, 0.26, 4.82, "C2C5BA")
    k.box("Condenser", 0, 2.2, 2.37, 5.57, 2.29, 0.17, "46585C")
    for i in range(7):
        k.box("Condenser grille", 0, 1.31 + 0.3 * i, 2.51, 5.58, 0.089, 0.09, "91A1A0")
    for x in (-1.46, 1.46):
        k.round("Impeller recess", x, 3.91, 0, 2.42, 0.11, IRON)
        for a in range(0, 180, 45):
            k.box(
                "Fan guard",
                x,
                3.99,
                0,
                2.25,
                0.061,
                0.092,
                "788281",
                rotation=(0, a, 0),
            )
        k.round("Fan motor", x, 4.06, 0, 0.52, 0.14, "99A19C")
    k.box("Electrical disconnect", 2.27, 2, -2.58, 1.1, 1.73, 0.57, "798481")
    k.box("HVAC label", 2.29, 2.31, -2.89, 0.66, 0.38, 0.069, "FFC343", role="decal")
    k.box("Return duct", -0.53, 1.45, -3.64, 2.48, 1.39, 2.8, "8B999D")
    k.box("Duct elbow", -0.53, 0.72, -4.28, 2.47, 1.44, 1.46, "82939C")


def _tank(k):
    for x in (-2.3, 2.3):
        for z in (-2.3, 2.3):
            k.box("Tank leg", x, 2.9, z, 0.35, 5.8, 0.35, IRON)
        for s in (-1, 1):
            k.rod("Steel brace", (x, 0.5, 2.3 * s), (x, 5.24, -2.3 * s), 0.18, IRON)
            k.rod("Steel brace", (2.3 * s, 0.5, x), (-2.3 * s, 5.24, x), 0.18, IRON)
    k.round("Water tower", 0, 10, 0, 8.14, 8.52, "986342", "WoodPlanks")
    for i in range(5):
        k.round("Hoop", 0, 6.14 + 1.88 * i, 0, 8.25, 0.16, IRON)
    for i in range(7):
        k.round("Tank roof", 0, 14.35 + 0.21 * i, 0, 8.82 - i * 1.29, 0.23, "687175")
    k.rod("Overflow pipe", (4.17, 0, 0), (4.17, 13.87, 0), 0.27, "977452")


def _pergola(k):
    for s in (-1, 1):
        for t in (-1, 1):
            k.box("Pergola post", s * 6.8, 4.55, t * 4.39, 0.39, 9.1, 0.39, TEAL)
        k.box("Pergola header", 0, 9, s * 4.4, 15.47, 0.63, 0.46, TEAL)
        k.box("Terrace lounge", s * 5.65, 1.1, 0, 2.12, 2.2, 7.31, STONE, "Fabric")
        k.box("Lounge back", s * 6.55, 2.32, 0, 0.52, 1.73, 7.3, TEAL, "Fabric")
    for i in range(-6, 7):
        k.box("Pergola slat", 1.16 * i, 9.58, 0, 0.48, 0.62, 10.55, "AC7653", "Wood")


def _equipment(node, fp, y, spec):
    """Reserve actual deck area in priority order, including courtyard exclusions."""
    x0, z0, x1, z1 = fp.bounds
    xc, zc = fp.center
    occupied = []
    polygon = Polygon(fp.points, fp.holes)
    prepare(polygon)

    def place(w, d, target):
        def fits(x, z):
            a, b = w / 2 + 0.87, d / 2 + 0.87
            if any(
                abs(x - u) < a + du and abs(z - v) < b + dv for u, v, du, dv in occupied
            ):
                return False
            return polygon.covers(box(x - a, z - b, x + a, z + b))

        def accept(x, z):
            occupied.append((x, z, w / 2, d / 2))
            return _Kit(node, x, y, z)

        if fits(*target):
            return accept(*target)
        # Search nearest grid positions for small, crowded or non-rectangular wings.
        best = None
        distance = float("inf")
        for i in range(ceil(fp.width / 3)):
            x = x0 + 1 + w / 2 + i * 3
            if (x - target[0]) ** 2 >= distance or x + w / 2 >= x1:
                continue
            for j in range(ceil(fp.depth / 3)):
                z = z0 + 1 + d / 2 + j * 3
                score = (x - target[0]) ** 2 + (z - target[1]) ** 2
                if score < distance and z + d / 2 < z1 and fits(x, z):
                    best, distance = (x, z), score
        if best:
            return accept(*best)
        return None

    anchor = spec.access
    if anchor is None and node.stories:
        # A stair cutout is local to its slab, even on a translated wing.
        slab = node.stories[-1].slab
        for cut in slab.cutouts:
            if cut.kind == "StairwellCutout":
                anchor = (
                    slab.position[0] + cut.offset[0],
                    slab.position[2] + cut.offset[2],
                )
                break
    if anchor is not None:
        access = place(10.7, 11.6, anchor)
        if access:
            _access(access, spec)
        elif spec.access is not None:
            raise ValueError("No space for rooftop access")
    if isinstance(spec, SteppedCrown):
        w = min(27, fp.width * 0.58)
        d = min(9, fp.depth * 0.3)
        # The crown is supported by its own raised base behind the cornice.
        if k := place(w + 1, d + 1, (xc, z1 - d / 2 - 1.5)):
            k.box(
                "Crown base",
                0,
                spec.height / 2,
                0,
                w,
                spec.height,
                d,
                spec.color,
                "Concrete",
                role="roof",
                bevel=Bevel(min(0.77, w * 0.14, d * 0.22), "y", segments=5)
                if node.metadata.get("exterior_bevels")
                else None,
            )
            _crown(k, spec, w, d)
    if spec.pergola and (k := place(15.5, 10.6, (x1 - 10, z1 - 8))):
        _pergola(k)
    if spec.water_tower and (k := place(9.4, 9.4, (x0 + 6, z0 + 6))):
        _tank(k)
    previous = None
    for i in range(spec.hvac_units):
        k = place(6.2, 10.1, (x1 - 5 - 8 * i, z0 + 7))
        if not k:
            break
        _chiller(k)
        if previous and previous.z == k.z and previous.x - k.x == 8:
            k.box("Duct bridge", 4, 1.86, 0, 2.12, 1.25, 2.12, "809197")
        previous = k
    for i in range(spec.skylights):
        if k := place(6, 4, (xc + 8 * (i - (spec.skylights - 1) / 2), zc)):
            k.box("Skylight curb", 0, 0.37, 0, 6, 0.74, 4, IRON)
            k.box(
                "Skylight",
                0,
                0.84,
                0,
                5.75,
                0.24,
                3.78,
                "549DB3",
                "Glass",
                role="glass_opaque",
            )
            for s in (-1, 1):
                k.box("Rooflight bar", s, 1, 0, 0.13, 0.16, 4, IRON)
    if spec.solar_array and (k := place(14, 6, (x0 + 11, zc))):
        for i in range(-1, 2):
            k.box(
                "Solar panel",
                i * 4.62,
                1.06,
                0,
                4.56,
                0.21,
                5.9,
                "203D55",
                "Glass",
                rotation=(17, 0, 0),
            )
            k.box("Panel stand", i * 4.62, 0.76, -2.15, 4.21, 1.52, 0.17, IRON)
    for i in range(spec.vents):
        if k := place(1.8, 1.8, (x0 + 3 + i * 3, z0 + 3)):
            k.round("Vent boot", 0, 0.16, 0, 1.53, 0.32, IRON)
            k.round("Exhaust stack", 0, 1.38, 0, 0.81, 2.45, "839296")
            k.round("Vent mushroom", 0, 2.61, 0, 1.52, 0.41, "B2B4AD")
            k.round("Vent cap", 0, 2.9, 0, 1.21, 0.22, "879197")


def _pitched(node, fp, y, spec):
    x, z = fp.center
    w, d, h = fp.width + 2 * spec.overhang, fp.depth + 2 * spec.overhang, spec.height

    def slope(u, v, width, depth, angle=0, shape="Wedge"):
        if width < 0.05 or depth < 0.05:
            return
        node.box(
            "Roof slope",
            x + u,
            y + h / 2,
            z + v,
            width,
            h,
            depth,
            spec.color,
            "Metal",
            rotation=(0, angle, 0),
            shape=shape,
            role="roof",
            material_id=spec.material,
        )

    if isinstance(spec, (Hip, Mansard)):
        # CornerWedge rises to (+X,+Z). Rotate each apex toward the ridge.
        run = min(w, d) * (0.23 if isinstance(spec, Mansard) else 0.5)
        a, b = (w - run) / 2, (d - run) / 2
        for sx in (-1, 1):
            slope(sx * a, 0, d - 2 * run, run, -90 * sx)
            slope(0, sx * b, w - 2 * run, run, 180 if sx > 0 else 0)
            for sz in (-1, 1):
                slope(
                    sx * a,
                    sz * b,
                    run,
                    run,
                    degrees(atan2(-sx, -sz)) - 45,
                    "CornerWedge",
                )
                node.rod(
                    "Hip flashing",
                    (x + sx * w / 2, y, z + sz * d / 2),
                    (x + sx * (w / 2 - run), y + h, z + sz * (d / 2 - run)),
                    0.19,
                    BRASS,
                    role="trim",
                )
        slope(0, 0, w - 2 * run, d - 2 * run, shape="Block")
    elif isinstance(spec, (Sawtooth, Shed)):
        count = spec.bays if isinstance(spec, Sawtooth) else 1
        for i in range(count):
            bay = d / count
            edge = (i + 1) * bay - d / 2
            slope(0, edge - bay / 2, w, bay)
            if isinstance(spec, Sawtooth):
                node.box(
                    "Sawtooth skylight",
                    x,
                    y + h * 0.71,
                    z + edge + 0.064,
                    w * 0.97,
                    h * 0.48,
                    0.125,
                    "558295",
                    "Glass",
                    role="glass_opaque",
                )
                for j in range(1, ceil(w / 4)):
                    node.box(
                        "Clerestory mullion",
                        x - w / 2 + j * 4,
                        y + h * 0.71,
                        z + edge + 0.17,
                        0.14,
                        h * 0.51,
                        0.14,
                        IRON,
                        "Metal",
                        role="trim",
                    )
    else:
        for side in (-1, 1):
            slope(0, side * d / 4, w, d / 2, 180 if side > 0 else 0)
            for i in range(ceil(w / 4)):
                u = x - w / 2 + 2 + i * 4
                if u < x + w / 2:
                    node.rod(
                        "Standing seam",
                        (u, y, z + side * d / 2),
                        (u, y + h, z),
                        0.106,
                        BRASS,
                        role="trim",
                    )
        node.box("Ridge cap", x, y + h, z, w, 0.29, 0.5, BRASS, "Metal", role="trim")
    node.box(
        "Fascia",
        x,
        y - 0.08,
        z,
        w + 0.24,
        0.34,
        d + 0.24,
        STONE,
        "Limestone",
        role="trim",
    )


def _vault(node, fp, y, spec):
    _, zc = fp.center
    x0, _, x1, _ = fp.bounds
    profile = [
        (fp.depth * 0.5 * cos(i * pi / 24), spec.height * sin(i * pi / 24))
        for i in range(25)
    ]
    node.sweep(
        "Barrel vault",
        profile,
        [(x0, y, zc), (x1, y, zc)],
        spec.color,
        "Metal",
        role="roof",
        material_id=spec.material,
    )
    for j in range(ceil(fp.width / 10) + 1):
        x = x0 + j * fp.width / ceil(fp.width / 10)
        node.add(
            arch_bead(
                "Vault rib", (x, y, zc), fp.depth / 2, spec.height, 0.08, BRASS, yaw=-90
            )
        )


def _dome(node, fp, y, spec):
    x, z = fp.center
    radius = min(fp.width, fp.depth) * 0.49
    h = spec.height
    k = _Kit(node, x, y, z)
    diameter = min(4, radius * 0.42)
    detailed = node.metadata.get("exterior_bevels")
    if detailed:
        # The copper skin and its ribs follow the same elliptical section.
        # End the flat cap beneath the lantern instead of pinching at a pole.
        limit = acos(diameter * 0.34 / radius if spec.lantern else 0.012)
        angles = [limit * i / 20 for i in range(21)]
        section = [(radius * cos(a), h * sin(a) / sin(limit)) for a in angles]
        node.revolve(
            "Dome drum",
            (x, y, z),
            section,
            spec.color,
            "Metal",
            segments=64,
            role="roof",
            material_id=spec.material,
        )
    else:
        for i in range(20):
            a, b = i * pi / 40, (i + 1) * pi / 40
            low, high = h * sin(a), h * sin(b)
            node.box(
                "Dome drum",
                x,
                y + (low + high) / 2,
                z,
                high - low,
                2 * radius * cos(a),
                2 * radius * cos(a),
                spec.color,
                "Metal",
                rotation=(0, 0, 90),
                shape="Cylinder",
                role="roof",
                material_id=spec.material,
            )
        section = [(radius * cos(j * pi / 20), h * sin(j * pi / 20)) for j in range(11)]
    for i in range(8):
        rib = k.at(0, 0, 0, i * 45)
        for a, b in pairwise(section):
            rib.rod(
                "Dome rib",
                (*a, 0),
                (*b, 0),
                0.21,
                BRASS,
            )
    if spec.lantern:
        k.round("Lantern", 0, h + 1.5, 0, diameter, 3, "93ADAF", "Glass")
        k.round("Lantern cornice", 0, h + 3.2, 0, diameter + 0.6, 0.45, BRASS)
        for i in range(8):
            k.at(0, 0, 0, i * 45).box(
                "Lantern pier", diameter / 2, h + 1.5, 0, 0.14, 3, 0.14, IRON
            )


def build_roof(wing, spec):
    """Add roof geometry above the deck of the highest (possibly inset) story."""
    if isinstance(spec, dict):
        spec = from_dict(spec)
    fp = wing.stories[-1].footprint if wing.stories else wing.footprint
    y = wing.top
    if isinstance(spec, FlatParapet):
        _parapet(wing, fp, y, spec)
        _equipment(wing, fp, y, spec)
    elif isinstance(spec, Gable):
        _pitched(wing, fp, y, spec)
    elif isinstance(spec, Dome):
        _dome(wing, fp, y, spec)
    elif isinstance(spec, BarrelVault):
        _vault(wing, fp, y, spec)
    else:
        raise TypeError(f"Unsupported roof: {spec!r}")
