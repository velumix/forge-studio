# Forge Studio — Technical Research & Baseline Audit

**Date:** December 2026  
**Baseline Version:** `forge-studio` `v0.1.0`  
**Goal:** Evolve Forge Studio into a universal AI extension (MCP + Rules + Hybrid Blueprint DSL & Python SDK) capable of designing, visually verifying, auditing, mesh-compiling, PBR-texturing, and exporting complex enterable buildings and city blocks to Roblox Studio with ease.

---

## 1. Baseline Codebase Audit (`v0.1.0`)

### What Already Works Well
| Subsystem | Files | Current Strengths |
| --- | --- | --- |
| **Desktop App Shell** | `forge/window.py`, `forge/panels.py`, `forge/theme.py`, `forge/desktop.py` | Fast PySide6 UI with inspector controls, Parts table, Luau viewer, undo/redo, single-instance `QLocalServer`, and system tray support. |
| **Real-Time Viewport** | `forge/viewport.py`, `forge/renderer.py`, `forge/geometry.py`, `forge/glsl/*` | GPU-instanced ModernGL 3.3 renderer with 3072px shadow map, procedural surface grain, planar coastal reflections, day/sunset lighting, and street-level camera framing. |
| **Project Storage** | `forge/core.py` (`data/projects.db`) | Lightweight SQLite persistence storing `[generator_id, settings]` with strict input validation and deterministic `random.Random(seed)` builds. |
| **Roblox Studio Bridge** | `forge/studio.py` | Safe per-action stdio MCP client to Roblox Studio (`list_roblox_studios`, `get_studio_state`, `execute_luau`) with Edit-mode verification before insertion. |
| **Packaging & Tests** | `tests/test_core.py`, `tests/test_luau.py`, `tests/package_models.py`, `tests/render.py` | Fast pytest suite, in-process MCP roundtrip tests, optional Lune `.rbxm` roundtrip verifier, and preview render smoke test. |

### The 6 Structural Bottlenecks Blocking AI Creation of Complex Buildings

1. **Part Explosion ("One Billion Parts" Problem)**
   - `forge/core.py` only emits flat `Part` records (`Block`, `Cylinder`, `Ball`) capped at `MAX_PARTS = 10_000`.
   - Exterior-only **Hotel Azura** (`plugins/azura.py`) already consumes **4,275 raw Parts**; a multi-story enterable landmark with interior walls, stairs, doors, trim, and furniture or a full city block easily demands **15,000–60,000+ primitives** if left uncompiled.
   - Emitting tens of thousands of unmerged Roblox `Part` instances creates severe draw-call overhead, replication lag, and unmanageable Explorer trees (`Parts 1`, `Parts 2`, ... chunked blindly every 500 parts).

2. **Zero In-App PBR Texture Pipeline**
   - `Part` only carries a flat 6-digit hex `color` and a stock Roblox `Enum.Material` string (`Concrete`, `Brick`, `Metal`, `Glass`, etc.).
   - The viewport fakes architectural texture in GLSL (`forge/glsl/object.frag`), but exported Roblox assets have **no custom PBR maps** (`ColorMap`, `NormalMap`, `RoughnessMap`, `MetalnessMap`, `EmissiveMap`) and no `SurfaceAppearance` bindings.

3. **Raw Coordinate Authoring Friction**
   - Current buildings are written as 700–1,200 lines of hand-computed `s.box(name, cx, cy, cz, w, h, d, ...)` arithmetic (`plugins/apartment.py` is 1,166 lines; `plugins/azura.py` is 757 lines).
   - AI models excel at semantic architectural intent (footprints, stories, bay rhythms, room floorplans, stairwells, wing setbacks, facade styles) and struggle with error-prone low-level center-coordinate arithmetic across hundreds of intersecting boxes.
   - There are no real boolean wall cutouts (windows are painted onto solid boxes), no enterable room/stair primitives, and no `Wedge`, `CornerWedge`, `Truss`, `Beam`, `SurfaceGui`, or explicit `Light` descriptors.

4. **Preset-Only MCP Surface (`forge/server.py`)**
   - The MCP server currently exposes only 4 tools: `generators`, `list_projects`, `create_project`, and `export_luau`.
   - AI clients (Cursor, VS Code, Codex, etc.) **cannot** invent a custom building, modify an existing design, hot-author a new generator, compile meshes, generate textures, or push updates live to the desktop viewport.

5. **Blind Authoring Loop (No Visual Feedback or Spatial QA)**
   - AI cannot see what it built. `tests/render.py` requires launching a visible Qt window rather than headless offscreen rendering.
   - There is no automated architectural QA (checking floating geometry, z-fighting coplanar faces, wall-opening leaks, Roblox R15 doorway/stair headroom clearances, or triangle budgets).

