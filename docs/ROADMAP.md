# Forge Studio v2 — Plan of Action & Implementation Roadmap

This roadmap breaks the transformation of **Forge Studio** into **6 clean, testable phases**. Each phase delivers immediate working value, maintains 100% passing CI (`pytest` + `ruff`), and keeps backward compatibility with existing showcase projects (`Hotel Azura`, `Ocean Drive`, `Cedar Heights`, `Harbor District`, `Willow Park`).

### Linked Engineering Specifications
- [docs/RESEARCH.md](RESEARCH.md) — Baseline `v0.1.0` audit & verified technical constraints
- [docs/GAME_PERFORMANCE_SPEC.md](GAME_PERFORMANCE_SPEC.md) — AAA & Roblox performance engineering (hybrid shell + GPU instancing, trim sheets, `AlphaMode.TintMask`, `SLIM` HLOD, occlusion culling, overdraw & Future lighting budgets)
- [docs/GTA_REALISM_SPEC.md](GTA_REALISM_SPEC.md) — GTA V / VI architectural realism standard (tripartite depth reveals, 5-layer PBR weathering & wet puddles, urban decals, rooftop greebles, curb-clustered street dressing & Roblox Unified Realistic Lighting presets)
- [docs/BUILDING_PHILOSOPHY.md](BUILDING_PHILOSOPHY.md) — Architectural & game level-design philosophy (Vitruvian triad, Christopher Alexander's Pattern Language, Compression & Release, 3rd-person Roblox scale, Kevin Lynch urban legibility & expressive "break-the-mold" architecture)
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — System overview & repository layout
- [docs/BLUEPRINT_DSL_SPEC.md](BLUEPRINT_DSL_SPEC.md) — Blueprint DSL v2.0 schema, topology-first floorplan solver, facade grammar & `forge.arch` SDK
- [docs/MESH_COMPILER_SPEC.md](MESH_COMPILER_SPEC.md) — `manifold3d` CSG, `<= 18k`-tri chunking, dual UVs/tangents, 2D wall collision decomposition & `.glb`/Open Cloud export
- [docs/TEXTURE_ENGINE_SPEC.md](TEXTURE_ENGINE_SPEC.md) — Hybrid ModernGL GPU + CPU procedural PBR synthesizer (24 architectural materials), signage atlases & viewport PBR upgrade
- [docs/AI_EXTENSION_SPEC.md](AI_EXTENSION_SPEC.md) — MCP v2 tool catalog with `ToolAnnotations`, headless visual contact sheets (`ImageContent`), live IPC sync, AST sandbox & R15 QA rules
- [docs/phases/README.md](phases/README.md) — Chained, copy-pasteable implementation prompts for Phases 1–6 ([phase-1.md](phases/phase-1.md) through [phase-6.md](phases/phase-6.md))

---

## Phase 0 — Repository Foundation, Deep Specs & Universal AI Packaging ✅
**Goal:** Establish version control, airtight pre-implementation engineering specifications, and universal editor integration files so any AI agent working in or with this repo immediately understands the architecture and guardrails.

- [x] Audit `v0.1.0` codebase and benchmark current part counts / rendering / StudioMCP flow.
- [x] Complete technical research on Roblox MeshPart limits, `SurfaceAppearance` PBR maps, `manifold3d`/`trimesh`/`xatlas` compilation, headless ModernGL, and multimodal MCP (`docs/RESEARCH.md`).
- [x] Finalize target system architecture (`docs/ARCHITECTURE.md`) and deep subsystem specs (`BLUEPRINT_DSL_SPEC.md`, `MESH_COMPILER_SPEC.md`, `TEXTURE_ENGINE_SPEC.md`, `AI_EXTENSION_SPEC.md`).
- [x] Initialize Git repository (`main`), tighten `.gitignore`, and push private GitHub repo `velumix/forge-studio`.
- [x] Add universal AI instruction files: `AGENTS.md`, `.cursor/rules/forge-studio.mdc`, `.github/copilot-instructions.md`, and `.vscode/mcp.json.example`.
- **Exit Gate:** Repo pushed to GitHub; all specifications cross-linked; baseline `pytest` & `ruff` pass cleanly.

---

## Phase 1 — Visual Closed-Loop MCP, Cinematic Moods, Cutaways & Live Desktop Sync
**Goal:** Give AI agents (Cursor, VS Code, Codex, Antigravity) **high-fidelity visual eyes**, **interior section-cut inspection**, **early Roblox performance telemetry**, and **`< 50 ms` live desktop viewport sync** — establishing the closed-loop foundation every later phase builds and verifies against.

- [x] **Shader & Viewport Upgrades (`forge/glsl/object.frag`, `forge/glsl/finish.frag`, `forge/renderer.py`, `forge/viewport.py`)**:
  - Add `uniform float cut_y;` horizontal section-cutaway plane (disabled when `<= 0.0`; discards fragments with `world.y > cut_y` and highlights cut edges cleanly) so both AI and desktop users can inspect interior floorplans.
  - Extend lighting moods beyond the binary `evening` toggle to support GTA-inspired moods (`los_santos_day`, `vice_city_golden`, `neon_rain_night`) while keeping `evening=True/False` 100% backward-compatible.
  - Decouple hardcoded plugin camera/site lookup tables out of `forge/viewport.py` into clean scene metadata (preserving identical default framing for `apartment`, `azura`, `city`, `drive`, and `park`).
- [x] **Headless Offscreen Multi-View Renderer (`forge/headless.py`)**:
  - Add `Pillow` to `pyproject.toml` (`uv lock` / `uv sync`) and render completely offscreen via `moderngl.create_context(standalone=True, require=330)` reusing `forge.renderer.Renderer` (zero Qt window dependency).
  - Support individual views (`hero`, `front`, `back`, `left`, `right`, `top`, `street`, custom `yaw/pitch/zoom`), GTA mood selection, `cut_y` elevation slices, and labeled **2×3 `exterior_sheet`** & **per-story `interior_sheet`** PNG contact sheets (`< 300 KB` optimized PNGs saved under `artifacts/renders/`).
- [x] **MCP v2 Foundation + Performance Telemetry (`forge/server.py`)**:
  - Keep the 4 legacy tools (`generators`, `list_projects`, `create_project`, `export_luau`) intact so all baseline tests stay green.
  - Add namespaced v2 tools with strict MCP **`ToolAnnotations`** (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) per [AI_EXTENSION_SPEC.md](AI_EXTENSION_SPEC.md):
    - `forge_catalog` (generators, palettes, controls, mood presets)
    - `forge_list_projects` & `forge_get_project` (bounds, material counts, and early Roblox performance telemetry: part budget, transparent glass count, light count, instancing/batching warnings per [GAME_PERFORMANCE_SPEC.md](GAME_PERFORMANCE_SPEC.md))
    - `forge_update_project` (edit existing project + push live IPC reload)
    - `forge_delete_project` (`destructiveHint=True`)
    - `forge_render_views` (headless offscreen render returning compact JSON metadata + native MCP **`ImageContent`** PNG inline)
  - Expose lean MCP Resources (`forge://guide/workflow`, `forge://projects/{name}/stats`) so `tools/list` stays token-compact.
- [x] **Live Desktop IPC & Cutaway Control (`forge/desktop.py` + `forge/window.py`)**:
  - Upgrade single-instance `QLocalServer` in `forge/desktop.py` to accept newline-delimited JSON commands (`ping`, `project_updated`, `set_view` with `cut_y`/`mood`/`evening`) while preserving empty-connection wake-up.
  - Add non-blocking `notify_desktop(payload)` helper called from `forge/server.py` (graceful no-op when desktop is closed) so MCP edits reload in the open desktop viewport in **`< 50 ms`**.
  - Add a clean viewport **Cutaway (`cut_y`)** control and mood toggle in `forge/window.py` so users can inspect the same slices & moods interactively.
- **Exit Gate:**
  - `tests/test_headless.py`, `tests/test_ipc.py`, and expanded `tests/test_core.py` verify valid PNG renders, measurable pixel deltas for `cut_y` & lighting moods, MCP `ImageContent` + `ToolAnnotations`, and live `QLocalServer` JSON-line IPC.
  - Visual proof inspection of `exterior_sheet` (verifying `FRONT`, `BACK`, `LEFT`, `RIGHT`, `STREET`, and `vice_city_golden`) + `cut_y` cutaway on `Hotel Azura` and `Cedar Heights`.
  - `uv run python -m pytest -q` (all 58+ baseline + new Phase 1 tests pass) and `uv run ruff check .` clean.

---

## Phase 2 — Semantic Scene IR & `forge.arch` Parametric SDK
**Goal:** Give Forge Studio a real architectural vocabulary so complex buildings (multi-wing, curved, stepped, enterable interiors, city blocks) take **tens of lines instead of 1,000+ lines of manual box math**.

- [x] **Semantic Scene Graph (`forge/ir.py`)**:
  - Implement hierarchical `SceneGraph` (`Site -> Building -> Wing -> Story -> Room / Opening / Trim / Prop / Light / Signage / Collision`).
  - Add full Roblox primitive support: `Block`, `Wedge`, `CornerWedge`, `Cylinder`, `Ball`, `Truss`, `Beam`, `SurfaceGui`, `PointLight`/`SpotLight`/`SurfaceLight`, plus `ExtrudedPolygon` & `SweptProfile`.
  - Keep a clean `LegacySceneAdapter` so existing `plugins/*.py` work untouched.
- [x] **`forge.arch` SDK (`forge/arch/`)**:
  - `footprint.py`: Rect, L/U/H/courtyard wings, chamfered/curved corners, setbacks, 2D polygon offsets.
  - `walls.py`: Hollow exterior & interior walls with **real registered openings** (windows, doors, arches, storefronts, balconies, curtain walls, pilasters, cornices).
  - `roofs.py`: Parapet, gable, hip, mansard, stepped Art Deco crown, dome, skylight, rooftop mechanical penthouses.
  - `interior.py`: Floorplan room layout, framed doorways (with optional hinged door leaf specs), R15-compliant staircases (straight, L-turn, U-turn, grand split, spiral), elevator shafts, railings, and starter modular furniture kits.
  - `site.py`: Multi-building city block grid, roads, crosswalks, curbs, plazas, terrain pads, trees/palms, lamps, benches, and signage frames.
- [x] **Viewport Upgrade**: Support `Wedge`/`CornerWedge`/custom triangle meshes, arbitrary light lists (not hardcoded names), and interactive UI toggles for **Floor Cutaway Slider** and **Collision Overlay**.
- **Exit Gate:** Build a showcase **enterable 4-story corner building** with lobby, stairs, upper rooms, balconies, and roof crown in `<120 lines` of `forge.arch` code — verified visually from all 4 sides + interior cutaway renders.

---

## Phase 3 — Declarative Architectural Blueprint DSL & Hybrid Plugin Authoring
**Goal:** Make creating and iterating on complex buildings effortless for any LLM via structured JSON/YAML specs — while retaining full Python SDK power for bespoke landmarks.

- [ ] **Blueprint Schema & Compiler (`forge/blueprint/`)**:
  - Define versioned Pydantic v2 schema (`schema_version: "2.0"`) covering `site`, `palette`, `materials`, `buildings`, `wings`, `stories`, `facades`, `roofs`, `interiors` (`rooms`, `doors`, `stairs`, `furniture`), `lighting`, and `signage`.
  - Compile Blueprint JSON deterministically through `forge.arch` into `SceneGraph`.
  - Store Blueprint projects natively in SQLite (`data/projects.db`, backward-compatible schema migration) and as portable `.forge.json` files.
- [ ] **Surgical AI Editing (`patch_blueprint`)**:
  - Support RFC 6902 JSON Patch + high-level semantic edits (`add_wing`, `update_facade`, `add_room`, `swap_material`, `set_stories`, `adjust_palette`) with undo/redo snapshots.
- [ ] **Hybrid Bespoke Plugin Authoring (`author_plugin` + Hot Reload)**:
  - Allow AI to write/update custom `forge.arch` Python plugins with AST safety validation, isolated test execution, and live hot-reload in both the MCP server and desktop app (no restart required!).
- [ ] **Style Preset Library**: Curated architectural style grammars (`art_deco`, `modern_glass`, `beaux_arts`, `brutalist`, `brownstone`, `industrial_loft`, `japanese_commercial`, `civic_classical`) that set cohesive proportions, moldings, roof crowns, and window rhythms automatically.
- **Exit Gate:** An AI agent in Cursor/VS Code/Codex creates a complex multi-wing enterable building purely via `create_blueprint` + 2 `patch_blueprint` refinements in under 60 seconds, with live desktop preview updates.

---

## Phase 4 — Production Mesh Compiler & Walkable Collision Engine
**Goal:** Eliminate the "one billion parts" problem — compile complex buildings into sleek, game-ready, low-draw-call Roblox `MeshPart` hierarchies with butter-smooth walkable collisions.

- [ ] **Add Compiler Dependencies to `pyproject.toml`**: `manifold3d`, `trimesh`, `xatlas`, `pygltflib`, `Pillow`, `pydantic`.
- [ ] **Watertight CSG & Hidden-Face Culling (`forge/compiler/csg.py`)**:
  - Convert semantic structural groups into `manifold3d` solids, subtract all `BooleanCutout` volumes (doors/windows/stairwells), and boolean-union touching co-material parts so all hidden interior overlaps disappear.
- [ ] **Semantic `<= 18,000`-Tri Auto-Chunker (`forge/compiler/chunker.py`)**:
  - Partition compiled geometry cleanly by semantic role (`Exterior_Shell`, `Trim`, `Glass`, `Floor01_Interior`, `Roof`, `Site`) and auto-split any chunk exceeding `18,000` triangles or `2,048` stud bounds.
  - Compute crisp dihedral-angle split normals (`38°` hard-surface architectural crease).
- [ ] **Dual UV Engine (`forge/compiler/uv.py`)**:
  - World-space stud-calibrated box/triplanar UVs for tiling architectural materials (perfect brick/plaster alignment across corners).
  - `xatlas` UV unwrapping + gutter-padded atlas packing for bespoke hero meshes, curved crowns, and signage.
- [ ] **Hybrid Walkable Collision Generator (`forge/compiler/collision.py`)**:
  - Emit minimal invisible primitive `Part`/`Wedge` colliders for floors, walls-around-openings, ramps, and stairs; set visual `MeshPart`s to `CanCollide = false` (`CollisionFidelity = Box`).
- [ ] **Production Exporters (`forge/compiler/export.py`)**:
  - **`.glb` Exporter** (binary glTF 2.0 with clean node hierarchy, UVs, normals, and embedded PBR textures — ready for Roblox Studio 3D Importer).
  - **Hybrid `.luau` / `.rbxm` Manifest** for placing invisible collision hulls, interactive doors (`HingeConstraint` + `ProximityPrompt`), `PointLight`/`SpotLight`/`SurfaceLight`, `SurfaceGui`, `TrussPart`, `Beam`, and `Seat`s in exact alignment with the imported mesh!
- **Exit Gate:** Compile a 6,000-primitive enterable landmark down to **<= 30 `MeshPart`s** (every chunk strictly `< 18,000` tris, watertight, zero hidden internal faces), verify walkable R15 collision hulls, and import cleanly into Roblox Studio via `.glb`.

---

## Phase 5 — In-App Procedural PBR Texture Engine & Roblox SurfaceAppearance
**Goal:** Generate real, studio-quality PBR textures and crisp signage directly inside Forge Studio — matching desktop preview to Roblox `SurfaceAppearance` 1:1.

- [ ] **Procedural PBR Material Synthesizer (`forge/textures/materials.py`)**:
  - Build deterministic NumPy/Pillow heightfield-to-PBR generators producing aligned `1024×1024` / `2048×2048` **`ColorMap`**, **`NormalMap`**, **`RoughnessMap`**, **`MetalnessMap`**, and **`EmissiveMap`** PNGs.
  - Ship 20+ architectural materials (bricks, fluted stucco, cast concrete, limestone, travertine, standing-seam metal, patina copper, brushed brass/steel, hardwood, terrazzo, subway tile, asphalt, mullion glass).
  - Disk cache keyed by `(material_id, params_hash, resolution)` so repeated builds compile in milliseconds.
- [ ] **Dynamic Signage & Decal Atlas Baker (`forge/textures/signage.py`)**:
  - Render crisp building names, neon marquees, storefront signage, and street signs onto UV-mapped Color + Emissive atlases (replacing hundreds of tiny letter cylinders).
- [ ] **Viewport PBR Shader Upgrade (`forge/renderer.py` + `forge/glsl/object.frag`)**:
  - Bind generated Albedo, Normal, Roughness, Metalness, and Emissive textures directly in ModernGL so desktop preview and headless MCP screenshots accurately preview the final textured meshes!
- [ ] **Roblox Delivery Pipeline (`forge/studio.py`)**:
  - Embed all generated PBR textures inside `.glb` exports (automatic `SurfaceAppearance` creation on Roblox 3D Import).
  - Add optional **Roblox Open Cloud Assets API** uploader (`FORGE_ROBLOX_API_KEY`) to upload `.glb` models asynchronously, retrieve `rbxassetid://`, and spawn + align the full mesh + collision + interactive assembly inside an open Studio place via StudioMCP!
- **Exit Gate:** Exported `.glb` imports into Roblox Studio with crisp `SurfaceAppearance` PBR materials (brick relief, brushed brass reflections, glowing neon marquee) matching the Forge Studio viewport.

---

## Phase 6 — Automated Architectural QA, City-Scale Composition & Polish
**Goal:** Ensure AI can deliver complex buildings and entire city districts reliably on the first try with zero geometry bugs.

- [ ] **Automated Architectural QA Auditor (`forge/qa/`)**:
  - **Walkability Check**: Verify every enterable door (`>= 4×7` studs), hallway (`>= 4×8` studs), and staircase (`step_rise <= 1.2`, `step_run >= 1.2`, `headroom >= 6.0` studs) against Roblox R15 avatar bounds.
  - **Geometry Hygiene**: Detect floating ungrounded structures, coplanar z-fighting overlaps, inter-room furniture/wall clipping, unenclosed exterior shells, and triangle/part budget overruns.
  - Return structured, patch-ready diagnostics directly to the AI via `audit_scene`.
- [ ] **City-Scale & Campus Composition**:
  - Multi-building parcel layouts, shared road/sidewalk networks, automatic building-to-street alignment, and instanced foliage/props with LOD/distance budgets.
- [ ] **Desktop UX & Extension Polish**:
  - Add **"Compile & Export (.glb + PBR)"**, **"Preview Collision Hulls"**, **"Floor Cutaway"**, and **"AI Activity Feed"** controls directly in Forge Studio's UI.
  - Ship a one-command MCP installer CLI (`uv run forge-mcp-install --client cursor|vscode|codex`) and showcase Blueprint gallery (`Grand Civic Library`, `Hotel Azura Enterable v2`, `Downtown Mixed-Use Block`).
- **Exit Gate:** End-to-end automated benchmark: an AI client builds a multi-wing enterable landmark + streetscape via MCP, passes `audit_scene` with `0 errors`, compiles to `< 30` PBR-textured `MeshPart`s + walkable collision hulls, and renders clean day/sunset/cutaway proof sheets.

---

## Recommended Next Action After Repo Creation
Start immediately on **Phase 1 (Visual Closed-Loop MCP + Live Desktop Sync)** — it is low-risk, touches a small surface area (`forge/headless.py`, `forge/server.py`, `forge/desktop.py`, `forge/window.py`), and immediately gives Cursor/VS Code/Codex **real visual feedback** so every subsequent phase (SDK, Blueprints, Mesh Compiler, PBR Textures) can be visually tested by AI as we build it!
