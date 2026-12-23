"""Opt-in architectural finishes for solved, rectangular floor plans."""

from math import cos, pi, sin

from ..bevel import Bevel
from ..ir import Node
from .interior import _overlaps

# Share the millwork, stone and hardware maps with the furniture.
WALNUT = ("875438", "Wood", "walnut_veneer")
BRASS = ("C99857", "Metal", "brushed_brass")
PLASTER = ("F2E7D1", "Concrete", "smooth_plaster")
OPAL = ("FFE2B5", "Neon", "Neon")
STONE = ("E4D8BD", "Marble", "Marble")


def _box(node, name, pos, size, finish, **options):
    tint, material, texture = finish
    return node.box(
        name,
        *pos,
        *size,
        tint,
        material,
        material_id=texture,
        role="trim",
        merge_group="Interior",
        **options,
    )


def _clear(deck, bounds):
    """A ceiling or inlay must never bridge a stair, shaft, atrium or setback."""
    if deck is None or deck.polygon:
        return False
    a, b, c, d = bounds
    x, _, z = deck.position
    w, _, depth = deck.size
    if a < x - w / 2 or c > x + w / 2 or b < z - depth / 2 or d > z + depth / 2:
        return False
    for hole in deck.cutouts:
        u, _, v = hole.offset
        dx, _, dz = hole.size
        if _overlaps(
            bounds, (x + u - dx / 2, z + v - dz / 2, x + u + dx / 2, z + v + dz / 2)
        ):
            return False
    return True


def finish_plan(plan, deck, style, *, lights):
    """Apply finishes after resolving upper-level voids and authored materials."""
    if not any(room.metadata.get("interior_fitout") for room in plan.rooms.values()):
        return
    for room in plan.rooms.values():
        if room.program == "stairwell":
            continue
        node = room.add(Node("Interior fitout"))
        _room(node, room, plan, deck, style, lights)


def _room(node, room, plan, deck, style, lights):
    y = plan.story.y
    height = plan.story.height - plan.story.slab.size[1]
    bounds = tuple(
        v if v == plan.bounds[i] else v + (0.5 if i < 2 else -0.5) * plan.thickness
        for i, v in enumerate(room.bounds)
    )
    a, b, c, d = bounds
    x, z = (a + c) / 2, (b + d) / 2
    w, depth = c - a, d - b
    if min(w, depth) < 9 or height < 10 or not _clear(deck, bounds):
        if lights:
            node.light("Ceiling light", (x, y + height - 0.4, z))
        return
    _walls(node, plan, room, bounds, height)
    if room.program == "suite":
        from .curtains import suite_curtains

        suite_curtains(node, room, plan, bounds, height)
    if (
        room.program == "lobby"
        and min(w, depth) > 15
        and _clear(plan.story.slab, bounds)
    ):
        _compass(node, x, y, z, room.metadata["furniture"])
    _ceiling(node, x, y + height, z, w, depth, style)
    grand = room.program == "lobby"
    arrival = room.metadata.get("hotel_arrival", False)
    # Broad foyers carry a rhythm of lanterns. Only automate extra emitters
    # on the main floor, and keep the upper levels within the light budget.
    offsets = (-w * 0.29, 0, w * 0.29) if w >= 36 else (0,)
    for dx in offsets:
        drop = _pendant(
            node, x + dx, y + height - 0.12, z, style, height, grand and not dx
        )
        if lights and (not dx or (plan.story.index == 0 and not arrival)):
            node.light(
                "Opal pendant",
                (x + dx, y + height - drop - 0.36, z),
                "FFEDD5",
                range=min(23, height + 6),
                brightness=0.76 if height > 14 else 0.65,
                shadows=arrival and room.program in ("lobby", "cafe"),
            )


