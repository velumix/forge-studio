"""Topology-first room partitions, wall-mounted furniture and walkable cores.

Plans use world (xmin, zmin, xmax, zmax) bounds. A split goes west to east
or north to south. Each split owns its wall, even across multiple T junctions.
"""

from dataclasses import dataclass
from itertools import combinations, pairwise
from math import (
    atan2,
    ceil,
    cos,
    degrees,
    hypot,
    isclose,
    isfinite,
    pi,
    radians,
    sin,
    tau,
)

from ..ir import Node

BRASS = "C99A59"
OAK = "95634B"
CREAM = "EADBC2"
IRON = "323F48"


def _within(inner, outer):
    return all(outer[i] <= inner[i] < inner[i + 2] <= outer[i + 2] for i in (0, 1))


def _overlaps(a, b):
    return all(a[i] < b[i + 2] and b[i] < a[i + 2] for i in (0, 1))


def _centered(x, z, w, d):
    return x - w / 2, z - d / 2, x + w / 2, z + d / 2


def _axis(axis, across, along):
    return (across, along) if axis == 0 else (along, across)


@dataclass(frozen=True)
class SharedWall:
    axis: int
    at: float
    start: float
    end: float
    host: object


class FloorPlan:
    """Partition a story with nested {split, ratios, zones} dictionaries.

    Leaves may be room IDs or {id, program} dictionaries. Supply a rectangular
    interior bounds override for a wing that only partially encloses its bounds.
    """

    def __init__(
        self,
        story,
        layout=None,
        *,
        bounds=None,
        inset=1.0,
        partition_thickness=0.6,
        color="E9DCC6",
    ):
        self.story = story
        x0, z0, x1, z1 = story.bounds
        self.bounds = bounds or (x0 + inset, z0 + inset, x1 - inset, z1 - inset)
        if not _within(self.bounds, story.bounds) or not 0 < partition_thickness < 4:
            raise ValueError("Invalid floor plan bounds or partition thickness")
        self.thickness = partition_thickness
        self.color = color
        self.rooms = {}
        self.partitions = []
        self.shared = {}
        self.connections = []
        if layout is not None:
            self.layout(layout)

    def split(self, axis, zones, ratios=None):
        return self.layout({"split": axis, "zones": zones, "ratios": ratios})

    def layout(self, layout):
        if self.rooms:
            raise ValueError("This plan is already partitioned")
        leaves, cuts = {}, []

        def divide(zone, bounds):
            if isinstance(zone, str):
                zone = {"id": zone}
            if "split" not in zone:
                key = zone.get("id")
                if not key or key in leaves:
                    raise ValueError(f"Missing or duplicate room ID {key!r}")
                program = zone.get("program", "room")
                clear = min(bounds[i + 2] - bounds[i] for i in (0, 1)) - self.thickness
                if clear <= 0 or (program in ("hallway", "corridor") and clear < 4.5):
                    raise ValueError(f"Room {key!r} is too narrow")
                leaves[key] = (bounds, program)
                return
            zones = zone["zones"]
            weights = zone.get("ratios")
            if weights is None:
                weights = [1] * len(zones)
            if (
                zone["split"] not in ("x", "z")
                or len(zones) < 2
                or len(zones) != len(weights)
                or not all(isfinite(w) and w > 0 for w in weights)
            ):
                raise ValueError(
                    "Expected an x or z split and one positive ratio per zone"
                )
            axis = 0 if zone["split"] == "x" else 1
            other = 1 - axis
            lo, hi = bounds[axis], bounds[axis + 2]
            unit = (hi - lo) / sum(weights)
            edges = [lo]
            for weight in weights[:-1]:
                edges.append(edges[-1] + weight * unit)
                cuts.append((axis, edges[-1], bounds[other], bounds[other + 2]))
            edges.append(hi)
            for child, (start, end) in zip(zones, pairwise(edges), strict=True):
                box = list(bounds)
                box[axis], box[axis + 2] = start, end
                divide(child, tuple(box))

        divide(layout, self.bounds)
        for name, (box, program) in leaves.items():
            room = self.story.room(name, box, program=program)
            room.metadata.update(
                floor_y=self.story.y,
                clear_height=self.story.height - self.story.slab.size[1],
                wall_margin=self.thickness / 2 + 0.12,
                reserved=[],
                furniture=[],
                openings=self.story.metadata.get("openings", []),
            )
            self.rooms[name] = room
        t = self.thickness
        h = self.story.height - self.story.slab.size[1]
        for axis, at, start, end in cuts:
            # A new wall butts against its parent's face, never its center line.
            a = start + (t / 2 if start != self.bounds[1 - axis] else 0)
            b = end - (t / 2 if end != self.bounds[3 - axis] else 0)
            x, z = _axis(axis, at, (a + b) / 2)
            w, d = _axis(axis, t, b - a)
            host = self.story.box(
                "Partition",
                x,
                self.story.y + h / 2,
                z,
                w,
                h,
                d,
                self.color,
                role="interior_wall",
                collide=True,
            )
            self.partitions.append(host)
            for first, second in combinations(self.rooms.values(), 2):
                u, v = first.bounds, second.bounds
                if not (u[axis + 2] == at == v[axis] or v[axis + 2] == at == u[axis]):
                    continue
                left = max(a, u[1 - axis], v[1 - axis])
                right = min(b, u[3 - axis], v[3 - axis])
                if right > left:
                    self.shared[frozenset((first.id, second.id))] = SharedWall(
                        axis, at, left, right, host
                    )
        self.story.metadata["connections"] = self.connections
        return self

    def connect(
        self,
        room_a,
        room_b,
        *,
        kind="door",
        width=None,
        height=8,
        offset=0,
        interactive=True,
    ):
        """Cut a shared partition. Offset runs along +X or +Z from the midpoint."""
        pair = frozenset((room_a, room_b))
        if pair not in self.shared:
            raise ValueError(f"{room_a} and {room_b} have no shared wall")
        if kind not in (
            "door",
            "double_door",
            "sliding_door",
            "archway",
            "open_casing",
        ):
            raise ValueError(f"Unknown opening type {kind!r}")
        wall = self.shared[pair]
        if width is None:
            width = 8 if kind == "double_door" else 4.5
        center = (wall.start + wall.end) / 2 + offset
        if (
            not 4 <= width <= wall.end - wall.start - 1 - 2 * abs(offset)
            or not 7 <= height <= wall.host.size[1] - 0.3
        ):
            raise ValueError(
                "Door needs a clear 4 × 7 opening and half a stud on each side"
            )
        x, z = _axis(wall.axis, wall.at, center)
        w, d = _axis(wall.axis, self.thickness, width)
        y = self.story.y
        swinging = interactive and kind in ("door", "double_door")
        span = width / (2 if kind == "double_door" else 1)
        clear = _centered(
            x, z, *_axis(wall.axis, 2 * max(3, span if swinging else 0), width + 0.6)
        )
        # Doors on opposite sides of a hall may share approach space.
        for hole in wall.host.cutouts:
            along = 2 if wall.axis == 0 else 0
            previous = wall.host.position[along] + hole.offset[along]
            if abs(center - previous) < (width + hole.size[along]) / 2 + 0.4:
                raise ValueError("Door frames overlap")
        for name in pair:
            for item in self.rooms[name].metadata["furniture"]:
                if _overlaps(clear, item["bounds"]):
                    raise ValueError("Door clearance conflicts with furniture")
        pos = (x, y + height / 2, z)
        opening = wall.host.cut(
            "ArchOpening" if kind == "archway" else "DoorOpening",
            tuple(a - b for a, b in zip(pos, wall.host.position, strict=True)),
            (w, height, d),
        )
        for name in pair:
            self.rooms[name].metadata["reserved"].append(clear)
        self.connections.append(
            {
                "from": room_a,
                "to": room_b,
                "type": kind,
                "width": width,
                "height": height,
                "center": pos,
            }
        )

        def frame(name, u, v, length, high):
            dx, dz = _axis(wall.axis, 0, u)
            fw, fd = _axis(wall.axis, self.thickness + 0.16, length)
            self.story.box(
                name, x + dx, y + v, z + dz, fw, high, fd, BRASS, "Metal", role="trim"
            )

        for sign in (-1, 1):
            frame("Door jamb", sign * (width / 2 + 0.13), height / 2, 0.2, height)
        frame("Door head", 0, height + 0.15, width + 0.46, 0.24)
        if kind == "archway":
            crown = min(wall.host.size[1] - height - 0.12, width / 4)
            for side in (-1, 1):
                points = []
                for i in range(13):
                    a = i * pi / 12
                    dx, dz = _axis(
                        wall.axis,
                        side * (self.thickness / 2 + 0.06),
                        width / 2 * cos(a),
                    )
                    points.append((x + dx, y + height + crown * sin(a), z + dz))
                for a, b in pairwise(points):
                    self.story.rod("Arch trim", a, b, 0.14, BRASS, role="trim")
        if interactive and (swinging or kind == "sliding_door"):
            for sign in (-1, 1) if kind == "double_door" else (-1,):
                hx, hz = _axis(wall.axis, 0, sign * width / 2)
                cx, cz = _axis(wall.axis, 0, sign * (width - span) / 2)
                self.story.interactive(
                    "HingedDoor" if swinging else "SlidingDoor",
                    "Door leaf",
                    (x + cx, pos[1], z + cz),
                    (span, height, 0.16),
                    hinge=(x + hx, y, z + hz),
                    pivot=(x + hx, y, z + hz),
                    swing=-sign * 90 if swinging else 0,
                    hinge_side="left" if sign < 0 else "right",
                    rotation=(0, 90 if wall.axis == 0 else 0, 0),
                )
                # Preview the door open so its clear passage remains legible.
                if swinging:
                    dx, dz = _axis(wall.axis, span / 2, sign * (width / 2 + 0.08))
                    fw, fd = _axis(wall.axis, span, 0.14)
                    self.story.box(
                        "Open leaf",
                        x + dx,
                        pos[1],
                        z + dz,
                        fw,
                        height - 0.06,
                        fd,
                        OAK,
                        "Wood",
                        role="interior_wall",
                    )
        return opening

    def furnish(self, room, preset, **options):
        return furniture(self.rooms[room], preset, **options)


