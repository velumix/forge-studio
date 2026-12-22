"""A clean baseline and deliberate defects for each of the twelve audit rules."""

import json
from dataclasses import replace

import pytest

from forge.arch import (
    Building,
    ElevatorShaft,
    FloorPlan,
    Footprint,
    Site,
    Staircase,
    WallSpec,
)
from forge.ir import CollisionPrimitive, SceneGraph
from forge.qa import audit_scene


def _codes(report):
    for issue in (*report["errors"], *report["warnings"]):
        assert issue["suggested_patch"] and issue["node"] and issue["message"]
    return {e["code"] for e in report["errors"] + report["warnings"]}


def _house(y=1):
    g = SceneGraph()
    Site(g, 64, 64)
    wing = Building(g, "villa").add_wing("wing", Footprint.rect(44, 40), y=y)
    return g, wing, wing.add_story()


def _levels():
    graph, wing, s = _house()
    s.facade(WallSpec(entry="south"))
    FloorPlan(s, "lobby")
    upper = wing.add_story()
    FloorPlan(upper, "suite")
    upper.light("reading", (1, upper.y + 4, 2))
    return graph, s, upper


def test_grounding_support_and_exemptions():
    g, _, s = _house(y=3)
    assert "QA_GROUNDING" in _codes(audit_scene(g))
    g.site.box("Foundation", 0, 1.1, 0, 44, 2.2, 40, "AAAAAA")
    g.site.box("Hanging feature", 24, 7, 0, 1, 1, 2, "111111", role="furniture")
    column = s.box("Column", 0, s.y + 2.05, 0, 2, 4, 2, "111111")
    assert "QA_GROUNDING" not in _codes(audit_scene(g))
    column.position = (0, s.y + 2.1, 0)
    issue = audit_scene(g)["errors"][0]
    assert issue["code"] == "QA_GROUNDING" and issue["delta_y"] == pytest.approx(-0.1)


def test_doors_need_through_cuts_connected_rooms_and_no_furniture():
    graph, _, level = _house()
    level.facade(WallSpec(entry="south"))
    plan = FloorPlan(level).split("z", ["rear", "lobby"])
    assert "QA_ROOM_REACHABILITY" in _codes(audit_scene(graph))
    plan.connect("rear", "lobby", width=4, height=7)
    assert audit_scene(graph)["passed"]
    wall = plan.partitions[0]
    saved = wall.cutouts[0]
    wall.cutouts[0] = replace(saved, size=(3.9, 7, 0.6))
    assert {"QA_ROOM_REACHABILITY", "QA_DOOR_CLEARANCE"} <= _codes(audit_scene(graph))
    wall.cutouts[0] = saved
    couch = plan.rooms["rear"].box(
        "Sofa", 0, 2, -2, 3, 2, 1, "555555", role="furniture"
    )
    assert "QA_DOOR_CLEARANCE" in _codes(audit_scene(graph))
    couch.position = (0, 2, -4.1)
    assert audit_scene(graph)["passed"]
    wall.cutouts.clear()
    assert "QA_DOOR_CLEARANCE" in _codes(audit_scene(graph))


@pytest.mark.parametrize(
    "kind", ("straight", "u_turn", "grand_split", "l_turn", "spiral")
)
def test_real_stair_and_upper_floor_bounds(kind):
    g, s, u = _levels()
    stair = Staircase(kind, run=1.25).build(s, u)
    ok = audit_scene(g)
    assert ok["passed"] and ok["metrics"]["reachable_rooms"] == 2, ok["errors"]
    assert "QA_STAIR_R15" not in _codes(ok)
    for key, invalid in (
        ("width", 3.9),
        ("rise", 1.21),
        ("run", 1.09),
        ("headroom", 5.99),
    ):
        old = stair[key]
        stair[key] = invalid
        assert "QA_STAIR_R15" in _codes(audit_scene(g))
        stair[key] = old
    u.slab.cutouts.clear()
    assert {"QA_STAIR_R15", "QA_ROOM_REACHABILITY"} <= _codes(audit_scene(g))


def test_missing_ramp_and_physical_headroom():
    g, s, u = _levels()
    Staircase("straight", run=1.3).build(s, u)
    tread = next(v for v in s.elements if v.name == "Tread")
    x, y, z = tread.position
    beam = s.box("Low beam", x, y + 5, z, 5, 0.5, 2, "555555")
    assert "QA_STAIR_R15" in _codes(audit_scene(g))
    s.elements.remove(beam)
    s.elements[:] = [v for v in s.elements if not isinstance(v, CollisionPrimitive)]
    assert "QA_STAIR_R15" in _codes(audit_scene(g))


def test_lift_reaches_upper_room_but_balcony_does_not():
    g, s, u = _levels()
    u.facade(WallSpec(entry="south"))
    assert "QA_ROOM_REACHABILITY" in _codes(audit_scene(g))
    ElevatorShaft().build([s, u])
    assert audit_scene(g)["passed"]


