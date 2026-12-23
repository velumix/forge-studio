"""Facade grammar. Each elevation uses its own outward-facing X/Y/Z frame."""

from dataclasses import dataclass, replace
from math import atan2, cos, degrees, hypot, isfinite, pi, sin
from random import Random

from ..bevel import Bevel
from ..solids import arch_bead, arched_pane
from .footprint import edges

SIDES = {"south": (0, 1), "north": (0, -1), "east": (1, 0), "west": (-1, 0)}
DOORS = (
    "entry",
    "grand_entry",
    "colonnade_entry",
    "garage_bay",
    "door",
    "double_door",
    "revolving_door",
    "sliding_door",
    "archway",
    "balcony_bay",
    "loggia",
)
WINDOWS = (
    "window",
    "recessed_window",
    "storefront",
    "ribbon_window",
    "curtain_wall",
    "arch_window",
    "porthole",
)
SOLID = ("solid", "pier", "pilaster", "buttress")
IRON = "263F44"
STONE = "DCC7A7"
LAMP = "FFD493"


@dataclass(frozen=True)
class WallSpec:
    """One bay grammar, optionally overridden per cardinal side in facade()."""

    bay_type: str = "recessed_window"
    bay_width: float = 8
    bays: int | None = None
    pattern: tuple[str, ...] = ()
    thickness: float = 1
    reveal_depth: float = 0.78
    window_ratio: tuple[float, float] = (0.68, 0.63)
    mullions: str | dict = "bronze"
    eyebrow_ledge: float = 1.1
    base_plinth: float = 1.4
    entry: str | None = None
    marquee: bool | dict = True
    balconies: bool = False
    balcony: dict | None = None
    stringcourse: bool = True
    cornice: dict | None = None
    crown: bool = False
    primary: str = "F4E6CB"
    secondary: str = "E79D7B"
    accent: str = "19777B"
    trim: str = "CF9F5D"
    glass: str = "497888"
    glass_mode: str = "hybrid_glass"

    def __post_init__(self):
        if (
            self.thickness < 0.8
            or self.thickness > 4
            or not 0.6 <= self.reveal_depth <= 1.2
        ):
            raise ValueError("Use 0.8–4 stud exterior walls and 0.6–1.2 stud reveals")
        if not 2 <= self.bay_width <= 256 or (
            self.bays is not None
            and (type(self.bays) is not int or not 1 <= self.bays <= 256)
        ):
            raise ValueError("Invalid facade bay width or count")
        if self.entry is not None and self.entry not in SIDES:
            raise ValueError("Entry must face north, south, east or west")
        if self.glass_mode not in ("real_glass", "hybrid_glass", "opaque_atlas"):
            raise ValueError("Unknown glass mode")
        if len(self.window_ratio) != 2 or not all(
            0.1 <= v <= 1 for v in self.window_ratio
        ):
            raise ValueError("Window width and height ratios must be within 0.1–1")
        for bay in (self.bay_type, *self.pattern):
            if bay not in (*DOORS, *WINDOWS, *SOLID):
                raise ValueError(f"Unknown facade bay: {bay}")
        if self.balcony and (
            self.balcony.get("every_n_bays", 2) < 1
            or self.balcony.get("depth", 3.5) < 1.2
        ):
            raise ValueError("Invalid balcony spacing or depth")

    @classmethod
    def storefront(cls, entry="south", **kwargs):
        return cls(
            **({"bay_type": "storefront", "bay_width": 10, "entry": entry} | kwargs)
        )

    @classmethod
    def curtain_wall(cls, **kwargs):
        return cls(bay_type="curtain_wall", **kwargs)

    @classmethod
    def art_deco(cls, **kwargs):
        return cls(**kwargs)


def _spec(value, base):
    if isinstance(value, WallSpec):
        return value
    if isinstance(value, str):
        return replace(base, bay_type=value)
    return replace(base, **(value or {}))


def facade(story, spec=None, **kwargs):
    """Apply a WallSpec, bay name, or mapping with default and per-side rules."""
    values = dict(spec) if isinstance(spec, dict) else {"default": spec}
    values.update(kwargs)
    overrides = {s: values.pop(s) for s in SIDES if s in values}
    base = replace(_spec(values.pop("default", None), WallSpec()), **values)
    styles = {s: _spec(overrides.get(s), base) for s in SIDES}
    _build(story, styles, getattr(story, "_facade", (None, (), ()))[1])
    return story


@dataclass(frozen=True)
class _Opening:
    side: str
    kind: str
    offset: float
    width: float
    sill: float
    height: float