def _void(story, bounds):
    x0, z0, x1, z1 = bounds
    slab = story.slab
    x, _, z = slab.position
    return slab.cut(
        "StairwellCutout",
        ((x0 + x1) / 2 - x, 0, (z0 + z1) / 2 - z),
        (x1 - x0, slab.size[1], z1 - z0),
    )


def _rail(node, a, b, *, end_post=True):
    """A brass handrail and guard over a continuous, narrow collision barrier."""
    x, y, z = a
    dx, dy, dz = (u - v for u, v in zip(b, a, strict=True))
    run = hypot(dx, dz)
    for h, diameter, color in ((3.55, 0.18, BRASS), (1.55, 0.1, IRON)):
        node.rod(
            "Guard rail",
            (x, y + h, z),
            (b[0], b[1] + h, b[2]),
            diameter,
            color,
            role="trim",
            merge_group="Interior",
        )
    count = ceil(run / 2.5)
    for i in range(count + int(end_post)):
        u = i / count
        node.box(
            "Baluster",
            x + u * dx,
            y + u * dy + 1.76,
            z + u * dz,
            0.13,
            3.58,
            0.13,
            IRON,
            "Metal",
            role="trim",
            instance_key="stair_baluster",
            merge_group="Interior",
        )
    node.collider(
        "Guard",
        (x + dx / 2, y + (dy + 3.55) / 2, z + dz / 2),
        (0.14, abs(dy) + 3.55, run),
        rotation=(0, degrees(atan2(dx, dz)), 0),
    )


