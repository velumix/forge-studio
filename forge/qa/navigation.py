"""Link traversable openings and floor penetrations into a room graph."""

from collections import defaultdict, deque
from math import cos, radians, sin

from shapely import box, union_all

from ..arch import Building, Wing
from ..arch.walls import SIDES
from ..ir import CollisionPrimitive, Room, SolidVolume, Story


def _distance(bounds, x, z):
    a, b, c, d = bounds
    return max(0, a - x, x - c) ** 2 + max(0, b - z, z - d) ** 2


def _nearest(rooms, x, z):
    return min(rooms, key=lambda r: _distance(r.bounds, x, z), default=None)


def _openings(s):
    for host in s.elements:
        if not isinstance(host, SolidVolume) or not host.cutouts:
            continue
        angle = radians(host.rotation[1])
        for cut in host.cutouts:
            if cut.kind not in ("ArchOpening", "DoorOpening"):
                continue
            normal = 0 if host.size[0] < host.size[2] else 2
            span = 2 - normal
            if (
                cut.size[normal]
                < host.size[normal] + 2 * abs(cut.offset[normal]) - 1e-5
            ):
                continue
            x, y, z = cut.offset
            wx = host.position[0] + x * cos(angle) + z * sin(angle)
            wz = host.position[2] + z * cos(angle) - x * sin(angle)
            elevation = host.position[1] + y - cut.size[1] / 2
            if cut.kind == "ArchOpening" and elevation > s.y + 0.05:
                continue  # arch crown slices, or an arched window with a sill
            # World-space normal axis. Partitions can face X or Z without rotation.
            axis = (
                0 if (host.size[0] < host.size[2]) != (abs(sin(angle)) > 0.7071) else 2
            )
            yield (
                wx,
                wz,
                axis,
                min(
                    cut.size[span],
                    host.size[span] / 2 + cut.size[span] / 2 - abs(cut.offset[span]),
                ),
                min(cut.size[1], host.position[1] + host.size[1] / 2 - elevation),
                host,
                elevation,
            )


def _doorways(s, rooms, geo, report, label):
    holes = list(_openings(s))
    exterior = [
        o
        for o in s.metadata.get("openings", [])
        if o["kind"] in ("DoorOpening", "ArchOpening") and o.get("sill", 0) <= 0.05
    ]
    internal = s.metadata.get("connections", [])
    for item in [*exterior, *internal]:
        x, _, z = item["position"] if "position" in item else item["center"]
        match = next(
            (i for i, h in enumerate(holes) if abs(x - h[0]) + abs(z - h[1]) < 0.02),
            None,
        )
        if match is None:
            report.error(
                "DOOR_CLEARANCE",
                label,
                f"Door at ({x:.2f}, {z:.2f}) has no through opening.",
                "Cut the wall through its full thickness.",
            )
            continue
        _, _, axis, width, height, host, elevation = holes.pop(match)
        width = min(width, item["width"])
        height = min(height, item["height"])
        room = _nearest(rooms, x, z)
        target = label + ("/" + room.id if room else "")
        if width < 4 - 1e-5 or height < 7 - 1e-5 or abs(elevation - s.y) > 0.05:
            report.error(
                "DOOR_CLEARANCE",
                target,
                f"Door to {host.name} measures {width:g} × {height:g} at elevation {elevation:g}.",
                "Provide a level 4 × 7 stud through opening.",
            )
            continue
        obstruction = geo.blocks(x, z, s.y, width, height, axis)
        if obstruction:
            report.error(
                "DOOR_CLEARANCE",
                target,
                f"{obstruction.name} blocks {host.name} near ({x:.2f}, {z:.2f}).",
                f"Move {obstruction.name} outside the 3.5-stud swing area.",
                blocker=obstruction.name,
            )
            continue
        yield x, z, room, {**item, "width": width}
    for x, z, axis, width, height, host, elevation in holes:
        if host.role == "interior_wall" and host.name == "Partition":
            continue
        if (
            width < 4
            or height < 7
            or abs(elevation - s.y) > 0.05
            or geo.blocks(x, z, s.y, width, height, axis)
        ):
            report.error(
                "DOOR_CLEARANCE",
                label,
                f"Invalid doorway in {host.name}.",
                "Provide a clear 4 × 7 opening with 3.5 stud approaches.",
            )
        elif host.role == "exterior_shell" and not hasattr(s, "_facade"):
            yield x, z, _nearest(rooms, x, z), {"side": "custom", "width": width}