def _panel_builder(node, bounds, y, side):
    """Return a wall-local builder, measuring relief from the interior face."""
    along = 2 * (1 - side % 2)

    def panel(
        name,
        center,
        span,
        base,
        rise,
        thickness,
        finish,
        offset=0,
        *,
        bevel=None,
        lip=0,
        print_cell=None,
    ):
        plane = bounds[side] + (1 if side < 2 else -1) * (offset + thickness / 2)
        pos = [plane, y + base + rise / 2, plane]
        dims = [thickness, rise, thickness]
        pos[along], dims[along] = center, span
        if lip:
            bevel = Bevel(lip, "xyz"[along])
        # Orient the artwork's local +Z toward the room on every wall.
        yaw = 0
        if print_cell is not None:
            yaw = (90, 0, -90, 180)[side]
            dims = (span, rise, thickness)
        part = _box(node, name, pos, dims, finish, bevel=bevel, rotation=(0, yaw, 0))
        part.print_cell = print_cell

    return panel


def _casing(panel, center, gap, h, crest):
    # The primary jamb is already 0.23 studs wide. Set the joinery beside
    # it, leaving the full rough opening free.
    for sign in (-1, 1):
        panel(
            "Walnut casing",
            center + sign * (gap + 0.14),
            0.28,
            0,
            h + 0.29,
            0.12,
            WALNUT,
            bevel=Bevel(0.038, "y", segments=1),
        )
    gap += 0.28
    panel("Portal frieze", center, 2 * gap, h + 0.29, 0.43, 0.12, WALNUT)
    panel("Portal cap", center, 2 * gap + 0.22, h + 0.72, 0.10, 0.17, BRASS, lip=0.03)
    if crest > 0:
        for i in range(-3, 4):
            rise = (1 - abs(i) * 0.21) * min(3.2, crest)
            if rise > 0.08:
                panel(
                    "Stepped crest",
                    center + i * 0.43,
                    0.31,
                    h + 0.82,
                    rise,
                    0.13,
                    BRASS,
                )
    return gap


def _window(panel, center, gap, op, height):
    sill, h = op["sill"], op["height"]
    panel("Marble window stool", center, gap * 2 + 0.20, sill - 0.12, 0.12, 0.36, STONE)
    if op["kind"] == "WindowOpening" and sill + h < height - 0.95:
        for sign in (-1, 1):
            panel(
                "Window return",
                center + sign * (gap - 0.08),
                0.18,
                sill,
                h,
                0.17,
                WALNUT,
            )
        panel("Blind pelmet", center, 2 * gap + 0.12, sill + h, 0.23, 0.35, WALNUT)


def _walls(node, plan, room, bounds, height):
    """Clip the low base rail and the taller interior dado to actual openings."""
    mural = room.program == "lobby"
    for side, label in enumerate(("west", "north", "east", "south")):
        along = 1 - side % 2
        first, last = bounds[along] + 0.12, bounds[along + 2] - 0.12
        inner = bounds[side] != plan.bounds[side]
        panel = _panel_builder(node, bounds, plan.story.y, side)
        gaps = []
        if inner:
            for link in plan.connections:
                pair = frozenset((link["from"], link["to"]))
                wall = plan.shared[pair]
                if (
                    room.id not in pair
                    or wall.at != room.bounds[side]
                    or wall.axis != side % 2
                ):
                    continue
                center = link["center"][2 * along]
                h = link["height"]
                gap = link["width"] / 2 + 0.24
                if (
                    link["type"] != "archway"
                    and h + 1.05 < height
                    and first < center - gap - 0.28
                    and last > center + gap + 0.28
                ):
                    grand = link["type"] == "open_casing" and room.program == "lobby"
                    gap = _casing(
                        panel, center, gap, h, height - h - 1.4 if grand else 0
                    )
                gaps.append((center - gap, center + gap))
        else:
            for op in plan.story.metadata.get("openings", ()):
                if op["side"] != label:
                    continue
                center = op["position"][2 * along]
                gap = op["width"] / 2 + 0.18
                if op["sill"] < 0.65:
                    gaps.append((center - gap, center + gap))
                elif first < center - gap - 0.10 and last > center + gap + 0.10:
                    _window(panel, center, gap, op, height)
        start = first
        for left, right in sorted(gaps) + [(last, last)]:
            length = min(left, last) - start
            if length > 0.12:
                center = start + length / 2
                if inner:
                    panel("Walnut dado", center, length, 0, 3.28, 0.075, WALNUT)
                    panel("Chair rail", center, length, 3.28, 0.10, 0.11, BRASS)
                    if _gallery(
                        room, panel, side, bounds, center, length, height, mural
                    ):
                        mural = False
                else:
                    panel("Skirting", center, length, 0, 0.52, 0.10, WALNUT)
            start = max(start, right)