def _flight(node, start, end, n, width, railing):
    x, y, z = start
    dx, dy, dz = (u - v for u, v in zip(end, start, strict=True))
    dist = hypot(dx, dz)
    yaw = (0, degrees(atan2(dx, dz)), 0)
    rise, run = dy / n, dist / n
    node.collider(
        "Stair ramp",
        (x + dx / 2, y + dy / 2, z + dz / 2),
        (width, dy, dist),
        "Wedge",
        yaw,
    )
    for i in range(n):
        t = (i + 0.5) / n
        node.box(
            "Tread",
            x + dx * t,
            y + dy * t,
            z + dz * t,
            width,
            rise,
            run,
            CREAM,
            "Marble",
            role="floor_slab",
            rotation=yaw,
        )
        t = (i + 0.04) / n
        node.box(
            "Nosing",
            x + dx * t,
            y + rise * (i + 1) + 0.025,
            z + dz * t,
            width - 0.16,
            0.05,
            0.095,
            BRASS,
            "Metal",
            role="trim",
            rotation=yaw,
            merge_group="Interior",
        )
    # Stringers under both edges keep the open underside of a flight supported.
    for sign in (-1, 1):
        u = sign * (width / 2 - 0.08)
        sx, sz = x + dz / dist * u, z - dx / dist * u
        node.rod(
            "Stringer",
            (sx, y, sz),
            (sx + dx, y + dy, sz + dz),
            0.27,
            IRON,
            role="trim",
            merge_group="Interior",
        )
        if railing:
            _rail(node, (sx, y, sz), (sx + dx, y + dy, sz + dz))


