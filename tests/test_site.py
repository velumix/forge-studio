"""Structural checks for campus parcels, street kits and roof profiles."""

from collections import Counter

import numpy as np
import pytest

from forge.arch import Building, Footprint, Roof, Site
from forge.arch.roofs import from_dict
from forge.geometry import part_bounds
from forge.ir import InteractiveInstance, SceneGraph, SolidVolume


@pytest.mark.parametrize("yaw", [0, 90, -90, 174])
def test_bead_is_one_closed_profile_over_the_full_opening(yaw):
    from forge.compiler.csg import combine
    from forge.geometry import rotations
    from forge.solids import arch_bead

    spring = (36, 13, -4)
    bead = arch_bead("Test", spring, 4, 2.75, 0.17, "CA9855", yaw=yaw)
    mesh = combine([bead], union=False)
    assert mesh.watertight and len(mesh.faces) < 18 * 44
    local = (mesh.vertices - spring) @ rotations([(0, yaw, 0)])[0]
    assert local[:, 1].max() == pytest.approx(2.92, abs=0.005)
    assert np.abs(local[:, 2]).max() <= 0.171
    for sign in (-1, 1):
        end = local[(local[:, 0] * sign > 3.8) & (local[:, 1] < 0.03)]
        np.testing.assert_allclose(end.mean(axis=0), [sign * 4, 0, 0], atol=0.0001)


def test_pitched_cafe_panels_meet_at_the_boss_and_follow_the_ribs():
    from forge.arch.site import _cafe, _Kit
    from forge.compiler.csg import combine

    graph = SceneGraph()
    site = Site(graph, 80, 60)
    _cafe(_Kit(graph.site, 22, 1, -3, 17), site.rng, "159396")
    panels = [p for p in graph.volumes() if p.name == "Parasol panel"]
    assert len(panels) == 12
    for v in panels:
        mesh = combine([v], union=False)
        assert mesh.watertight
        top = mesh.vertices[mesh.vertices[:, 1].argmax()]
        np.testing.assert_allclose(top, [22, 9.677, -3], atol=0.0001)
    ribs = [p for p in graph.volumes() if p.name == "Parasol rib"]
    low, high = part_bounds(ribs)
    assert len(ribs) == 12
    np.testing.assert_allclose(high[:, 1] - low[:, 1], 0.715, atol=0.001)
    assert (
        sum(
            v.name == "Cup handle" and v.merge_group == "Exterior"
            for v in graph.volumes()
        )
        == 2
    )


def _wing(graph, fp=None):
    wing = Building(graph, "hotel").add_wing("west", fp or Footprint.rect(72, 52))
    wing.add_story(14)
    return wing


@pytest.mark.parametrize(
    ("kind", "shape", "count"),
    [
        ("gable", "Wedge", 2),
        ("hip", "CornerWedge", 4),
        ("mansard", "CornerWedge", 4),
        ("shed", "Wedge", 1),
        ("dome", "Cylinder", 20),
        ("barrel_vault", "SweptProfile", 1),
        ("sawtooth_industrial", "Wedge", 4),
    ],
)
def test_roof_profiles_use_the_last_floor_outline(kind, shape, count):
    graph = SceneGraph()
    wing = _wing(graph, Footprint.rect(72, 52).translated(101, -70))
    wing.add_story(12, setback=4)
    wing.set_roof({"type": kind})
    roof = [p for p in graph.volumes() if p.shape == shape and p.role == "roof"]
    assert len(roof) == count
    low, high = part_bounds([p.preview() for p in roof])
    assert np.isfinite(low).all() and np.isfinite(high).all()
    assert low[:, 0].min() >= 101 - 33 - 0.01 and high[:, 0].max() <= 101 + 33 + 0.01
    assert low[:, 2].min() >= -70 - 23 - 0.01 and high[:, 2].max() <= -70 + 23 + 0.01
    assert low[:, 1].min() == pytest.approx(wing.top, abs=0.01)


def test_roof_kit_layout_and_r15_guards():
    graph = SceneGraph()
    wing = _wing(graph)
    wing.set_roof(
        Roof.terrace_parapet(
            access=(0, -14),
            hvac_units=3,
            skylights=2,
            water_tower=True,
            solar_array=True,
        )
    )
    parts = list(graph.volumes())
    names = Counter(p.name for p in parts)
    assert (
        names["HVAC unit"] == 3 and names["Duct bridge"] == 2 and names["Skylight"] == 2
    )
    assert names["Water tower"] and names["Pergola slat"] and names["Solar panel"]
    assert all(p.instance_key == "HVAC unit" for p in parts if p.name == "HVAC unit")
    core = next(p for p in parts if p.name == "Stair bulkhead")
    assert core.position == (0, wing.top + 4.8, -14)
    guards = [p for p in graph.collisions if p.name == "Guardrail"]
    assert len(guards) == 4
    assert all(p.position[1] + p.size[1] / 2 - wing.top >= 3.2 for p in guards)


