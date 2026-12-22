"""Stable lighting IDs for the editor, MCP and headless renderer."""

MOODS = ("los_santos_day", "vice_city_golden", "neon_rain_night")
LEGACY_LIGHTS = dict(zip(("day", "sunset", "night"), MOODS, strict=True))


def resolve(mood=None, lighting="day"):
    if lighting not in LEGACY_LIGHTS:
        raise ValueError("Lighting must be day, sunset or night")
    if mood is None:
        return LEGACY_LIGHTS[lighting]
    if mood not in MOODS:
        raise ValueError(f"Choose one of {', '.join(MOODS)}")
    return mood