def _penetration(upper):
    slab = upper.slab
    boxes = []
    for cut in slab.cutouts:
        if (
            cut.kind != "StairwellCutout"
            or cut.size[1] < slab.size[1] + abs(cut.offset[1]) * 2 - 1e-5
        ):
            continue
        x = slab.position[0] + cut.offset[0]
        z = slab.position[2] + cut.offset[2]
        w, _h, d = cut.size
        boxes.append(box(x - w / 2, z - d / 2, x + w / 2, z + d / 2))
    return union_all(boxes).buffer(1e-5)


def _stair(s, upper, record, report, label, geo):
    a, b, c, d = record["bounds"]
    w = record["width"]
    expected = box(a, b, c, d)
    if record["type"] == "l_turn":
        expected = box(a, b, a + w, d).union(box(a, b, c, b + w))
    faults = []
    if (
        not upper
        or upper.slab not in upper.elements
        or not _penetration(upper).covers(expected)
    ):
        faults.append("missing or mismatched upper slab cut")
    if record["rise"] > 1.2 or record["run"] < 1.1 or w < 4 or record["steps"] < 1:
        faults.append("rise, run, or width outside R15 limits")
    if min(record["headroom"], s.height - s.slab.size[1]) < 6:
        faults.append("headroom below 6 studs")
    ramps = []
    steps = []
    for v in s.elements:
        if not isinstance(v, (CollisionPrimitive, SolidVolume)):
            continue
        x, _, z = v.position
        if _distance(record["bounds"], x, z) > 1e-6:
            continue
        if v.name == "Stair ramp" and v.shape == "Wedge" and v.can_collide:
            ramps.append(v)
        if v.name in ("Tread", "Spiral tread"):
            steps.append(v)
            if v.size[1] > 1.20001 or (
                v.name == "Tread" and (v.size[2] < 1.09999 or v.size[0] < 4)
            ):
                faults.append("noncompliant physical tread")
    if len(steps) < record["steps"] or not ramps:
        faults.append("missing treads or walkable ramp")
    elif upper:
        low = min(v.position[1] - v.size[1] / 2 for v in ramps)
        top = max(v.position[1] + v.size[1] / 2 for v in ramps)
        if abs(low - s.y) > 0.05 or abs(top - upper.y) > 0.05:
            faults.append("ramps do not reach both floors")
        for tread in steps:
            x, y, z = tread.position
            foot = y + tread.size[1] / 2
            for t in s.elements:
                if (
                    not isinstance(t, SolidVolume)
                    or t.role
                    not in ("roof", "exterior_shell", "interior_wall", "floor_slab")
                    or t.name in ("Tread", "Spiral tread", "Slab")
                    or id(t) not in geo.index
                ):
                    continue
                i = geo.index[id(t)]
                if (
                    foot < geo.lo[i, 1] < foot + 6 - 1e-5
                    and _distance(geo.rect(i), x, z) < 1e-6
                ):
                    faults.append(f"{t.name} obstructs headroom")
                    break
    if faults:
        report.error(
            "STAIR_R15",
            label,
            ", ".join(dict.fromkeys(faults)) + ".",
            "Use rise ≤1.2, run ≥1.1, width ≥4, 6 studs headroom and a matching ramp and upper slab cut.",
        )
        return False
    if record["run"] < 1.2:
        report.warn(
            "STAIR_R15",
            label,
            "Tread depth meets the 1.1-stud minimum.",
            "Allow 1.2 studs for a more comfortable stride.",
        )
    return True


