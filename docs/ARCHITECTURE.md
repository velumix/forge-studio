# Forge Studio v2 — Target System Architecture

This document defines the architecture that transforms **Forge Studio** from a parametric Roblox box-plugin viewer into a **universal AI extension and production architectural compiler** (MCP + Rules + Blueprint DSL + `forge.arch` SDK + Mesh Compiler + In-App PBR Texture Engine).

---

## 1. End-to-End Architecture Overview

```mermaid
flowchart TD
    subgraph AI["AI Clients (Universal Extension Layer)"]
        C1["Cursor (.cursor/rules + MCP)"]
        C2["VS Code / Copilot (mcp.json + instructions)"]
        C3["Codex / Claude Code / Antigravity (AGENTS.md + MCP)"]
    end

    subgraph MCP["Forge Studio MCP Server (forge.server)"]
        T1["Discovery & Schema Tools / Resources"]
        T2["Blueprint & SDK Authoring Tools (create / patch / hot-reload)"]
        T3["Headless Render Tools (Multi-Angle + Interior Cutaways -> ImageContent)"]
        T4["Architectural QA Auditor (Walkability / Z-Fight / Budgets)"]
        T5["Mesh, Texture & Studio Export Tools"]
    end

    subgraph CORE["Authoring & Semantic Scene IR"]
        DSL["Blueprint DSL (JSON/YAML + Pydantic Schema)"]
        SDK["forge.arch Python SDK (Footprints, Walls, Interiors, Roofs, Sites)"]
        LEGACY["Legacy Plugin Adapter (Scene.box / Scene.rod)"]
        IR["Semantic Scene Graph (forge.ir)\nBuildings -> Wings -> Floors -> Rooms / Openings / Trim / Props / Lights"]
    end

    subgraph LIVE["Live Feedback & Desktop App"]
        GL["Headless ModernGL Renderer (forge.headless)"]
        QA["Spatial & R15 Walkability QA (forge.qa)"]
        APP["Forge Studio Desktop App (PySide6 + Live IPC Sync)"]
    end

    subgraph PROD["Production Mesh & PBR Compiler"]
        CSG["manifold3d CSG & Hidden-Face Culling"]
        CHUNK["Semantic <=18k-Tri Auto-Chunker + UV Engine (World Box + xatlas)"]
        TEX["In-App Procedural PBR Texture & Signage Atlas Engine"]
        COL["Hybrid Walkable Collision Generator (Invisible Hulls)"]
        EXP["Exporters: .glb (Embedded PBR) | .rbxm | Luau | Open Cloud + StudioMCP"]
    end

    AI <-->|Stdio / Streamable HTTP MCP| MCP
    T2 --> DSL
    T2 --> SDK
    DSL --> SDK
    LEGACY --> IR
    SDK --> IR
    IR --> GL
    IR --> QA
    IR -->|Live IPC Push| APP
    GL -->|PNG ImageContent| T3
    QA -->|Structured Diagnostics| T4
    IR --> CSG
    CSG --> CHUNK
    IR --> TEX
    IR --> COL
    CHUNK --> EXP
    TEX --> EXP
    COL --> EXP
    EXP --> T5
```

---

## 2. Core Subsystems

### 2.1 Semantic Scene Graph (`forge/ir.py`)
Replaces flat `list[Part]` as the internal representation while preserving a zero-breakage adapter for existing plugins (`apartment`, `azura`, `city`, `drive`, `park`):

- **Hierarchical Tree**: `Project -> Site -> Building -> Wing -> Story -> Zone/Room -> Element`.
- **Rich Element Types**:
  - `SolidVolume`: Primitives (`Block`, `Wedge`, `CornerWedge`, `Cylinder`, `Ball`, `ExtrudedPolygon`, `RevolvedProfile`, `SweptProfile`) with explicit `material_id`, `role` (`structure`, `facade`, `trim`, `glass`, `interior_wall`, `floor`, `roof`, `furniture`, `foliage`, `collision_only`), and `merge_group` tag.
  - `BooleanCutout`: Real openings (`DoorOpening`, `WindowOpening`, `ArchOpening`, `StairwellCutout`) linked to a host wall/slab so both visual geometry and collision geometry stay cleanly open.
  - `InteractiveInstance`: Elements that MUST remain discrete Roblox instances on export:
    - Hinged / sliding / revolving **Doors** (`HingeConstraint` + `ProximityPrompt` metadata)
    - **Lighting** (`PointLight`, `SpotLight`, `SurfaceLight` with color, range, brightness, shadows)
    - **Signage & Decals** (`SurfaceGui` or UV-mapped Emissive texture quads)
    - **Roblox Structural / FX Primitives** (`TrussPart`, `Beam`, `Seat`, `SpawnLocation`)
  - `CollisionPrimitive`: Auto-generated lightweight invisible `Block`/`Wedge` colliders for every walkable floor, wall segment around doorways, ramp, and staircase.