def cut_opening(story, side, width=5.5, height=8.5, kind="door", offset=0, sill=0):
    """Replace intersecting bays. Positive offsets run along +X or +Z."""
    if side not in SIDES or kind not in (*DOORS, *WINDOWS):
        raise ValueError("Invalid opening kind or side")
    if side in ("north", "east"):
        offset = -offset
    if (
        not all(isfinite(x) for x in (width, height, offset, sill))
        or min(width, height) < 0.5
        or sill < 0
        or height + sill > story.height - 0.8
    ):
        raise ValueError("Opening must fit within the clear floor height")
    if kind in DOORS and (sill or width < 4.5 or height < 7.5):
        raise ValueError("Doorways need a level 4.5 × 7.5 stud clear opening")
    styles, cuts, _ = getattr(
        story, "_facade", (dict.fromkeys(SIDES, WallSpec("solid")), (), ())
    )
    if any(
        o.side == side and abs(o.offset - offset) < (o.width + width) / 2 + 0.1
        for o in cuts
    ):
        raise ValueError("Openings cannot overlap")
    item = _Opening(side, kind, offset, width, sill, height)
    return _build(story, styles, (*cuts, item))


def _project(p, axis):
    return p[0] * axis[0] + p[1] * axis[1]


def _portal_edges(points, sides):
    # A round rotunda has a vertex on the centerline. Recess the vestibule
    # onto a chord so the entrance can span two or more angular bays.
    for side, span in sides.items():
        axis = SIDES[side]
        while len(points) > 4:
            scores = [_project(p, axis) for p in points]
            front = max(scores)
            face = [i for i, x in enumerate(scores) if abs(x - front) < 1e-6]
            if len(face) > 2:
                break
            if len(face) == 2:
                a, b = (points[i] for i in face)
                if hypot(a[0] - b[0], a[1] - b[1]) >= span:
                    break
            if len(points) - len(face) < 4:
                break
            points = tuple(p for i, p in enumerate(points) if i not in face)
    return points


def _build(story, styles, cuts):
    spans = {
        s: max([o.width + 2 * abs(o.offset) + 0.8 for o in cuts if o.side == s] or [6])
        for s in SIDES
        if styles[s].entry == s or any(o.side == s for o in cuts)
    }
    outer = _portal_edges(story.footprint.points, spans)
    walls = []
    for ring in (outer, *story.footprint.holes):
        runs = [
            _Wall(story, a, b, styles, len(walls) + i)
            for i, (a, b) in enumerate(edges(ring))
        ]
        for i, wall in enumerate(runs):
            prev, nxt = runs[i - 1], runs[(i + 1) % len(runs)]

            # Butt perpendicular walls. At inside corners one member must
            # extend beyond the vertex to enclose the corner of the room.
            def joint(a, b):
                return a.nx * b.nz - a.nz * b.nx

            start, end = joint(prev, wall), joint(wall, nxt)
            if abs(wall.nx) > 0.9999:
                if abs(start) > 0.9999:
                    wall.start = prev.spec.thickness * start
                if abs(end) > 0.9999:
                    wall.end = nxt.spec.thickness * end
            wall.wrap = start > 0.9999 and end > 0.9999 and abs(wall.nz) > 0.9999
        walls.extend(runs)
    selected = {}
    for side in spans:
        axis = SIDES[side]
        selected[side] = max(
            (wall for wall in walls[: len(outer)] if wall.side == side),
            key=lambda w: (_project((w.x, w.z), axis), w.width),
        )
    # Preserve unrelated interior work when replacing an existing elevation.
    previous = getattr(story, "_facade", (None, (), ()))[2]
    first = len(story.elements)
    try:
        for wall in walls:
            active = selected.get(wall.side) is wall
            wall.build([o for o in cuts if o.side == wall.side and active], active)
    except Exception:
        del story.elements[first:]
        raise
    story._facade = styles, cuts, tuple(story.elements[first:])
    if previous:
        old = {id(item) for item in previous}
        story.elements[:] = [e for e in story.elements if id(e) not in old]
    story.metadata["openings"] = [o for w in walls for o in w.openings]
    if cuts:
        return selected[cuts[-1].side].last_cut


