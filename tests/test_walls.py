"""Footprint contact, window reveals, door clearances and modular facade kits."""

import pytest
from shapely import Polygon as Shape

from forge.arch.footprint import (
    ChamferRect,
    Circle,
    Courtyard,
    Ellipse,
    Footprint,
    HShape,
    LShape,
    Octagon,
    Polygon,
    Rect,
    RoundedRect,
    UShape,
)
from forge.arch.walls import WallSpec
from forge.ir import InteractiveInstance, SceneGraph, SolidVolume, Story


@pytest.mark.parametrize(
    ("shape", "area"),
    [
        (Rect(60, 40), 2400),
        (ChamferRect(60, 40, 4), 2368),
        (LShape(60, 40, 10), 900),
        (UShape(60, 40, 10), 1200),
        (HShape(60, 40, 10), 1200),
        (Courtyard(60, 40, 10), 1600),
        (Polygon([(0, 0), (0, 40), (60, 40), (60, 0)]), 2400),
    ],
)
def test_floor_outlines_and_insets(shape, area):
    assert shape.area == pytest.approx(area)
    geometry = Shape(shape.points, shape.holes)
    assert geometry.is_valid and geometry.exterior.is_ccw
    assert all(not ring.is_ccw for ring in geometry.interiors)
    inner = shape.inset(1)
    assert geometry.contains(Shape(inner.points, inner.holes))
    assert inner.area < area
    shifted = shape.translated(-200, 51)
    assert shifted.center == (shape.center[0] - 200, shape.center[1] + 51)
    assert shifted.area == pytest.approx(area)


def test_curved_wings_directional_setback_and_courtyard():
    assert Circle(12).bounds == pytest.approx((-12, -12, 12, 12))
    assert len(Octagon(15).points) == 8
    assert Ellipse(40, 20).bounds == pytest.approx((-20, -10, 20, 10))
    shape = RoundedRect(60, 40, 4, 4)
    assert len(shape.points) == 20 and 2368 < shape.area < 2400
    assert not shape.contains(29.9, 19.9)
    assert not Courtyard(60, 40, 10).contains(0, 0)
    assert shape.setback(north=1, south=2, east=3, west=1).bounds == pytest.approx(
        (-29, -19, 27, 18)
    )


@pytest.mark.parametrize("side", ["north", "south", "west", "east"])
def test_attachment_is_exact_even_at_a_rounded_corner(side):
    parent = Footprint.rounded_rect(60, 40, 8).translated(31, 5)
    child = Rect(4, 4)
    align = "left" if side in ("north", "south") else "front"
    a = Shape(parent.points)
    b = Shape(child.attach(parent, side, align).points)
    assert a.distance(b) == pytest.approx(0, abs=1e-8)
    assert a.intersection(b).area == pytest.approx(0, abs=1e-8)
    attached = child.attach(parent, side, align, overlap=0.5)
    assert a.intersection(Shape(attached.points)).area > 0


def test_attachment_reference_and_invalid_dimensions():
    main = Rect(60, 40).translated(10, -45)
    child = Rect(20, 12)
    assert child.attach(main, "east", "back", overlap=1, offset=3).bounds == (
        39,
        -62,
        59,
        -50,
    )
    assert child.attach(main, "top").center == main.center
    assert child.attach(main, "north", "right").bounds == (20, -77, 40, -65)
    for invalid in (
        lambda: child.attach(main, "east", offset=200),
        lambda: child.inset(7),
        lambda: Courtyard(20, 10, 8),
        lambda: Polygon([(0, 0), (3, 2), (0, 3), (3, 0)]),
        lambda: RoundedRect(20, 10, 7),
        lambda: Circle(0),
    ):
        with pytest.raises(ValueError):
            invalid()


def _story(footprint=None, *, seed=5, enterable=True):
    g = SceneGraph("Elevation")
    story = g.site.add(
        Story("Test", footprint or Rect(72, 52), 1, 16, 0, enterable, seed)
    )
    return g, story