- **Metadata-Driven Viewport Hints**: Camera framing presets, site ground type (`urban`, `waterfront`, `park`, `campus`, `studio`), and floorplan cutaway heights travel inside the `SceneGraph` rather than being hardcoded by plugin name in `viewport.py`.

---

### 2.2 Hybrid Authoring Layer (Blueprint DSL + `forge.arch` SDK)

#### A. Declarative Architectural Blueprint DSL (`forge/blueprint/`)
Designed so any LLM can author an entire complex building in **one clean, schema-validated JSON/YAML document** and refine it via targeted patches (`patch_blueprint`):

```json
{
  "schema_version": "2.0",
  "name": "Grand Civic Library",
  "style": "beaux_arts",
  "palette": {
    "primary": "#EDE6D8",
    "trim": "#C8B89D",
    "accent": "#2E4A56",
    "metal": "#B89458",
    "glass": "#6D93A8"
  },
  "site": {
    "size": [140, 110],
    "roads": ["south", "west"],
    "plaza": { "material": "limestone_paver", "steps": 4 },
    "landscaping": { "trees": "oak", "lamps": "classic_globe" }
  },
  "buildings": [
    {
      "id": "main_library",
      "wings": [
        {
          "id": "central_rotunda",
          "footprint": { "shape": "rect", "size": [64, 42], "corner_style": "chamfer", "corner_radius": 4 },
          "stories": [
            {
              "level": 0,
              "height": 16,
              "enterable": true,
              "facade": { "bays": 7, "arch_windows": true, "colonnade": { "side": "south", "columns": 6 } },
              "interior": {
                "rooms": [
                  { "id": "atrium", "bounds": [-28, -18, 28, 18], "floor": "terrazzo_cream", "ceiling_height": 15 },
                  { "id": "reading_west", "bounds": [-30, -18, -14, 18], "door_to": "atrium" }
                ],
                "stairs": [
                  { "type": "grand_split", "from_level": 0, "to_level": 1, "position": [0, -10] }
                ]
              }
            },
            {
              "level": 1,
              "count": 2,
              "height": 12,
              "setback": [2, 2],
              "enterable": true,
              "facade": { "bays": 7, "pilasters": true, "cornice": true }
            }
          ],
          "roof": { "type": "dome_with_parapet", "material": "patina_copper", "lantern": true }
        }
      ]
    }
  ]
}
```

Key AI Ergonomics:
- **Relative & Semantic Positioning**: Wings attach to edges (`attach_to: "central_rotunda.east"`), rooms divide interior floorplates cleanly, doors connect room IDs (`door_to: "atrium"`), stairs span `from_level` -> `to_level` automatically computing compliant rise/run!
- **Incremental Editing**: `patch_blueprint` accepts RFC 6902 JSON Patch or semantic operations (`add_wing`, `update_facade`, `add_room`, `swap_material`, `adjust_story_count`) so AI never has to regenerate an entire building to tweak one balcony or roof crown.
- **Deterministic Validation**: Pydantic validates every reference, dimension, and style key before compilation, returning clear machine-readable suggestions on any invalid input.

