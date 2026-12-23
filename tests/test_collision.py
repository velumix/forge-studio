"""Exercise the native import track independently from the visual meshes."""

import os
import subprocess
from math import prod
from pathlib import Path

import numpy as np
import pytest
from shapely import Polygon, union_all

from forge.arch.footprint import Rect
from forge.arch.interior import Staircase
from forge.compiler.collision import arc_colliders, build_collisions
from forge.compiler.export import compile_asset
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
    g.metadata["realism"] = {"interior_fitout": True}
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
        "HingedDoor", "Entry", (20, 5, 0), (10, 10, 0.18), style="grand_entry"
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
assert(i.Door:FindFirstChild("Walnut panel") and i.Entry:FindFirstChild("Transom"))
for _, leaf in {i.Entry, i.Door, i.Lift} do
    for _, piece in leaf:GetChildren() do
        if piece:IsA("BasePart") then
            assert(piece.Join.Part0==leaf and piece.Join.Part1==piece)
            assert(piece.Massless and not piece.Anchored and not piece.CanCollide)
            assert(not piece.CanQuery and not piece.CanTouch)
        end
    end
end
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


@pytest.mark.skipif(
    not os.environ.get("FORGE_LUNE"), reason="Set FORGE_LUNE to a Lune executable"
)
@pytest.mark.parametrize("mode", ["static", "indexed", "family"])
def test_overlay_import_alignment(tmp_path, mode):
    kits = mode != "static"
    g = SceneGraph("Imported")
    for i, (x, z, material) in enumerate(
        [(-15, 4, "Concrete"), (20, 14, "Metal"), (0, -16, "Wood")], 1
    ):
        g.box(
            f"Post{i}",
            x,
            5,
            z,
            2,
            10,
            3,
            "ABCDEF",
            "Concrete" if kits else material,
            collide=True,
            instance_key="post" if kits else None,
        )
        if mode == "family":
            # Same material and dimensions, separate repeated mesh with a new tint.
            g.box(
                f"Post{i + 3}",
                x + 6,
                5,
                z - 3,
                2,
                10,
                3,
                "FEDCBA",
                "Concrete",
                collide=True,
                instance_key="second",
            )
    report = compile_asset(g, output_dir=tmp_path, resolution=256)
    assert report["mesh_nodes"] == (6 if mode == "family" else 3)
    assert report["unique_meshes"] == {"static": 3, "indexed": 1, "family": 2}[mode]
    source = Path(report["overlay"]).read_text(encoding="utf-8")
    # Use the uploaded-root path for kits, and the local named model otherwise.
    if kits:
        source = source.replace(
            "local suppliedRoot = nil", "local suppliedRoot = model"
        )
    script = tmp_path / "alignment.luau"
    script.write_text(
        f'local mode = "{mode}"\n'
        + """
local r = require("@lune/roblox")
local Instance,Enum,CFrame,Vector3,Color3 = r.Instance,r.Enum,r.CFrame,r.Vector3,r.Color3
local workspace,model,pivot,moves
local kits = mode ~= "static"
-- Lune provides real CFrame arithmetic but no Model pivot methods.
r.implementMethod("Model","GetPivot",function(self) return pivot end)
r.implementMethod("Model","PivotTo",function(self,target)
    local delta = target * pivot:Inverse()
    for _, p in self:GetDescendants() do
        if p:IsA("BasePart") then p.CFrame = delta * p.CFrame end
    end
    moves += 1
    pivot = target
end)
local function run()
"""
        + source
        + """
end
local centers = {Vector3.new(-15,5,4),Vector3.new(20,5,14),Vector3.new(0,5,-16)}
local names = {"Exterior_Shell_Concrete_01","Exterior_Shell_Metal_02","Exterior_Shell_Wood_03"}
local order = {1,2,3}
if mode == "family" then
    for i = 1,3 do centers[i+3] = centers[i] + Vector3.new(6,0,-3) end
    order = {5,3,4,2,6,1} -- Studio repeats each mesh name and may reorder nodes.
end
local function kitName(i, indexed)
    local family = i <= 3 and "Exterior_Kit_Concrete_01" or "Exterior_Kit_Concrete_02"
    return indexed and (family .. "_" .. ((i-1)%3+1)) or family
end
local function setup(turned)
    workspace, model = Instance.new("Folder"), Instance.new("Model")
    model.Parent, model.Name = workspace, kits and "Uploaded" or "Imported"
    pivot, moves = CFrame.new(4,2,13) * CFrame.Angles(0,.4,0), 0
    local meshes = {}
    for _,i in order do
        local p = centers[i]
        local mesh = Instance.new("MeshPart")
        mesh.Name = kits and kitName(i, mode == "indexed") or names[i]
        mesh.Size = Vector3.new(2,10,3)
        mesh.CFrame = (turned and CFrame.Angles(0,math.pi,0) or CFrame.new()) * CFrame.new(p)
        mesh.Parent = model
        Instance.new("SurfaceAppearance").Parent = mesh
        meshes[i] = mesh
    end
    return meshes
end
for _, turned in {true,false} do
    local meshes = setup(turned)
    run()
    assert(moves == (turned and 1 or 0))
    for i, mesh in meshes do
        local proxy = model.Collision["Post" .. i]
        assert((mesh.CFrame.Position - centers[i]).Magnitude < .001)
        assert((mesh.CFrame.Position - proxy.CFrame.Position).Magnitude < .001)
        assert(mesh.CFrame.LookVector.Z < -.999)
        assert(mesh.Name == (kits and kitName(i, true) or names[i]))
        assert(mesh.SurfaceAppearance.Color == Color3.fromHex(i <= 3 and "ABCDEF" or "FEDCBA"))
        assert(mesh.SurfaceAppearance.AlphaMode == Enum.AlphaMode.TintMask)
    end
end
local defects = {"size", "center", "missing", "mixed", "extra"}
if mode == "family" then
    table.insert(defects, "duplicate")
    table.insert(defects, "wrong family")
    table.insert(defects, "extra copy")
end
for _, defect in defects do
    local meshes = setup(true)
    if defect == "size" then meshes[3].Size *= .28
    elseif defect == "center" then meshes[3].CFrame += Vector3.new(1,0,0)
    elseif defect == "missing" then meshes[3].Parent = nil
    elseif defect == "mixed" then meshes[3].CFrame = CFrame.new(centers[3])
    elseif defect == "duplicate" then meshes[3].CFrame = meshes[1].CFrame
    elseif defect == "wrong family" then meshes[3].Name,meshes[4].Name = meshes[4].Name,meshes[3].Name
    elseif defect == "extra copy" then meshes[1]:Clone().Parent = model
    else Instance.new("Part").Parent = model end
    local before = {}
    for i,mesh in meshes do before[i] = mesh.Name end
    assert(not pcall(run))
    assert(moves == 0 and not model:FindFirstChild("Collision"))
    assert(meshes[1].Parent == model and not model:FindFirstChild("Exterior"))
    for i,mesh in meshes do assert(mesh.Name == before[i]) end
end
""",
        encoding="utf8",
    )
    subprocess.run(
        [os.environ["FORGE_LUNE"], "run", str(script)], check=True, timeout=20
    )
