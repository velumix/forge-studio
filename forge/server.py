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

from . import blueprint, core, modeler, projects, studio, world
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
STUDIO_MUTATE = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=True,
    idempotentHint=False,
    openWorldHint=False,
)


def _plugin(key: str):
    if key == "blueprint":
        return blueprint.generator
    if key == "model":
        return modeler.generator
    if key == "world":
        return world.generator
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
    if generator == "model":
        return modeler.generator.generate(settings)
    if generator == "world":
        return world.generator.generate(settings)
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
    is_doc = project.generator in ("blueprint", "model", "world")
    settings = project.settings if is_doc else plugin.defaults() | project.settings
    if scene is None:
        scene = _scene(project.generator, settings)
    return {
        "name": project.name,
        "type": project.generator if is_doc else "plugin",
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
    """Discover generators, controls, defaults, palettes, styles, archetypes, materials and moods."""
    from .blueprint.scaffold import ARCHETYPES
    from .blueprint.schema import STYLES
    from .textures.custom import load_all_custom_materials
    from .textures.materials import CATALOG

    load_all_custom_materials()
    return generators() | {
        "moods": list(MOODS),
        "styles": list(STYLES),
        "archetypes": sorted(ARCHETYPES),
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


@app.tool(annotations=READ)
def forge_get_model_schema() -> dict[str, Any]:
    """Get the JSON Schema for declarative 3D models (bevels, lathes, extrusions, tubes, cutouts, arrays & mirrors)."""
    return modeler.ModelSpec.model_json_schema()


@app.tool(annotations=CREATE)
def forge_build_model(
    model: dict | str,
    name: str | None = None,
    replace: bool = False,
    focus: bool = True,
) -> dict[str, Any]:
    """Build any non-building 3D model/prop/monument/vehicle from declarative CSG, lathes, bevels, extrusions, tubes, arrays & mirrors. Saves locally and updates desktop live."""
    doc = modeler.parse_model(model)
    target_name = (name or doc["name"]).strip()
    doc["name"] = target_name
    scene = _scene("model", doc)
    try:
        core.save(target_name, "model", doc, replace=replace, preview=scene)
    except IntegrityError as exc:
        raise ValueError(
            "Model already exists. Pass replace=True to overwrite or choose a new name."
        ) from exc
    return _report_edit(projects.get(target_name), scene, focus)


@app.tool(annotations=CREATE)
def forge_compose_blueprint(
    name: str,
    archetype: Literal[
        "hotel", "cafe", "library", "shop_row", "tower", "warehouse", "villa"
    ] = "hotel",
    style: str | None = None,
    width: StrictFloat | None = None,
    depth: StrictFloat | None = None,
    stories: int | None = None,
    elevator: bool | None = None,
    stairs: Literal["straight", "l_turn", "u_turn", "grand_split"] | None = None,
    sign_text: str | None = None,
    mood: Literal["los_santos_day", "vice_city_golden", "neon_rain_night"] = "vice_city_golden",
    furnish: bool = True,
    street_dressing: Literal["none", "minimal", "standard", "lively"] = "minimal",
    seed: int = 42,
    replace: bool = False,
    focus: bool = True,
) -> dict[str, Any]:
    """Generate a complete, schema-valid, R15-walkable Blueprint 2.0 building in one compact call, ready for immediate rendering or patching."""
    from .blueprint.scaffold import scaffold_blueprint

    doc = scaffold_blueprint(
        name,
        archetype=archetype,
        style=style,
        width=width,
        depth=depth,
        stories=stories,
        elevator=elevator,
        stairs=stairs,
        sign_text=sign_text,
        mood=mood,
        furnish=furnish,
        street_dressing=street_dressing,
        seed=seed,
    )
    scene = _scene("blueprint", doc)
    try:
        core.save(doc["name"], "blueprint", doc, replace=replace, preview=scene)
    except IntegrityError as exc:
        raise ValueError(
            "Project already exists. Pass replace=True to overwrite or choose another name."
        ) from exc
    return _report_edit(projects.get(doc["name"]), scene, focus)


@app.tool(annotations=CREATE)
def forge_compose_world(
    world_spec: dict | str,
    name: str | None = None,
    replace: bool = False,
    focus: bool = True,
) -> dict[str, Any]:
    """Assemble multiple saved Forge projects (buildings + 3D models) onto one coordinated world grid with ground-snapping and overlap checks."""
    doc = world.parse_world(world_spec)
    target_name = (name or doc["name"]).strip()
    doc["name"] = target_name
    graph = world.compile_world(doc)
    scene = graph.to_scene()
    try:
        core.save(target_name, "world", doc, replace=replace, preview=scene)
    except IntegrityError as exc:
        raise ValueError(
            "World project already exists. Pass replace=True or choose another name."
        ) from exc
    return _report_edit(projects.get(target_name), scene, focus) | {
        "overlaps": graph.metadata.get("overlaps", [])
    }


@app.tool(annotations=CREATE)
def forge_create_material(
    name: str,
    image_path: str,
    tile_studs: int = 8,
    roughness: StrictFloat = 0.58,
    metalness: StrictFloat = 0.0,
    strength: StrictFloat = 3.5,
    resolution: Literal[256, 512, 1024, 2048] = 1024,
) -> dict[str, Any]:
    """Bake any local texture image into a persistent 4-map PBR material (Albedo, Normal, ORM, Emissive) and register it live in Forge's material catalog."""
    from .textures.custom import register_custom_material

    return register_custom_material(
        name,
        image_path,
        tile_studs=tile_studs,
        roughness=roughness,
        metalness=metalness,
        strength=strength,
        resolution=resolution,
    )


@app.tool(annotations=UPDATE)
def forge_auto_fix(
    project: str, max_passes: int = 3, focus: bool = True
) -> dict[str, Any]:
    """Deterministically heal architectural QA issues (blocked doors, narrow stairs, isolated rooms, draw/light budgets) on a Blueprint project."""
    from .qa.autofix import auto_fix_blueprint

    saved = _blueprint_project(project)
    healed = auto_fix_blueprint(saved.settings, max_passes=max_passes)
    if healed["fixes_applied"]:
        scene = _scene("blueprint", healed["document"])
        saved.update(healed["document"], scene)
        notify_desktop({"cmd": "project_updated", "name": saved.name, "focus": focus})
    return {
        "project": saved.name,
        "before_score": healed["before_score"],
        "after_score": healed["after_score"],
        "fixes_applied": healed["fixes_applied"],
        "passed": healed["audit"]["passed"],
        "remaining_errors": len(healed["audit"]["errors"]),
        "remaining_warnings": len(healed["audit"]["warnings"]),
    }


@app.tool(annotations=READ)
def forge_inspect_space(project: str) -> dict[str, Any]:
    """Spatial tape-measure: returns exact world bounds for stories, rooms, doorways, elevators, and unoccupied free_zones floor rects inside each room."""
    from .spatial import inspect_space

    saved = projects.get(project)
    scene = _scene(saved.generator, saved.settings)
    return {"project": saved.name, **inspect_space(scene)}


@app.tool(annotations=UPDATE)
def forge_checkpoint(project: str, label: str) -> dict[str, Any]:
    """Save a named snapshot checkpoint of a project so you can experiment freely and roll back or visually diff."""
    return projects.save_checkpoint(project, label)


@app.tool(annotations=READ)
def forge_list_checkpoints(project: str) -> dict[str, Any]:
    """List saved named checkpoints for a project."""
    return {"project": project.strip(), "checkpoints": projects.list_checkpoints(project)}


@app.tool(annotations=UPDATE)
def forge_restore_checkpoint(
    project: str, label: str, focus: bool = True
) -> dict[str, Any]:
    """Restore a saved checkpoint back onto the live project and refresh the desktop viewport."""
    gen, settings, _ = projects.get_checkpoint(project, label)
    scene = _scene(gen, settings)
    restored = projects.restore_checkpoint(project, label, scene)
    return _report_edit(restored, scene, focus) | {"restored_checkpoint": label}


@app.tool(annotations=READ, structured_output=False)
def forge_compare_views(
    project: str,
    checkpoint_label: str,
    camera: str | tuple[StrictFloat, StrictFloat, StrictFloat] = "hero",
    mood: Literal[*MOODS] = "vice_city_golden",
    cut_y: StrictFloat = 0,
) -> list[TextContent | ImageContent]:
    """Render a side-by-side BEFORE (checkpoint) | AFTER (current) visual diff PNG with part and QA score deltas."""
    from .headless import compare_views
    from .ir import SceneGraph
    from .qa import audit_scene

    saved = projects.get(project)
    before_gen, before_settings, _ = projects.get_checkpoint(saved.name, checkpoint_label)
    before_scene = _scene(before_gen, before_settings)
    after_scene = _scene(saved.generator, saved.settings)
    result = compare_views(
        before_scene,
        after_scene,
        before_kind=before_gen,
        after_kind=saved.generator,
        before_label=f"BEFORE ({checkpoint_label})",
        after_label="AFTER (CURRENT)",
        camera=camera,
        mood=mood,
        cut_y=cut_y,
    )
    qa_before = audit_scene(before_scene.graph or SceneGraph.from_legacy_scene(before_scene))
    qa_after = audit_scene(after_scene.graph or SceneGraph.from_legacy_scene(after_scene))
    slug = re.sub(r"[^a-z0-9]+", "-", saved.name.lower()).strip("-") or "project"
    digest = sha256(result.png).hexdigest()[:16]
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    path = RENDER_DIR / f"forge-diff-{slug}-{digest}.png"
    if not path.exists():
        path.write_bytes(result.png)
    summary = {
        "project": saved.name,
        "checkpoint": checkpoint_label,
        "parts_before": len(before_scene.parts),
        "parts_after": len(after_scene.parts),
        "qa_score_before": qa_before["score"],
        "qa_score_after": qa_after["score"],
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


@app.tool(annotations=READ, structured_output=False)
def forge_render_views(
    project: str,
    views: str
    | list[str]
    | tuple[StrictFloat, StrictFloat, StrictFloat] = "exterior_sheet",
    lighting: Literal["day", "sunset", "night"] = "day",
    cut_y: StrictFloat = 0,
    show_collisions: bool = False,
    show_qa: bool = False,
    focus_node: str | None = None,
    wetness: StrictFloat | None = None,
    weathering: StrictFloat | None = None,
    width: Dimension | None = None,
    height: Dimension | None = None,
    mood: Literal[*MOODS] | None = None,
) -> list[TextContent | ImageContent]:
    """Render PNG and JSON. Choose exterior_sheet, interior_sheet, material_sheet, hero, front, back, left, right, top, street, a preset list or [yaw,pitch,zoom]. Supports show_collisions, show_qa (3D red/amber QA error beacons), and focus_node (zoom onto a specific room/wing/part). Mood overrides lighting."""
    from .headless import render_views

    saved = projects.get(project)
    scene = _scene(saved.generator, saved.settings)
    if saved.generator == "blueprint" and mood is None and lighting == "day":
        preset = saved.settings.get("realism", {}).get("mood")
        if preset in MOODS:
            mood = preset
    elif saved.generator == "model" and mood is None and lighting == "day":
        preset = saved.settings.get("mood")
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
        show_qa=show_qa,
        focus_node=focus_node,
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


# --- Live Roblox Studio MCP Bridge (Scripts, Models, Explorer & Playtest) ---


@app.tool(annotations=READ)
async def roblox_list_studios() -> dict[str, Any]:
    """List open Roblox Studio places with their studio_id, mode (Edit/Play), placeId and universeId."""
    studios = await studio.list_studios()
    return {"studios": studios, "count": len(studios)}


@app.tool(annotations=READ)
async def roblox_explore_tree(
    root_path: str = "game",
    query: str | None = None,
    class_name: str | None = None,
    max_depth: int = 3,
    max_results: int = 120,
    studio_id: str | None = None,
) -> dict[str, Any]:
    """Browse or search the live Roblox Studio Explorer hierarchy (Workspace, ServerScriptService, ReplicatedStorage, etc.)."""
    return await studio.explore_tree(
        root_path,
        query=query,
        class_name=class_name,
        max_depth=max_depth,
        max_results=max_results,
        studio_id=studio_id,
    )


@app.tool(annotations=READ)
async def roblox_inspect_instance(
    path: str, studio_id: str | None = None
) -> dict[str, Any]:
    """Inspect an instance's class, children, attributes, tags, script metadata, or BasePart/Model bounds and CFrame."""
    return await studio.inspect_object(path, studio_id=studio_id)


@app.tool(annotations=READ)
async def roblox_read_script(
    path: str,
    start_line: int | None = None,
    end_line: int | None = None,
    studio_id: str | None = None,
) -> dict[str, Any]:
    """Read a Script, LocalScript, or ModuleScript from Roblox Studio (with optional 1-based line range)."""
    return await studio.read_script(
        path, start_line=start_line, end_line=end_line, studio_id=studio_id
    )


@app.tool(annotations=READ)
async def roblox_search_scripts(
    query: str,
    root_path: str = "game",
    case_sensitive: bool = False,
    max_matches: int = 80,
    studio_id: str | None = None,
) -> dict[str, Any]:
    """Search across all Scripts, LocalScripts, and ModuleScripts in Roblox Studio and return matching paths and line numbers."""
    return await studio.search_scripts(
        query,
        root_path=root_path,
        case_sensitive=case_sensitive,
        max_matches=max_matches,
        studio_id=studio_id,
    )


@app.tool(annotations=UPDATE)
async def roblox_write_script(
    path: str,
    source: str,
    script_type: Literal["Script", "LocalScript", "ModuleScript"] = "Script",
    enabled: bool = True,
    create_folders: bool = True,
    studio_id: str | None = None,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Create or replace a Script, LocalScript, or ModuleScript in Roblox Studio with Undo recording. Requires confirmed=True."""
    return await studio.write_script(
        path,
        source,
        script_type=script_type,
        enabled=enabled,
        create_folders=create_folders,
        studio_id=studio_id,
        confirmed=confirmed,
    )


@app.tool(annotations=UPDATE)
async def roblox_patch_script(
    path: str,
    edits: list[dict[str, Any]],
    studio_id: str | None = None,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Apply surgical {target, replacement} edits atomically to an existing Roblox Studio script with Undo recording. Requires confirmed=True."""
    return await studio.patch_script(
        path, edits, studio_id=studio_id, confirmed=confirmed
    )


@app.tool(annotations=UPDATE)
async def roblox_create_tree(
    parent_path: str,
    spec: dict[str, Any] | list[dict[str, Any]],
    replace_existing: bool = False,
    studio_id: str | None = None,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Create a complete Roblox hierarchy (Folders, Models, RemoteEvents, ScreenGuis, Scripts, Parts) in one atomic Undo step. Requires confirmed=True."""
    return await studio.create_tree(
        parent_path,
        spec,
        replace_existing=replace_existing,
        studio_id=studio_id,
        confirmed=confirmed,
    )


@app.tool(annotations=STUDIO_MUTATE)
async def roblox_sync_scripts(
    local_dir: str,
    target_path: str,
    direction: Literal["push", "pull"] = "push",
    delete_missing: bool = False,
    studio_id: str | None = None,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Rojo-style 2-way script directory sync (*.server.luau, *.client.luau, *.luau, init.*.luau) between local disk and Roblox Studio. Push requires confirmed=True."""
    return await studio.sync_folder(
        local_dir,
        target_path,
        direction=direction,
        delete_missing=delete_missing,
        studio_id=studio_id,
        confirmed=confirmed,
    )


@app.tool(annotations=STUDIO_MUTATE)
async def roblox_modify_instance(
    path: str,
    action: Literal["update", "clone", "delete"] = "update",
    new_name: str | None = None,
    parent_path: str | None = None,
    position: tuple[StrictFloat, StrictFloat, StrictFloat] | None = None,
    rotation: tuple[StrictFloat, StrictFloat, StrictFloat] | None = None,
    properties: dict[str, Any] | None = None,
    attributes: dict[str, Any] | None = None,
    add_tags: list[str] | None = None,
    remove_tags: list[str] | None = None,
    studio_id: str | None = None,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Move/pivot, rename, reparent, update properties/attributes/tags, clone, or delete any model or instance in Studio with Undo recording. Requires confirmed=True."""
    return await studio.modify_instance(
        path,
        action=action,
        new_name=new_name,
        parent_path=parent_path,
        position=position,
        rotation=rotation,
        properties=properties,
        attributes=attributes,
        add_tags=add_tags,
        remove_tags=remove_tags,
        studio_id=studio_id,
        confirmed=confirmed,
    )


@app.tool(annotations=UPDATE)
async def roblox_insert_asset(
    asset_id: int | str,
    parent_path: str = "Workspace",
    position: tuple[StrictFloat, StrictFloat, StrictFloat] | None = None,
    name: str | None = None,
    studio_id: str | None = None,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Insert a Roblox asset (rbxassetid://) into Studio at a chosen parent and position with Undo recording. Requires confirmed=True."""
    return await studio.insert_marketplace_asset(
        asset_id,
        parent_path=parent_path,
        position=position,
        name=name,
        studio_id=studio_id,
        confirmed=confirmed,
    )


@app.tool(annotations=UPDATE)
async def roblox_send_forge_model(
    project: str,
    mode: Literal["parts", "bundle"] = "parts",
    position: tuple[StrictFloat, StrictFloat, StrictFloat] = (0.0, 0.0, 0.0),
    creator_id: int | str | None = None,
    group: bool = False,
    resolution: Literal[256, 512, 1024, 2048, 4096] = 2048,
    studio_id: str | None = None,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Insert a saved Forge project into an open Roblox Studio place as classic parts or a compiled PBR GLB + walkable overlay bundle (bundle requires FORGE_ROBLOX_API_KEY and creator_id). Requires confirmed=True."""
    if confirmed is not True:
        raise PermissionError(
            "Pass confirmed=True after user approval before inserting a Forge model into Roblox Studio."
        )
    saved = projects.get(project)
    scene = _scene(saved.generator, saved.settings)
    if mode == "bundle":
        if not creator_id:
            raise ValueError("Pass numeric creator_id when mode='bundle'.")
        from .compiler.export import compile_asset

        slug = re.sub(r"[^a-z0-9]+", "_", saved.name.lower()).strip("_") or "asset"
        slug += "_" + sha256(saved.name.encode()).hexdigest()[:8]
        report = compile_asset(
            scene, saved.name, EXPORT_DIR / slug, resolution=resolution
        )
        async with studio.session() as client:
            target = await studio.resolve_studio(
                client, studio_id, require_edit=True
            )
        published = await studio.publish_bundle(
            report,
            target,
            creator_id,
            group=group,
            position=position,
            confirmed=True,
        )
        return {
            "project": saved.name,
            "mode": "bundle",
            "studio": target,
            "mesh_nodes": report["mesh_nodes"],
            **published,
        }

    source = core.luau(scene, saved.name, position)
    async with studio.session() as client:
        target = await studio.resolve_studio(client, studio_id, require_edit=True)
        output = await studio.perform(client, target, source)
    return {
        "project": saved.name,
        "mode": "parts",
        "studio": target,
        "parts": len(scene.parts),
        "position": list(position),
        "output": output,
    }


@app.tool(annotations=STUDIO_MUTATE)
async def roblox_execute_luau(
    code: str,
    datamodel: Literal["Edit", "Client", "Server"] = "Edit",
    timeout: int = 45,
    undo_label: str | None = "Forge Luau Script",
    studio_id: str | None = None,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Execute Luau directly in Roblox Studio (Edit, Client, or Server DataModel). Edit runs can record an Undo waypoint. Requires confirmed=True."""
    return await studio.run_luau(
        code,
        datamodel=datamodel,
        timeout=timeout,
        undo_label=undo_label,
        studio_id=studio_id,
        confirmed=confirmed,
    )


@app.tool(annotations=UPDATE)
async def roblox_playtest(
    action: Literal["play", "run", "stop"],
    studio_id: str | None = None,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Start Play, Start Run, or Stop a Roblox Studio playtest session. Requires confirmed=True."""
    return await studio.playtest(action, studio_id=studio_id, confirmed=confirmed)


@app.tool(annotations=READ)
async def roblox_console(studio_id: str | None = None) -> dict[str, Any]:
    """Read recent Roblox Studio Output console logs (prints, warnings, and script errors)."""
    return await studio.get_console(studio_id=studio_id)


@app.tool(annotations=READ, structured_output=False)
async def roblox_screenshot(
    studio_id: str | None = None,
) -> list[TextContent | ImageContent]:
    """Capture the live Roblox Studio viewport so you can visually inspect models, lighting, and UI in-engine."""
    result = await studio.capture_screenshot(studio_id=studio_id)
    summary = TextContent(
        type="text",
        text=json.dumps({"studio": result["studio"]}, separators=(",", ":")),
    )
    items = [summary]
    for block in result["content"]:
        if getattr(block, "type", None) == "image":
            items.append(
                ImageContent(
                    type="image",
                    mimeType=getattr(block, "mimeType", "image/png"),
                    data=block.data,
                )
            )
        elif getattr(block, "type", None) == "text" and block.text.strip():
            items.append(TextContent(type="text", text=block.text))
    return items


@app.resource("forge://guide/roblox-studio.md", mime_type="text/markdown")
def roblox_studio_guide() -> str:
    """Guide for scripting, modeling, playtesting, and deploying directly to Roblox Studio."""
    return """# Roblox Studio Live MCP Guide

Forge Studio bridges directly to your open Roblox Studio place so you can author **both Luau scripts and 3D models** from one MCP server.

## Inspect first (Read-Only)
1. Call `roblox_list_studios` to discover open Studio windows and confirm Edit mode.
2. Use `roblox_explore_tree` and `roblox_inspect_instance` to inspect Workspace, ServerScriptService, ReplicatedStorage, StarterPlayer, and existing models.
3. Use `roblox_search_scripts` and `roblox_read_script` before editing any script.

## Scripts & Folder Sync (Undoable via Ctrl+Z)
- Use `roblox_write_script` (`script_type="Script" | "LocalScript" | "ModuleScript"`, `confirmed=True`) to create or replace a single script.
- Use `roblox_patch_script` (`edits=[{"target": "...", "replacement": "..."}]`, `confirmed=True`) for surgical edits on existing scripts.
- Use `roblox_create_tree` to scaffold an entire feature tree (RemoteEvents, Folders, ScreenGuis, Scripts, Models) in **one** atomic Undo step.
- Use `roblox_sync_scripts` (`direction="push"|"pull"`) for Rojo-style 2-way sync of `*.server.luau`, `*.client.luau`, `*.luau`, and `init.*.luau` directories between local disk and Studio.

## Models & Assets (Undoable via Ctrl+Z)
- Design buildings in Forge (`forge_create_blueprint`, `forge_render_views`, `forge_audit_scene`), then deploy straight into Studio with `roblox_send_forge_model(project, mode="parts"|"bundle", position=[x,y,z], confirmed=True)`.
- Insert Marketplace/Creator Store models via `roblox_insert_asset`.
- Move, rotate, reparent, clone, tag, set attributes/properties, or delete any instance with `roblox_modify_instance`.
- Run bespoke construction or utility Luau via `roblox_execute_luau`.

## Verify in Engine
- Start a test session with `roblox_playtest(action="run"|"play", confirmed=True)`, inspect runtime errors via `roblox_console`, visually check the viewport with `roblox_screenshot`, and stop with `roblox_playtest(action="stop", confirmed=True)`.
"""


@app.prompt()
def build_roblox_feature(brief: str = "") -> str:
    """Build and verify a complete Roblox feature (3D models + Luau scripts) end-to-end."""
    return f"""Read forge://guide/roblox-studio.md.
1. Call roblox_list_studios and roblox_explore_tree to understand the current place structure and existing scripts.
2. For architectural/3D models, design & QA them with Forge (`forge_create_blueprint` -> `forge_render_views` -> `forge_audit_scene`) before deploying with `roblox_send_forge_model`.
3. For gameplay/UI/server logic, inspect existing scripts with `roblox_search_scripts` / `roblox_read_script`, then author clean modular Luau using `roblox_write_script` or `roblox_patch_script` (ask user approval before passing confirmed=True).
4. Verify with `roblox_playtest`, `roblox_console`, and `roblox_screenshot`.
Feature brief:
{brief}"""


if __name__ == "__main__":
    app.run(transport="stdio")
