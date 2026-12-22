"""Local Forge tools and visual previews. No Studio writes or code execution."""

import base64
import json
import re
from collections import Counter
from hashlib import sha256
from sqlite3 import IntegrityError
from typing import Annotated, Any, Literal
from urllib.parse import unquote

from mcp.server.fastmcp import FastMCP
from mcp.types import ImageContent, TextContent, ToolAnnotations
from pydantic import Field, StrictFloat

from . import core, projects
from .geometry import bounds
from .ipc import notify_desktop
from .moods import MOODS

app = FastMCP("Forge Studio")
issues: dict[str, str] = {}
plugins = core.discover(issues)
RENDER_DIR = core.ROOT / "artifacts" / "renders"
Dimension = Annotated[int, Field(ge=128, le=2048, strict=True)]

READ = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)
UPDATE = ToolAnnotations(
    readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
)
CREATE = UPDATE.model_copy(update={"idempotentHint": False})
DELETE = UPDATE.model_copy(update={"destructiveHint": True})


def _plugin(key: str) -> core.Plugin:
    if key not in plugins:
        raise ValueError(f"The project uses an unavailable generator: {key}")
    return plugins[key]


def _bounds(scene: core.Scene) -> dict:
    low, high = bounds(scene.parts)
    return {
        "min": low.round(4).tolist(),
        "max": high.round(4).tolist(),
        "size": (high - low).round(4).tolist(),
    }


def _stats(project: projects.Project, scene: core.Scene | None = None) -> dict:
    plugin = _plugin(project.generator)
    settings = plugin.defaults() | project.settings
    if scene is None:
        scene = plugin.generate(settings)
    return {
        "name": project.name,
        "type": "plugin",
        "generator": project.generator,
        "modified": project.modified,
        "settings": settings,
        "parts": len(scene.parts),
        "meshes": 0,
        "bounds": _bounds(scene),
        "floor_elevations": list(scene.floor_elevations),
        "materials": dict(Counter(part.material for part in scene.parts)),
        "telemetry": projects.telemetry(scene, project.generator),
    }


@app.tool(annotations=READ)
def generators() -> dict[str, Any]:
    """List installed generator IDs, editable controls, palettes and defaults."""
    return {
        "generators": {
            k: {
                "title": p.title,
                "defaults": p.defaults(),
                "controls": {key: vars(c) for key, c in p.controls.items()},
            }
            for k, p in plugins.items()
        },
        "palettes": list(core.PALETTES),
        "seed_range": [core.SEED.low, core.SEED.high],
        "plugin_errors": issues,
    }


@app.tool(annotations=READ)
def list_projects() -> dict[str, Any]:
    """Read saved Forge projects as name to [generator, settings]."""
    return core.projects()


@app.tool(annotations=CREATE)
def create_project(name: str, generator: str, settings: dict) -> dict[str, Any]:
    """Save a new local project without overwriting existing work. No Studio changes."""
    if generator not in plugins:
        raise ValueError(
            f"Unknown generator {generator!r}. Call generators to list available IDs."
        )
    p = plugins[generator]
    params = p.defaults() | settings
    scene = p.generate(params)
    try:
        core.save(name, generator, params, preview=scene)
    except IntegrityError as exc:
        raise ValueError("Project already exists. Choose another name.") from exc
    notify_desktop({"cmd": "project_updated", "name": name.strip(), "focus": True})
    return {"name": name.strip(), "parts": len(scene.parts)}


@app.tool(annotations=READ)
def export_luau(name: str) -> str:
    """Return the source for a saved model. Does not run the source."""
    saved = core.projects()
    if name not in saved:
        raise ValueError(
            f"Unknown project {name!r}. Call list_projects to see saved names."
        )
    kind, params = saved[name]
    return core.luau(_plugin(kind).generate(params), name)


@app.tool(annotations=READ)
def forge_catalog() -> dict[str, Any]:
    """Discover generators, controls, defaults, palettes and lighting moods."""
    return generators() | {"moods": list(MOODS)}


@app.tool(annotations=READ)
def forge_list_projects() -> dict[str, Any]:
    """List projects, newest first, with settings, bounds, material counts and Roblox telemetry."""
    results = []
    for project in projects.list_saved():
        try:
            results.append(_stats(project))
        except Exception as exc:  # noqa: BLE001 - Isolate broken or unavailable plugins.
            results.append({**vars(project), "type": "plugin", "error": str(exc)})
    return {"projects": results}


@app.tool(annotations=READ)
def forge_get_project(name: str) -> dict[str, Any]:
    """Inspect settings, bounds in studs, materials, part budgets, lights and batching warnings."""
    return _stats(projects.get(name))