def _landing(node, box, y):
    a, b, c, d = box
    node.box(
        "Landing",
        (a + c) / 2,
        y - 0.22,
        (b + d) / 2,
        c - a,
        0.44,
        d - b,
        CREAM,
        "Marble",
        role="floor_slab",
        collide=True,
    )


def _protect_opening(lower, upper, area, kind, width):
    """Protect slab edges while leaving the arrival and continuing flights clear."""
    a, b, c, d = area
    x = (a + c) / 2
    y = upper.y
    # A later flight in the same stack supersedes the removable end guard.
    lower.children[:] = [
        child
        for child in lower.children
        if child.metadata.get("stair_entry") != (kind, x, d)
    ]
    _rail(upper, (a - 0.12, y, b), (a - 0.12, y, d))
    if kind != "straight":
        _rail(upper, (a, y, b - 0.12), (c, y, b - 0.12))
    if kind == "l_turn":
        _rail(upper, (a + width + 0.12, y, b + width), (a + width + 0.12, y, d))
        _rail(upper, (a + width, y, b + width + 0.12), (c, y, b + width + 0.12))
    else:
        _rail(upper, (c + 0.12, y, b), (c + 0.12, y, d))
    if kind == "spiral":
        opening = (c - a) / 4
        _rail(upper, (a, y, d + 0.12), (x - opening, y, d + 0.12))
        _rail(upper, (x + opening, y, d + 0.12), (c, y, d + 0.12))
    else:
        start = x - width / 2 if kind == "grand_split" else a
        if not any(
            s["type"] == kind and s["bounds"][3] == d
            for s in upper.metadata.get("stairs", [])
        ):
            end_guard = upper.add(Node("Stair entry guard", stair_entry=(kind, x, d)))
            _rail(end_guard, (start, y, d + 0.12), (start + width, y, d + 0.12))


