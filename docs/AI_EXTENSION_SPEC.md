# Universal AI Extension, MCP v2, Visual Loop & QA Specification

**Status:** Engineering Specification (Pre-Implementation)  
**Target Modules:** `forge/server.py`, `forge/headless.py`, `forge/qa/*`, `forge/desktop.py`, `.cursor/rules/*`, `.vscode/*`, `AGENTS.md`  
**Target Clients:** Cursor, VS Code (GitHub Copilot), Codex CLI, Claude Code, Antigravity (any MCP-compatible agent)

---

## 1. Design Goals for Effortless AI Authoring

An AI agent using Forge Studio should be able to go from a prompt like:
> *"Build a 6-story Art Deco corner hotel with a walkable grand lobby, café, u-turn stairwell to upper floors, recessed curved windows, rooftop garden, and streetscape — ready for Roblox Studio."*

to a **visually verified, QA-passed, PBR-textured, low-draw-call `.glb` + walkable collision bundle** in **4 to 6 clean tool calls**:

```text
1. forge_catalog()                    -> Discover styles, PBR materials, presets (1 fast read)
2. forge_create_blueprint(...)        -> Build full multi-wing enterable Blueprint + live desktop preview
3. forge_render_views(..., contact)   -> Inspect 2x3 visual contact sheet + interior floor cutaway inline!
4. forge_audit_scene(...)             -> Run automated R15 walkability, z-fighting, grounding & budget QA
5. forge_patch_blueprint(...)         -> Fix any visual/QA critique surgically (repeat 3-4 if needed)
6. forge_compile_and_export(...)      -> Emit <=18k-tri PBR .glb + walkable collision overlay + optional Studio push
```

---

## 2. MCP v2 Tool Catalog & Token-Budgeted Design

Per 2025–2026 MCP best practices for Cursor, VS Code, and Codex:
- **Strict Namespacing (`forge_*`)**: Prevents collisions when users run multiple MCP servers (e.g., Roblox Studio MCP + GitHub MCP + Forge Studio MCP side by side).
- **Lean `tools/list` Payload**: Only **12 high-leverage tools** with flat, concise schemas (keeping total tool metadata `< 2,500` tokens). Full JSON Schemas and material catalogs are served on demand via **MCP Resources** (`forge://...`) and `forge_get_schema`.
- **Explicit `ToolAnnotations`**: Accurate `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint` so IDEs auto-approve safe inspection/render/audit calls without click fatigue.