def test_plant_does_not_bridge_courtyard():
    graph = SceneGraph()
    fp = Footprint.courtyard(64, 48, 11)
    wing = _wing(graph, fp)
    wing.set_roof(Roof.flat_parapet(hvac_units=4, skylights=3))
    parts = [p for p in graph.volumes() if p.name in ("HVAC unit", "Skylight")]
    assert len(parts) == 7
    for p in parts:
        x, _, z = p.position
        width, _, depth = p.size
        for a in (-0.5, 0, 0.5):
            for b in (-0.5, 0, 0.5):
                assert fp.contains(x + width * a, z + depth * b)
    assert sum(p.name == "Parapet" for p in graph.volumes()) == 8


def test_roof_descriptors_validate_counts():
    assert from_dict({"type": "stepped_crown", "tiers": 4}) == Roof.stepped_crown(
        tiers=4
    )
    for data in (
        {"type": "unknown"},
        {"type": "hip", "height": -1},
        {"type": "sawtooth_industrial", "bays": 0},
        {"type": "flat_parapet", "hvac_units": -1},
    ):
        with pytest.raises(ValueError):
            from_dict(data)


def test_parcel_setbacks_and_road_intersections():
    graph = SceneGraph()
    site = Site(graph, 108, 84).grid(2, 2, gap=8)
    origin = site.place("2-2", Footprint.rect(40, 30), front_setback=5)
    assert origin == (29, 22)
    with pytest.raises(ValueError, match="setbacks"):
        site.place("1-1", Footprint.rect(49, 38))
    with pytest.raises(ValueError, match="overlap"):
        site.add_parcel("intruder", 27, 22, 15, 15)
    site.add_road("south", width=20).add_road("west", width=24)
    (junction,) = [p for p in graph.volumes() if p.name == "Intersection"]
    assert junction.position == pytest.approx((-66, 0.25, 52))
    assert (
        sum(p.name == "Curb ramp" and p.shape == "Wedge" for p in graph.collisions) == 4
    )
    with pytest.raises(ValueError):
        site.add_road("south")


def test_seeded_dressing_follows_ground_floor_and_keeps_entry_clear():
    def create(seed):
        graph = SceneGraph(seed=seed)
        site = Site(graph, 100, 84).add_road()
        wing = _wing(graph)
        wing.stories[0].cut_opening("north", width=5, height=8, offset=-21)
        wing.add_story(11, setback=3)
        wing.set_roof(Roof.stepped_crown(tiers=3, access=(0, -14)))
        site.dress(wing, detail=True).rear_alley(wing)
        return graph

    graph = create(47)
    assert graph.site.elements == create(47).site.elements
    assert graph.site.elements != create(48).site.elements
    assert len(graph.to_preview_parts()) < 2100
    parts = [p for p in graph.site.elements if isinstance(p, SolidVolume)]
    names = Counter(p.name for p in parts)
    assert names["Palm leaflet"] > 600 and names["Café bistro table"] == 4
    assert names["Streetlight"] and names["Electrical meter"] and names["Dumpster"]
    assert all(not light.shadows and light.range <= 32 for light in graph.lights)
    stoop = next(p for p in parts if p.name == "Delivery stoop")
    assert stoop.position[0] == -21 and stoop.position[2] < -26
    for part in graph.collisions:
        x, y, z = part.position
        w, h, d = part.size
        if y + h / 2 > 1.5 and y - h / 2 < 7 and z + d / 2 > 26:
            assert abs(x) - w / 2 >= 2


def test_plaza_and_sign_create_seats_and_label():
    graph = SceneGraph()
    site = Site(graph, 84, 56).add_plaza(steps=3)
    site.add_sign("PIER", 0, 13, 21, kind="billboard")
    for i, kind in enumerate(("hedge", "cypress", "oak", "palm")):
        site.add_tree(i * 15 - 25, -20, kind)
    entries = [e for e in graph.walk() if isinstance(e, InteractiveInstance)]
    assert sum(e.kind == "Seat" for e in entries) == 2
    assert any(
        e.kind == "SurfaceGui" and e.properties["text"] == "PIER" for e in entries
    )
    assert len([c for c in graph.collisions if c.name == "Plaza"]) == 4