@dataclass(frozen=True)
class Staircase:
    """Build a stair between adjacent stories. North is the initial direction.

    For repeated cores, room bounds align the foot of each flight with the
    arrival landing below, including where floor-to-floor heights change.
    """

    kind: str = "u_turn"
    width: float = 5
    run: float = 1.25
    radius: float | None = None
    railing: bool = True
    center: tuple[float, float] | None = None
    from_story: int = 0
    to_story: int | None = None

    @classmethod
    def spiral(cls, **kwargs):
        return cls("spiral", **kwargs)

    def build(self, lower, upper, *, center=None, bounds=None):
        if self.kind not in ("straight", "l_turn", "u_turn", "grand_split", "spiral"):
            raise ValueError("Unknown stair type")
        h = upper.y - lower.y
        if not isclose(h, lower.height) or upper.index != lower.index + 1:
            raise ValueError("Stairs must join adjacent floors")
        if h - upper.slab.size[1] < 6:
            raise ValueError("Stairs need at least six studs of headroom")
        if not self.width >= 4.5 or not self.run >= 1.1:
            raise ValueError("Stair width must be at least 4.5 and run at least 1.1")
        center = self.center if center is None else center
        if center is not None and bounds is not None:
            raise ValueError("Specify either a center or room bounds")
        bounds = bounds or lower.bounds
        w = self.width
        turned = self.kind not in ("straight", "spiral")
        n = ceil(h / 2) if turned else ceil(h)
        count = n * 2 if turned else n
        rise = h / count
        headroom = h - upper.slab.size[1]
        run = self.run
        depth = n * run + (w if turned else 0)
        wide = {"u_turn": 2 * w + 0.6, "grand_split": 3 * w + 1.2, "l_turn": depth}.get(
            self.kind, w
        )
        if self.kind == "spiral":
            # Reserve a sixth of the circle for a level arrival before the
            # next flight. Measure the run along the tread's center line.
            half_angle = 5 * pi / (6 * n)
            r = (
                self.radius
                if self.radius is not None
                else max(w + 1.5, w / 2 + run / (2 * sin(half_angle)))
            )
            run = 2 * (r - w / 2) * sin(half_angle)
            if r < w + 0.55 or run < 1.1:
                raise ValueError("Spiral radius leaves too little walking space")
            wide = depth = 2 * r
        if headroom < 6:
            raise ValueError("Stairs need at least six studs of headroom")
        if center is None:
            x = (bounds[0] + bounds[2]) / 2
            if self.kind in ("u_turn", "grand_split"):
                z = bounds[3] - 5.5 - depth / 2
            else:
                z = (bounds[1] + bounds[3]) / 2
        else:
            x, z = center
        area = _centered(x, z, wide, depth)
        if not all(_within(area, box) for box in (lower.bounds, upper.bounds, bounds)):
            raise ValueError(f"Insufficient room for a {wide:g} × {depth:g} stair")
        if any(
            _overlaps(area, item["bounds"]) for item in lower.metadata.get("stairs", [])
        ):
            raise ValueError("Overlapping stair cores")
        a, b, c, d = area
        y, top = lower.y, upper.y
        if self.kind == "l_turn":
            # Preserve the usable corner opposite the L.
            _void(upper, (a, b, a + w, d))
            _void(upper, (a + w, b, c, b + w))
        else:
            _void(upper, area)
        if self.kind == "spiral":
            self._spiral(lower, upper, x, z, r, n, rise)
        elif self.kind == "straight":
            _flight(lower, (x, y, d), (x, top, b), n, w, self.railing)
        else:
            mid = y + h / 2
            landing = (a, b, a + w if self.kind == "l_turn" else c, b + w)
            _landing(lower, landing, mid)
            entry = x if self.kind == "grand_split" else a + w / 2
            _flight(lower, (entry, y, d), (entry, mid, b + w), n, w, self.railing)
            if self.kind == "l_turn":
                _flight(
                    lower,
                    (a + w, mid, b + w / 2),
                    (c, top, b + w / 2),
                    n,
                    w,
                    self.railing,
                )
            else:
                exits = [c - w / 2]
                if self.kind == "grand_split":
                    exits.append(a + w / 2)
                for exit_x in exits:
                    _flight(
                        lower,
                        (exit_x, mid, b + w),
                        (exit_x, top, d),
                        n,
                        w,
                        self.railing,
                    )
            # Support and protect the exposed edges of the half landing.
            for side in (a + 0.2, landing[2] - 0.2):
                if lower.slab.cutouts:
                    # Hang upper landings from the slab edge rather than
                    # planting a pier in the middle of the opening below.
                    lower.rod(
                        "Landing hanger",
                        (side, mid - 0.2, b + 0.2),
                        (side, top - upper.slab.size[1], b - 0.12),
                        0.22,
                        IRON,
                        role="interior_wall",
                    )
                    continue
                lower.box(
                    "Landing pier",
                    side,
                    y + (mid - y - 0.44) / 2,
                    b + 0.2,
                    0.36,
                    mid - y - 0.44,
                    0.36,
                    IRON,
                    "Metal",
                    role="interior_wall",
                    collide=True,
                )
            if self.railing:
                # The rear run owns both corner posts. Side returns end on
                # those posts instead of contributing a second coincident box.
                _rail(lower, (a, mid, b), (landing[2], mid, b))
                _rail(lower, (a, mid, b + w), (a, mid, b), end_post=False)
                if self.kind != "l_turn":
                    _rail(lower, (c, mid, b + w), (c, mid, b), end_post=False)
        if self.railing:
            _protect_opening(lower, upper, area, self.kind, w)
        record = {
            "type": self.kind,
            "to_story": upper.id,
            "steps": count,
            "rise": rise,
            "run": run,
            "width": w,
            "headroom": headroom,
            "bounds": area,
        }
        lower.metadata.setdefault("stairs", []).append(record)
        return record

    def _spiral(self, lower, upper, x, z, r, n, rise):
        w = self.width
        y = lower.y
        lower.rod("Newel", (x, y, z), (x, upper.y, z), 0.86, IRON, role="interior_wall")
        inner = r - w
        # The radial edges meet both flights exactly, including on stacked stairs.
        q = cos(pi / 6)
        upper.extrude(
            "Landing",
            [
                (x - inner / 2, z + inner * q),
                (x + inner / 2, z + inner * q),
                (x + r / 2, z + r * q),
                (x + r / 2, z + r),
                (x - r / 2, z + r),
                (x - r / 2, z + r * q),
            ],
            upper.y - 0.44,
            0.44,
            CREAM,
            "Marble",
            role="floor_slab",
            collide=True,
        )
        angle_step = 5 * tau / (6 * n)
        for i in range(n):
            a = pi / 6 + angle_step * i
            b = a + angle_step
            angle = (a + b) / 2
            rot = (0, 90 + degrees(angle), 0)
            at = y + i * rise
            points = [
                (x + radius * sin(t), z + radius * cos(t))
                for radius, t in ((inner, a), (r, a), (r, b), (inner, b))
            ]
            lower.extrude(
                "Spiral tread", points, at, rise, CREAM, "Marble", role="floor_slab"
            )
            lower.rod(
                "Spoke",
                (x, at + 0.14, z),
                (x + inner * sin(angle), at + 0.14, z + inner * cos(angle)),
                0.24,
                IRON,
                role="interior_wall",
            )
            # Parallel ramp strips approximate the fan's changing chord length.
            for j in range(4):
                outer = r - w + (j + 1) * w / 4
                radius = (outer - w / 8) * cos(angle_step / 2)
                px, pz = x + radius * sin(angle), z + radius * cos(angle)
                size = (
                    w / 4 * cos(angle_step / 2),
                    rise,
                    2 * outer * sin(angle_step / 2),
                )
                lower.collider(
                    "Stair ramp", (px, at + rise / 2, pz), size, "Wedge", rot
                )
            if self.railing:
                for radius in (r - w + 0.06, r - 0.06):
                    p = (x + radius * sin(a), at, z + radius * cos(a))
                    q = (x + radius * sin(b), at + rise, z + radius * cos(b))
                    _rail(lower, p, q, end_post=False)