def inspect(graph, geo, report):
    wings = [n for n in graph.nodes() if isinstance(n, Wing)]
    owners = {
        w: b.id
        for b in graph.nodes()
        if isinstance(b, Building)
        for w in b.wings.values()
    }
    labels = {
        s: "/".join(filter(None, (owners.get(wing), wing.id, s.id)))
        for wing in wings
        for s in wing.stories
    }
    lights = graph.lights
    stories = [n for n in graph.nodes() if isinstance(n, Story)]
    rooms = {
        s: [n for n in s.children if isinstance(n, Room)]
        for s in stories
        if s.enterable
    }
    names = {r: labels.get(s, s.id) + "/" + r.id for s in rooms for r in rooms[s]}
    edges = defaultdict(set)
    doors = []

    def join(a, b):
        if a and b:
            edges[a].add(b)
            edges[b].add(a)

    for s in stories:
        label = labels.get(s, s.id)
        openings = s.metadata.get("openings", [])
        if (
            not s.enterable
            and s.index > 0
            and any(
                isinstance(v, SolidVolume)
                and 0 < v.transparency < 1
                and (v.role.startswith("glass") or v.material == "Glass")
                for v in s.walk()
            )
        ):
            report.warn(
                "TRANSPARENCY_BATCH",
                label,
                "Transparent glazing on a non-enterable upper floor.",
                "Use opaque_atlas for upper-floor windows.",
            )
        if not s.enterable:
            continue
        by_id = {r.id: r for r in rooms[s]}
        for x, z, room, item in _doorways(s, rooms[s], geo, report, label):
            if "from" in item:
                join(by_id.get(item["from"]), by_id.get(item["to"]))
            elif room:
                doors.append((s, room, x, z, item["side"], item["width"]))
        for room in rooms[s]:
            a, b, c, d = room.bounds
            if room.program in ("hall", "hallway", "corridor") and (
                min(c - a, d - b) < 4 or s.height - 0.8 < 8
            ):
                report.error(
                    "DOOR_CLEARANCE",
                    names[room],
                    "Corridor is too narrow or low.",
                    "Widen the corridor to 4 studs and allow 8 studs of clear height.",
                )
            lit = any(
                s.y <= v.position[1] < s.y + s.height
                and v.brightness > 0
                and _distance(room.bounds, v.position[0], v.position[2]) < 1e-6
                for v in lights
            )
            if not lit:
                lit = any(
                    o["kind"] in ("WindowOpening", "ArchOpening")
                    and (o["kind"] == "WindowOpening" or o.get("sill", 0) > 0)
                    and _distance(room.bounds, o["position"][0], o["position"][2])
                    <= 2.25
                    for o in openings
                )
            if not lit:
                report.warn(
                    "LIGHTING_COVERAGE",
                    names[room],
                    "Room has no light or daylight opening.",
                    'Set ceiling_lights to "auto_grid" or add a window.',
                )
            for v in room.elements:
                if (
                    isinstance(v, SolidVolume)
                    and v.role == "furniture"
                    and id(v) in geo.index
                ):
                    l, t, r, f = geo.rect(geo.index[id(v)])
                    if l < a - 0.05 or t < b - 0.05 or r > c + 0.05 or f > d + 0.05:
                        report.warn(
                            "DOOR_CLEARANCE",
                            names[room],
                            f"{v.name} crosses the room boundary.",
                            f"Move {v.name} inside the wall line.",
                        )
    for wing in wings:
        for s in wing.stories:
            if s not in rooms:
                continue
            for rec in s.metadata.get("stairs", []):
                upper = next(
                    (
                        u
                        for u in wing.stories
                        if u.index == s.index + 1
                        and u.id == rec["to_story"]
                        and u in rooms
                    ),
                    None,
                )
                if _stair(s, upper, rec, report, labels[s], geo):
                    a, b, c, d = rec["bounds"]
                    join(
                        _nearest(rooms[s], (a + c) / 2, (b + d) / 2),
                        _nearest(rooms[upper], (a + c) / 2, (b + d) / 2),
                    )
            for shaft in s.metadata.get("elevators", []):
                a, b, c, d = shaft["bounds"]
                for upper in wing.stories:
                    if (
                        upper.index == s.index + 1
                        and upper in rooms
                        and upper.id in shaft["levels"]
                        and shaft in upper.metadata.get("elevators", [])
                        and _penetration(upper).contains(
                            box(a + 0.6, b + 0.6, c - 0.6, d - 0.6)
                        )
                    ):
                        join(
                            _nearest(rooms[s], (a + c) / 2, d),
                            _nearest(rooms[upper], (a + c) / 2, d),
                        )
    opposite = {"north": "south", "south": "north", "east": "west", "west": "east"}
    for s, room, x, z, side, width in doors:
        linked = False
        nx, nz = SIDES.get(side, (0, 0))
        for other, target, u, v, edge, other_width in doors:
            along = abs((x - u) * nz - (z - v) * nx)
            across = (u - x) * nx + (v - z) * nz
            if (
                other is not s
                and opposite.get(side) == edge
                and abs(s.y - other.y) < 0.05
                and -0.05 <= across <= 4.05
                and (width + other_width) / 2 - along >= 4 - 1e-5
            ):
                join(room, target)
                linked = True
        if linked:
            continue
        # A door facing a neighboring wing with no aligned through opening
        # cannot be counted as an exterior entrance.
        if any(
            other is not s
            and abs(other.y - s.y) < 0.05
            and other.footprint.contains(x + nx * 2.1, z + nz * 2.1)
            for other in stories
        ):
            report.error(
                "DOOR_CLEARANCE",
                names[room],
                "Doorway faces a solid neighboring wall.",
                "Align both wing openings with at least four studs of shared width.",
            )
        elif s.index == 0 and s.y <= 1.05:
            join("outdoors", room)
    queue = deque(["outdoors"])
    seen = set(queue)
    while queue:
        for target in edges[queue.popleft()]:
            if target not in seen:
                seen.add(target)
                queue.append(target)
    report.metrics.update(rooms=len(names), reachable_rooms=len(seen) - 1)
    for s, level in rooms.items():
        for room in level:
            if room not in seen:
                a, b, c, d = room.bounds
                nearest = _nearest(
                    [r for r in level if r in seen], (a + c) / 2, (b + d) / 2
                )
                patch = (
                    f"Connect {room.id} to {nearest.id}."
                    if nearest
                    else (
                        "Add a ground-level entry."
                        if not s.index
                        else "Add a stair or lift connected to the floor below."
                    )
                )
                report.error(
                    "ROOM_REACHABILITY",
                    names[room],
                    "No route from an exterior entrance.",
                    patch,
                )
    for wing in wings:
        sides = set()
        for s in wing.stories:
            sides.update(o["side"] for o in s.metadata.get("openings", []))
            for v in s.elements:
                if isinstance(v, SolidVolume) and _is_detail(v):
                    x, _, z = v.position
                    a, b, c, d = s.bounds
                    side = min(
                        (
                            (abs(z - b), "north"),
                            (abs(z - d), "south"),
                            (abs(x - a), "west"),
                            (abs(x - c), "east"),
                        )
                    )
                    if side[0] <= 1.5:
                        sides.add(side[1])
        missing = sorted(set(opposite) - sides)
        if missing:
            report.warn(
                "ALL_SIDES_DETAIL",
                wing.id,
                "Blank elevations: " + ", ".join(missing) + ".",
                "Add windows, pilasters or a service door on blank facades.",
            )


def _is_detail(v):
    return v.role.startswith("glass") or any(
        w in v.name.lower() for w in ("pilaster", "fluted pier", "window")
    )