@pytest.mark.parametrize(
    "offset,paired", [(0, True), (2, True), (3, False), (10, False)]
)
def test_adjoining_wing_needs_shared_clear_width(offset, paired):
    graph = SceneGraph()
    Site(graph, 90, 60)
    building = Building(graph, "villa")
    a = building.add_wing("a", Footprint.rect(32, 40), origin=(-16, 0)).add_story()
    b = building.add_wing("b", Footprint.rect(32, 40), origin=(16, 0)).add_story()
    a.facade(WallSpec("solid", entry="south"))
    a.cut_opening("east", kind="archway", width=6, height=8)
    b.cut_opening("west", kind="archway", width=6, height=8, offset=offset)
    FloorPlan(a, "foyer")
    FloorPlan(b, "salon")
    report = audit_scene(graph)
    assert report["passed"] == paired, report
    assert report["metrics"]["reachable_rooms"] == 1 + int(paired)
    if not paired:
        assert {"QA_ROOM_REACHABILITY", "QA_DOOR_CLEARANCE"} <= _codes(report)


def test_only_coplanar_overlapping_different_materials_fight():
    g = SceneGraph()
    g.site.box("A", 0, 0.5, 0, 1, 1, 1, "AAAAAA")
    b = g.site.box("B", 0, 0.5, 0, 1, 1, 1, "555555")
    assert _codes(audit_scene(g)) == set()
    b.material_id = "Metal"
    b.position = (0.01, 0.01, 0.01)
    assert "QA_Z_FIGHTING" in _codes(audit_scene(g))
    b.position = (0.02, 0.02, 0.02)
    assert "QA_Z_FIGHTING" not in _codes(audit_scene(g))
    b.position = (0, 1.5, 0)
    assert "QA_Z_FIGHTING" not in _codes(audit_scene(g))


def test_blank_facade_lighting_and_glazing():
    g, wing, s = _house()
    FloorPlan(s, "gallery")
    assert {"QA_ALL_SIDES_DETAIL", "QA_LIGHTING_COVERAGE"} <= _codes(audit_scene(g))
    s.facade(WallSpec(entry="south"))
    attic = wing.add_story(enterable=False)
    pane = attic.box(
        "Window", 0, 18, 19, 4, 4, 0.15, "555555", "Glass", role="glass_opaque"
    )
    assert not {
        "QA_ALL_SIDES_DETAIL",
        "QA_LIGHTING_COVERAGE",
        "QA_TRANSPARENCY_BATCH",
    } & _codes(audit_scene(g))
    pane.transparency = 0.3
    assert "QA_TRANSPARENCY_BATCH" in _codes(audit_scene(g))


def test_hidden_contacts_use_actual_slab_fragments():
    graph = SceneGraph()
    slab = graph.site.box("Floor", 0, 0.5, 0, 24, 1, 24, "666666")
    slab.cut("StairwellCutout", (8, 0, 8), (4, 1, 4))
    rug = graph.site.box("Rug", 0, 1.05, 0, 4, 0.1, 6, "888888", "Fabric")
    leg = graph.site.box("Leg", 0, 2, 0, 1, 2, 1, "666666", "Metal")
    assert "QA_Z_FIGHTING" not in _codes(audit_scene(graph))
    rug.position = (8, 1.05, 8)
    leg.position = (8, 2, 8)
    assert "QA_Z_FIGHTING" in _codes(audit_scene(graph))


@pytest.mark.parametrize(
    ("field", "limit", "code"),
    (
        ("estimated_vram_mb", 25, "VRAM_BUDGET"),
        ("estimated_draw_calls", 45, "DRAW_CALLS"),
        ("max_chunk_triangles", 18000, "MESH_BUDGET"),
        ("glb_size_mb", 20, "MESH_BUDGET"),
    ),
)
def test_manifest_limits(field, limit, code):
    g = SceneGraph()
    good = audit_scene(g, {field: limit})
    assert good["passed"] and good["score"] == 100
    bad = audit_scene(g, {field: limit + 1})
    assert "QA_" + code in _codes(bad)
    assert bad["passed"] == (code == "DRAW_CALLS")
    assert json.loads(json.dumps(bad)) == bad


def test_mesh_extent_and_instancing():
    g = SceneGraph()
    for x in (1, 4, 8):
        g.site.box("fin", x, 1, 0, 1, 2, 1, "888888", role="kit_instance")
    bad = audit_scene(
        g, {"chunks": [{"name": "wide", "extent": [1, 1, 2048.1], "triangles": 12}]}
    )
    assert {"QA_MESH_BUDGET", "QA_DRAW_CALLS"} <= _codes(bad)
    for obj in g.site.elements:
        obj.instance_key = "fin"
    assert _codes(audit_scene(g)) == set()


def test_district_limits_and_shadow_lights():
    g = SceneGraph()
    Building(g, "a")
    Building(g, "b")
    for i in range(6):
        g.site.light(str(i), (0, 5, 0), shadows=True, range=40)
    assert not _codes(
        audit_scene(g, {"estimated_vram_mb": 64, "estimated_draw_calls": 120})
    )
    g.site.light("excess", (0, 4, 0), shadows=True)
    out = audit_scene(g, {"estimated_vram_mb": 65, "estimated_draw_calls": 121})
    assert {"QA_SHADOW_LIGHT_BUDGET", "QA_VRAM_BUDGET", "QA_DRAW_CALLS"} <= _codes(out)
