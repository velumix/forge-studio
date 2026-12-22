"""Exercise the native import track independently from the visual meshes."""

import os
import subprocess
from math import prod

import numpy as np
import pytest
from shapely import Polygon, union_all

from forge.arch.footprint import Rect
from forge.arch.interior import Staircase
from forge.compiler.collision import arc_colliders, build_collisions
from forge.compiler.overlay import generate_overlay
from forge.geometry import rotations
from forge.ir import SceneGraph, Story


def test_rotated_wall_openings_exact_coverage():
    graph = SceneGraph()
    v = graph.site.box(
        "Wall", 1, 5, 9, 40, 10, 1, "EEEEEE", rotation=(0, 37, 0), collide=True
    )
    v.cut("DoorOpening", (0, -1, 0), (4, 8, 1))
    for x in (-12, 12):
        v.cut("WindowOpening", (x, 1, 0), (4, 4, 1))
    v.cut("WindowOpening", (13, 1, 0), (2, 4, 1))  # contained duplicate
    parts = build_collisions(graph)
    assert len(parts) == 7
    assert sum(prod(p.size) for p in parts) == pytest.approx(336)
    transform = rotations([v.rotation])[0]
    offsets = [(np.array(p.position) - v.position) @ transform for p in parts]
    for x in np.arange(-19.75, 20, 0.5):
        for y in np.arange(-4.75, 5, 0.5):
            door = abs(x) < 2 and y < 3
            window = 10 < abs(x) < 14 and -1 < y < 3
            covered = sum(
                np.all(np.abs(center - (x, y, 0)) < np.array(p.size) / 2)
                for center, p in zip(offsets, parts, strict=True)
            )
            assert covered == int(not (door or window))


def test_arch_courses_do_not_create_slivers_across_openings():
    graph = SceneGraph()
    wall = graph.box("Arch", 0, 5, 0, 24, 10, 1, "EEEEEE", collide=True)
    wall.cut("ArchOpening", (0, -1.25, 0), (6, 7.5, 1))
    for n in range(12):
        wall.cut("ArchOpening", (0, 2.5 + (n + 0.5) / 24, 0), (6 - n / 10, 1 / 24, 1))
    parts = build_collisions(graph)
    assert min(min(p.size) for p in parts) == pytest.approx(1 / 24)
    assert not any(
        abs(p.position[0]) < p.size[0] / 2 and p.position[1] < 8 for p in parts
    )


def test_floor_holes_and_smooth_stairs():
    graph = SceneGraph()
    lower, upper = [
        graph.add(Story(str(i), Rect(58, 46), i * 12, 12, i)) for i in range(2)
    ]
    Staircase("straight").build(lower, upper)
    parts = build_collisions(graph)
    assert all(
        p.can_collide and p.can_query and not p.cast_shadow and not p.can_touch
        for p in parts
    )
    assert len([p for p in parts if p.shape == "Wedge" and p.name == "Stair ramp"]) == 1
    assert not any(p.name == "Tread" for p in parts)
    slabs = [p for p in parts if p.name == "Slab" and p.position[1] > 0]
    assert len(slabs) == 4
    (cut,) = upper.slab.cutouts
    assert sum(prod(p.size) for p in slabs) == pytest.approx(
        prod(upper.slab.size) - prod(cut.size)
    )
    center = np.add(upper.slab.position, cut.offset)
    for p in slabs:
        assert np.any(
            np.abs(p.position - center) + 1e-8 >= np.add(cut.size, p.size) / 2
        )


@pytest.mark.parametrize("tip", [6, 9])
def test_concave_decks_leave_courtyard_clear(tip):
    graph = SceneGraph()
    points = [(0, 0), (12, 0), (12, 4), (6, 4), (tip, 8), (0, 8)]
    holes = [[(2, 2), (4, 2), (4, 4), (2, 4)]]
    graph.site.extrude("Deck", points, 0, 1, "EEEEEE", holes=holes, collide=True)
    footprint = Polygon(points, holes)
    regions = []
    for p in build_collisions(graph):
        if p.shape == "Wedge":
            corners = np.array([[0, -1, -1], [0, -1, 1], [0, 1, 1]])
        else:
            corners = np.array([[-1, 0, -1], [-1, 0, 1], [1, 0, 1], [1, 0, -1]])
        xyz = (corners * p.size / 2) @ rotations([p.rotation])[0].T + p.position
        regions.append(Polygon(xyz[:, [0, 2]]))
    assert sum(r.area for r in regions) == pytest.approx(footprint.area)
    assert union_all(regions).symmetric_difference(footprint).area < 0.0001


def test_chordal_segments():
    arc = arc_colliders("Curve", (0, 5, 0), 10, 10, 1, 180, 0)
    assert len(arc) == 15
    assert all(p.shape == "Block" and p.size[1:] == (10, 1) for p in arc)
    assert np.diff([p.rotation[1] for p in arc]) == pytest.approx([12] * 14)


