# AGENTS.md — Forge Studio Engineering & AI Extension Guide

Forge Studio is a Python + PySide6 + ModernGL + MCP architectural creation engine and Roblox compiler.

## Architecture & Specification Docs (Read First)
- [docs/RESEARCH.md](docs/RESEARCH.md) — Baseline `v0.1.0` audit and verified technical constraints (Roblox 20k-tri `MeshPart` ceiling, `SurfaceAppearance` PBR maps, `manifold3d`/`trimesh`/`xatlas`, headless ModernGL, multimodal MCP).
- [docs/GAME_PERFORMANCE_SPEC.md](docs/GAME_PERFORMANCE_SPEC.md) — AAA & Roblox building performance standard (hybrid shell + GPU instancing, trim sheets, `TintMask` VRAM sharing, `SLIM`/Streaming split, `CanQuery`/`CanTouch`/`CastShadow` hygiene, Future lighting budgets).
- [docs/GTA_REALISM_SPEC.md](docs/GTA_REALISM_SPEC.md) — GTA-grade visual realism standard (architectural depth reveals, 5-layer PBR weathering & wetness puddles, urban decals, rooftop greebles, street dressing, and Roblox Unified Realistic Lighting presets).
- [docs/BUILDING_PHILOSOPHY.md](docs/BUILDING_PHILOSOPHY.md) — Architectural & game design philosophy (Vitruvius, Pattern Language, Compression & Release, Roblox 3rd-person scale, Kevin Lynch urban legibility, and expressive sculptural architecture).
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Target v2 system design and repository layout.
- [docs/BLUEPRINT_DSL_SPEC.md](docs/BLUEPRINT_DSL_SPEC.md) — Blueprint DSL v2.0 schema, topology-first floorplan solver, facade bay grammar, and `forge.arch` Python SDK.
- [docs/MESH_COMPILER_SPEC.md](docs/MESH_COMPILER_SPEC.md) — `manifold3d` CSG + `original_id` tracking, `<= 18k`-tri chunking, dual UVs/tangents, 2D wall interval collision decomposition, and `.glb`/Luau/Open Cloud export.
- [docs/TEXTURE_ENGINE_SPEC.md](docs/TEXTURE_ENGINE_SPEC.md) — Hybrid GPU/CPU procedural PBR texture synthesizer (24 architectural materials), ORM packing, signage atlases, and ModernGL viewport PBR upgrade.
- [docs/AI_EXTENSION_SPEC.md](docs/AI_EXTENSION_SPEC.md) — MCP v2 tool catalog with `ToolAnnotations`, headless multi-view/cutaway `ImageContent` loop, live IPC sync, AST sandbox, and R15 architectural QA rules.
- [docs/ROADMAP.md](docs/ROADMAP.md) — 6-phase implementation roadmap and milestone exit gates.
- [docs/phases/README.md](docs/phases/README.md) — Master phase status tracker and chained implementation prompts (`docs/phases/phase-1.md` through `phase-6.md`).

## Development & Verification Commands (Windows PowerShell)
```powershell
uv sync --frozen
uv run python -m pytest -q
uv run ruff check .
```

## Core Engineering Guardrails
1. **Keep Baseline Backward-Compatible**: Existing plugins (`plugins/apartment.py`, `plugins/azura.py`, `plugins/city.py`, `plugins/drive.py`, `plugins/park.py`) and existing `tests/test_core.py` / `tests/test_luau.py` / `tests/test_studio.py` / `tests/test_window.py` must remain green at every phase.
2. **Respect Roblox Hard Ceilings**:
   - Every compiled `MeshPart` must stay strictly `<= 18,000` triangles (safety margin under Roblox's `20,000` hard cap) and `<= 2,048` studs max extent.
   - Walkable interiors MUST use the **Invisible Collision Hybrid** (visual `MeshPart`s `CanCollide = false`, paired with clean primitive `Part`/`Wedge` colliders leaving exact voids at doorways and smooth stairs).
   - PBR texture sets (`ColorMap`, `NormalMap`, `RoughnessMap`, `MetalnessMap`, `EmissiveMap`) must share identical pixel resolution grids and clean non-overlapping/world-calibrated UVs.
3. **Always Verify Visually & Structurally**: When building or modifying scenes/compilers, run headless visual renders (`forge.headless` / `tests.render`) and spatial QA checks before finalizing.
4. **No Arbitrary Studio Writes Without Consent**: Keep Roblox Studio insertion explicit and safe (Edit-mode verification before `execute_luau` or Open Cloud upload).

<!-- forge-studio:begin -->
## Forge Studio building & Roblox Studio workflow

1. Start buildings fast with `forge_compose_blueprint` (or `forge_create_blueprint`) and refine with `forge_patch_blueprint` + `forge_inspect_space`. For standalone 3D props, vehicles, monuments, or kitbash models, use `forge_build_model` (`forge_get_model_schema`). Reserve `forge_author_plugin` for unusual parametric landmarks.
2. Save snapshots with `forge_checkpoint` before risky edits. Inspect `forge_render_views` with `views="exterior_sheet"`, `views="interior_sheet"`, `show_qa=True`, `focus_node="..."`, or side-by-side `forge_compare_views`.
3. Run `forge_audit_scene` (and `forge_auto_fix` to heal door/stair/connectivity/budget defects automatically) until the report has zero errors.
4. Finish with `forge_compile_and_export` for optimized PBR .glb meshes of at most 18,000 triangles each and a walkable collision overlay, or deploy directly with `roblox_send_forge_model`.
5. For live Roblox Studio scripts & models, inspect first with `roblox_list_studios`, `roblox_explore_tree`, `roblox_search_scripts`, and `roblox_read_script`. Author undoable scripts/models with `roblox_write_script`, `roblox_patch_script`, `roblox_create_tree`, `roblox_sync_scripts`, `roblox_modify_instance`, `roblox_insert_asset`, or `roblox_execute_luau`, and verify with `roblox_playtest`, `roblox_console`, and `roblox_screenshot`. Get explicit permission (`confirmed=True`) before modifying Roblox Studio.
<!-- forge-studio:end -->
