"""Emit optional Studio Edit-mode presets. Only allowlisted values enter Lua."""

from dataclasses import dataclass


@dataclass(frozen=True)
class _Mood:
    clock: float
    latitude: float
    brightness: float
    exposure: float
    softness: float
    ambient: tuple
    outdoor: tuple
    density: float
    offset: float
    haze: float
    glare: float
    color: tuple
    decay: tuple
    contrast: float
    saturation: float
    tint: tuple
    threshold: float
    intensity: float
    size: int
    rays: float
    spread: float


_PRESETS = {
    "vice_city_golden": _Mood(
        clock=17.1,
        latitude=25.8,
        brightness=3.0,
        exposure=-0.15,
        softness=0.15,
        ambient=(63, 61, 61),
        outdoor=(142, 135, 127),
        density=0.36,
        offset=0.16,
        haze=2.0,
        glare=0.55,
        color=(255, 198, 158),
        decay=(186, 118, 108),
        contrast=0.045,
        saturation=-0.08,
        tint=(255, 250, 244),
        threshold=1.32,
        intensity=0.48,
        size=24,
        rays=0.20,
        spread=0.72,
    ),
    "los_santos_day": _Mood(
        clock=14.5,
        latitude=34.0,
        brightness=3.3,
        exposure=0.25,
        softness=0.12,
        ambient=(48, 46, 44),
        outdoor=(168, 154, 136),
        density=0.32,
        offset=0.18,
        haze=1.7,
        glare=0.40,
        color=(232, 226, 214),
        decay=(165, 158, 148),
        contrast=0.16,
        saturation=0.10,
        tint=(255, 244, 230),
        threshold=1.20,
        intensity=0.35,
        size=20,
        rays=0.14,
        spread=0.65,
    ),
    "neon_rain_night": _Mood(
        clock=22.2,
        latitude=25.8,
        brightness=0.85,
        exposure=0.15,
        softness=0.18,
        ambient=(22, 24, 38),
        outdoor=(30, 36, 62),
        density=0.40,
        offset=0.12,
        haze=2.2,
        glare=0.25,
        color=(48, 54, 88),
        decay=(24, 28, 52),
        contrast=0.22,
        saturation=0.16,
        tint=(225, 232, 255),
        threshold=0.95,
        intensity=0.62,
        size=28,
        rays=0,
        spread=0,
    ),
    "overcast_coastal": _Mood(
        clock=13.0,
        latitude=25.8,
        brightness=2.2,
        exposure=0.15,
        softness=0.35,
        ambient=(65, 68, 72),
        outdoor=(153, 161, 171),
        density=0.41,
        offset=0.18,
        haze=2.25,
        glare=0.12,
        color=(197, 215, 223),
        decay=(127, 148, 159),
        contrast=0.11,
        saturation=-0.08,
        tint=(229, 239, 248),
        threshold=1.2,
        intensity=0.23,
        size=20,
        rays=0.04,
        spread=0.8,
    ),
}


def preset(mood: str) -> str:
    """Return a self-contained lighting script to run separately from the overlay."""
    if mood not in _PRESETS:
        raise ValueError(f"Unknown lighting mood. Choose one of {', '.join(_PRESETS)}")
    p = _PRESETS[mood]
    return f"""-- Forge Studio · {mood} · Optional place-wide lighting preset
-- Run in the Studio Command Bar in Edit mode. Repeat to switch moods.
assert(not game:GetService("RunService"):IsRunning(), "Stop Play mode before applying a lighting preset")
local lighting = game:GetService("Lighting")
local function effect(class)
    local name = "Forge" .. class
    local existing = lighting:FindFirstChild(name)
    if existing then
        if existing:IsA(class) and existing:GetAttribute("ForgeLighting") then return existing end
        warn("Preserved existing " .. name .. ". Rename it to use the Forge effect.")
        return nil
    end
    if class == "Atmosphere" and lighting:FindFirstChildOfClass("Atmosphere") then
        warn("Preserved the existing Atmosphere. Move it outside Lighting to use Forge haze.")
        return nil
    end
    local instance = Instance.new(class)
    instance.Name = name
    instance:SetAttribute("ForgeLighting", true)
    instance.Parent = lighting
    return instance
end

if not pcall(function() lighting.LightingStyle = Enum.LightingStyle.Realistic end) then
    warn("In Lighting properties set LightingStyle to Realistic for this preset.")
end
if not pcall(function() lighting.PrioritizeLightingQuality = true end) then
    warn("Enable PrioritizeLightingQuality in Lighting properties.")
end
lighting.GlobalShadows = true
lighting.ShadowSoftness = {p.softness}
lighting.ClockTime = {p.clock}
lighting.GeographicLatitude = {p.latitude}
lighting.Brightness = {p.brightness}
lighting.ExposureCompensation = {p.exposure}
lighting.EnvironmentDiffuseScale = 1.0
lighting.EnvironmentSpecularScale = 1.0
lighting.Ambient = Color3.fromRGB{p.ambient}
lighting.OutdoorAmbient = Color3.fromRGB{p.outdoor}

local air = effect("Atmosphere")
if air then
    air.Density = {p.density}
    air.Offset = {p.offset}
    air.Haze = {p.haze}
    air.Glare = {p.glare}
    air.Color = Color3.fromRGB{p.color}
    air.Decay = Color3.fromRGB{p.decay}
end
local grade = effect("ColorCorrectionEffect")
if grade then
    grade.Contrast = {p.contrast}
    grade.Saturation = {p.saturation}
    grade.TintColor = Color3.fromRGB{p.tint}
    grade.Enabled = true
end
local bloom = effect("BloomEffect")
if bloom then
    bloom.Threshold = {p.threshold}
    bloom.Intensity = {p.intensity}
    bloom.Size = {p.size}
    bloom.Enabled = true
end
local rays = effect("SunRaysEffect")
if rays then
    rays.Intensity = {p.rays}
    rays.Spread = {p.spread}
    rays.Enabled = {"true" if p.rays else "false"}
end
return "Forge applied {mood}"
"""
