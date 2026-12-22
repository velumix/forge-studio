"""Compile validated architectural intent to the same IR as Python landmarks."""

from collections import defaultdict
from copy import copy
from itertools import pairwise

from shapely import Polygon, box, union_all

from ..arch import Building, ElevatorShaft, FloorPlan, Site, Staircase, furniture
from ..arch.interior import FURNITURE
from ..arch.site import EDGES, _Kit
from ..arch.walls import SIDES
from ..ir import SceneGraph, SolidVolume
from .schema import Blueprint
from .styles import STYLES


def _data(model, *, explicit=False):
    if model is None:
        return {}
    return model.model_dump(
        mode="json", by_alias=True, exclude_none=True, exclude_unset=explicit
    )


def _site(graph, spec):
    site = Site(graph, spec.width, spec.depth)
    for parcel in spec.parcels:
        values = _data(parcel)
        site.add_parcel(values.pop("id"), **values)
    for plaza in spec.plazas:
        site.add_plaza(**_data(plaza))
    for tree in spec.trees:
        site.add_tree(**_data(tree))
    return site


def _stack(building, spec, site, origin, parcel):
    """Resolve attachments in dependency order, including forward references."""
    waiting = {wing.id: wing for wing in spec.wings}
    stories = {}
    while waiting:
        for key, model in list(waiting.items()):
            fp = model.footprint.build()
            attach = None
            if model.attach:
                target = model.attach
                if target.to not in building.wings:
                    continue
                attach = (
                    target.to,
                    target.edge,
                    target.align,
                    target.overlap,
                    target.offset,
                )
            base = site.place(parcel, fp) if parcel and not attach else origin
            offset = tuple(a + b for a, b in zip(base, model.origin, strict=True))
            wing = building.add_wing(key, fp, origin=offset, attach=attach)
            for group in model.stories:
                for i in range(group.repeat):
                    label = group.id
                    if label and i:
                        label = f"{label}_{i + 1}"
                    setback = group.setback if not i else 0
                    if setback and not isinstance(setback, (float, int)):
                        values = (
                            setback if isinstance(setback, dict) else _data(setback)
                        )
                        fp = wing.footprint.setback(**values)
                        level = wing.add_story(
                            group.height, group.enterable, id=label, footprint=fp
                        )
                    else:
                        level = wing.add_story(
                            group.height, group.enterable, id=label, setback=setback
                        )
                    stories[level] = group
            del waiting[key]
            break
        else:
            raise ValueError(
                f"Unresolved or cyclic wing attachments: {', '.join(waiting)}"
            )
    return stories


def _links(building, spec):
    """Replace window bays on shared elevations with paired clear passages."""
    links = defaultdict(lambda: defaultdict(list))
    supported = set()
    for model in spec.wings:
        attach = model.attach
        if not attach:
            continue
        parent = building.wings[attach.to]
        child = building.wings[model.id]
        side = attach.edge
        if side == "top":
            supported.add(parent)
            continue
        opposite = {"north": "south", "south": "north", "east": "west", "west": "east"}[
            side
        ]
        axis = int(side in ("east", "west"))
        for a in parent.stories:
            for b in child.stories:
                if a.y >= b.y + b.height or b.y >= a.y + a.height:
                    continue
                lo = max(a.bounds[axis], b.bounds[axis])
                hi = min(a.bounds[axis + 2], b.bounds[axis + 2])
                for story, edge in ((a, side), (b, opposite)):
                    offsets = links[story][edge]
                    if (
                        a.enterable
                        and b.enterable
                        and abs(a.y - b.y) < 0.001
                        and hi - lo >= 10
                    ):
                        offsets.append((lo + hi) / 2 - story.footprint.center[axis])
    return links, supported


