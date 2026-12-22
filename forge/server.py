"""Local Forge projects, isolated generator authoring and visual previews."""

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

from . import blueprint, core, projects
from .geometry import bounds
from .ipc import notify_desktop
from .moods import MOODS

app = FastMCP("Forge Studio")
issues: dict[str, str] = {}
plugins = core.discover(issues)
RENDER_DIR = core.ROOT / "artifacts" / "renders"
EXPORT_DIR = core.ROOT / "artifacts" / "exports"
Dimension = Annotated[int, Field(ge=128, le=2048, strict=True)]

READ = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)
UPDATE = ToolAnnotations(
    readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
)
CREATE = UPDATE.model_copy(update={"idempotentHint": False})
DELETE = UPDATE.model_copy(update={"destructiveHint": True})


def _plugin(key: str):
    if key == "blueprint":
        return blueprint.generator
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


def _architecture(graph):
    from .ir import Room, Story

    nodes = list(graph.nodes())
    return {
        "rooms": sum(isinstance(n, Room) for n in nodes),
        "adjacency": [
            {"story": s.id, "connections": s.metadata["connections"]}
            for s in nodes
            if isinstance(s, Story) and s.metadata.get("connections")
        ],
        "colliders": len(graph.collisions),
    }


def _stats(project: projects.Project, scene: core.Scene | None = None) -> dict:
    plugin = _plugin(project.generator)
    is_bp = project.generator == "blueprint"
    settings = project.settings if is_bp else plugin.defaults() | project.settings
    if scene is None:
        scene = plugin.generate(settings)
    return {
        "name": project.name,
        "type": "blueprint" if is_bp else "plugin",
        **(_architecture(scene.graph) if scene.graph else {}),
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
    if project.generator == "blueprint":
        raise ValueError("Edit architecture with forge_patch_blueprint")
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


@app.tool(annotations=READ)
def forge_get_schema(section: str = "root") -> dict[str, Any]:
    """Get the root, wing, facade, interior, roof, site or patch JSON Schema."""
    from .blueprint.schema import get_schema

    return get_schema(section)


@app.resource("forge://schema/blueprint.json", mime_type="application/json")
def blueprint_schema() -> str:
    return json.dumps(forge_get_schema())


def _blueprint_project(name):
    project = projects.get(name)
    if project.generator != "blueprint":
        raise ValueError("Expected a blueprint project")
    return project


@app.resource("forge://projects/{name}/blueprint.json", mime_type="application/json")
def project_blueprint(name: str) -> str:
    return json.dumps(_blueprint_project(unquote(name)).settings, ensure_ascii=False)


def _report_edit(project, scene, focus):
    notify_desktop({"cmd": "project_updated", "name": project.name, "focus": focus})
    report = _stats(project, scene)
    report.pop("settings")
    report.pop("adjacency", None)
    return report


@app.tool(annotations=CREATE)
def forge_create_blueprint(
    blueprint: dict | str, name: str | None = None, focus: bool = True
) -> dict[str, Any]:
    """Validate a v2 JSON object or YAML string, save it locally and show the result."""
    generator = _plugin("blueprint")
    doc = generator.validated(blueprint)
    name = name or doc["name"]
    scene = generator.generate(doc)
    try:
        core.save(name, "blueprint", doc, preview=scene)
    except IntegrityError as exc:
        raise ValueError(
            "Choose a new project name or patch the existing blueprint"
        ) from exc
    return _report_edit(projects.get(name), scene, focus)


@app.tool(annotations=CREATE)
def forge_patch_blueprint(
    name: str, operations: list[dict] | dict, focus: bool = True
) -> dict[str, Any]:
    """Atomically validate, compile and save RFC 6902 or semantic operations. See the patch schema."""
    from .blueprint.patcher import apply_patch

    project = _blueprint_project(name)
    doc = apply_patch(project.settings, operations)
    scene = blueprint.generator.generate(doc)
    return _report_edit(project.update(doc, scene), scene, focus)


@app.tool(annotations=UPDATE)
def forge_author_plugin(key: str, source: str) -> dict[str, Any]:
    """Validate a bespoke generator in a capped worker, install locally and hot reload."""
    from .sandbox import author_plugin

    plugin = author_plugin(key, source)
    plugins[key] = plugin
    issues.pop(key, None)
    return {"key": key, "title": plugin.title, "defaults": plugin.defaults()}


@app.tool(annotations=UPDATE)
def forge_compile_and_export(
    project: str, resolution: Literal[256, 512, 1024, 2048, 4096] = 2048
) -> dict[str, Any]:
    """Compile local meter-unit GLB meshes, a Luau interaction overlay and a budget manifest."""
    from .compiler.export import compile_asset

    saved = projects.get(project)
    scene = _plugin(saved.generator).generate(saved.settings)
    slug = re.sub(r"[^a-z0-9]+", "_", saved.name.lower()).strip("_") or "asset"
    slug += "_" + sha256(saved.name.encode()).hexdigest()[:8]
    return compile_asset(scene, saved.name, EXPORT_DIR / slug, resolution=resolution)


@app.tool(annotations=READ, structured_output=False)
def forge_render_views(
    project: str,
    views: str
    | list[str]
    | tuple[StrictFloat, StrictFloat, StrictFloat] = "exterior_sheet",
    lighting: Literal["day", "sunset", "night"] = "day",
    cut_y: StrictFloat = 0,
    show_collisions: bool = False,
    wetness: StrictFloat | None = None,
    weathering: StrictFloat | None = None,
    width: Dimension | None = None,
    height: Dimension | None = None,
    mood: Literal[*MOODS] | None = None,
) -> list[TextContent | ImageContent]:
    """Render PNG and JSON. Choose exterior_sheet, interior_sheet, material_sheet, hero, front, back, left, right, top, street, a preset list or [yaw,pitch,zoom]. Positive cut_y clips at world Y or above each floor on interior_sheet. Mood overrides lighting."""
    from .headless import render_views

    saved = projects.get(project)
    scene = _plugin(saved.generator).generate(saved.settings)
    if saved.generator == "blueprint" and mood is None and lighting == "day":
        preset = saved.settings.get("realism", {}).get("mood")
        if preset in MOODS:
            mood = preset
    result = render_views(
        scene,
        saved.generator,
        views,
        lighting=lighting,
        mood=mood,
        cut_y=cut_y,
        show_collisions=show_collisions,
        wetness=wetness,
        weathering=weathering,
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

Use forge_get_schema and forge_create_blueprint to design a new building. Refine with forge_patch_blueprint and inspect interior_sheet with show_collisions. Reserve forge_author_plugin for bespoke generators.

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