@dataclass(frozen=True)
class ElevatorShaft:
    """Enclosed lift core with paired landing doors, a call plate and guide rails."""

    width: float = 9
    depth: float = 9
    door_width: float = 5

    def build(self, stories, *, center=(0, 0)):
        floors = list(stories)
        w, d = self.width, self.depth
        x, z = center
        if not 4 <= self.door_width <= w - 2 or d < 6:
            raise ValueError("A shaft needs a 4-stud entry and room for its jambs")
        if len(floors) < 2 or any(
            not isclose(a.y + a.height, b.y) for a, b in pairwise(floors)
        ):
            raise ValueError("A shaft needs contiguous stories")
        bounds = _centered(x, z, w, d)
        if any(not _within(bounds, s.bounds) or s.height < 9.5 for s in floors):
            raise ValueError("Shaft does not fit every story")
        a, b, c, front = bounds
        for i, s in enumerate(floors):
            if i:
                _void(s, (a + 0.5, b + 0.5, c - 0.5, front - 0.5))
            h = s.height - s.slab.size[1]
            for sx in (a + 0.25, c - 0.25):
                s.box(
                    "Shaft side",
                    sx,
                    s.y + h / 2,
                    z,
                    0.5,
                    h,
                    d,
                    CREAM,
                    role="interior_wall",
                    collide=True,
                )
            s.box(
                "Shaft rear",
                x,
                s.y + h / 2,
                b + 0.25,
                w - 1,
                h,
                0.5,
                IRON,
                role="interior_wall",
                collide=True,
            )
            wall = s.box(
                "Lift portal",
                x,
                s.y + h / 2,
                front - 0.25,
                w - 1,
                h,
                0.5,
                CREAM,
                role="interior_wall",
                collide=True,
            )
            wall.cut("DoorOpening", (0, 4 - h / 2, 0), (self.door_width, 8, 0.5))
            for sign in (-1, 1):
                offset = sign * self.door_width / 4
                px = x + offset
                s.box(
                    "Lift guide",
                    x + sign * (w / 2 - 0.65),
                    s.y + s.height / 2,
                    z,
                    0.22,
                    s.height,
                    0.28,
                    IRON,
                    "Metal",
                    role="interior_wall",
                )
                s.box(
                    "Lift gate",
                    px,
                    s.y + 4,
                    front - 0.22,
                    self.door_width / 2 - 0.04,
                    8,
                    0.14,
                    "8D989A",
                    "Metal",
                    role="interior_wall",
                )
                s.interactive(
                    "SlidingDoor",
                    "Lift gate",
                    (px, s.y + 4, front - 0.22),
                    (self.door_width / 2, 8, 0.14),
                    travel=(offset * 2, 0, 0),
                    level=i,
                )
                s.box(
                    "Portal jamb",
                    x + sign * (self.door_width / 2 + 0.1),
                    s.y + 4,
                    front,
                    0.2,
                    8,
                    0.26,
                    BRASS,
                    "Metal",
                    role="trim",
                    merge_group="Interior",
                )
            s.box(
                "Lift header",
                x,
                s.y + 8.13,
                front,
                self.door_width + 0.4,
                0.26,
                0.26,
                BRASS,
                "Metal",
                role="trim",
                merge_group="Interior",
            )
            s.box(
                "Call plate",
                x + self.door_width / 2 + 0.58,
                s.y + 3.7,
                front + 0.05,
                0.42,
                1,
                0.1,
                IRON,
                "Metal",
                role="trim",
                merge_group="Interior",
            )
            s.box(
                "Call button",
                x + self.door_width / 2 + 0.58,
                s.y + 3.7,
                front + 0.13,
                0.19,
                0.19,
                0.07,
                BRASS,
                "Neon",
                role="trim",
                merge_group="Interior",
            )
            s.metadata.setdefault("elevators", []).append(
                {
                    "bounds": bounds,
                    "levels": [level.id for level in floors],
                    "door_width": self.door_width,
                }
            )
        return bounds


