# Phase 6 Prompt — Automated Architectural & Roblox Perf QA, City-Scale Composition & Extension Polish

> **Status:** Pending  
> **Prerequisites:** Phase 5 complete (`docs/phases/phase-5.md`)  
> **Final Release Gate:** Forge Studio `v2.0.0` Universal AI Extension Ready

---

## Copy-Pasteable Agent Prompt

```markdown
You are implementing **Phase 6 (Final Phase)** of **Forge Studio v2** in `c:\Users\c0dec\OneDrive\Desktop\PythonCode` (`velumix/forge-studio`).

### 1. Read the Specs & Completed Phase 5 Files First
Read:
- `AGENTS.md`
- `docs/ROADMAP.md` (Phase 6)
- `docs/phases/README.md`
- `docs/AI_EXTENSION_SPEC.md` (Sections 5 & 7 — 12 QA rules, MCP Prompts, `forge.install` universal setup CLI)
- `docs/GAME_PERFORMANCE_SPEC.md` (Section 6 — mobile/PC Roblox performance budget thresholds)
- `docs/GTA_REALISM_SPEC.md` (Section 5 — 3 Roblox Unified Realistic Lighting presets)
- Existing code: `forge/ir.py`, `forge/blueprint/*`, `forge/compiler/*`, `forge/textures/*`, `forge/server.py`, `forge/window.py`.

### 2. Phase 6 Objective
Complete the autonomous AI quality gate, multi-building city-block composition, one-click GTA Roblox lighting presets, desktop v2 UI controls, and zero-friction universal installer for Cursor, VS Code, Codex, and Claude Code — proving end-to-end that AI can create complex, realistic, performant Roblox buildings at ease.

### 3. Required Deliverables
1. **Automated Architectural & Roblox Performance QA Auditor (`forge/qa/`)**
   - Implement all 12 rules from `docs/AI_EXTENSION_SPEC.md` & `docs/GAME_PERFORMANCE_SPEC.md`:
     - Structural & R15 Walkability: `QA_GROUNDING`, `QA_DOOR_CLEARANCE`, `QA_ROOM_REACHABILITY` (BFS from exterior entries across doors/stairs), `QA_STAIR_R15`, `QA_Z_FIGHTING`, `QA_ALL_SIDES_DETAIL`, `QA_LIGHTING_COVERAGE`.
     - Roblox Performance Budgets: `QA_MESH_BUDGET` (`<= 18k` tris/MeshPart, `<= 2048` studs, `<= 20 MB` `.glb`), `QA_DRAW_CALLS`, `QA_VRAM_BUDGET` (`<= 25 MB` building / `<= 64 MB` block), `QA_TRANSPARENCY_BATCH`, `QA_SHADOW_LIGHT_BUDGET` (`<= 2` building / `<= 6` block shadow-casting lights, clamped `Range`).
   - Return structured JSON with `passed`, `score`, `errors`, `warnings`, and actionable `suggested_patch` hints directly via `forge_audit_scene` and MCP Resource `forge://projects/{name}/audit.json`.
2. **City-Scale District Composer & Roblox Lighting Presets**
   - Complete multi-building parcel/block Blueprint composition sharing roads, sidewalks, decals, trim sheets, and `TintMask` PBR materials across buildings (staying inside `< 64 MB` VRAM and `< 120` draw calls for an entire 4–6 building block!).
   - Emit `LightingPreset.luau` alongside exports for `vice_city_golden`, `los_santos_day`, and `neon_rain_night` using Roblox's Unified Realistic Lighting (`LightingStyle = Realistic`, `EnvironmentDiffuseScale = 1`, `EnvironmentSpecularScale = 1`, `Atmosphere`, `ColorCorrection`, `Bloom`, `SunRays`).
3. **Desktop UI v2 Polish & MCP Prompts (`forge/window.py`, `extensions/`, `forge/server.py`)**
   - Add desktop controls/extensions for **"Compile & Export (.glb + PBR + Overlay)"**, **"Run Architectural & Perf QA"**, **"Floor Cutaway"**, **"Collision Hull Overlay"**, and **"Mood Selector"**.
   - Expose MCP Prompts (`design_landmark`, `design_enterable_interior`, `design_city_block`, `visual_critique_loop`) and Resource `forge://guide/architectural-playbook.md`.
4. **Universal AI Extension Installer & Showcase Gallery (`forge/install.py`, `examples/`)**
   - Implement `uv run python -m forge.install --client cursor|vscode|codex|claude|all` to cleanly configure MCP + rules files without clobbering unrelated user settings.
   - Ship 3 Blueprint v2 showcase files (`examples/grand_meridian_hotel.forge.json`, `examples/civic_library.forge.json`, `examples/vice_downtown_block.forge.json`).

### 4. Final End-to-End Benchmark & Release Gate
- Add tests in `tests/test_qa.py`, `tests/test_install.py`, and `tests/test_e2e_v2.py` verifying all 12 QA rules (both positive pass cases and intentionally broken failure detection), city-block compilation budgets, and installer config generation.
- Execute the full autonomous end-to-end benchmark on all 3 showcase Blueprints:
  - `forge_create_blueprint` -> `forge_audit_scene` (`0 errors`) -> `forge_compile_and_export` (`<= 18k` tris/chunk, watertight, VRAM within budget) -> `forge_render_views` (`exterior_sheet` + `interior_sheet` + `material_sheet` visually verified!).
- Run `uv run python -m pytest -q` and `uv run ruff check .` until 100% green.
- Update `README.md`, `docs/ROADMAP.md`, and `docs/phases/README.md` marking Phase 6 ✅ Done, bump version to `2.0.0` in `pyproject.toml`, commit cleanly, and push!
```