class _Wall:
    def __init__(self, story, a, b, styles, index):
        self.story = story
        # Concentrate curved profiles at eye level. Preserve the structural
        # openings and the square stacking faces between neighboring stories.
        self.street_detail = story.metadata.get("exterior_bevels") and not story.index
        self.x, self.z = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        self.width = hypot(a[0] - b[0], a[1] - b[1])
        self.start = self.end = 0
        self.height = story.height - 0.8
        self.nx, self.nz = (b[1] - a[1]) / self.width, (a[0] - b[0]) / self.width
        self.yaw = degrees(atan2(self.nx, self.nz))
        self.side = max(SIDES, key=lambda s: _project(SIDES[s], (self.nx, self.nz)))
        self.spec = styles[self.side]
        self.transparent = (
            self.spec.glass_mode == "real_glass"
            or self.spec.glass_mode == "hybrid_glass"
            and story.enterable
        )
        self.random = Random(f"{story.seed}/{story.index}/{index}")
        self.openings = []

    def point(self, x, y, z):
        return (
            self.x + x * self.nz + z * self.nx,
            self.story.y + y,
            self.z - x * self.nx + z * self.nz,
        )

    def box(
        self, name, x, y, z, w, h, d, color, mat="Concrete", *, role="trim", **kwargs
    ):
        return self.story.box(
            name,
            *self.point(x, y, z),
            w,
            h,
            d,
            color,
            mat,
            role=role,
            rotation=(0, self.yaw, 0),
            instance_key=name,
            **kwargs,
        )

    def rod(self, name, p, q, d, color, material="Metal"):
        return self.story.rod(
            name,
            self.point(*p),
            self.point(*q),
            d,
            color,
            material,
            role="kit_instance",
            instance_key=name,
        )

    def open(self, kind, x, sill, w, h, arch=0):
        t = self.spec.thickness
        self.openings.append(
            {
                "side": self.side,
                "kind": kind,
                "position": self.point(x, sill + h / 2, -t / 2),
                "width": w,
                "height": h,
                "sill": sill,
            }
        )
        self.last_cut = self.host.cut(
            kind,
            (x - self.shift, sill + (h - self.height) / 2, 0),
            (w, h, t + 0.1),
            rise=arch,
        )
        if arch:
            self.story.add(
                arch_bead(
                    "Arch molding",
                    self.point(x, sill + h - arch, 0.06),
                    w / 2 + 0.06,
                    arch + 0.06,
                    0.17,
                    self.spec.trim,
                    yaw=self.yaw,
                    role="kit_instance",
                )
            )

    def build(self, custom, active):
        s, w, h = self.spec, self.width, self.height
        self.shift = (self.end - self.start) / 2
        self.host = self.story.box(
            f"{self.side.title()} exterior wall",
            *self.point(self.shift, h / 2, -s.thickness / 2),
            w - self.start - self.end,
            h,
            s.thickness,
            s.primary,
            rotation=(0, self.yaw, 0),
            collide=self.story.enterable,
        )
        self._courses()
        if w < 2.5 and not custom:
            return
        front = active and s.entry == self.side
        count = len(s.pattern) or s.bays or max(1, round(w / s.bay_width))
        if s.bays and len(self.story.footprint.points) > 8:
            count = max(1, round(s.bays / len(self.story.footprint.points)))
        if front and not s.pattern and count % 2 == 0:
            count -= 1
        margin = s.thickness if w > 9 else max(0, self.start, self.end)
        if front and not (s.pattern or s.bays):
            while count > 1 and (w - 2 * margin) / count < 11.3:
                count -= 2
        pitch = (w - 2 * margin) / count
        if pitch < 2 and not custom:
            if not s.bays and not s.pattern and not front:
                return
            raise ValueError("Not enough facade length for the requested bays")
        intervals = [
            (o.offset - o.width / 2 - 0.2, o.offset + o.width / 2 + 0.2) for o in custom
        ]
        if any(l < -w / 2 + self.end or r > w / 2 - self.start for l, r in intervals):
            raise ValueError("Opening exceeds the wall span")
        if w > 9 and not custom:
            for sign in (-1, 1):
                self._corner(sign * (w / 2 - 0.57))
        for i in range(count):
            x = (i - (count - 1) / 2) * pitch
            if any(x - pitch / 2 < r and x + pitch / 2 > l for l, r in intervals):
                continue
            kind = s.pattern[i] if s.pattern else s.bay_type
            if front and i == count // 2 and not s.pattern:
                kind = "grand_entry"
            if (
                kind in ("window", "recessed_window")
                and self.side in ("south", "east")
                and (s.balconies or s.balcony)
                and pitch >= 6
                and (i + 1) % (s.balcony or {}).get("every_n_bays", 2) == 0
            ):
                kind = "balcony_bay"
            if kind in DOORS:
                self._door(kind, x, min(10, pitch - 1.3), min(h - 1.4, 10))
            elif kind in WINDOWS:
                full = kind in ("storefront", "curtain_wall")
                width = min(
                    pitch - 1.1,
                    pitch
                    * (0.9 if full or kind == "ribbon_window" else s.window_ratio[0]),
                )
                height = min(h - 1.5, h * (0.82 if full else s.window_ratio[1]))
                self._window(kind, x, (h - height) * 0.5, width, height)
            elif kind != "solid":
                self._pier(x, min(2.5, pitch * 0.58))
            if (
                i
                and kind != "solid"
                and not any(l - 0.6 < x - pitch / 2 < r + 0.6 for l, r in intervals)
            ):
                self._pier(x - pitch / 2, 0.78 if i % 3 else 1.03)
        for o in custom:
            if o.kind in DOORS:
                self._door(o.kind, o.offset, o.width, o.height)
            else:
                self._window(o.kind, o.offset, o.sill, o.width, o.height)

    def _courses(self):
        s, w, h = self.spec, self.width, self.height
        if s.stringcourse:
            self.box(
                "Stringcourse",
                0,
                h + 0.37,
                0.17,
                w + 0.75 * self.wrap,
                0.79,
                0.41,
                s.primary,
            )
            self.box(
                "Shadow reveal",
                0,
                h + 0.045,
                0.425,
                w + 0.85 * self.wrap,
                0.13,
                0.10,
                s.accent,
                "Metal",
            )
        if not self.story.index and s.bay_type == "storefront":
            self.box(
                "Transfer beam",
                0,
                h - 0.42,
                0.13,
                w + 0.64 * self.wrap,
                0.84,
                0.38,
                s.primary,
            )
            self.box(
                "Beam fillet",
                0,
                h - 0.76,
                0.37,
                w + 0.78 * self.wrap,
                0.1,
                0.1,
                s.trim,
                "Metal",
            )
        if s.crown or s.cornice:
            depth = (s.cornice or {}).get("projection", 1.45)
            scale = (s.cornice or {}).get("height", 1.05)
            for layer, width, cy, thickness, shade, mat in [
                ("Cornice bed", 0.55, -0.3, 0.38, s.secondary, "Concrete"),
                ("Crown fillet", 0.72, -0.04, 0.12, s.trim, "Metal"),
                ("Crown fascia", 1, 0.23, 0.43, s.primary, "Concrete"),
                ("Crown coping", 1.06, 0.53, 0.15, s.accent, "Metal"),
            ]:
                projection = depth * width
                self.box(
                    layer,
                    0,
                    h + cy * scale,
                    projection / 2 + (0.04 if mat == "Metal" else 0),
                    w + 2 * projection * self.wrap + (0.08 if mat == "Metal" else 0),
                    thickness * scale,
                    projection,
                    shade,
                    mat,
                )
        if self.side == "north" and w > 6 and s.bay_type != "solid":
            x = w / 2 - 0.39
            self.rod("Rainwater leader", (x, -0.8, 0.25), (x, h, 0.25), 0.26, IRON)
            for y in (1, h - 1):
                self.box("Leader strap", x, y, 0.21, 0.46, 0.14, 0.4, s.trim, "Metal")

    def _corner(self, x):
        s, h = self.spec, self.height
        self.box(
            "Corner pier",
            x,
            h / 2,
            0.10,
            1.06,
            h,
            0.24,
            s.accent,
            bevel=Bevel(0.08, "y") if self.street_detail else None,
        )
        self.box("Pier arris", x, h / 2, 0.24, 0.22, h - 0.12, 0.105, s.trim, "Metal")
        if not self.story.index:
            self.box(
                "Opal uplight",
                x,
                h * 0.6,
                0.32,
                0.32,
                h * 0.47,
                0.16,
                LAMP,
                "Neon",
                bevel=Bevel(0.07, "y") if self.street_detail else None,
            )
            for y in (0.365, 0.835):
                self.box(
                    "Uplight cap", x, h * y, 0.32, 0.38, 0.21, 0.24, s.trim, "Metal"
                )

    def _pier(self, x, width):
        s, h = self.spec, self.height
        self.box(
            "Fluted pier",
            x,
            h / 2 + 0.015,
            0.14,
            width,
            h - 0.03,
            0.34,
            s.primary,
            role="kit_instance",
            bevel=Bevel(min(0.125, width * 0.25), "y") if self.street_detail else None,
        )
        self.box(
            "Reeded reveal", x, h / 2, 0.34, width * 0.54, h - 0.9, 0.08, s.secondary
        )
        self.box("Brass inlay", x, h / 2, 0.405, 0.095, h - 1.45, 0.07, s.trim, "Metal")
        if self.story.index == 0 and s.base_plinth:
            self.box(
                "Plinth block",
                x,
                s.base_plinth / 2,
                0.24,
                width + 0.15,
                s.base_plinth,
                0.52,
                STONE,
                bevel=Bevel(0.135, "y") if self.street_detail else None,
            )
            self.box(
                "Plinth cap",
                x,
                s.base_plinth + 0.035,
                0.3,
                width + 0.23,
                0.12,
                0.55,
                s.trim,
                "Metal",
            )
        if s.crown:
            for j in (-1, 0, 1):
                ht = 1 if j else 1.65
                self.box(
                    "Crown fin",
                    x + j * 0.26,
                    h - 0.83 + ht / 2,
                    0.62,
                    0.22,
                    ht + 1.7,
                    0.67,
                    s.primary,
                )
                self.box(
                    "Fin tip",
                    x + j * 0.26,
                    h + ht + 0.07,
                    0.62,
                    0.22,
                    0.1,
                    0.7,
                    s.trim,
                    "Metal",
                )

    def _fanlight(self, x, spring, z, rx, ry, frame_color):
        """Fit five spokes between a bronze inner arch and the stone reveal."""
        # Sweep in the XZ plane, then stand it on the top rail. Each spoke
        # meets a miter so even shallow elliptical fanlights have closed joints.
        scale = 0.35
        half = min(0.065, ry * 0.05)
        arc = [(rx * cos(i * pi / 12), ry * sin(i * pi / 12)) for i in range(13)]
        hoop = self.story.sweep(
            "Fanlight arch",
            [(-half, 0), (half, 0), (half, 0.16), (-half, 0.16)],
            [(scale * u, 0, -scale * v) for u, v in arc],
            self.spec.trim,
            "Metal",
            role="trim",
            rotation=(90, 0, -self.yaw),
        )
        u, depth, v = hoop.position
        hoop.position = self.point(x + u, spring - v, z + depth)
        for dx, dy in arc[2:-1:2]:
            mid = (1 + scale) / 2
            self.story.box(
                "Fanlight muntin",
                *self.point(x + mid * dx, spring + mid * dy, z + 0.06),
                (1 - scale) * hypot(dx, dy) + 0.04,
                half * 1.7,
                0.12,
                frame_color,
                "Metal",
                role="trim",
                rotation=(0, self.yaw, degrees(atan2(dy, dx))),
            )

    def _window(self, kind, x, sill, w, h):
        s, r = self.spec, self.random
        if kind == "porthole":
            return self._porthole(x, sill + h / 2, min(w, h) * 0.45)
        arch = min(w / 2, h * 0.42) if kind == "arch_window" else 0
        self.open("ArchOpening" if arch else "WindowOpening", x, sill, w, h, arch)
        y = sill + h / 2
        z = -s.reveal_depth
        if arch:
            z = -min(s.reveal_depth, s.thickness - 0.1)
        commercial = kind in ("storefront", "curtain_wall")
        tint = r.random()
        warm = tint < 0.40
        glass = (
            s.glass
            if commercial
            else ("B37D55" if warm else "6F99A3" if tint < 0.55 else "254657")
        )
        see_through = self.transparent
        pane = self.box(
            "Recessed glazing",
            x,
            y,
            z,
            w,
            h,
            0.09,
            glass,
            "Glass",
            role="glass_transparent" if see_through else "glass_opaque",
            transparency=(0.58 if commercial else 0.38) if see_through else 0,
        )
        if arch:
            pane.triangles = arched_pane(pane.size, arch)
        if self.story.enterable:
            self.story.collider(
                "Glazing", self.point(x, y, z), (w, h, 0.12), rotation=(0, self.yaw, 0)
            )
        frame_color = IRON if s.mullions != "bronze" else "543E33"
        grid = s.mullions if isinstance(s.mullions, dict) else {}
        cols = int(grid.get("cols", 3 if commercial else 2))
        rows = int(grid.get("rows", 1))
        if not 1 <= cols <= 12 or not 1 <= rows <= 12:
            raise ValueError("Use 1–12 window columns and rows")
        for i in range(cols + 1):
            px = x + (w - 0.15) * (i / cols - 0.5)
            self.box(
                "Casement",
                px,
                y - arch / 2,
                z + 0.14,
                0.15,
                h - arch,
                0.19,
                frame_color,
                "Metal",
                role="kit_instance",
            )
        for i in range(rows + 1):
            self.box(
                "Window rail",
                x,
                sill + 0.075 + (h - arch - 0.15) * i / rows,
                z + 0.135,
                w - 0.28,
                0.15,
                0.18,
                frame_color,
                "Metal",
            )
        if arch and see_through and self.story.metadata.get("exterior_bevels"):
            self._fanlight(x, sill + h - arch, z + 0.045, w / 2, arch, frame_color)
        if not arch and grid.get("transom", True):
            self.box(
                "Transom",
                x,
                sill + h * 0.762,
                z + 0.135,
                w - 0.28,
                0.14,
                0.13,
                s.trim,
                "Metal",
            )
        drop = r.choice((0, 0, 0.25, 0.5, 0.75))
        blind = bool(drop and not commercial and not arch)
        if blind:
            linen = self.story.metadata.get("interior_fitout", False)
            if linen:
                drop = min(drop, 0.38)
            self.box(
                "Roller blind",
                x,
                sill + h * (1 - drop / 2),
                z - 0.09,
                w - 0.25,
                h * drop,
                0.065,
                ("E6D3B6" if warm else "D7C9B0")
                if linen
                else ("E6C599" if warm else "8298A0"),
                "Plastic" if linen else "SmoothPlastic",
                role="furniture",
            )
            if linen:
                for fold in (0.15, 0.34):
                    self.box(
                        "Roman shade pleat",
                        x,
                        sill + h * (1 - drop) + fold,
                        z - 0.148,
                        w - 0.28,
                        0.115,
                        0.088,
                        "D5BF9F",
                        "Plastic",
                        role="furniture",
                    )
            self.box(
                "Blind hem",
                x,
                sill + h * (1 - drop),
                z - 0.09,
                w - 0.18,
                0.075,
                0.11,
                IRON,
                "Metal",
            )
        # Seat the diffuser against the underside of the actual window head,
        # just inside the reveal. Omit it when a blind or pane occupies the
        # recess, or when there is no flat lintel to support it.
        setback = s.thickness - s.reveal_depth
        if (
            warm
            and see_through
            and not arch
            and sill + h < self.height
            and setback >= (0.19 if blind else 0.11)
            and (not blind or h * drop >= 0.46)
        ):
            self.box(
                "Cove strip",
                x,
                sill + h - 0.025,
                -s.thickness + 0.03,
                w * 0.74,
                0.05,
                0.05,
                LAMP,
                "Neon",
                role="furniture",
            )
        if commercial and sill > 0:
            self.box(
                "Kickplate",
                x,
                (sill - 0.2) / 2,
                0.14,
                w + 0.36,
                sill - 0.2,
                0.34,
                STONE,
            )
            self.box(
                "Kick rail",
                x,
                sill * 0.55,
                0.3625,
                w + 0.15,
                0.115,
                0.105,
                s.trim,
                "Metal",
            )
        self.box(
            "Projecting sill",
            x,
            sill - 0.1,
            0.12,
            w + 0.38,
            0.2,
            0.56,
            s.primary,
            bevel=Bevel(0.055, "x") if self.street_detail else None,
        )
        if s.eyebrow_ledge:
            p = s.eyebrow_ledge
            self.box(
                "Eyebrow ledge",
                x,
                sill + h + 0.12,
                p / 2,
                w + 0.65,
                0.24,
                p,
                s.primary,
                bevel=Bevel(min(0.075, p * 0.3), "x") if self.street_detail else None,
            )
            self.box(
                "Eyebrow edge",
                x,
                sill + h + 0.12,
                p + 0.04,
                w + 0.65,
                0.14,
                0.08,
                s.accent,
                "Metal",
            )

    def _porthole(self, x, y, r):
        s = self.spec
        diameter = 2 * r
        self.open("WindowOpening", x, y - r, diameter, diameter)
        # A round inset set into a square bronze marine casting.
        self.box(
            "Porthole casting",
            x,
            y,
            -s.reveal_depth,
            diameter,
            diameter,
            0.16,
            s.trim,
            "Metal",
            collide=self.story.enterable,
        )
        self.story.box(
            "Porthole",
            *self.point(x, y, 0.14 - s.reveal_depth),
            0.12,
            diameter * 0.88,
            diameter * 0.88,
            s.glass,
            "Glass",
            role="glass_opaque",
            shape="Cylinder",
            rotation=(0, self.yaw + 90, 0),
            instance_key="Porthole",
        )
        for index in range(12):
            a, b = index * pi / 6, (index + 1) * pi / 6
            p = (x + r * 0.89 * cos(a), y + r * 0.89 * sin(a), 0.22 - s.reveal_depth)
            q = (x + r * 0.89 * cos(b), y + r * 0.89 * sin(b), 0.22 - s.reveal_depth)
            self.rod("Porthole rim", p, q, 0.14, IRON)

    def _door(self, kind, x, w, h):
        s = self.spec
        if w < 4.5 or h < 7.5:
            raise ValueError("Door bay is too small for the 4.5 × 7.5 stud R15 minimum")
        arch = min(w / 2, h - 7.5) if kind == "archway" else 0
        self.open("ArchOpening" if arch else "DoorOpening", x, 0, w, h, arch)
        entry = kind in ("grand_entry", "colonnade_entry", "revolving_door")
        z = -2.65 if entry else -s.reveal_depth
        for sign in (-1, 1):
            px = x + sign * (w / 2 + 0.15)
            self.box(
                "Door casing",
                px,
                (h - arch) / 2 + 0.03,
                0.135,
                0.24,
                h - arch - 0.06,
                0.32,
                s.trim,
                "Metal",
                bevel=Bevel(0.052, "y") if self.street_detail else None,
            )
            if entry:
                self.box(
                    "Vestibule return",
                    px + sign * 0.035,
                    h / 2,
                    (z - 0.03) / 2,
                    0.24,
                    h,
                    -z - 0.03,
                    IRON,
                    "Metal",
                    collide=True,
                )
                if self.street_detail:
                    center = px + sign * 0.37
                    self.box(
                        "Sconce mount",
                        center,
                        h * 0.64,
                        0.06,
                        0.41,
                        3.2,
                        0.14,
                        s.trim,
                        "Metal",
                        bevel=Bevel(0.115, "z"),
                    )
                    for end in (-1, 1):
                        self.box(
                            "Sconce collar",
                            center,
                            h * 0.64 + end * 1.355,
                            0.29,
                            0.31,
                            0.13,
                            0.46,
                            s.trim,
                            "Metal",
                            bevel=Bevel(0.12, "y"),
                        )
                self.box(
                    "Marquee sconce",
                    px + sign * 0.37,
                    h * 0.64,
                    0.3,
                    0.24,
                    2.65,
                    0.39,
                    LAMP,
                    "Neon",
                    bevel=Bevel(0.095, "y", rim=0.035) if self.street_detail else None,
                )
        if not arch:
            self.box(
                "Door lintel",
                x,
                h + 0.14,
                0.195,
                w + 0.85,
                0.28,
                0.39,
                s.trim,
                "Metal",
                bevel=Bevel(0.062, "x") if self.street_detail else None,
            )
        balcony = kind in ("loggia", "balcony_bay")
        clear = 4.8 if balcony and w > 5 else w
        if kind != "archway":
            sliding = kind in ("sliding_door", "garage_bay", "revolving_door")
            # With fixed sidelights, put the hinge at the inside face of the
            # bronze stile (0.18 glass + 0.09 trim) so it swings past the pane.
            hinge = self.point(x - clear / 2, h / 2, z - 0.135 if clear < w else z)
            self.story.interactive(
                "SlidingDoor" if sliding else "HingedDoor",
                kind,
                self.point(x, h / 2, z),
                (clear, h, 0.18),
                pivot=hinge,
                hinge_side="left",
                swing=0 if sliding else 90,
                rotation=(0, self.yaw, 0),
                style=kind,
            )
            for sign in (-1, 1):
                self.box(
                    "Open door stile",
                    x + sign * (w / 2 + (0.11 if balcony else 0.055)),
                    h / 2,
                    z - 0.115 if entry else z,
                    0.16,
                    h,
                    0.23,
                    s.trim,
                    "Metal",
                )
        if entry and s.marquee:
            self._marquee(x, h)
        if balcony:
            if clear < w:
                panel = (w - clear) / 2
                for sign in (-1, 1):
                    self.box(
                        "Balcony sidelight",
                        x + sign * (w / 2 - panel / 2),
                        h / 2,
                        z,
                        panel,
                        h,
                        0.09,
                        s.glass,
                        "Glass",
                        role="glass_transparent"
                        if self.transparent
                        else "glass_opaque",
                        transparency=0.35 if self.transparent else 0,
                    )
                    self.box(
                        "French casing",
                        x + sign * (clear / 2 + 0.06),
                        h / 2,
                        z + 0.115,
                        0.12,
                        h,
                        0.14,
                        IRON,
                        "Metal",
                    )
                    self.box(
                        "French rail",
                        x + sign * (w / 2 - panel / 2),
                        h * 0.74,
                        z + 0.095,
                        max(0.05, panel - 0.24),
                        0.11,
                        0.10,
                        s.trim,
                        "Metal",
                    )
            self._balcony(x, w + 0.65)
        if kind == "colonnade_entry":
            for sign in (-1, 1):
                a = x + sign * (w / 2 + 1.05)
                self.rod(
                    "Colonnade",
                    (a, 0, 3.2),
                    (a, h + 0.4, 3.2),
                    0.93,
                    s.primary,
                    "Concrete",
                )
                self.box(
                    "Column pedestal",
                    a,
                    0.43,
                    3.2,
                    1.32,
                    0.86,
                    1.32,
                    STONE,
                    collide=True,
                    bevel=Bevel(0.105) if self.street_detail else None,
                )
                self.box(
                    "Column capital",
                    a,
                    h + 0.33,
                    3.2,
                    1.35,
                    0.33,
                    1.35,
                    s.trim,
                    "Metal",
                    bevel=Bevel(0.08) if self.street_detail else None,
                )

    def _streamline(self, x, h, w, d, fascia):
        """Wrap a stepped Miami canopy around two tangent quarter circles."""
        s = self.spec
        radius = min(2.2, w * 0.18, d * 0.55)
        cx, cz = w / 2 - radius, d - radius

        def course(name, base, height, lip, shade, material):
            # Concentric reveals keep the nose radius constant across the stack.
            r = radius + lip
            plan = [(cx + r, 0.01)]
            for side in (1, -1):
                for i in range(9):
                    angle = (i if side > 0 else 8 - i) * pi / 16
                    plan.append((side * (cx + r * cos(angle)), cz + r * sin(angle)))
            plan.append((-cx - r, 0.01))
            footprint = [self.point(x + u, 0, v)[::2] for u, v in plan]
            self.story.extrude(
                name,
                footprint,
                self.story.y + h + base,
                height,
                shade,
                material,
                role="trim",
            )

        course("Rolled brass canopy lip", 0.45, 0.20, 0.12, s.trim, "Metal")
        course("Curved fluted fascia", 0.65, fascia, 0, s.secondary, "Concrete")
        course("Stepped canopy cap", 0.65 + fascia, 0.17, 0.34, s.primary, "Concrete")
        course("Canopy coping", 0.82 + fascia, 0.10, 0.20, s.trim, "Metal")
        for offset in (0.18, 0.82):
            course(
                "Continuous cove", 0.62 + offset * fascia, 0.07, 0.055, "FFB583", "Neon"
            )
        for i in (-1, 0, 1):
            course(
                "Wraparound brass fillet",
                0.62 + (0.5 + i * 0.115) * fascia,
                0.06,
                0.075,
                s.trim,
                "Metal",
            )

        # A recessed coffer over the doorway, separated from the three downlights.
        # Terminate at the outer face of the pilasters, clear of the reeding.
        start, end = max(0.42, 0.055 * d), 0.745 * d
        for sign in (-1, 1):
            self.box(
                "Soffit edge",
                x + sign * w * 0.44,
                h + 0.38,
                (start + end) / 2,
                0.09,
                0.14,
                end - start,
                s.trim,
                "Metal",
            )
        for i in range(9):
            self.box(
                "Canopy soffit rib",
                x + (i - 4) * w * 0.06,
                h + 0.385,
                d * 0.33,
                0.105,
                0.13,
                d * 0.58,
                s.trim,
                "Metal",
            )
        for i in (-1, 0, 1):
            self.box(
                "Recessed downlight bezel",
                x + i * w * 0.33,
                h + 0.432,
                d * 0.69,
                0.93,
                0.075,
                0.93,
                s.trim,
                "Metal",
            )

    def _marquee(self, x, h):
        s = self.spec
        opts = s.marquee if isinstance(s.marquee, dict) else {}
        w, d = opts.get("width", 16), opts.get("depth", 5.2)
        fascia = max(0.55, min(1.9, self.height - h - 1))
        if opts.get("profile") == "streamline" and w >= 6 and d >= 2:
            self._streamline(x, h, w, d, fascia)
        else:
            for i, (offset, height, shade) in enumerate(
                (
                    (0, 0.21, s.trim),
                    (0.22, fascia, s.accent),
                    (0.23 + fascia, 0.25, s.primary),
                )
            ):
                self.box(
                    "Entry canopy",
                    x,
                    h + 0.45 + offset + height / 2,
                    d / 2,
                    w + i * 0.45,
                    height,
                    d + i * 0.25,
                    shade,
                )
            self.box(
                "Marquee neon",
                x,
                h + 0.76 + fascia,
                d + 0.29,
                w + 0.92,
                0.11,
                0.08,
                "FF996D",
                "Neon",
            )
        if self.height - h > fascia + 1.45:
            for sign in (-1, 1):
                a = x + sign * w * 0.41
                self.rod(
                    "Canopy tie rod",
                    (a, h + 0.88 + fascia, d * 0.84),
                    (a, self.height - 0.5, 0.1),
                    0.13,
                    s.trim,
                )
        self.box(
            "Vestibule ceiling", x, h + 0.17, -1.45, w * 0.67, 0.25, 2.8, IRON, "Metal"
        )
        self.box(
            "Entry threshold", x, 0.025, 0.85, w * 0.58, 0.09, d, "BC9269", "Pavement"
        )
        for i in (-1, 0, 1):
            self.box(
                "Soffit lamp",
                x + i * w * 0.33,
                h + 0.395,
                d * 0.69,
                0.72,
                0.115,
                0.72,
                LAMP,
                "Neon",
            )
        self.story.light(
            "Portico", self.point(x, h - 0.25, d * 0.5), range=13, brightness=1.4
        )
        if opts.get("text"):
            self.story.interactive(
                "SurfaceGui",
                "Marquee",
                self.point(x, h + 0.67 + fascia * 0.5, d + 0.2),
                (w, fascia, 0.08),
                text=opts["text"],
                rotation=(0, self.yaw, 0),
            )

    def _balcony(self, x, w):
        s = self.spec
        d = (s.balcony or {}).get("depth", 3.5)
        self.box(
            "Balcony slab",
            x,
            -0.24,
            d / 2,
            w,
            0.48,
            d,
            s.primary,
            collide=True,
            role="kit_instance",
        )
        self.box(
            "Balcony fascia", x, -0.23, d + 0.0625, w, 0.24, 0.125, s.accent, "Metal"
        )
        for sign in (-1, 1):
            px = x + sign * (w / 2 - 0.12)
            self.rod(
                "Cantilever bracket",
                (px, -0.52, d * 0.72),
                (px, -1.5, 0.08),
                0.18,
                IRON,
            )
            self.box("Guard return", px, 3.52, d / 2, 0.16, 0.17, d, s.trim, "Metal")
            self.box("Guard return rail", px, 1.68, d / 2, 0.1, 0.1, d, IRON, "Metal")
            self.story.collider(
                "Guard return",
                self.point(px, 1.75, d / 2),
                (0.12, 3.5, d),
                rotation=(0, self.yaw, 0),
            )
        for y, color in ((0.44, IRON), (3.18, IRON), (3.52, s.trim)):
            self.box("Balcony rail", x, y, d - 0.12, w, 0.15, 0.16, color, "Metal")
        n = max(4, round(w / 0.68))
        for i in range(n + 1):
            px = x + (w - 0.24) * (i / n - 0.5)
            self.box(
                "Baluster",
                px,
                1.75,
                d - 0.12,
                0.105,
                3.5,
                0.105,
                IRON,
                "Metal",
                role="kit_instance",
            )
        self.story.collider(
            "Balcony guard",
            self.point(x, 1.75, d - 0.12),
            (w, 3.5, 0.16),
            rotation=(0, self.yaw, 0),
        )