# Local furniture faces +Z. Dimensions are full wall frontage and depth.
FURNITURE = {
    "sofa": (7, 7.4),
    "bed": (10.8, 8.2),
    "desk": (6, 5.8),
    "reception_desk": (9, 3),
    "bar": (8, 5.8),
    "cafe_table": (7.4, 3.4),
    "bookcase": (5, 1.4),
    "concierge": (9, 7.5),
    "sideboard": (6.8, 2.4),
    "arcade": (3.2, 3.4),
    "wardrobe": (5.8, 2.7),
    "parlor_palm": (3.8, 3.8),
}


def furniture(room, preset, *, wall="north", offset=0):
    """Fit an item against a room wall, sliding around door swings and other items."""
    if preset not in FURNITURE or wall not in ("north", "south", "east", "west"):
        raise ValueError("Unknown furniture preset or wall")
    w, d = FURNITURE[preset]
    if (
        preset in ("wardrobe", "concierge")
        and room.metadata.get("clear_height", 12) < 9
    ):
        raise ValueError(f"Insufficient ceiling clearance for {preset}")
    a, b, c, f = room.bounds
    yaw = {"north": 0, "east": -90, "south": 180, "west": 90}[wall]
    dx, dz = round(sin(radians(yaw))), round(cos(radians(yaw)))
    along = c - a if dz else f - b
    margin = max(0.5, room.metadata.get("wall_margin", 0))
    limit = (along - w) / 2 - margin
    x0, z0 = (a + c) / 2, (b + f) / 2
    if dx:
        x0 -= dx * ((c - a - d) / 2 - margin)
    else:
        z0 -= dz * ((f - b - d) / 2 - margin)
    used = list(room.metadata.setdefault("reserved", []))
    # Leave open approaches to facade doors. A tall freestanding cabinet
    # must also stay clear of windows, even when its back misses the glazing.
    for opening in room.metadata.get("openings", []):
        is_window = opening["kind"] == "WindowOpening"
        if is_window and preset not in ("bookcase", "arcade", "wardrobe"):
            continue
        px, _, pz = opening["position"]
        dims = (opening["width"] + 0.6, 3 if is_window else 8)
        if opening["side"] in ("east", "west"):
            dims = dims[::-1]
        used.append(_centered(px, pz, *dims))
    # The closest feasible position lies at the requested offset, an edge
    # of an occupied interval or a limit of the supporting wall.
    positions = {-limit, limit, offset}
    for box in used:
        axis = 0 if dz else 1
        ref = x0 if dz else z0
        positions.update(
            (box[axis] - ref - w / 2 - 0.15, box[axis + 2] - ref + w / 2 + 0.15)
        )
    for shift in sorted(positions, key=lambda u: (abs(u - offset), u)):
        if not -limit <= shift <= limit:
            continue
        x, z = (x0 + shift, z0) if dz else (x0, z0 + shift)
        area = _centered(x, z, w if dz else d, d if dz else w)
        if _within(area, room.bounds) and not any(
            _overlaps(area, item) for item in used
        ):
            break
    else:
        raise ValueError(f"No clear space for {preset} against the {wall} wall")
    y = room.metadata["floor_y"]
    room.metadata["reserved"].append(area)
    room.metadata.setdefault("furniture", []).append(
        {"preset": preset, "wall": wall, "bounds": area}
    )

    from .furnishings import dress

    dress(room, preset, x, y, z, yaw)
    return area