6. **Hardcoded Scene Coupling & No Universal AI Extension Packaging**
   - `forge/viewport.py` hardcodes camera angles and site presets by generator name (`apartment`, `city`, `park`, `azura`, `drive`), and `forge/core.py` hardcodes point-light attachment by magic part names (`"Diffuser"`, `"Lamp"`, `"Canopy light"`).
   - The desktop window only polls SQLite every 3 seconds (no real-time IPC refresh when an AI agent edits a scene).
   - There is no universal editor configuration pack (`.cursor/rules/`, `.github/copilot-instructions.md`, `AGENTS.md`, `mcp.json` presets).

---

## 2. Verified Technical Research

### 2.1 Roblox MeshPart, PBR & Studio Constraints
| Constraint / Capability | Verified Specification | Architectural Implication for Forge Studio |
| --- | --- | --- |
| **MeshPart Triangle Limit** | **20,000 triangles** hard ceiling per `MeshPart` (16-bit index safety across mobile/low-end GPUs). | Compiler MUST auto-chunk compiled meshes semantically & spatially with a safe budget of **<= 18,000 triangles per `MeshPart`** and **<= 2,048 studs** max extent per chunk. |
| **PBR `SurfaceAppearance`** | Supports **ColorMap (Albedo)**, **NormalMap**, **RoughnessMap**, **MetalnessMap**, and **EmissiveMap** up to **4096×4096** (engine streams/downscales dynamically; 1024×1024–2048×2048 is the sweet spot for architecture). | In-app texture generator should output aligned 1024px / 2048px (optional 4096px) PBR texture sets per material/trim atlas with identical UV grids. |
| **glTF / GLB Native Import** | Roblox Studio's 3D Importer natively supports **`.glb`** (single-file binary glTF 2.0 with embedded PBR textures, hierarchy, normals, and UVs). | `.glb` with embedded PBR maps is the primary production 3D interchange format — zero broken external texture links. |
| **Open Cloud Assets API** | `POST https://apis.roblox.com/assets/v1/assets` accepts multipart `.glb`/`.fbx` (<= 20 MB per file, `asset:write` scope) and asynchronously returns an `assetId` (`rbxassetid://...`) with embedded textures parsed automatically. | Enables optional **one-click cloud publish + StudioMCP `InsertService` spawn** directly from Forge Studio / AI MCP! |
| **Studio MCP Limits** | Roblox's built-in Studio MCP executes Luau and inspects/edits Explorer, but **cannot generate mesh geometry directly**. | Forge Studio fills the exact missing half of Roblox Studio MCP: Forge compiles meshes + PBR textures locally, then delivers them via `.glb` 3D Importer, Open Cloud `assetId` + Luau placement, or hybrid `.rbxm`/Luau. |
| **Walkable Interior Collisions** | `PreciseConvexDecomposition` uses HACD convex hulls (heavy CPU cost and prone to doorway snagging on giant whole-building meshes). Industry best practice is the **Invisible Collision Hybrid**: visual `MeshPart`s set `CanCollide = false` (`CollisionFidelity = Box`), paired with minimal invisible primitive `Part`/`Wedge` colliders for floors, walls-around-openings, ramps, and stair treads. | Forge Studio has the **exact semantic architectural graph** (floors, walls, doorways, stairs) BEFORE mesh merging — so it can auto-generate a 100% crisp, snag-free, ultra-low-cost invisible collision layer automatically! |

### 2.2 Pure-Python Mesh Compilation & UV Stack (`Python 3.12` + `uv`)
To keep Forge Studio lightweight, zero-Blender-dependency, fast (<1–3s compiles), and installable via a single `uv sync`:

| Library | Role in Forge Compiler | Why This Choice |
| --- | --- | --- |
| **`manifold3d`** | Watertight Constructive Solid Geometry (CSG): exact boolean subtraction of window/door/arch openings from walls, and boolean union of overlapping structural volumes (eliminating internal/hidden faces!). | C++20 core with Python wheels; guarantees 100% watertight manifold output with zero T-junction/non-manifold failures common in naive boolean engines. |
| **`trimesh`** | Mesh scene graph, normal/winding validation, connected-component splitting, spatial octree/grid chunking (`<= 18k` tris), and collision/bounds analysis. | Mature pure-Python/NumPy ecosystem with direct `manifold3d` and glTF interop. |
| **`xatlas`** | UV chart unwrapping and gutter-padded atlas packing for bespoke hero meshes, curved crowns, and AO-baked trim atlases. | Fast C++ bindings; handles chart seams and padding cleanly. Combined with **world-space triplanar/box architectural UVs** for tiling masonry/wood/plaster so texel density stays 100% uniform with zero distortion. |
| **`pygltflib` + `Pillow`** | Exact glTF 2.0 / binary `.glb` assembly with PBR `metallicRoughnessTexture` (G=Roughness, B=Metalness), `normalTexture`, `emissiveTexture`, `baseColorTexture`, and clean Roblox-ready node hierarchy. | Full control over glTF 2.0 PBR extensions, embedded PNG/WebP buffers, and metadata. |
| **`pydantic`** | Schema validation & JSON Schema export for the **Declarative Architectural Blueprint DSL**. | Generates crisp JSON Schema directly exposed to AI clients via MCP (`get_blueprint_schema`) with exact field-level error diagnostics when an AI makes a mistake. |

### 2.3 Headless Visual Feedback & Multimodal MCP
- **Headless Offscreen Rendering**: `moderngl.create_context(standalone=True, require=330)` runs offscreen on Windows WGL / Linux EGL without opening any Qt window. Reusing Forge Studio's existing `Renderer` shaders lets the MCP server render **1024×768 PNGs or multi-angle contact sheets in ~100–300 ms**!
- **Multimodal MCP Tool Responses**: Returning `mcp.types.ImageContent` (base64 `image/png`) from `render_views` allows Cursor, VS Code Copilot, Codex, Claude Code, and Antigravity to **natively inspect renders inline** inside the agent loop — enabling true visual self-critique (`design -> render -> inspect -> patch -> re-render`).

### 2.4 In-App Procedural PBR Texture Generation
Instead of requiring artists or external DCC tools to paint textures:
- **Deterministic Tileable PBR Synthesis (NumPy + SciPy/Pillow + GPU Shader Baking)**:
  - Architectural heightfield generators (running-bond/Flemish brick, fluted Art Deco stucco, cast concrete panels with tie-rod dimples, ashlar limestone blocks, standing-seam metal roofing, wood planks, terrazzo tiles, window mullion/curtain atlases, asphalt/crosswalks).
  - Heightfield -> Sobel/Scharr tangent-space **Normal Map**, physically calibrated **Roughness Map** (e.g., mortar matte `0.90`, glazed brick `0.38`, brushed brass `0.28`), **Metalness Map**, subtle **Ambient Occlusion / Cavity Dirt** multiplied into Albedo, and crisp **Emissive Masks** for lit windows and neon signs.
  - **Custom Signage & Decal Atlas Generator**: Renders crisp typography, logos, marquees, street signs, and storefront awnings onto UV-mapped texture atlases using Pillow/FreeType — replacing hundreds of tiny letter cylinders with **1 quad + crisp Emissive/Color textures**!
- **Unified Preview Parity**: Upgrade `forge/glsl/object.frag` to sample the actual generated PBR texture arrays/atlases so what the user and AI see in Forge Studio's viewport matches Roblox Studio's `SurfaceAppearance` output closely.

---

## 3. Core Design Philosophy: Making Complex Buildings Effortless for AI

Why do AI agents normally fail at complex 3D buildings?
1. **Coordinate Drift**: Placing 500 boxes by absolute `(x, y, z)` center coordinates causes gaps, floating balconies, and blocked doors.
2. **No Architectural Vocabulary**: AI thinks in terms of *"a 6-story L-shaped Art Deco corner building with a double-height recessed limestone lobby, curved glass corner, cantilevered balconies on floors 3–5, a central stairwell, and a stepped crown"* — NOT `box(12.35, 34.12, -8.4, ...)`.
3. **No Visual Eyes**: Flying blind without seeing front, back, sides, roof, street view, and floorplan cutaways guarantees subtle defects.
4. **Export Friction**: Even a great 10,000-part prototype is unusable in a real Roblox game unless compiled into clean `<20k`-tri meshes with real PBR textures and smooth walkable collisions.

**Forge Studio v2 solves all four simultaneously:**
- **Speak Architecture, Not Coordinates** (Hybrid Blueprint DSL + `forge.arch` SDK).
- **See Everything Instantly** (Headless Multi-View + Interior Section-Cut Renderer via MCP `ImageContent`).
- **Verify Before Export** (Automated R15 Walkability, Clipping, Z-Fighting & Budget QA).
- **Ship Production Meshes + PBR Textures** (`manifold3d` + `xatlas` + In-App PBR Synthesizer -> `.glb` / `.rbxm` / Open Cloud / StudioMCP).
