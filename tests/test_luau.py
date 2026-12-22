"""Optional execution check against Lune's local Roblox object model."""

import os
import subprocess
from pathlib import Path

import pytest

from forge import core


@pytest.mark.skipif(
    not os.environ.get("FORGE_LUNE"),
    reason="Set FORGE_LUNE to a Lune executable for local Luau testing",
)
@pytest.mark.parametrize("key", ["apartment", "city", "park", "azura", "drive"])
def test_execute_luau_locally(tmp_path, key):
    plugin = core.discover()[key]
    params = plugin.defaults()
    if key == "city":
        params.update(rows=5, columns=5, height=18, windows=100)
    scene = plugin.generate(params)
    scene.rod(
        "Angle check", (0, 0, 0), (3, 4, -5), 0.5, "334455", "Glass", transparency=0.45
    )
    source = core.luau(scene, "Local Model", (45, 8, -31))
    script = tmp_path / "verify.luau"
    script.write_text(
        """
local roblox = require("@lune/roblox")
local CFrame = roblox.CFrame
local task = require("@lune/task")
local Instance, Color3, Vector3, Enum = roblox.Instance, roblox.Color3, roblox.Vector3, roblox.Enum
local workspace = Instance.new("Folder")
local prior = Instance.new("Model")
prior.Name = "Local Model"
prior.Parent = workspace
local function run()
"""
        + source
        + f'''
end
local message = run()
assert(message == "Forge created Local Model (2) ({len(scene.parts)} parts)", message)
assert(prior.Parent == workspace and #prior:GetChildren() == 0)
local result = assert(workspace:FindFirstChild("Local Model (2)"))
local count = 0
for _, folder in ipairs(result:GetChildren()) do
    assert(#folder:GetChildren() <= 500)
    for _, p in ipairs(folder:GetChildren()) do
        assert(p:IsA("Part") and p.Anchored and p.Size.X>0 and p.Material)
        count += 1
    end
end
assert(count=={len(scene.parts)})
local angle = result:FindFirstChild("Angle check",true)
assert(angle.Shape == Enum.PartType.Cylinder)
assert(math.abs(angle.Transparency-0.45)<0.001)
assert((angle.CFrame.Position - Vector3.new(46.5,10,-33.5)).Magnitude < .001)
assert((angle.CFrame.RightVector - Vector3.new(3,4,-5).Unit).Magnitude < .001)
local diffuser=result:FindFirstChild("Diffuser",true) or result:FindFirstChild("Canopy light",true)
assert(diffuser and diffuser:FindFirstChildOfClass("PointLight").Range>0)
local first = result:FindFirstChild("Parts 1"):FindFirstChild("{scene.parts[0].name}")
assert(math.abs(first.CFrame.Position.X - {scene.parts[0].position[0] + 45}) < .001)
print(message)
''',
        encoding="utf-8",
    )
    subprocess.run(
        [str(Path(os.environ["FORGE_LUNE"]).resolve()), "run", str(script)],
        check=True,
        timeout=35,
    )
