"""Verify the generated Luau independently of Studio."""

import os
import subprocess

import pytest

from forge.lighting import preset


@pytest.mark.parametrize(
    ("mood", "clock", "bloom"),
    [
        ("vice_city_golden", 17.1, 0.48),
        ("los_santos_day", 14.5, 0.35),
        ("neon_rain_night", 22.2, 0.62),
    ],
)
def test_export_lighting_controls(mood, clock, bloom):
    source = preset(mood)
    assert f"lighting.ClockTime = {clock}" in source
    assert "lighting.EnvironmentDiffuseScale = 1.0" in source
    assert f"bloom.Intensity = {bloom}" in source
    assert "lighting.EnvironmentSpecularScale = 1.0" in source
    assert (
        "pcall(function() lighting.LightingStyle = Enum.LightingStyle.Realistic"
        in source
    )
    assert "pcall(function() lighting.PrioritizeLightingQuality = true" in source
    assert ":Destroy()" not in source


def test_reject_invalid_mood():
    with pytest.raises(ValueError):
        preset('day"; error("unexpected")')


@pytest.mark.skipif(
    not os.environ.get("FORGE_LUNE"), reason="Set FORGE_LUNE to a Lune executable"
)
def test_switch_lighting_locally(tmp_path):
    script = tmp_path / "lighting.luau"
    script.write_text(
        """
local r = require("@lune/roblox")
local Instance,Enum,Color3 = r.Instance,r.Enum,r.Color3
local lighting = Instance.new("Lighting")
local user = Instance.new("BloomEffect")
user.Name,user.Intensity,user.Parent = "Existing",.25,lighting
local running = false
local game = {}
function game:GetService(key)
    if key == "Lighting" then return lighting end
    return {IsRunning=function() return running end}
end
local function day()
"""
        + preset("los_santos_day")
        + """
end
local function night()
"""
        + preset("neon_rain_night")
        + """
end
day()
assert(#lighting:GetChildren()==5)
assert(lighting.ForgeSunRaysEffect.Enabled)
local atmosphere = lighting.ForgeAtmosphere
night()
assert(not lighting.ForgeSunRaysEffect.Enabled)
assert(lighting.ForgeAtmosphere == atmosphere and math.abs(atmosphere.Haze-2.2)<.001)
assert(user.Parent==lighting and user.Intensity==.25)
assert(#lighting:GetChildren()==5)
running=true
assert(not pcall(day))
running=false
lighting=Instance.new("Lighting")
local existing = Instance.new("Atmosphere")
existing.Haze,existing.Parent=.75,lighting
day()
assert(existing.Parent==lighting and existing.Haze==.75)
assert(not lighting:FindFirstChild("ForgeAtmosphere"))
""",
        encoding="utf-8",
    )
    subprocess.run(
        [os.environ["FORGE_LUNE"], "run", str(script)], check=True, timeout=20
    )