def _gallery(room, panel, side, bounds, x, width, height, mural):
    """Frame a single waterfront print where built-in casework leaves room."""
    if width < 8 or room.program not in ("lobby", "hallway", "lounge", "reading_room"):
        return False
    # Check the actual wall edge, as central seating can also use a wall label.
    along = 1 - side % 2
    for f in room.metadata["furniture"]:
        area = f["bounds"]
        if (
            abs(area[side] - bounds[side]) < 0.8
            and x + width / 2 > area[along]
            and area[along + 2] > x - width / 2
            and f["preset"] in ("bookcase", "concierge", "wardrobe", "arcade")
        ):
            return False
    if width >= 11 and mural:
        for sign in (-1, 1):
            u = x + sign * (width / 2 - 0.86)
            panel("Fluted pilaster", u, 1.18, 3.38, height - 4.04, 0.08, WALNUT)
            for rib in (-1, 0, 1):
                panel(
                    "Pilaster flute",
                    u + rib * 0.32,
                    0.14,
                    3.38,
                    height - 4.04,
                    0.065,
                    WALNUT,
                    0.08,
                )
            panel("Sconce back", u, 0.65, 5.62, 3.48, 0.06, BRASS, 0.145)
            panel(
                "Opal sconce",
                u,
                0.43,
                5.94,
                2.84,
                0.22,
                OPAL,
                0.205,
                bevel=Bevel(0.098, "y", rim=0.025, segments=4),
            )
    if width < 11 or not mural:
        # Small end bays hold a slender framed plaster panel.
        panel("Raised moulding", x, width - 1.4, 4.2, height - 6.1, 0.08, WALNUT)
        panel("Raised field", x, width - 1.65, 4.33, height - 6.36, 0.03, PLASTER, 0.08)
        return False

    from ..textures.print_atlas import WATERFRONT

    base = 4.92
    # Give the print a true recessed mat. The face of the moulding stands proud
    # of the artwork, so the rails cast a narrow shadow over the mount.
    panel("Gallery frame", x, 6.94, base, 4.62, 0.10, WALNUT)
    for sign in (-1, 1):
        panel(
            "Gilt stile",
            x + sign * 3.39,
            0.16,
            base,
            4.62,
            0.15,
            BRASS,
            0.10,
            bevel=Bevel(0.032, "y", segments=1),
        )
        panel(
            "Gilt rail",
            x,
            6.62,
            base + (4.46 if sign > 0 else 0),
            0.16,
            0.15,
            BRASS,
            0.10,
            lip=0.032,
        )
    panel("Gallery mat", x, 6.62, base + 0.16, 4.30, 0.058, PLASTER, 0.10)
    panel("Print keyline", x, 6.13, base + 0.40, 3.82, 0.022, WALNUT, 0.158)
    panel(
        "Waterfront print",
        x,
        6.04,
        base + 0.43,
        3.76,
        0.022,
        ("FFFFFF", "Plastic", "print_atlas"),
        0.180,
        print_cell=WATERFRONT,
    )
    return True