#### B. `forge.arch` Parametric Python SDK (`forge/arch/`)
The Blueprint compiler itself is built on top of `forge.arch`. For truly bespoke one-off landmarks (e.g., an asymmetric parametric museum, a gothic cathedral with flying buttresses, or a custom neon waterfront block), AI can also author hot-reloaded Python modules in `plugins/` using the exact same high-level SDK:
- `forge.arch.footprint`: `Rect`, `Polygon`, `LShape`, `UShape`, `RoundedRect`, `Octagon`, `Circle`, boolean 2D union/inset/offset for setbacks and terraces.
- `forge.arch.walls`: `WallShell` with real cutouts, curtain walls, recessed window bays, mullions, spandrels, pilasters, cornices, stringcourses, balconies, arches, colonnades.
- `forge.arch.roofs`: `FlatParapet`, `Gable`, `Hip`, `Mansard`, `SteppedCrown`, `Dome`, `BarrelVault`, rooftop mechanical penthouses, skylights, solar arrays.
- `forge.arch.interior`: `FloorPlan`, `Room`, `Doorway` (framed + optional interactive leaf), `Staircase` (straight, L-turn, U-turn, grand split, spiral — auto-validated to R15 step dimensions), `ElevatorShaft`, `Railing`, and modular `furniture` presets (reception desks, booths, bookshelves, beds, tables, kitchen islands, lobby seating).
- `forge.arch.site`: `CityBlock`, `RoadSegment`, `Intersection`, `Crosswalk`, `Sidewalk`, `Plaza`, `TerrainPad`, plus reusable `foliage` (palms, oaks, hedges, planters) and `signage` (billboards, neon marquees, blade signs).

---

### 2.3 Production Mesh Compiler (`forge/compiler/`)
Solves the **"no one billion parts"** requirement cleanly for Roblox Studio:

1. **Semantic Grouping & Watertight CSG Merging (`manifold3d`)**
   - Groups static geometry by `(building_or_zone, material_id, transparency_mode)` — e.g., `Exterior_Limestone`, `Exterior_Trim_Brass`, `Exterior_Glass`, `Floor01_Walls_Plaster`, `Floor01_Floors_Terrazzo`, `Roof_Copper`.
   - Performs exact `manifold3d` boolean union within each static structural group and subtracts registered `BooleanCutout` volumes (doors, windows, stairwells).
   - **Result**: Internal overlapping faces vanish automatically; coplanar faces simplify; 6,000+ raw architectural boxes collapse into **15–40 crisp, watertight `MeshPart` meshes**!

