# GitHub Copilot Instructions — Forge Studio

Forge Studio is a Python + PySide6 + ModernGL + MCP architectural creation engine, mesh compiler, and in-app PBR texture generator for Roblox Studio.

## Specification Documents
Read the relevant spec before implementing any v2 module:
- `docs/ARCHITECTURE.md` — High-level system architecture & directory layout
- `docs/BLUEPRINT_DSL_SPEC.md` — Declarative Blueprint DSL v2.0 & `forge.arch` SDK
- `docs/MESH_COMPILER_SPEC.md` — `manifold3d` CSG, `<= 18k`-tri auto-chunking, UVs, walkable collisions & `.glb` export
- `docs/TEXTURE_ENGINE_SPEC.md` — In-app procedural PBR texture & signage atlas engine
- `docs/AI_EXTENSION_SPEC.md` — MCP v2 tools, `ToolAnnotations`, headless `ImageContent` renders, live IPC & QA rules
- `docs/ROADMAP.md` — Phased milestones and exit gates

## Verification & Standards
- Run `uv run python -m pytest -q` and `uv run ruff check .` after changes.
- Keep existing `plugins/*.py` generators and baseline tests 100% green.
- Enforce Roblox hard caps: `<= 18,000` triangles per `MeshPart`, `1` material per `MeshPart`, OpenGL `+Y` normal maps, meters (`studs * 0.28`) `.glb` export, and invisible primitive collision proxies for walkable interiors.
- When using Forge Studio as an AI extension via MCP: build via Blueprint DSL (`forge_create_blueprint` / `forge_patch_blueprint`), inspect with `forge_render_views` (all sides + interior cutaways), pass `forge_audit_scene`, and finish with `forge_compile_and_export`.

<!-- forge-studio:begin -->
## Forge Studio building & Roblox Studio workflow

1. Start buildings fast with `forge_compose_blueprint` (or `forge_create_blueprint`) and refine with `forge_patch_blueprint` + `forge_inspect_space`. For standalone 3D props, vehicles, monuments, or kitbash models, use `forge_build_model` (`forge_get_model_schema`). Reserve `forge_author_plugin` for unusual parametric landmarks.
2. Save snapshots with `forge_checkpoint` before risky edits. Inspect `forge_render_views` with `views="exterior_sheet"`, `views="interior_sheet"`, `show_qa=True`, `focus_node="..."`, or side-by-side `forge_compare_views`.
3. Run `forge_audit_scene` (and `forge_auto_fix` to heal door/stair/connectivity/budget defects automatically) until the report has zero errors.
4. Finish with `forge_compile_and_export` for optimized PBR .glb meshes of at most 18,000 triangles each and a walkable collision overlay, or deploy directly with `roblox_send_forge_model`.
5. For live Roblox Studio scripts & models, inspect first with `roblox_list_studios`, `roblox_explore_tree`, `roblox_search_scripts`, and `roblox_read_script`. Author undoable scripts/models with `roblox_write_script`, `roblox_patch_script`, `roblox_create_tree`, `roblox_sync_scripts`, `roblox_modify_instance`, `roblox_insert_asset`, or `roblox_execute_luau`, and verify with `roblox_playtest`, `roblox_console`, and `roblox_screenshot`. Get explicit permission (`confirmed=True`) before modifying Roblox Studio.
<!-- forge-studio:end -->
