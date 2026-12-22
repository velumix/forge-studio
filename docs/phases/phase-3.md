# Phase 3 Prompt — Declarative Blueprint DSL v2.0, Surgical Patching & Hybrid Plugin Authoring

> **Status:** Pending  
> **Prerequisites:** Phase 2 complete (`docs/phases/phase-2.md`)  
> **Next Phase:** [docs/phases/phase-4.md](phase-4.md) *(already created in `docs/phases/`)*

---

## Copy-Pasteable Agent Prompt

```markdown
You are implementing **Phase 3** of **Forge Studio v2** in `c:\Users\c0dec\OneDrive\Desktop\PythonCode` (`velumix/forge-studio`).

### 1. Read the Specs & Completed Phase 2 Files First
Read:
- `AGENTS.md`
- `docs/ROADMAP.md` (Phase 3)
- `docs/phases/README.md`
- `docs/BLUEPRINT_DSL_SPEC.md` (Full spec — schema v2.0, style presets, BSP interior grammar, realism block, RFC 6902 + semantic patching)
- `docs/AI_EXTENSION_SPEC.md` (Sections 2 & 6 — `forge_get_schema`, `forge_create_blueprint`, `forge_patch_blueprint`, `forge_author_plugin` AST sandbox)
- `docs/GTA_REALISM_SPEC.md` (Section 6 — `realism` controls)
- Existing code: `forge/ir.py`, `forge/arch/*`, `forge/core.py`, `forge/server.py`, `forge/window.py`.

### 2. Phase 3 Objective
Enable any AI client (Cursor, VS Code, Codex, Antigravity) to design, iteratively refine, and hot-reload complex multi-wing enterable buildings and city blocks via **schema-validated Blueprint JSON/YAML** (`forge_create_blueprint` / `forge_patch_blueprint`) **or** sandboxed bespoke `forge.arch` Python plugins (`forge_author_plugin`), with instant live desktop preview sync.

### 3. Required Deliverables
1. **Blueprint DSL v2.0 Schema & Compiler (`forge/blueprint/`)**
   - Add `pydantic>=2` (and `pyyaml` if supporting YAML) to `pyproject.toml` (`uv lock` / `uv sync`).
   - `forge/blueprint/schema.py`: Complete Pydantic v2 models (`Blueprint`, `SiteSpec`, `BuildingSpec`, `WingSpec`, `StorySpec`, `FacadeSpec`, `InteriorSpec`, `ZoneNode`, `ConnectionSpec`, `VerticalCoreSpec`, `RoofSpec`, `SignageSpec`, `RealismSpec`) with crisp, LLM-friendly validation errors and sectional JSON Schema export (`root`, `wing`, `facade`, `interior`, `roof`, `site`, `patch`).
   - `forge/blueprint/styles.py`: 10 architectural style grammar presets (`art_deco`, `modern_glass`, `beaux_arts`, `brutalist`, `brownstone`, `industrial_loft`, `civic_classical`, `japanese_commercial`, `mediterranean`, `gothic_revival`) providing cohesive proportions, moldings, roof crowns, and window rhythms.
   - `forge/blueprint/compiler.py`: Deterministic Blueprint -> `forge.arch` -> `forge.ir.SceneGraph` compiler.
   - `forge/blueprint/patcher.py`: Supports both RFC 6902 JSON Patch (`add`, `replace`, `remove`, `move`, `copy`) AND high-level semantic edits (`set_story_count`, `add_wing`, `update_facade`, `add_connection`, `swap_material`, `update_palette`, `set_roof`, `set_realism`) with undo snapshots.
2. **Backward-Compatible SQLite & File Persistence (`forge/core.py`)**
   - Persist Blueprint projects cleanly in `data/projects.db` (storing `["blueprint", blueprint_dict]` alongside legacy `[plugin_key, settings]` with zero migration breakage) and support portable `.forge.json` import/export.
3. **Sandboxed Hybrid Plugin Authoring (`forge/sandbox.py` + hot reload)**
   - Implement AST import/builtin allowlist (`math`, `random`, `colorsys`, `dataclasses`, `typing`, `itertools`, `forge.core`, `forge.ir`, `forge.arch.*`; block `os`, `sys`, `subprocess`, `socket`, `pathlib`, `open`, `eval`, `exec`, `ctypes`, `importlib`).
   - Dry-run newly authored plugin code in an isolated worker subprocess with a 5-second timeout and part/triangle cap before saving to `plugins/` and hot-reloading in both MCP and desktop (`{"cmd": "plugins_reloaded"}` IPC).
   - Honor `FORGE_ALLOW_PLUGIN_AUTHORING=0` kill switch.
4. **MCP v2 Authoring Tools (`forge/server.py`)**
   - Add `forge_get_schema(section)`, `forge_create_blueprint`, `forge_patch_blueprint`, and `forge_author_plugin` with exact `ToolAnnotations`, plus MCP Resource `forge://schema/blueprint.json` and `forge://projects/{name}/blueprint.json`.
   - Update `forge/window.py` to open, display, undo/redo, and live-reload Blueprint projects seamlessly alongside legacy plugins.

### 4. Verification & Exit Gate
- Add tests in `tests/test_blueprint.py` and `tests/test_sandbox.py` covering schema validation, all 10 style presets, RFC 6902 + semantic patching, AST sandbox rejection of unsafe code (`os`, `open`, `eval`, infinite loops), hot-reload, and end-to-end MCP Blueprint creation -> patch -> `forge_render_views`.
- Run `uv run python -m pytest -q` and `uv run ruff check .` until 100% green.
- Visually verify a complex multi-wing enterable Blueprint built purely from JSON + 2 `forge_patch_blueprint` refinements via `exterior_sheet` + `interior_sheet`.
- Mark Phase 3 complete in `docs/ROADMAP.md` and `docs/phases/README.md`, commit cleanly, and stop.

### 5. Handoff to Next Phase
Once Phase 3 is verified and committed, proceed next to **`docs/phases/phase-4.md`** (already created inside `docs/phases/`) to build the Production Mesh Compiler (`manifold3d` CSG, GPU instancing, `<= 18k`-tri chunking, dual UVs/tangents, walkable collision engine, and `.glb`/SLIM export).
```