def test_storefront_registered_door_and_no_visual_or_collision_blocker():
    g, story = _story()
    story.facade(WallSpec.storefront())
    door = next(e for e in story.elements if isinstance(e, InteractiveInstance))
    assert (
        door.kind == "HingedDoor" and door.swing == 90 and door.pivot != door.position
    )
    assert 2.5 <= 26 - door.position[2] <= 4.5
    shell = next(e for e in story.elements if e.name == "South exterior wall")
    opening = next(c for c in shell.cutouts if c.kind == "DoorOpening")
    assert 9 <= opening.size[0] <= 11 and 9.5 <= opening.size[1] <= 11
    for part in (*shell.pieces(), *g.collisions):
        if part.name == "South exterior wall":
            assert (
                abs(part.position[0]) >= part.size[0] / 2 + 2
                or part.position[1] - part.size[1] / 2 >= 8
            )
    assert any(v.name == "Entry canopy" for v in g.volumes())
    assert any(v.name == "Canopy tie rod" for v in g.volumes())
    assert any(v.name == "Plinth block" for v in g.volumes())
    assert g.lights and all(not light.shadows for light in g.lights)


def test_replacing_an_existing_window_with_a_service_door():
    g, story = _story()
    story.facade(WallSpec.storefront())
    furniture = story.box("Desk", 0, 2, -3, 8, 2, 3, "FFFFFF", role="furniture")
    cut = story.cut_opening("north", offset=-21, width=5, height=8)
    assert cut.kind == "DoorOpening"
    assert furniture in story.elements
    assert len([v for v in story.elements if v.name == "North exterior wall"]) == 1
    assert any(
        o["kind"] == "DoorOpening" and o["position"][0] == -21
        for o in story.metadata["openings"]
    )
    for part in (*g.volumes(), *g.collisions):
        x, y, z = part.position
        w, h, d = part.size
        if abs(x + 21) < w / 2 + 1.5 and abs(z + 25.5) < d / 2 + 0.4:
            assert y + h / 2 <= 1 or y - h / 2 >= 8
    before = list(story.elements)
    with pytest.raises(ValueError, match="overlap"):
        story.cut_opening("north", offset=-21)
    with pytest.raises(ValueError, match="4.5"):
        story.cut_opening("west", width=4.2, height=7.25)
    with pytest.raises(ValueError, match="wall span"):
        story.cut_opening("east", offset=60)
    assert story.elements == before


def test_rotunda_curtain_wall_and_chord_portal():
    g, story = _story(Circle(26))
    story.facade(WallSpec.curtain_wall(bays=16, mullions="bronze"))
    assert len(story.metadata["openings"]) == 16
    story.cut_opening("south", width=12, height=11, kind="revolving_door")
    door = next(e for e in g.walk() if e.name == "revolving_door")
    assert door.position[0] == pytest.approx(0) and door.size[:2] == (12, 11)
    assert len([e for e in g.walk() if e.name == "Slab"]) == 1


def test_art_deco_modular_details_and_room_variation():
    def build(seed):
        g, story = _story(seed=seed)
        story.facade(WallSpec.art_deco(balconies=True, crown=True))
        return g

    g = build(35)
    pieces = list(g.volumes())
    assert pieces == list(build(35).volumes()) and pieces != list(build(86).volumes())
    assert len(pieces) < 1500
    names = {v.name for v in pieces}
    assert {
        "Corner pier",
        "Baluster",
        "Crown coping",
        "Roller blind",
        "Rainwater leader",
        "Cove strip",
    } <= names
    assert all(v.instance_key for v in pieces if v.role == "kit_instance")
    assert any(c.name == "Balcony guard" and c.size[1] >= 3.2 for c in g.collisions)
    panes = [v for v in pieces if v.name == "Recessed glazing"]
    assert len({v.color for v in panes}) >= 3
    for pane in panes:
        x, _, z = pane.position
        assert 0.6 <= min(36 - abs(x), 26 - abs(z)) <= 1.2
        assert pane.role == "glass_transparent" and 0.0 < pane.transparency < 1


def test_opaque_non_enterable_windows_and_arch_grammar():
    g, story = _story(enterable=False)
    story.facade(
        {
            "default": "window",
            "south": {"pattern": ["arch_window", "porthole", "arch_window"]},
        }
    )
    glass = [p for p in g.volumes() if p.material == "Glass"]
    assert glass and all(
        p.role == "glass_opaque" and p.transparency == 0 for p in glass
    )
    assert any(p.shape == "Cylinder" for p in glass)
    assert any(
        c.kind == "ArchOpening"
        for e in story.elements
        if isinstance(e, SolidVolume)
        for c in e.cutouts
    )
    assert not any(p.name == "Glazing" for p in g.collisions)