def _facade(level, spec, style, colors, glass_mode, links, crown):
    base = style["facade"].copy()
    if level.index == 0:
        base.update(style["ground"])
    if not level.enterable:
        base["entry"] = None
    base.update(
        {k: colors[k] for k in ("primary", "secondary", "accent", "glass", "trim")}
    )
    base.update(
        crown=crown, glass_mode=glass_mode if level.enterable else "opaque_atlas"
    )
    opts = _data(spec.facade, explicit=True)
    overrides = {side: opts.pop(side) for side in SIDES if side in opts}
    base.update(opts.pop("default", {}))
    base.update(opts)
    for edge in links:
        overrides[edge] = {
            "entry": None,
            "bay_type": "solid",
            "pattern": (),
            "balconies": False,
            "balcony": None,
            "stringcourse": False,
            "cornice": None,
            "crown": False,
        }
    level.facade({"default": base, **overrides})
    for edge, offsets in links.items():
        for offset in offsets:
            level.cut_opening(edge, kind="archway", width=6, height=8, offset=offset)
    if (
        not level.index
        and level.enterable
        and not any(
            o["kind"] in ("DoorOpening", "ArchOpening")
            for o in level.metadata["openings"]
        )
    ):
        side = next(
            (s for s in ("south", "north", "east", "west") if s not in links), None
        )
        if side:
            level.cut_opening(side, kind="entry", width=6, height=8)
    return base["thickness"]


def _zones(layout):
    if isinstance(layout, str):
        yield {"id": layout}
    elif layout.get("split"):
        for child in layout["zones"]:
            yield from _zones(child)
    else:
        yield layout


def _hotel(level, bounds, core_depth):
    x0, z0, x1, z1 = bounds
    w, d = x1 - x0, z1 - z0
    if w < 34 or d < core_depth + 9:
        return None
    wings = (w - 13) / 2
    programs = (
        ("cafe", "lounge", "lobby")
        if level.index == 0
        else ("suite", "suite", "hallway")
    )

    def room(name, program):
        return {"id": name, "program": program, "furnish": True}

    return {
        "split": "z",
        "ratios": [core_depth, d - core_depth],
        "zones": [
            {
                "split": "x",
                "ratios": [wings, 13, wings],
                "zones": [
                    room("west", programs[0]),
                    {"id": "stairs", "program": "stairwell"},
                    room("east", programs[1]),
                ],
            },
            room("gallery", programs[2]),
        ],
    }


def _connect(plan, connections):
    if connections:
        for c in connections:
            options = c.copy()
            plan.connect(
                options.pop("from"),
                options.pop("to"),
                kind=options.pop("type"),
                **options,
            )
        return
    # A spanning tree favors wide shared walls. Prefer hallways over passages
    # through private rooms and provide open casings into common spaces.
    public = {"lobby", "hallway", "corridor", "stairwell"}
    groups = {key: key for key in plan.rooms}

    def order(pair):
        wall = plan.shared[pair]
        return (
            any(plan.rooms[k].program in public - {"stairwell"} for k in pair),
            wall.end - wall.start,
        )

    for pair in sorted(plan.shared, key=order, reverse=True):
        a, b = sorted(pair)
        wall = plan.shared[pair]
        if groups[a] == groups[b] or wall.end - wall.start < 5:
            continue
        opened = all(plan.rooms[k].program in public for k in pair)
        plan.connect(
            a,
            b,
            kind="open_casing" if opened else "door",
            width=min(8 if opened else 4.5, wall.end - wall.start - 1),
        )
        before, after = groups[b], groups[a]
        groups = {k: after if v == before else v for k, v in groups.items()}
    if len(set(groups.values())) > 1:
        raise ValueError("Rooms cannot be connected with 4-stud clear openings")