def _script():
    g = SceneGraph()
    g.site.collider("Ramp", (2, 4, 8), (6, 8, 10), "Wedge", (0, 90, 0))
    g.site.light("Porch", (0, 10, 0))
    g.site.interactive(
        "HingedDoor",
        "Door",
        (0, 4, 1),
        (4, 8, 0.2),
        pivot=(0, 4, 3),
        rotation=(0, 90, 0),
        swing=90,
    )
    g.site.interactive(
        "SlidingDoor", "Lift", (0, 4, -1), (4, 8, 0.2), travel=(-4, 0, 0)
    )
    g.site.interactive(
        "SurfaceGui", "Menu", (0, 8, 0), text='Café "]]\nerror("fail")\\'
    )
    for kind in ("Seat", "TrussPart", "SpawnLocation", "Beam"):
        g.site.interactive(kind, kind, (0, 0, 0))
    return generate_overlay(g, "Imported", build_collisions(g))


def test_overlay_keeps_text_inert():
    source = _script()
    assert r"Café \034]]\010error(\034fail\034)\092" in source
    assert "Enum.ModelLevelOfDetail.SLIM" in source
    assert 'make("Script", "DoorController"' in source
    g = SceneGraph()
    g.site.light("Invalid", (0, float("nan"), 0))
    with pytest.raises(ValueError, match="non-finite"):
        generate_overlay(g, "Scene", [])


@pytest.mark.skipif(
    not os.environ.get("FORGE_LUNE"), reason="Set FORGE_LUNE to a Lune executable"
)
def test_overlay_local_execution(tmp_path):
    script = tmp_path / "overlay.luau"
    script.write_text(
        """
local r = require("@lune/roblox")
local luau = require("@lune/luau")
local Instance,Enum,Color3,CFrame,Vector3 = r.Instance,r.Enum,r.Color3,r.CFrame,r.Vector3
local UDim2,ColorSequence = r.UDim2,r.ColorSequence
local workspace = Instance.new("Folder")
local model = Instance.new("Model")
model.Name,model.Parent = "Imported",workspace
local wall = Instance.new("MeshPart")
wall.Name, wall.Parent = "Exterior_Shell_Concrete_01",model
local glass = Instance.new("MeshPart")
glass.Name, glass.Parent = "Interior_Glass_Glass_02",model
glass.Transparency=0
local warnings = 0
local function warn(message)
    if message:find("MeshId") then warnings += 1 end
end
local function kit(family, index, id)
    local p = Instance.new("MeshPart")
    p.Name = "Exterior_Kit_brushed_brass_" .. family .. "_" .. index
    p.MeshId = id and ("rbxassetid://" .. id) or ""
    p.Parent = model
    return p
end
kit("03", 1, 101)
kit("03", 2, 101)
kit("03", 3, nil)
kit("04", 1, 102)
local function run()
"""
        + _script()
        + r"""
end
run()
assert(warnings==0)
assert(not wall.CanQuery and not wall.CanCollide and not wall.CanTouch and wall.CastShadow)
assert(not glass.CastShadow and glass.Transparency > 0 and glass.Parent==model.Interior)
assert(model.Exterior.ModelStreamingMode==Enum.ModelStreamingMode.Atomic)
assert(model.Interior.ModelStreamingMode==Enum.ModelStreamingMode.Nonatomic)
local ramp = model.Collision.Ramp
assert(ramp:IsA("WedgePart") and ramp.CanCollide and ramp.CanQuery and not ramp.CanTouch)
assert(model.Lighting.Porch.Porch:IsA("PointLight"))
local i = model.Interactive
assert(i.Door.Hinge:IsA("HingeConstraint") and not i.Door.Anchored)
assert(i.Door.Operate:IsA("ProximityPrompt"))
assert(i.Menu.Sign.Lettering.Text=='Café "]]\nerror("fail")\\')
assert(i.Lift.Anchored and i.Seat.CanTouch and i.SpawnLocation.CanTouch)
assert(i.Beam.Beam:IsA("Beam") and i.TrussPart:IsA("TrussPart"))
assert(luau.compile(i.DoorController.Source))
assert(not pcall(run))
workspace = Instance.new("Folder")
model = Instance.new("Model")
model.Name,model.Parent = "Imported",workspace
local first = kit("03", 1, 101)
local second = kit("03", 2, 102)
kit("03", 3, 103)
run()
assert(warnings==1)
assert(first.MeshId=="rbxassetid://101" and second.MeshId=="rbxassetid://102")
""",
        encoding="utf-8",
    )
    subprocess.run(
        [os.environ["FORGE_LUNE"], "run", str(script)], check=True, timeout=20
    )
