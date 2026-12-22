"""Verify visible geometry and the corresponding R15 collision paths."""

from itertools import combinations
from math import cos, radians, sin

import pytest

from forge.arch.footprint import Rect
from forge.arch.interior import FURNITURE, ElevatorShaft, FloorPlan, Staircase
from forge.ir import InteractiveInstance, SceneGraph, Story


def _stories(*heights):
    graph = SceneGraph()
    levels = []
    y = 2
    for i, h in enumerate(heights):
        levels.append(graph.site.add(Story(f"floor{i}", Rect(58, 46), y, h, i)))
        y += h
    return graph, levels


def _contains(item, x, y, z):
    return all(
        abs(a - b) <= d / 2 + 1e-6
        for a, b, d in zip((x, y, z), item.position, item.size, strict=True)
    )


def _overlap(a, b):
    return all(
        abs(x - y) < (u + v) / 2 - 1e-6
        for x, y, u, v in zip(a.position, b.position, a.size, b.size, strict=True)
    )


def test_bsp_owns_each_t_junction_once():
    graph, (floor,) = _stories(13)
    plan = FloorPlan(floor).split(
        "z",
        [
            {"split": "x", "zones": ["study", "suite"]},
            {"id": "hall", "program": "hallway"},
            {"split": "x", "ratios": [1, 2, 1], "zones": ["lounge", "lobby", "cafe"]},
        ],
        [2, 1, 2],
    )
    assert len(plan.partitions) == 5
    assert len(plan.shared) == 8
    assert sum(
        (c - a) * (d - b)
        for a, b, c, d in (room.bounds for room in plan.rooms.values())
    ) == pytest.approx(56 * 44)
    for first, second in combinations(plan.partitions, 2):
        assert not _overlap(first, second)
    with pytest.raises(ValueError, match="shared"):
        plan.connect("study", "cafe")
    for name in ("study", "suite", "lounge", "lobby", "cafe"):
        plan.connect("hall", name, kind="archway" if name == "lobby" else "door")
    assert len(floor.metadata["connections"]) == 5
    for entry in plan.connections:
        assert not any(_contains(c, *entry["center"]) for c in graph.collisions)
    doors = [d for d in graph.walk() if isinstance(d, InteractiveInstance)]
    assert len(doors) == 4
    assert all(d.pivot != d.position and d.swing == 90 for d in doors)
    assert len([v for v in graph.volumes() if v.name == "Door jamb"]) == 10


@pytest.mark.parametrize("axis", ["x", "z"])
def test_openings_are_clear_across_the_whole_wall(axis):
    graph, (story,) = _stories(11)
    plan = FloorPlan(story).split(axis, ["left", "right"])
    for options in ({"width": 3.99}, {"height": 6.99}, {"offset": 40}):
        with pytest.raises(ValueError):
            plan.connect("left", "right", **options)
    wall = plan.partitions[0]
    assert not wall.cutouts
    plan.connect("left", "right", kind="double_door", offset=3)
    assert len(wall.cutouts) == 1
    for off in (-3.99, 0, 3.99):
        x, z = (0, 3 + off) if axis == "x" else (3 + off, 0)
        assert all(not _contains(c, x, story.y + 0.01, z) for c in graph.collisions)
        assert any(_contains(c, x, story.y + 8.1, z) for c in graph.collisions)
    with pytest.raises(ValueError, match="overlap"):
        plan.connect("left", "right", offset=3)
    assert len([d for d in story.elements if isinstance(d, InteractiveInstance)]) == 2


def test_invalid_layout_leaves_no_partial_partitions():
    _, (s,) = _stories(11)
    for layout in (
        {"split": "x", "zones": ["a", "a"]},
        {"split": "z", "ratios": [1, 0], "zones": ["a", "b"]},
        {"split": "y", "zones": ["a", "b"]},
        {
            "split": "z",
            "ratios": [1, 99],
            "zones": [{"id": "hall", "program": "hallway"}, "b"],
        },
    ):
        with pytest.raises(ValueError):
            FloorPlan(s, layout)
        assert not s.children and s.elements == [s.slab]