@app.tool(annotations=UPDATE)
def forge_update_project(
    name: str, settings: dict, focus: bool = True
) -> dict[str, Any]:
    """Merge changed settings, validate and save. Reload the desktop, optionally focusing this project."""
    project = projects.get(name)
    plugin = _plugin(project.generator)
    params = plugin.defaults() | project.settings | settings
    scene = plugin.generate(params)
    updated = project.update(params, scene)
    notify_desktop({"cmd": "project_updated", "name": updated.name, "focus": focus})
    return _stats(updated, scene)


@app.tool(annotations=DELETE)
def forge_delete_project(name: str) -> dict[str, Any]:
    """Permanently delete a saved local project. Missing projects are a no-op."""
    deleted = projects.delete(name)
    if deleted:
        notify_desktop({"cmd": "project_deleted", "name": deleted})
    return {"name": deleted or name.strip(), "deleted": deleted is not None}


@app.tool(annotations=READ, structured_output=False)
def forge_render_views(
    project: str,
    views: str
    | list[str]
    | tuple[StrictFloat, StrictFloat, StrictFloat] = "exterior_sheet",
    lighting: Literal["day", "sunset", "night"] = "day",
    cut_y: StrictFloat = 0,
    show_collisions: bool = False,
    width: Dimension | None = None,
    height: Dimension | None = None,
    mood: Literal[*MOODS] | None = None,
) -> list[TextContent | ImageContent]:
    """Render PNG and JSON. Choose exterior_sheet, interior_sheet, hero, front, back, left, right, top, street, a preset list or [yaw,pitch,zoom]. Positive cut_y clips at world Y or above each floor on interior_sheet. Mood overrides lighting."""
    from .headless import render_views

    saved = projects.get(project)
    scene = _plugin(saved.generator).generate(saved.settings)
    result = render_views(
        scene,
        saved.generator,
        views,
        lighting=lighting,
        mood=mood,
        cut_y=cut_y,
        show_collisions=show_collisions,
        width=width,
        height=height,
    )
    # Keep project text out of path components and reuse identical render artifacts.
    slug = re.sub(r"[^a-z0-9]+", "-", saved.name.lower()).strip("-") or "project"
    digest = sha256(result.png).hexdigest()[:16]
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    path = RENDER_DIR / f"forge-{slug}-{digest}.png"
    if not path.exists():
        path.write_bytes(result.png)
    summary = {
        "project": saved.name,
        "parts": len(scene.parts),
        "bounds": _bounds(scene),
        "floor_elevations": list(scene.floor_elevations),
        "views": result.views,
        "mood": result.mood,
        "moods": result.moods,
        "cut_y": max(0, cut_y),
        "cuts": result.cuts,
        "width": result.width,
        "height": result.height,
        "path": str(path),
    }
    return [
        TextContent(type="text", text=json.dumps(summary, separators=(",", ":"))),
        ImageContent(
            type="image",
            mimeType="image/png",
            data=base64.b64encode(result.png).decode("ascii"),
        ),
    ]


@app.resource("forge://guide/workflow", mime_type="text/markdown")
def workflow() -> str:
    """Design, inspect and refine a Forge project locally."""
    return """# Forge Studio authoring workflow

1. Call forge_catalog for controls, palettes, ranges and moods. Use forge_list_projects to find existing work.
2. Call create_project with a new name, generator and settings, or forge_get_project to inspect a save. Bounds use studs and Y is up. Modification times are Unix seconds.
3. Call forge_render_views with the project name for an exterior_sheet showing the hero angle, street and all four sides. Try [yaw,pitch,zoom] or ["front","back","left","right"]. Select los_santos_day, vice_city_golden or neon_rain_night with mood.
   Use positive cut_y for a section at that elevation. On interior_sheet it sets the height above each floor, defaulting to 6.5 studs. The cuts and moods lists follow the order of views in the PNG.
4. Check telemetry for the part budget, glazing, lights and batching risks. Opaque parts with matching shape, size, material and color in groups of three or more are instancing candidates. Verify actual draw calls in Studio.
5. Call forge_update_project with only changed settings. Saves reload the open desktop. Set focus to false on updates to avoid switching projects. Render again and check scale, grounding, materials and silhouettes.
6. Use export_luau to read the source. Get explicit permission before inserting anything into Roblox Studio. Use forge_delete_project only when permanent deletion is intended.
"""


@app.resource("forge://projects/{name}/stats", mime_type="application/json")
def project_stats(name: str) -> str:
    """Read live project statistics using a percent-encoded project name."""
    return json.dumps(forge_get_project(unquote(name)), separators=(",", ":"))


if __name__ == "__main__":
    app.run(transport="stdio")
