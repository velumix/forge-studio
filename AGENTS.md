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