2. **Automatic Roblox Budget Chunking (`trimesh`)**
   - Any merged group exceeding **18,000 triangles** (safe margin below Roblox's 20,000 hard ceiling) or **2,048 studs** bounding extent is automatically split along architectural boundaries (story / wing / spatial octree grid) into clean numbered chunks (`Exterior_Limestone_01`, `Exterior_Limestone_02`).
   - Preserves clean sharp/smooth split normals based on dihedral crease angle (default `38°` for hard-surface architecture, smooth shading on columns/domes/arches).

3. **Dual-Mode UV Pipeline (`world-box` + `xatlas`)**
   - **Tiling Architectural Surfaces** (brick, stucco, concrete, wood planks, limestone, metal): **World-space triplanar/box-projected UVs** locked to real stud scale (e.g., `1 UV tile = 8×8 studs`). Guarantees zero stretching, aligned brick courses across adjacent walls/corners, and effortless material swapping.
   - **Bespoke / Signage / Baked Hero Parts** (marquees, custom murals, AO-baked crowns/trim): **`xatlas` UV unwrapping & gutter-padded atlas packing** (`2–4 px` margin).

4. **Hybrid Walkable Collision Generator**
   - All detailed visual `MeshPart`s export with `CanCollide = false`, `CollisionFidelity = Box` (zero physics decomposition overhead).
   - Simultaneously, the compiler emits a minimal `Collision` folder of invisible (`Transparency = 1`, `CastShadow = false`, `CanCollide = true`) primitive `Part`/`Wedge` boxes derived directly from the semantic floor slabs, wall segments (leaving exact clean voids at every doorway/arch!), and stair slopes/treads.
   - Result: Butter-smooth Roblox R15 walking up stairs and through doorways at a fraction of the physics cost.

5. **Discrete Interactive & Native Roblox Layer**
   - Doors (pivoted at hinge edge with `HingeConstraint` / `ProximityPrompt`), Lights (`PointLight`/`SpotLight`/`SurfaceLight`), `SurfaceGui` signs, `TrussPart` ladders, `Beam` cables/neon strips, and `Seat`s remain editable native Roblox instances organized cleanly in the model hierarchy (`Model -> VisualMeshes / Collision / Interactive / Lighting`).

---

### 2.4 In-App Procedural PBR Texture & Signage Engine (`forge/textures/`)
Generates studio-grade, Roblox `SurfaceAppearance`-ready PBR texture sets **directly inside Forge Studio** with zero external software required:

| Texture Channel | Generation Method | Roblox Mapping |
| --- | --- | --- |
| **ColorMap (Albedo)** | Layered procedural pigments + mortar/grout lines + subtle block-to-block tonal variation + cavity darkening (AO) + palette tinting. | `SurfaceAppearance.ColorMap` (sRGB PNG) |
| **NormalMap** | Sobel/Scharr gradient from high-precision float32 architectural heightfield (brick relief, fluted stucco ridges, stone bevels, wood grain, panel seams, tie-holes). | `SurfaceAppearance.NormalMap` (OpenGL tangent-space PNG) |
| **RoughnessMap** | Physically calibrated per-feature roughness (e.g., glossy glazed tile `0.25`, satin paint `0.48`, rough mortar `0.90`, weathered concrete `0.78`, brushed brass `0.30`). | `SurfaceAppearance.RoughnessMap` (Linear grayscale PNG) |
| **MetalnessMap** | Clean binary/masked metalness (`1.0` for brass/copper/steel/aluminum mullions, `0.0` for masonry/wood/plaster, masked oxidation for patina copper). | `SurfaceAppearance.MetalnessMap` (Linear grayscale PNG) |
| **EmissiveMap** | Generated for neon marquees, lit interior window blinds/curtain atlases, and illuminated storefront signage. | `SurfaceAppearance.EmissiveMaskContent` / glTF `emissiveTexture` |

**Built-In Procedural Material Families (v2 Launch Catalog):**
1. Masonry: Running-bond Brick, Flemish Brick, Ashlar Limestone, Travertine, Cast Concrete Panels, CMU Block.
2. Facade & Plaster: Smooth Stucco, Art Deco Fluted Plaster, Terracotta Ribbed Tile, Painted Clapboard Siding.
3. Roofing & Paving: Standing-Seam Metal, Patina Copper, Clay Barrel Tile, Terrazzo, Flagstone Pavers, Asphalt with Road Markings.
4. Interiors: Herringbone/Plank Hardwood, Subway Tile, Carpet Tile, Drywall, Acoustic Ceiling Grid.
5. Metal & Glazing: Brushed Brass, Anodized Bronze, Blackened Steel, Architectural Mullion Glass (with procedural interior room depth/blinds option for non-enterable upper towers!).
6. **Dynamic Signage Atlas Generator**: Renders crisp custom building names, shop signs, street signs, and Art Deco marquees with FreeType typography onto `1024×1024` Color + Emissive atlases (no more 800-part cylinder lettering!).

**Viewport Parity**: Upgrade `forge/renderer.py` & `forge/glsl/object.frag` to bind generated PBR texture sets directly in ModernGL so the desktop viewport and headless MCP screenshots show the **exact textures** that export to Roblox.

---

### 2.5 Universal AI Extension Layer (`forge/server.py` + Editor Packs)

#### MCP Tools Catalog (v2)
| Category | Tool Name | Purpose |
| --- | --- | --- |
| **Discovery** | `list_catalog` | Lists Blueprint schema summary, architectural styles, procedural PBR materials, furniture/component presets, palettes, and installed plugins. |
| **Discovery** | `list_projects` / `get_project` | Inspects saved projects, full Blueprint JSON, bounds, story count, part/mesh budget, and QA status. |
| **Authoring** | `create_blueprint` | Creates & validates a new building/block project from a Blueprint JSON spec; immediately compiles preview & pushes live to desktop UI. |
| **Authoring** | `patch_blueprint` | Applies surgical JSON Patch or semantic edits (`add_wing`, `edit_story`, `add_room`, `set_palette`, `set_material`) without rewriting the whole file. |
| **Authoring** | `author_plugin` | Writes, validates, and hot-reloads a bespoke `forge.arch` Python plugin (for custom landmarks beyond DSL presets) with strict import/runtime safety checks. |
| **Visual Eyes** | `render_views` | Headless ModernGL offscreen render returning **MCP `ImageContent` PNGs** (or 2×2 / 2×3 contact sheet): `hero`, `front`, `back`, `left`, `right`, `top`, `street`, `sunset`, `night`, and **`interior_cutaway` (sliced at any floor level!)**. |
| **Quality Gate** | `audit_scene` | Runs automated spatial, structural, R15 walkability, clipping, z-fighting, UV, and Roblox 20k-tri chunk budget checks; returns structured pass/fail + actionable fixes. |
| **Production** | `compile_asset` | Runs the full `manifold3d` mesh compiler + PBR texture generator + walkable collision generator, outputting `.glb`, PBR texture PNGs, collision manifest, and compile telemetry (e.g., `6,420 primitives -> 24 MeshParts, 84,210 tris, 6 PBR sets`). |
| **Delivery** | `export_asset` | Exports `.glb` (for Roblox 3D Importer), `.rbxm` (via Lune), standalone `.luau` (for native Part/hybrid placement), or optional Open Cloud upload + StudioMCP placement. |

#### MCP Resources & Prompt Templates
- **Resources**: `forge://schema/blueprint.json`, `forge://guide/ai-architecture`, `forge://catalog/materials`, `forge://projects/{name}/blueprint.json`, `forge://projects/{name}/audit.json`.
- **Prompts**: `design_complex_building`, `design_walkable_interior`, `design_city_block`, `visual_critique_loop`.

#### Live Desktop Synchronization (IPC)
Upgrade `forge/desktop.py`'s existing `QLocalServer` from a simple wake-up ping to a **lightweight local JSON-line IPC channel** so whenever Cursor, VS Code, or Codex calls `create_blueprint`, `patch_blueprint`, or `compile_asset`, the open Forge Studio window immediately switches to / hot-reloads that scene in **<50 ms** (with SQLite polling kept as a fallback).

#### Universal AI Editor Packaging
Ship zero-friction setup files directly in the repository:
- `.cursor/rules/forge-studio.mdc` (Cursor native rules teaching the 4-step `plan -> build -> render_views -> audit_scene -> compile_asset` workflow)
- `.github/copilot-instructions.md` & `.vscode/mcp.json.example` (VS Code / GitHub Copilot)
- `AGENTS.md` (Codex CLI, Claude Code, Antigravity, Windsurf universal agent instructions)
- `forge.mcp.example.json` (ready-to-paste MCP server config)
- CLI installer: `uv run forge-mcp-install --client cursor|vscode|codex|claude`

---

## 3. Data & File Layout (Target Repository Structure)

```text
forge-studio/
├── AGENTS.md                       # Universal AI agent instructions
├── .cursor/rules/forge-studio.mdc  # Cursor-specific rules
├── docs/
│   ├── RESEARCH.md                 # Baseline audit & verified technical research
│   ├── ARCHITECTURE.md             # System architecture (this document)
│   └── ROADMAP.md                  # Phased plan of action & milestones
├── forge/
│   ├── core.py                     # Legacy Part/Scene/Plugin compat + SQLite DB
│   ├── ir.py                       # Semantic Scene Graph (v2 core data model)
│   ├── arch/                       # Parametric architectural SDK
│   │   ├── footprint.py            # 2D shapes, wings, setbacks, curves
│   │   ├── walls.py                # Cutout walls, facades, bays, trim, balconies
│   │   ├── roofs.py                # Parapets, gables, mansards, domes, crowns
│   │   ├── interior.py             # Rooms, doors, R15 stairs, elevators, furniture
│   │   └── site.py                 # Blocks, roads, plazas, foliage, signage
│   ├── blueprint/                  # Declarative JSON/YAML DSL + Pydantic schema + patcher
│   ├── compiler/                   # manifold3d CSG, <=18k-tri chunker, UVs, collision, GLB/RBXM
│   ├── textures/                   # In-app procedural PBR generator + signage atlas baker
│   ├── qa/                         # Walkability, z-fighting, floating, & budget auditor
│   ├── headless.py                 # Standalone ModernGL offscreen multi-view + cutaway renderer
│   ├── renderer.py                 # Unified ModernGL PBR + instanced renderer
│   ├── viewport.py                 # Interactive Qt viewport (supports visual/collision/cutaway modes)
│   ├── window.py                   # Desktop app shell + Live IPC listener
│   ├── server.py                   # Universal FastMCP server (Tools, Resources, Prompts)
│   ├── studio.py                   # Roblox StudioMCP + optional Open Cloud uploader
│   └── glsl/                       # Shaders (upgraded for PBR maps + section cutaway planes)
├── plugins/                        # Built-in & AI-authored bespoke generators
├── extensions/                     # Desktop UI tools (Report, Snapshot, Compile & Export)
└── tests/                          # Unit, CSG/mesh, texture, QA, headless render & MCP tests
```