def _plan(level, spec, inset, colors, depth, automatic):
    interior = _data(spec.interior)
    layout = interior.get("layout")
    x0, z0, x1, z1 = level.bounds
    bounds = (x0 + inset, z0 + inset, x1 - inset, z1 - inset)
    if not layout and (automatic or interior.get("template") == "hotel_corridor_floor"):
        layout = _hotel(level, bounds, depth)
    layout = layout or {"id": "main", "program": interior.get("template", "room")}
    plan = FloorPlan(
        level,
        layout,
        bounds=bounds,
        partition_thickness=interior.get("partition_thickness", 0.6),
        color=colors.get("interior_wall", "E9DCC6"),
    )
    _connect(plan, interior.get("connections"))
    for zone in _zones(layout):
        name = zone["id"]
        room = plan.rooms[name]
        if zone.get("floor"):
            room.metadata["floor"] = zone["floor"]
        a, b, c, d = room.bounds
        if (
            interior.get("ceiling_lights") == "auto_grid"
            and room.program != "stairwell"
        ):
            room.light(
                "Ceiling light",
                ((a + c) / 2, level.y + level.height - 1.2, (b + d) / 2),
            )
        presets = {
            "cafe": "cafe_table",
            "lounge": "sofa",
            "lobby": "reception_desk",
            "suite": "bed",
            "bedroom": "bed",
            "office": "desk",
            "reading_room": "desk",
            "hallway": "sofa",
        }
        if zone.get("furnish") and not zone.get("furniture"):
            for wall in ("north", "east", "west", "south"):
                try:
                    plan.furnish(name, presets.get(room.program, "sofa"), wall=wall)
                except ValueError:
                    continue
                break
            # Keep the center of each room open. Add complementary pieces
            # only along free wall segments, preserving every door approach.
            extras = {
                "suite": [("desk", "west"), ("sofa", "east")],
                "lobby": [("sofa", "west"), ("sofa", "east"), ("cafe_table", "south")],
                "hallway": [("sofa", "west"), ("sofa", "east")],
                "cafe": [
                    ("bar", "east"),
                    ("cafe_table", "west"),
                    ("cafe_table", "south"),
                ],
                "lounge": [("sofa", "east"), ("bookcase", "west")],
            }
            for preset, wall in extras.get(room.program, ()):
                if min(c - a, d - b) < 15:
                    continue
                try:
                    plan.furnish(name, preset, wall=wall)
                except ValueError:
                    continue
        for item in zone.get("furniture", []):
            plan.furnish(name, item["preset"], wall=item["wall"], offset=item["offset"])
        if zone.get("furnish") and all(
            c.get("room") and c["room"] != name
            for c in interior.get("vertical_cores", ())
        ):
            _seating(room)
    return plan


def _seating(room):
    """Furnish broad public rooms while retaining a central arrival aisle."""
    a, b, c, d = room.bounds
    width, depth = c - a, d - b
    reading = room.program == "reading_room"
    if (
        room.program not in ("lobby", "lounge", "reading_room", "cafe", "hallway")
        or min(width, depth) < 20
    ):
        return
    x, z = (a + c) / 2, (b + d) / 2
    preset = "cafe_table" if reading or room.program == "cafe" else "sofa"
    w, h = FURNITURE[preset]
    # Use the normal clearance solver within a smaller placement envelope.
    # Both the door reservations and the furniture list belong to the room.
    positions = [x] if reading else [x + side * width * 0.255 for side in (-1, 1)]
    rows = (-1, 1) if depth >= 27 and (reading or room.program == "cafe") else (0,)
    for u in positions:
        for row in rows:
            v = z + row * depth * 0.15
            bay = copy(room)
            bay.bounds = (
                u - w / 2 - 0.51,
                v - h / 2 - 0.5,
                u + w / 2 + 0.51,
                v + h / 2 + 0.5,
            )
            try:
                furniture(bay, preset, wall="north" if row <= 0 else "south")
            except ValueError:
                continue
            if reading:
                desk = _Kit(room, u, room.metadata["floor_y"], v, role="furniture")
                for side in (-1, 1):
                    desk.box(
                        "Reading mat",
                        side * 0.86,
                        3.035,
                        0.15,
                        0.89,
                        0.07,
                        1.38,
                        "304D49",
                        "Fabric",
                    )
                    desk.box(
                        "Open folio",
                        side * 0.86,
                        3.12,
                        0.15,
                        0.76,
                        0.10,
                        1.16,
                        "F7E8C8",
                        "Wood",
                    )
                desk.round("Reading light", 0, 3.67, -0.83, 0.13, 1.34, "B08D58")
                desk.box(
                    "Banker shade", 0, 4.38, -0.83, 0.78, 0.44, 1.32, "246C54", "Glass"
                )
                desk.box(
                    "Reading bulb", 0, 4.13, -0.83, 0.64, 0.07, 1.17, "FFE3A6", "Neon"
                )


