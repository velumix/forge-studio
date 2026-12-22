"""Local Forge projects, isolated generator authoring and visual previews."""

import base64
import json
import re
from collections import Counter
from functools import lru_cache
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


@lru_cache(maxsize=1)
def _blueprint_scene(document: str) -> core.Scene:
    """Retain just the current read-only preview across an MCP authoring loop."""
    return blueprint.generator.generate(json.loads(document))


def _scene(generator, settings):
    if generator == "blueprint":
        # Key by the complete saved document so desktop edits invalidate the preview.
        return _blueprint_scene(json.dumps(settings, allow_nan=False))
    return _plugin(generator).generate(settings)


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
        scene = _scene(project.generator, settings)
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
    from .blueprint.schema import STYLES
    from .textures.materials import CATALOG

    return generators() | {
        "moods": list(MOODS),
        "styles": list(STYLES),
        "materials": sorted(CATALOG),
    }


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
    scene = _scene("blueprint", doc)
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
    scene = _scene("blueprint", doc)
    return _report_edit(project.update(doc, scene), scene, focus)


@app.tool(annotations=UPDATE)
def forge_author_plugin(key: str, source: str) -> dict[str, Any]:
    """Validate a bespoke generator in a capped worker, install locally and hot reload."""
    from .sandbox import author_plugin

    plugin = author_plugin(key, source)
    plugins[key] = plugin
    issues.pop(key, None)
    return {"key": key, "title": plugin.title, "defaults": plugin.defaults()}


@app.tool(annotations=READ)
def forge_audit_scene(project: str) -> dict[str, Any]:
    """Check structure, R15 routes, lighting and estimated export budgets. Returns suggested fixes."""
    from .ir import SceneGraph
    from .qa import audit_scene

    saved = projects.get(project)
    scene = _scene(saved.generator, saved.settings)
    return audit_scene(scene.graph or SceneGraph.from_legacy_scene(scene, saved.name))


@app.resource("forge://projects/{name}/audit.json", mime_type="application/json")
def project_audit(name: str) -> str:
    """Read the current preflight audit for a saved project."""
    return json.dumps(forge_audit_scene(unquote(name)), ensure_ascii=False)


@app.tool(annotations=UPDATE)
def forge_compile_and_export(
    project: str, resolution: Literal[256, 512, 1024, 2048, 4096] = 2048
) -> dict[str, Any]:
    """Export local GLB meshes, PBR textures, Luau overlay, optional lighting script and budget manifest."""
    from .compiler.export import compile_asset

    saved = projects.get(project)
    scene = _scene(saved.generator, saved.settings)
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
    scene = _scene(saved.generator, saved.settings)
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
6. Check forge_audit_scene, repair errors, and call forge_compile_and_export for the GLB, overlay, lighting and budget manifest. Use export_luau to read the classic source. Get explicit permission before inserting anything into Roblox Studio. Use forge_delete_project only when permanent deletion is intended.
"""


@app.resource("forge://guide/architectural-playbook.md", mime_type="text/markdown")
def playbook() -> str:
    """Plan architecture, verify walkable routes and check export budgets."""
    return """# Architectural playbook

1. Read forge_catalog and forge_get_schema. Use a distinct project name. Sketch the street, entrances, building footprints and circulation before adding facade details. Forge uses studs with Y up. Use forge_create_blueprint for a validated plan.
2. Give every enterable room a route to a street door. Allow 4 × 7 studs per opening, 3.5 clear on each side, and 4 × 8 for corridors. Reserve 4 studs of stair width, at least 6 of headroom, rise up to 1.2 and run of at least 1.2. Cut through the upper slab. Keep doors and landings clear of furniture.
3. Inspect forge_render_views with exterior_sheet, interior_sheet and material_sheet. Use show_collisions and cut_y to check the walking path. Review all four sides, parapets, shadows and night lighting. Run forge_audit_scene, use forge_patch_blueprint to correct specific defects and repeat until errors are clear. Legacy parts lack semantic room data.
4. Call forge_compile_and_export locally. Inspect the manifest. Budget 18,000 triangles per mesh, 25 MiB of texture memory for one building or 64 for a block. Use static batching for a compact landmark and hybrid for repeated district kits. Check imported mesh and texture IDs and profile in Studio. Obtain permission before upload, place edits or applying the optional lighting preset.
"""


@app.prompt()
def design_landmark(brief: str = "") -> str:
    """Design a distinctive multi-wing landmark at street and skyline scale."""
    return f"""Use forge://guide/architectural-playbook.md. Read forge_get_schema for wing, facade and roof. Lay out a main entrance and connected secondary wing with matching story heights, a recognizable crown and a service elevation. Create the plan with forge_create_blueprint. Review day and golden hour from street and roof views, then run visual_critique_loop. Design brief follows.
{brief}"""


@app.prompt()
def design_enterable_interior(project: str = "") -> str:
    """Plan an R15 route through a building."""
    return f"""Read forge://guide/architectural-playbook.md and the interior schema. Start at a street entry, connect the lobby to every room and reserve a stair core and matching floor cutouts. Inspect interior_sheet with show_collisions, and trace door clearance on each floor. Use forge_audit_scene and forge_patch_blueprint to resolve disconnected rooms. Project or brief follows.
{project}"""


@app.prompt()
def design_city_block(brief: str = "") -> str:
    """Lay out a mixed-use block with shared street and texture budgets."""
    return f"""Read forge_get_schema for site and root. Use forge_create_blueprint with four to six parcels on shared roads and sidewalks. Face shop entrances to the street. Vary heights, share trim and tintable materials, and reserve transparent glazing for enterable floors. Inspect the exterior_sheet and interior_sheet. Run forge_audit_scene, patch defects, and check the export stays under 120 estimated draws and 64 MiB of textures. Brief follows.
{brief}"""


@app.prompt()
def visual_critique_loop(project: str = "") -> str:
    """Inspect exterior, interiors and materials before a local export."""
    return f"""For project {project!r}, call forge_get_project then forge_render_views for exterior_sheet, interior_sheet and material_sheet. Compare front, back, left and right. Inspect the cutaway with show_collisions and night mood for blocked doors, stairs and dark rooms. Run forge_audit_scene. Address specific findings via forge_patch_blueprint or forge_update_project for a generator. Repeat the same views and audit. Report remaining warnings. Only compile after zero errors. Ask before changing Studio or uploading."""


@app.resource("forge://projects/{name}/stats", mime_type="application/json")
def project_stats(name: str) -> str:
    """Read live project statistics using a percent-encoded project name."""
    return json.dumps(forge_get_project(unquote(name)), separators=(",", ":"))


if __name__ == "__main__":
    app.run(transport="stdio")