| Tool Name | Annotations (`RO` / `Destr` / `Idem` / `Open`) | Purpose & Return Contract |
| --- | --- | --- |
| `forge_catalog` | `T / F / T / F` | Lists architectural styles, 24 PBR materials, furniture/component presets, palettes, and installed generators. |
| `forge_get_schema` | `T / F / T / F` | Returns focused Pydantic JSON Schema for a requested section (`root`, `wing`, `facade`, `interior`, `roof`, `site`, `patch`) — avoids dumping huge schemas upfront. |
| `forge_list_projects` | `T / F / T / F` | Lists saved projects with type (`blueprint` \| `plugin`), part/mesh counts, bounds, and last modified time. |
| `forge_get_project` | `T / F / T / F` | Returns full Blueprint JSON (or plugin settings), room adjacency map, floor elevations, and bounding box summary. |
| `forge_create_blueprint` | `F / F / F / F` | Validates & saves a new Blueprint v2 project, compiles IR preview, pushes live IPC update to desktop UI, returns bounds + primitive/room counts. |
| `forge_patch_blueprint` | `F / F / F / F` | Applies RFC 6902 JSON Patch or semantic operations (`add_wing`, `update_facade`, `add_connection`, `swap_material`, `set_roof`) with automatic undo history & live IPC reload. |
| `forge_update_project` | `F / F / T / F` | Updates settings on legacy/bespoke plugin projects (`apartment`, `azura`, custom plugins) + live IPC reload. |
| `forge_delete_project` | `F / T / T / F` | Permanently deletes a saved project from local SQLite (explicitly marked `destructiveHint=true`). |
| `forge_author_plugin` | `F / F / T / F` | Writes, AST-validates, sandbox-tests, and hot-reloads a bespoke `forge.arch` Python plugin in `plugins/` (no restart needed!). |
| `forge_render_views` | `T / F / T / F` | **Headless ModernGL offscreen render** returning native MCP **`ImageContent` PNG** (single view or 2×2 / 2×3 labeled contact sheet) + saved file path. Supports `hero`, `front`, `back`, `left`, `right`, `top`, `street`, `sunset`, `night`, custom `(yaw, pitch, zoom)`, `cut_y` interior floor cutaway, and `show_collisions=True`. |
| `forge_audit_scene` | `T / F / T / F` | Runs the complete architectural, R15 walkability, z-fighting, grounding, and Roblox budget QA suite; returns pass/fail score + structured fix hints. |
| `forge_compile_and_export` | `F / F / T / F` | Compiles `manifold3d` meshes (`<= 18k` tris/MeshPart), bakes PBR textures + signage atlases, builds invisible walkable collision overlay, and writes `.glb` + `_Overlay.luau` + `manifest.json` (plus optional `.rbxm` via Lune). |
| `forge_send_to_studio` | `F / F / F / T` | *(Opt-in, `openWorldHint=true`)* Lists/verifies open Roblox Studio Edit sessions or uploads `.glb` via Open Cloud (`FORGE_ROBLOX_API_KEY`) and inserts the aligned model + overlay safely. |

### MCP Resources & Prompts
- **Resources**:
  - `forge://schema/blueprint.json` — Complete Blueprint DSL v2.0 JSON Schema
  - `forge://catalog/materials.json` — Full PBR material table + physical parameters
  - `forge://guide/architectural-playbook.md` — Concise 1-page AI building recipe & R15 dimension cheat sheet
  - `forge://projects/{name}/blueprint.json` — Live Blueprint source
  - `forge://projects/{name}/audit.json` — Latest QA audit report
- **Prompts** (Slash-commandable in Cursor / VS Code / Claude):
  - `design_landmark` — Guided workflow for complex multi-wing landmark buildings
  - `design_enterable_interior` — Guided floorplan, room connectivity & stair workflow
  - `design_city_block` — Multi-building parcel, road & landscaping district planner
  - `visual_critique_loop` — Renders all 4 cardinal sides + interior cutaway, audits, and patches defects

---

## 3. Headless Offscreen Visual Loop (`forge/headless.py`)

Why this is the single highest-ROI Phase 1 feature:
- Runs `moderngl.create_context(standalone=True, require=330)` inside the MCP server process (or dedicated render worker) — **zero Qt window pops up**, works even when Forge Studio desktop is closed!
- Reuses `forge/renderer.py` directly so headless renders match the desktop viewport pixel-for-pixel.
- **Standard Contact Sheets** (1 tool call = complete 360° + interior inspection!):
  - **`exterior_sheet` (2×3 grid, `1260×840`, `< 280 KB` optimized PNG)**:
    1. `HERO (DAY)` | 2. `HERO (SUNSET)` | 3. `STREET LEVEL`
    4. `FRONT (+Z)` | 5. `BACK (-Z)` | 6. `LEFT/RIGHT OR TOP`
  - **`interior_sheet` (per-story horizontal cutaways at `floor_y + 6.5` studs)**:
    - Top-down isometric cutaway of each enterable floor with crisp room labels, doorway flow arrows, and optional translucent green collision overlay!
  - **`material_sheet`**: Close-up oblique macro showing baked PBR brick/stucco/brass normal relief and marquee signage.
- **FastMCP Return Pattern**:
  ```python
  from mcp.server.fastmcp import Image as McpImage
  # Returns [TextContent(json_metadata), ImageContent(png_bytes)]
  ```
  Wait: always return a compact JSON text summary alongside the `ImageContent` (bounds, active camera list, saved file path, floor elevations) so both multimodal and text-only clients get complete context!