def _compass(node, x, y, z, furniture):
    """A sixteen-point stone wind rose with a brass perimeter and central boss."""
    if any(
        _overlaps((x - 3.2, z - 3.2, x + 3.2, z + 3.2), f["bounds"]) for f in furniture
    ):
        return

    def point(i, r):
        return x + r * cos(i * pi / 8), z + r * sin(i * pi / 8)

    def inset(name, ring, finish, holes=(), *, base=0, top=0.035):
        color, material, texture = finish
        node.extrude(
            name,
            ring,
            y + base,
            top - base,
            color,
            material,
            holes=holes,
            role="trim",
            merge_group="Interior",
            material_id=texture,
        )

    def rim(radius):
        return [point(i / 2, radius) for i in range(32)]

    verde = ("184B49", "Marble", "Marble")
    alabaster = ("FFF0D2", "Marble", "Marble")
    jade = ("529893", "Marble", "Marble")
    inset("Medallion rim", rim(3.15), BRASS, (rim(3.06),))
    inset("Ivory band", rim(3.06), alabaster, (rim(2.85),))
    inset("Verde field", rim(2.85), verde, top=0.018)
    for i in range(16):
        tip = point(i, 2.68 if i % 4 == 0 else 2.15 if i % 2 == 0 else 1.58)
        for sign, finish in ((1, alabaster), (-1, jade)):
            inset(
                "Compass ray",
                [(x, z), point(i + sign * 0.5, 0.93), tip],
                finish,
                base=0.018,
            )
    inset(
        "Compass pivot",
        [point(i, 0.24) for i in range(16)],
        BRASS,
        base=0.035,
        top=0.046,
    )


def _ceiling(node, x, y, z, width, depth, style):
    """Recess the plaster field above a dropped edge with a warm inner lip."""
    _box(node, "Ceiling plaster", (x, y - 0.06, z), (width, 0.12, depth), PLASTER)
    top = y - 0.12

    def border(name, offset, breadth, drop, finish, radius=0):
        w, d = width - 2 * offset, depth - 2 * offset
        for s in (-1, 1):
            _box(
                node,
                name,
                (x + s * (w - breadth) / 2, top - drop / 2, z),
                (breadth, drop, d),
                finish,
                bevel=Bevel(radius, "z") if radius else None,
            )
            _box(
                node,
                name,
                (x, top - drop / 2, z + s * (d - breadth) / 2),
                (w - 2 * breadth, drop, breadth),
                finish,
                bevel=Bevel(radius, "x") if radius else None,
            )

    timber = style in ("civic_classical", "mediterranean", "industrial_loft")
    border("Cornice", 0, 1.04, 0.54, WALNUT if timber else PLASTER, radius=0.115)
    border("Cove diffuser", 1.04, 0.17, 0.33, OPAL)
    border("Ceiling reveal", 1.21, 0.14, 0.24, BRASS)
    if timber and min(width, depth) >= 15:
        # Stop at the inner lip so the light ribbon stays continuous.
        for direction in (-1, 1):
            _box(
                node,
                "Ceiling beam",
                (x, top - 0.18, z + direction * depth * 0.24),
                (width - 2.7, 0.36, 0.35),
                WALNUT,
            )
            if style == "civic_classical":
                _box(
                    node,
                    "Cross beam",
                    (x + direction * width * 0.21, top - 0.26, z),
                    (0.52, 0.52, depth - 2.7),
                    WALNUT,
                )


def _pendant(node, x, y, z, style, height, grand):
    drop = min(height - 9.2, 3.9 if grand else 2.75)
    span = 4.2 if grand else 2.15

    # Compact drum lights in suites, tiered opal pendants in the foyer.
    def tier(name, size, high, finish):
        nonlocal y
        if height < 13 or style in ("modern_glass", "industrial_loft"):
            _box(node, name, (x, y - high / 2, z), (size, high, size * 0.36), finish)
        else:
            _box(
                node,
                name,
                (x, y - high / 2, z),
                (high, size, size),
                finish,
                shape="Cylinder",
                rotation=(0, 0, 90),
            )
        y -= high

    body = min(1.9 if grand else 1.1, drop * 0.65)
    tier("Ceiling rose", 1.2, 0.12, BRASS)
    tier("Pendant stem", 0.18, drop - body - 0.12, BRASS)
    tier("Shade rim", span, body * 0.11, BRASS)
    tier("Opal glass", span * 0.94, body * 0.5, OPAL)
    tier("Shade ring", span, body * 0.09, BRASS)
    tier("Diffuser", span * 0.68, body * 0.24, OPAL)
    tier("Finial", span * 0.47, body * 0.06, BRASS)
    return drop