def _cores(wing, plans, descriptions):
    levels = wing.stories
    handled = set()
    for idx, core in descriptions:
        start, stop = core.get("connects_stories", (idx, len(levels) - 1))
        if not 0 <= start < stop < len(levels):
            raise ValueError("Vertical core must span existing stories in its wing")
        group = levels[start : stop + 1]
        if any(level not in plans for level in group):
            raise ValueError("A vertical core must connect enterable stories")
        kind = core["type"].removesuffix("_stair")
        room = core.get("room")
        if room and room not in plans[group[0]].rooms:
            raise ValueError(f"Unknown vertical core room {room!r}")
        bounds = plans[group[0]].rooms[room].bounds if room else plans[group[0]].bounds
        center = core.get("center")
        x, z = center or ((bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2)
        if kind == "elevator_shaft":
            ElevatorShaft(core.get("width", 9), core.get("depth", 9)).build(
                group, center=(x, z)
            )
        elif kind == "atrium_void":
            for story in group[1:]:
                _atrium(story, x, z, core.get("width", 8), core.get("depth", 8))
        else:
            stair = Staircase(
                kind,
                **{
                    k: core[k]
                    for k in ("width", "run", "radius", "railing")
                    if k in core
                },
            )
            for low, high in pairwise(group):
                stair.build(low, high, center=center, bounds=None if center else bounds)
        if kind != "atrium_void":
            handled.update(group[:-1])
    for lower, upper in pairwise(levels):
        if lower not in plans or upper not in plans or lower in handled:
            continue
        p = plans[lower]
        room = next((r for r in p.rooms.values() if r.program == "stairwell"), None)
        if not room and len(p.rooms) > 1:
            continue
        bounds = room.bounds if room else p.bounds
        width, depth = bounds[2] - bounds[0], bounds[3] - bounds[1]
        kind = "u_turn" if width >= 10 and depth >= 16 else "straight"
        Staircase(kind, width=4.5, run=1.15).build(lower, upper, bounds=bounds)


def _atrium(story, x, z, w, d):
    host = story.slab
    host.cut(
        "StairwellCutout",
        (x - host.position[0], 0, z - host.position[2]),
        (w, host.size[1], d),
    )
    for sign in (-1, 1):
        for px, pz, bw, bd in (
            (x + sign * w / 2, z, 0.15, d),
            (x, z + sign * d / 2, w, 0.15),
        ):
            story.box(
                "Atrium guard",
                px,
                story.y + 1.8,
                pz,
                bw,
                3.6,
                bd,
                "7EADB6",
                "Glass",
                transparency=0.4,
                role="glass_transparent",
                collide=True,
            )


def _roof(wing, model, style, colors, bp):
    roof = _data(model.roof) or style["roof"].copy()
    roof.setdefault("color", colors["roof"])
    if "roof" in bp.materials:
        roof.setdefault("material", bp.materials["roof"])
    if roof["type"] in ("flat_parapet", "terrace_parapet", "stepped_crown"):
        hvac, vents = {
            "none": (0, 0),
            "minimal": (1, 1),
            "standard": (2, 3),
            "rich": (4, 6),
        }[bp.realism.rooftop_greebles]
        roof.setdefault("hvac_units", hvac)
        roof.setdefault("vents", vents)
    try:
        wing.set_roof(roof)
    except TypeError as exc:
        raise ValueError(f"Invalid {roof['type']} options: {exc}") from exc


def _apply_slots(wing, colors, materials):
    by_color = {value: key for key, value in colors.items()}
    for item in wing.walk():
        if not isinstance(item, SolidVolume):
            continue
        slot = by_color.get(item.color)
        if item.role == "floor_slab" and item.name == "Slab":
            slot = "interior_floor"
            item.color = colors.get(slot, item.color)
        elif item.role == "interior_wall" and item.name == "Partition":
            slot = "interior_wall"
        elif item.role.startswith("glass"):
            slot = "glass"
        elif item.role == "roof":
            slot = "roof"
        if slot in materials:
            item.material_id = materials[slot]


def _portico(wing, colors, site):
    """A free-standing classical order aligned with a clear, axial entrance."""
    floor = wing.stories[0]
    front = floor.bounds[3]
    if front + 10 > site.depth / 2 or len(wing.base.points) != 4:
        return
    entry = next(
        (
            o
            for o in floor.metadata["openings"]
            if o["side"] == "south" and o["kind"] == "DoorOpening"
        ),
        None,
    )
    if not entry:
        return
    x = entry["position"][0]
    half = min(x - floor.bounds[0] - 1, floor.bounds[2] - x - 1, 22)
    if half < 18:
        return
    k = _Kit(wing, x, floor.y, front)
    stone, trim = colors["primary"], colors["trim"]
    cap = min(wing.top - floor.y, 33) - 5
    if cap < 12:
        return
    for side in (-1, 1):
        for index in range(3):
            offset = side * (6.7 + index * (half - 8.7) / 2)
            if any(
                abs(x + offset - o["position"][0]) < o["width"] / 2 + 1.4
                for o in floor.metadata["openings"]
                if o["side"] == "south" and o["kind"] == "DoorOpening"
            ):
                continue
            c = k.at(offset, 0, 7.2)
            c.box(
                "Stylobate",
                0,
                0.53,
                0,
                2.55,
                1.14,
                2.55,
                stone,
                "Limestone",
                collide=True,
            )
            for label, y, d, h, shade in (
                ("Plinth", 1.2, 2.63, 0.2, trim),
                ("Torus", 1.46, 2.37, 0.32, stone),
                ("Column", cap / 2 + 0.31, 1.89, cap - 2.62, stone),
                ("Necking", cap - 0.93, 2.13, 0.19, trim),
                ("Echinus", cap - 0.61, 2.39, 0.45, stone),
            ):
                c.round(label, 0, y, 0, d, h, shade, "Limestone")
            c.box("Abacus", 0, cap - 0.2, 0, 2.73, 0.41, 2.73, stone, "Limestone")
            wing.collider("Portico column", c.point(0, cap / 2, 0), (1.86, cap, 1.86))
        k.box(
            "Tympanum",
            side * half / 2,
            cap + 7,
            5,
            8.6,
            5,
            half,
            stone,
            "Limestone",
            shape="Wedge",
            rotation=(0, -90 * side, 0),
        )
        for z in (9.38, 9.57):
            k.rod(
                "Raking cornice",
                (0, cap + 9.53, z),
                (side * (half + 0.4), cap + 4.45, z),
                0.44,
                trim,
            )
    for label, y, width, h, depth, shade in (
        ("Architrave", 0.35, 0, 0.7, 9.3, stone),
        ("Fascia", 0.85, 0.3, 0.3, 9.54, trim),
        ("Frieze", 2.28, 0.08, 2.56, 9.3, stone),
        ("Cornice", 3.97, 1.52, 0.82, 10.1, stone),
        ("Cymatium", 4.46, 1.88, 0.16, 10.21, trim),
    ):
        k.box(
            label,
            0,
            cap + y,
            depth / 2 - 0.02,
            half * 2 + width,
            h,
            depth + 0.04,
            shade,
            "Limestone",
        )
    for i in range(-16, 17):
        k.box(
            "Dentil",
            i * half / 16,
            cap + 3.54,
            9.49,
            0.54,
            0.41,
            0.46,
            stone,
            "Limestone",
        )
    for side in (-1, 1):
        k.node.light(
            "Portico lantern",
            k.point(side * 8, cap - 1, 4),
            "FFDFAC",
            range=23,
            brightness=1.35,
        )


def _ribbon(level, links, colors):
    """Tie successive window hoods together around the public corners."""
    if len(level.footprint.points) != 4:
        return
    x, z = level.footprint.center
    y = level.y + level.height - 0.78
    width, depth = level.footprint.width, level.footprint.depth
    for edge in ("south", "east", "west"):
        if edge in links:
            continue
        front = edge == "south"
        w = width + 3.96 if front else depth
        k = _Kit(level, x, y, z, EDGES[edge], role="trim").at(
            0, 0, (depth if front else width) / 2
        )
        k.box(
            "Eyebrow slab",
            0,
            -0.28,
            1.03,
            w,
            0.35,
            1.86,
            colors["primary"],
            "Concrete",
        )
        k.box("Brass lip", 0, -0.21, 2.01, w, 0.12, 0.10, colors["trim"])
        k.box("Cove light", 0, -0.41, 2.025, w, 0.065, 0.13, "FCA67E", "Neon")


def _building(graph, site, bp, spec):
    style_id = spec.style or bp.style
    style = STYLES[style_id]
    colors = style["palette"] | {
        k: v.lstrip("#").upper() for k, v in bp.palette.items()
    }
    building = Building(graph, spec.id, style_id)
    stories = _stack(building, spec, site, spec.origin, spec.parcel)
    links, supported = _links(building, spec)
    for model in spec.wings:
        wing = building.wings[model.id]
        plans = {}
        cores = []
        first = 0
        for group in model.stories:
            if group.interior:
                cores.extend((first, _data(c)) for c in group.interior.vertical_cores)
            first += group.repeat
        depth = max(s.height for s in wing.stories) * 0.65 + 11.5
        automatic = not cores and sum(s.enterable for s in wing.stories) > 1
        for level in wing.stories:
            description = stories[level]
            inset = _facade(
                level,
                description,
                style,
                colors,
                bp.glass_mode,
                links[level],
                level is wing.stories[-1],
            )
            if level.enterable:
                fp = level.footprint
                if (
                    bp.realism.back_alley_detail
                    and not level.index
                    and wing is next(iter(building.wings.values()))
                    and fp.width >= 32
                    and "north" not in links[level]
                    and len(fp.points) == 4
                ):
                    level.cut_opening(
                        "north", width=5, height=8, offset=-fp.width * 0.27
                    )
                rectangular = Polygon(fp.points, fp.holes).covers(
                    box(*fp.bounds).buffer(-inset)
                )
                plans[level] = _plan(
                    level,
                    description,
                    inset,
                    colors,
                    depth,
                    rectangular and automatic and not description.interior,
                )
            if bp.realism.decals:
                level.metadata["decals"] = True
            if style_id == "art_deco" and level.index and level is not wing.stories[-1]:
                _ribbon(level, links[level], colors)
        _cores(wing, plans, cores)
        if wing not in supported:
            _roof(wing, model, style, colors, bp)
        if (
            style_id == "civic_classical"
            and model is spec.wings[0]
            and not model.attach
        ):
            _portico(wing, colors, site)
        _apply_slots(wing, colors, bp.materials)
    return building


def _dressing(site, bp, buildings):
    density = bp.realism.street_dressing
    dress = bp.site.dress if bp.site.dress is not None else density != "none"
    if not (dress or bp.realism.back_alley_detail or bp.site.roads):
        return
    occupied = []
    for b in buildings.values():
        for wing in b.wings.values():
            fp = wing.base
            occupied.append(Polygon(fp.points, fp.holes))
            for o in wing.stories[0].metadata.get("openings", []):
                if o["kind"] not in ("DoorOpening", "ArchOpening"):
                    continue
                x, _, z = o["position"]
                dx, dz = SIDES[o["side"]]
                span = min(5, o["width"] / 2)
                reach = (site.depth / 2 - dz * z) if dz else (site.width / 2 - dx * x)
                w, d = (reach / 2, span) if dx else (span, reach / 2)
                x, z = x + dx * reach / 2, z + dz * reach / 2
                occupied.append(box(x - w, z - d, x + w, z + d))
    blocked = union_all(occupied)

    def clear(x, z, width, depth):
        return not blocked.intersects(
            box(x - width / 2, z - depth / 2, x + width / 2, z + depth / 2)
        )

    for road in bp.site.roads:
        options = {"side": road} if isinstance(road, str) else _data(road)
        site.add_road(clear=clear, **options)

    for building in buildings.values():
        wing = next(iter(building.wings.values()))
        _, rear, _, front = wing.base.bounds
        if dress and site.depth / 2 - front >= 4 and wing.base.width >= 16:
            site.dress(
                wing, cafe=density != "minimal", detail=density == "lively", clear=clear
            )
        if (
            bp.realism.back_alley_detail
            and rear + site.depth / 2 >= 4
            and wing.base.width >= 18
        ):
            site.rear_alley(wing)


def _sign(site, buildings, sign):
    if sign.position:
        xyz = sign.position
        yaw = sign.yaw
    else:
        building = (
            buildings[sign.building]
            if sign.building
            else next(iter(buildings.values()))
        )
        wing = (
            building.wings[sign.wing]
            if sign.wing
            else next(iter(building.wings.values()))
        )
        x, z = wing.base.center
        dx, dz = SIDES[sign.side]
        clearance = 4.05 if sign.type == "marquee" else 0.7
        y = wing.top - sign.height / 2 - 1
        xyz = (
            x + dx * (wing.base.width / 2 + clearance),
            y,
            z + dz * (wing.base.depth / 2 + clearance),
        )
        yaw = EDGES[sign.side] + sign.yaw
    site.add_sign(
        sign.text,
        *xyz,
        width=sign.width,
        height=sign.height,
        yaw=yaw,
        kind=sign.type,
        neon=sign.neon,
    )


def compile_blueprint(bp: Blueprint | dict) -> SceneGraph:
    """Validate a Blueprint and compile an independent, deterministic scene."""
    bp = Blueprint.model_validate(bp)
    graph = SceneGraph(bp.name, site_context=bp.site_context, seed=bp.seed)
    graph.metadata.update(
        style=bp.style,
        realism=_data(bp.realism),
        mood=bp.realism.mood,
        batch_mode=bp.batch_mode,
        lighting=_data(bp.lighting),
        materials=dict(bp.materials),
    )
    site = _site(graph, bp.site)
    buildings = {spec.id: _building(graph, site, bp, spec) for spec in bp.buildings}
    _dressing(site, bp, buildings)
    if bp.realism.decals:
        for side, width in site.roads.items():
            span = site.width if side in ("north", "south") else site.depth
            street = _Kit(graph.site, 0, 0, 0, EDGES[side])
            for i in range(4):
                street.box(
                    "Road detail",
                    (i - 1.5) * 4,
                    0.5,
                    width * 0.25 + span / 2,
                    2.8,
                    0.05,
                    2.8,
                    "444447",
                    "Asphalt",
                    role="decal",
                    material_id="decals",
                )
    for sign in bp.signage:
        _sign(site, buildings, sign)
    return graph
