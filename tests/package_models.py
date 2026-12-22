"""Build the default showcase models with FORGE_LUNE and verify the saved binaries.

Run from the project directory with python -m tests.package_models.
"""

import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from forge import core

MODELS = {"azura": "Hotel Azura", "drive": "Ocean Drive"}
OUTPUT = core.ROOT / "artifacts" / "roblox"

PREAMBLE = """
local roblox = require("@lune/roblox")
local task = require("@lune/task")
local fs = require("@lune/fs")
local serde = require("@lune/serde")
local Instance, Color3, Vector3, Enum = roblox.Instance, roblox.Color3, roblox.Vector3, roblox.Enum
local CFrame = roblox.CFrame
local workspace = Instance.new("Folder")
local function generate()
"""

CHECK = """
end
local message = generate()
local spec = serde.decode("json", fs.readFile("expected.json"))
local model = assert(workspace:FindFirstChild(spec.name))
fs.writeFile("model.rbxm", roblox.serializeModel({model}))
local loaded = roblox.deserializeModel(fs.readFile("model.rbxm"))
assert(#loaded == 1 and loaded[1]:IsA("Model") and loaded[1].Name == spec.name)
local root = loaded[1]
local total = 0
local lights = 0
local groups = math.ceil(#spec.parts / 500)
assert(#root:GetChildren() == groups, "Unexpected folder count")
for group = 1, groups do
    local folder = assert(root:FindFirstChild("Parts " .. group))
    assert(folder:IsA("Folder") and #folder:GetChildren() <= 500)
    for _, part in ipairs(folder:GetChildren()) do
        total += 1
        local row = spec.parts[total]
        local label = "Mismatch at part " .. total .. " (" .. row.name .. "): "
        assert(part:IsA("Part") and part.Anchored and part.Name == row.name, label .. "identity")
        assert(part.Shape == Enum.PartType[row.shape], label .. "shape")
        assert(part.Material == Enum.Material[row.material], label .. "material")
        assert(math.abs(part.Transparency - row.transparency) < 0.001, label .. "transparency")
        assert((part.Size - Vector3.new(table.unpack(row.size))).Magnitude < 0.001, label .. "size")
        local cf = part.CFrame
        assert((cf.Position - Vector3.new(table.unpack(row.position))).Magnitude < 0.001, label .. "position")
        local a = row.rotation
        local rot = CFrame.Angles(math.rad(a[1]), math.rad(a[2]), math.rad(a[3]))
        assert((cf.RightVector - rot.RightVector).Magnitude < 0.001, label .. "rotation X")
        assert((cf.UpVector - rot.UpVector).Magnitude < 0.001, label .. "rotation Y")
        local color = Color3.fromHex(row.color)
        for _, channel in ipairs({"R", "G", "B"}) do
            assert(math.abs(part.Color[channel] - color[channel]) <= 1/255 + 1e-5, label .. "color")
        end
        for _, child in ipairs(part:GetChildren()) do
            assert(child:IsA("PointLight") and child.Range > 0 and #child:GetChildren() == 0, label .. "child")
            lights += 1
        end
    end
end
assert(total == #spec.parts, "Part count mismatch")
assert(lights > 0, "Expected working lights")
print(message, "Verified saved RBXM, including " .. lights .. " lights")
"""


def package(title, plugin, directory):
    scene = plugin.generate(plugin.defaults())
    source = core.luau(scene, title)
    # The reference values come directly from the generator so errors in the
    # emitted Luau and in binary serialization can both be detected.
    spec = {"name": title, "parts": [vars(p) for p in scene.parts]}
    (directory / "expected.json").write_text(json.dumps(spec), encoding="utf-8")
    subprocess.run(
        [os.environ.get("FORGE_LUNE", "lune"), "run", "-"],
        input=(PREAMBLE + source + CHECK).encode(),
        cwd=directory,
        check=True,
        timeout=60,
    )
    (directory / "model.rbxm").replace(directory / (title + ".rbxm"))
    (directory / (title + ".luau")).write_bytes(source.encode())


def main():
    plugins = core.discover()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as tmp:
        directory = Path(tmp)
        for key, title in MODELS.items():
            package(title, plugins[key], directory)
        for title in MODELS.values():
            for suffix in (".rbxm", ".luau"):
                (directory / (title + suffix)).replace(OUTPUT / (title + suffix))


if __name__ == "__main__":
    main()
