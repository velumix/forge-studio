# Phase 1 Prompt — Visual Closed-Loop MCP, Cinematic Moods, Cutaways & Live Desktop Sync

> **Status:** Pending  
> **Prerequisites:** Phase 0 complete (`velumix/forge-studio` initialized with `docs/` specs)  
> **Next Phase:** [docs/phases/phase-2.md](phase-2.md)

---

## Copy-Pasteable Agent Prompt

```markdown
You are implementing **Phase 1** of **Forge Studio v2** in `c:\Users\c0dec\OneDrive\Desktop\PythonCode` (`velumix/forge-studio`).

### 1. Read the Specs & Existing Files First
Read:
- `AGENTS.md`
- `docs/ROADMAP.md` (Phase 1)
- `docs/phases/README.md`
- `docs/AI_EXTENSION_SPEC.md` (Sections 2, 3, and 4)
- `docs/GAME_PERFORMANCE_SPEC.md` (Section 6 — telemetry targets)
- `docs/GTA_REALISM_SPEC.md` (Section 5 — lighting moods)
- Existing code: `forge/core.py`, `forge/renderer.py`, `forge/viewport.py`, `forge/glsl/object.frag`, `forge/glsl/finish.frag`, `forge/desktop.py`, `forge/window.py`, `forge/server.py`, and `tests/test_core.py`.

### 2. Phase 1 Objective
Give AI clients (Cursor, VS Code, Codex, Antigravity) **headless multi-angle + interior cutaway visual eyes**, **GTA-inspired lighting moods**, **early Roblox performance telemetry**, and **`< 50 ms` live desktop viewport sync** — while keeping all 58 existing tests and all 5 bundled plugins 100% green and backward-compatible.

### 3. Required Deliverables
1. **Cutaway Plane, GTA Moods & Metadata Decoupling (`forge/glsl/object.frag`, `forge/glsl/finish.frag`, `forge/renderer.py`, `forge/viewport.py`)**
   - Add `uniform float cut_y;` (disabled when `<= 0.0`; discards fragments where `world.y > cut_y` when enabled, with clean cut-edge shading) for horizontal interior floorplan inspection.
   - Extend lighting moods to support `los_santos_day`, `vice_city_golden`, and `neon_rain_night` while keeping the existing `evening: bool` property fully backward-compatible.
   - Move hardcoded plugin camera/site lookup tables out of `forge/viewport.py` into clean default scene metadata while preserving identical default framing for `apartment`, `azura`, `city`, `drive`, and `park`.
2. **Headless Offscreen Multi-View Renderer (`forge/headless.py`)**
   - Add `Pillow` to `pyproject.toml` (`uv lock` / `uv sync`).
   - Render completely offscreen via `moderngl.create_context(standalone=True, require=330)` reusing `forge.renderer.Renderer` (zero Qt window needed).
   - Support views (`hero`, `front`, `back`, `left`, `right`, `top`, `street`, custom `yaw`/`pitch`/`zoom`), `mood` (`los_santos_day` | `vice_city_golden` | `neon_rain_night`), `cut_y` cutaway slicing, and labeled **2×3 `exterior_sheet`** & **per-story `interior_sheet`** PNG contact sheets (`< 300 KB` optimized PNG saved under `artifacts/renders/`).
3. **MCP v2 Foundation & Roblox Performance Telemetry (`forge/server.py`)**
   - Keep legacy tools (`generators`, `list_projects`, `create_project`, `export_luau`) untouched and passing `tests/test_core.py`.
   - Add namespaced v2 tools with explicit MCP **`ToolAnnotations`** (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`):
     - `forge_catalog`: generators, palettes, controls, and mood presets (`readOnlyHint=True`).
     - `forge_list_projects` & `forge_get_project`: bounds, material counts, and early Roblox perf telemetry (part count vs 10k cap, semi-transparent glass count, light count, instancing/batching warnings) (`readOnlyHint=True`).
     - `forge_update_project`: update an existing project's settings + push live IPC reload.
     - `forge_delete_project`: delete a saved project (`destructiveHint=True`).
     - `forge_render_views`: headless render returning compact JSON metadata + native MCP **`ImageContent`** PNG inline (`readOnlyHint=True`).
   - Expose lean MCP Resources (`forge://guide/workflow`, `forge://projects/{name}/stats`) so `tools/list` stays token-compact.
4. **Live Desktop IPC & Cutaway UI (`forge/desktop.py`, `forge/window.py`)**
   - Upgrade `Session`'s user-scoped `QLocalServer` pipe to accept newline-delimited JSON commands (`{"cmd": "ping"}`, `{"cmd": "project_updated", "name": "...", "focus": true}`, `{"cmd": "set_view", "cut_y": ..., "mood": "...", "evening": ...}`) while preserving empty-connection wake-up.
   - Add non-blocking `notify_desktop(payload)` called by `forge/server.py` after writes (silent no-op if desktop is closed; `< 50 ms` live reload when open).
   - Add a clean viewport **Cutaway (`cut_y`)** control and mood toggle in `forge/window.py`.

### 4. Verification & Exit Gate
- Add tests in `tests/test_headless.py`, `tests/test_ipc.py`, and expand `tests/test_core.py` covering headless single-view/sheet/cutaway/mood renders, MCP `ImageContent` + `ToolAnnotations`, and `QLocalServer` JSON-line IPC.
- Run `uv run python -m pytest -q` and `uv run ruff check .` until 100% clean.
- Visually inspect a generated `exterior_sheet` PNG (verifying all 4 sides including `BACK`, street level, and `vice_city_golden`) and a `cut_y` cutaway PNG of `Hotel Azura` and `Cedar Heights`.
- Mark Phase 1 complete in `docs/ROADMAP.md` and `docs/phases/README.md`, commit cleanly, and stop.

### 5. Handoff to Next Phase
Once Phase 1 is verified and committed, proceed next to **`docs/phases/phase-2.md`** (already created in `docs/phases/`) to build the Semantic Scene IR and `forge.arch` Parametric SDK.
```