@pytest.mark.parametrize(
    ("kind", "ramps"),
    [("straight", 1), ("l_turn", 2), ("u_turn", 2), ("grand_split", 3), ("spiral", 56)],
)
def test_stair_geometry_landings_and_headroom(kind, ramps):
    graph, (lower, upper) = _stories(13.5, 11)
    info = Staircase(kind).build(lower, upper, center=(1, -2))
    assert 0 < info["rise"] <= 1.2 and info["run"] >= 1.1
    assert info["steps"] * info["rise"] == pytest.approx(upper.y - lower.y)
    assert info["headroom"] >= 6
    assert upper.slab.cutouts and not lower.slab.cutouts
    assert all(cut.kind == "StairwellCutout" for cut in upper.slab.cutouts)
    collisions = graph.collisions
    wedges = [item for item in collisions if item.name == "Stair ramp"]
    assert len(wedges) == ramps
    assert all(v.shape == "Wedge" for v in wedges)
    assert all(
        "Tread" not in c.name and "Spiral tread" not in c.name for c in collisions
    )
    assert any(c.name == "Guard" for c in collisions)
    upper_floor = list(upper.slab.pieces())
    for ramp in wedges:
        x, y, z = ramp.position
        assert not any(_contains(slab, x, upper.y - 0.2, z) for slab in upper_floor)
        if kind == "spiral":
            continue
        yaw = radians(ramp.rotation[1])
        for sign in (-1, 1):
            dist = sign * ramp.size[2] / 2
            point = (
                x + dist * sin(yaw),
                y + sign * ramp.size[1] / 2,
                z + dist * cos(yaw),
            )
            assert any(
                c.name in ("Slab", "Landing") and _contains(c, *point)
                for c in collisions
            )
    if kind == "spiral":
        assert any(
            c.name == "Landing"
            and c.position[1] + c.size[1] / 2 == pytest.approx(upper.y)
            for c in collisions
        )


def test_stacked_stairs_align_between_unequal_floors():
    _, (one, two, three) = _stories(16, 11, 11)
    stair = Staircase()
    bounds = (-16, -15, -2, 8)
    first = stair.build(one, two, bounds=bounds)
    second = stair.build(two, three, bounds=bounds)
    assert first["bounds"][3] == second["bounds"][3]
    assert first["bounds"][1] < second["bounds"][1]
    assert len(two.slab.cutouts) == len(three.slab.cutouts) == 1


def test_impossible_stairs_do_not_cut_the_floor():
    _, (lower, upper) = _stories(12, 11)
    for stair in (
        Staircase(run=1),
        Staircase(width=4.25),
        Staircase.spiral(radius=3),
        Staircase("unknown"),
        Staircase(center=(55, 0)),
    ):
        with pytest.raises(ValueError):
            stair.build(lower, upper)
        assert not upper.slab.cutouts
    _, (low, high) = _stories(6.5, 11)
    with pytest.raises(ValueError, match="headroom"):
        Staircase().build(low, high)


def test_shaft_connects_floors_and_leaves_the_bottom_intact():
    graph, levels = _stories(14, 11, 11)
    ElevatorShaft().build(levels, center=(6, -3))
    assert not levels[0].slab.cutouts
    for level in levels[1:]:
        assert len(level.slab.cutouts) == 1
        assert not any(_contains(p, 6, level.y - 0.25, -3) for p in level.slab.pieces())
    gates = [e for e in graph.walk() if isinstance(e, InteractiveInstance)]
    assert len(gates) == 6 and all(e.kind == "SlidingDoor" for e in gates)


@pytest.mark.parametrize("preset", FURNITURE)
def test_furniture_stays_in_room_and_avoids_door_swings(preset):
    _, (story,) = _stories(12)
    plan = FloorPlan(story).split("x", ["lobby", "suite"])
    plan.connect("lobby", "suite")
    area = plan.furnish("suite", preset, wall="west")
    room = plan.rooms["suite"]
    x0, z0, x1, z1 = room.bounds
    assert x0 < area[0] < area[2] < x1
    assert z0 < area[1] < area[3] < z1
    assert area[1] > 2.25 or area[3] < -2.25
    assert all(e.instance_key and e.role == "furniture" for e in room.elements)