---

## 4. Live Desktop Synchronization Protocol (`forge/desktop.py` IPC)

Currently `forge/window.py` polls SQLite every 3 seconds and does not detect in-place updates to the *currently open* project or newly authored plugins.

**v2 Local IPC Upgrade**:
- Reuse `forge/desktop.py`'s existing user-scoped `QLocalServer` pipe (`forge-studio-<sha256>`).
- Upgrade from empty-packet wake-up to newline-delimited JSON commands (still 100% local user-only socket `QLocalServer.UserAccessOption`):
  - `{"cmd": "ping"}` -> wake / focus window (legacy behavior preserved!)
  - `{"cmd": "project_updated", "name": "Grand Meridian Hotel", "focus": true}` -> Desktop immediately reloads the project from SQLite and redraws the viewport in **`< 50 ms`**!
  - `{"cmd": "plugins_reloaded", "plugin": "custom_museum"}` -> Desktop hot-reloads the Python generator module and refreshes the sidebar without restarting!
  - `{"cmd": "set_view", "cut_y": 14.5, "evening": true, "show_collisions": false}` -> Lets the user watch the exact floor cutaway or lighting mode the AI is currently inspecting!
- If the desktop app isn't running, the MCP server's IPC notify silently no-ops (timeout `50 ms`) and continues headless seamlessly.

---

## 5. Automated Architectural & Roblox QA Auditor (`forge/qa/`)

Every building passes a deterministic, fast (`< 200 ms`) audit via `forge_audit_scene`:

| Audit Rule ID | Severity | Verification Logic | Actionable Fix Hint Returned to AI |
| --- | --- | --- | --- |
| `QA_GROUNDING` | `ERROR` | No building wing, pier, column, or exterior furniture floats `> 0.05` studs above its supporting slab/ground (unless tagged `cantilever`/`balcony`/`hanging`). | Reports exact node ID & delta Y (`"Drop wing 'east_annex' by -1.2 studs"`). |
| `QA_DOOR_CLEARANCE` | `ERROR` | Every enterable doorway has clear opening `>= 4.0 W × 7.0 H` studs AND zero furniture/columns within a `3.5`-stud swing clearance zone in front/behind. | Reports blocking element ID & room name. |
| `QA_ROOM_REACHABILITY` | `ERROR` | BFS graph traversal from exterior `entry` doors across all room `connections` and `vertical_cores` verifies **100% of enterable rooms are reachable**. | Lists unreachable room IDs and nearest adjacent room to connect. |
| `QA_STAIR_R15` | `ERROR` | Verifies every staircase has `step_rise <= 1.2`, `step_run >= 1.1`, `width >= 4.0`, `headroom >= 6.0`, and matching slab cutout on the upper floor. | Suggests increasing stairwell length or switching `straight_stair` -> `u_turn_stair`. |
| `QA_Z_FIGHTING` | `WARNING` | Spatial hash detects coplanar overlapping faces of *different* materials separated by `< 0.015` studs (within same material CSG merges them cleanly). | Reports overlapping part pair & axis offset needed. |
| `QA_MESH_BUDGET` | `ERROR` | Verifies estimated/compiled triangles per `MeshPart` `<= 18,000`, extents `<= 2,048` studs, and total `.glb` size `<= 20 MB`. | Suggests splitting chunk or enabling non-enterable upper floors. |
| `QA_ALL_SIDES_DETAIL` | `WARNING` | Flags blank featureless rear (`-Z`) or side facades on standalone buildings (ensuring back walls aren't ignored!). | Suggests adding rear windows, service door, or pilasters. |
| `QA_LIGHTING_COVERAGE` | `WARNING` | Checks that enterable rooms have at least 1 interior light source or daylight window so interiors aren't pitch black at night. | Suggests `"ceiling_lights": "auto_grid"`. |
| `QA_DRAW_CALLS` | `WARNING` | Verifies estimated unique unbatched draw calls (`<= 45` hero building / `<= 120` city block) and flags repeated elements (`>= 3×`) not routed to GPU instancing. | Suggests enabling kit instancing or master trim sheet sharing. |
| `QA_VRAM_BUDGET` | `ERROR` | Estimates total PBR texture VRAM (`<= 25 MB` building / `<= 64 MB` block, hard cap `96 MB`) and flags duplicate tint-only texture sets. | Suggests `SurfaceAppearance.AlphaMode = TintMask` or `1024px` cap. |
| `QA_TRANSPARENCY_BATCH` | `WARNING` | Flags semi-transparent (`Transparency > 0`) glazing on non-enterable upper floors that breaks Roblox opaque batching & spikes mobile overdraw. | Suggests switching upper floors to opaque reflective `window_atlas`. |
| `QA_SHADOW_LIGHT_BUDGET` | `ERROR` | Verifies `<= 2` (building) / `<= 6` (block) overlapping shadow-casting lights (`Shadows=true`), clamped `Range <= 32`, and `CastShadow=false` on small trim/enclosed decor. | Lists excess shadow-casting lights to set `Shadows = false`. |

---

## 6. Security & Sandboxing for Hybrid Python Plugins (`forge_author_plugin`)

Because `forge_author_plugin` lets an AI write bespoke `forge.arch` Python plugins when Blueprint DSL isn't enough, we enforce strict **defense-in-depth**:
1. **AST Import Allowlist**: Only permits safe mathematical & Forge SDK imports (`math`, `random`, `colorsys`, `dataclasses`, `typing`, `itertools`, `forge.core`, `forge.ir`, `forge.arch.*`). Blocks `os`, `sys`, `subprocess`, `socket`, `pathlib`, `open`, `eval`, `exec`, `__import__`, `ctypes`, `importlib`.
2. **Subprocess Dry-Run with Timeout & Resource Cap**: New/edited plugin code is first executed in an isolated worker subprocess with a **5-second wall-clock timeout** and strict primitive/triangle cap before being written into `plugins/` and hot-reloaded.
3. **Explicit User Trust Boundary**: Plugins live visibly in `plugins/` (Git-tracked/reviewable), and `forge_author_plugin` can be disabled completely via `FORGE_ALLOW_PLUGIN_AUTHORING=0` for strict Blueprint-only environments.

---

## 7. Universal Editor Setup & Installer (`forge-mcp-install`)

To make Forge Studio genuinely plug-and-play across **Cursor**, **VS Code**, **Codex CLI**, and **Claude Code**:
- Provide `uv run python -m forge.install --client cursor|vscode|codex|claude|all` which safely writes/merges only the `"forge"` entry into the target client's MCP config (using absolute `.venv/Scripts/python.exe` path and workspace `cwd`) and copies/links the corresponding rules file:
  - **Cursor**: `.cursor/mcp.json` + `.cursor/rules/forge-studio.mdc`
  - **VS Code / Copilot**: `.vscode/mcp.json` + `.github/copilot-instructions.md`
  - **Codex CLI**: `~/.codex/config.toml` (`[mcp_servers.forge]`) + `AGENTS.md`
  - **Claude Code / Desktop**: `.mcp.json` + `AGENTS.md`
- Ship a **4-Step AI Prompt Contract** inside every rules file so any model immediately knows:
  1. Prefer **`forge_create_blueprint` + `forge_patch_blueprint`** for 95% of buildings (reserve `forge_author_plugin` for exotic parametric landmarks).
  2. Always call **`forge_render_views(mode="exterior_sheet")`** AND **`interior_sheet`** (when enterable) to inspect all 4 sides + floorplans with your own eyes.
  3. Always pass **`forge_audit_scene`** with `0 errors` before compiling.
  4. Always finish with **`forge_compile_and_export`** so the user gets optimized `< 18k`-tri PBR `.glb` meshes + walkable collision overlay (never raw multi-thousand-part dumps unless requested).
