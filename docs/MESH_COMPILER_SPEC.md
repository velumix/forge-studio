# Production Mesh Compiler & Walkable Collision Specification

**Status:** Engineering Specification (Pre-Implementation)  
**Target Module:** `forge/compiler/*`  
**Core Dependencies:** `manifold3d`, `trimesh`, `xatlas`, `pygltflib`, `numpy`, `Pillow`  
**Mission:** Compile arbitrarily complex architectural scenes (5,000–50,000+ logical primitives) into sleek, watertight, PBR-textured Roblox `MeshPart` hierarchies (typically **15–45 `MeshPart`s** per building) with butter-smooth walkable collisions and zero "one billion parts" bloat.

---

## 1. Hard Roblox Platform Constraints (Verified)

| Constraint | Hard Engine Limit | Forge Compiler Safety Budget |
| --- | --- | --- |
| Triangles per `MeshPart` / `EditableMesh` | `20,000` triangles (`60,000` verts) | **`<= 18,000` triangles** per chunk |
| Max `MeshPart` Bounding Extent | `2,048` studs per axis | **`<= 1,024` studs** per chunk (recommended `<= 256` for streaming/culling) |
| Materials per `MeshPart` | **1** `SurfaceAppearance` per `MeshPart` | **Strict 1 material per compiled chunk** |
| glTF 2.0 Scale Convention | `1 stud = 0.28 m` (`25:7` ratio) | Default `.glb` export in **Meters** (`studs * 0.28`); Roblox 3D Importer `Scale Unit = Meter` gives 1:1 stud parity! |
| Open Cloud Assets API File Size | `<= 20 MB` per `.glb` upload | Automatic multi-file district splitting if a giant city block exceeds `18 MB` |
| Normal Map Convention | OpenGL tangent-space (`+Y` up) | Strict OpenGL `+Y` normals + explicit `VEC4` glTF `TANGENT` attribute |
| Transparency / Glass | `SurfaceAppearance.AlphaMode = Transparency` + `MeshPart.Transparency >= 0.02` for soft alpha | Dedicated glass & foliage chunks (NEVER mixed with opaque masonry in one `MeshPart`) |

---

## 2. Six-Stage Compilation Pipeline

```mermaid
flowchart LR
    S1["1. IR Extraction\n(Volumes, Cutouts, Instances)"] --> S2["2. manifold3d CSG\n(Cutouts + Union + OriginalID)"]
    S2 --> S3["3. Semantic & Budget Split\n(By Material + <=18k Tris)"]
    S3 --> S4["4. Normals, UVs & Tangents\n(Crease Split + Box/xatlas + Mikk)"]
    S4 --> S5["5. Collision & Interactive\n(2D Wall Decomposition + Wedges)"]
    S5 --> S6["6. Package & Export\n(.glb + .luau + .rbxm + Manifest)"]
```

### Stage 1: Semantic Bucket Partitioning (Dual-Track Shell + GPU Instancing)
From `forge.ir.SceneGraph`, elements are routed into **five clean tracks** aligned with [GAME_PERFORMANCE_SPEC.md](GAME_PERFORMANCE_SPEC.md):
1. **Macro Structural Shells** (exterior load-bearing walls with cutouts, floor slabs, roof decks, parapets, interior partitions) -> **CSG Merged Shell Track** (`CastShadow = true` on exterior shell; maximizes Roblox native **Occlusion Culling**).
2. **Repeating Modular Kit Elements (`count >= 3`)** (identical window casements, balconies, columns, railings, AC units, streetlamps, furniture, trees) -> **GPU-Instanced Mesh Track** (shared glTF Mesh -> identical Roblox `MeshContent` + `SurfaceAppearance` collapsing dozens/hundreds of instances into **1 draw call**, `RenderFidelity = Performance` on secondary props).
3. **Opaque vs. Translucent Glazing Track**:
   - *Non-enterable upper floors*: **Opaque reflective atlas glass (`Transparency = 0`)** — batches cleanly with zero alpha overdraw!
   - *Enterable ground lobbies & walk-in rooms*: Separated **`*_Glass` MeshParts** (`CastShadow = false`, `CanQuery = false`, `CanTouch = false`), never merged into opaque masonry.
4. **Interactive & Native Instances** (hinged/sliding door leaves, `PointLight`/`SpotLight`/`SurfaceLight`, `SurfaceGui`, `TrussPart`, `Beam`, `Seat`, `SpawnLocation`) -> **Discrete Native Roblox Track**.
5. **Walkable Collision Geometry** (floors, walls with doorways/arches, stairs, ramps, railings) -> **Invisible Collision Proxy Track** (`CanCollide = true`, `CanQuery = true`, `CanTouch = false`, `CastShadow = false`).

### Roblox Instance Property & Streaming Hierarchy Defaults (Auto-Emitted in `_Overlay.luau`)
- **Model Split**: `<Building>_Exterior` (`ModelStreamingMode = Atomic`, `LevelOfDetail = SLIM`) + `<Building>_Interior` (`ModelStreamingMode = Nonatomic`, grouped per floor) + `Collision` (`Atomic`).
- **Visual-Only MeshParts**: Automatically strip physics/query overhead (`CanCollide = false`, `CanQuery = false`, `CanTouch = false`) and set `CastShadow = false` on small trims (`< 1.5` studs), glass, foliage, signage, and enclosed interior decor.

### Stage 2: Watertight CSG & Hidden-Face Elimination (`manifold3d`)
1. Every `SolidVolume` converts to a watertight `manifold3d.Manifold` primitive (`cube`, `cylinder`, `sphere`, `extrude(polygon)`, `revolve`, `wedge`, `corner_wedge`) transformed by its exact 4×4 matrix.
2. **Material Provenance Tracking**: Each input solid calls `.as_original()` and registers `original_id -> (material_id, semantic_group, uv_mode)` in a lookup dictionary.
3. **Opening Subtractions (Per Host Assembly)**:
   - Every `BooleanCutout` (door, window, archway, stairwell slab void) expands by `+0.02` studs along its penetration normal (eliminating coplanar grazing artifacts) and subtracts cleanly from its host wall/slab manifold:
     ```python
     host_manifold = host_manifold - Manifold.batch_boolean(cutouts, OpType.Add)
     ```
4. **Structural Co-Group Union**:
   - Touching structural solids within the same `(zone_id, merge_group)` union via `Manifold.batch_boolean(solids, OpType.Add)`.
   - **Automatic Hidden-Face Culling**: Every overlapping interior face between joined walls, corners, floor slabs, piers, and cornices vanishes mathematically!
   - **Coplanar Face Simplification**: Adjacent coplanar triangles sharing the same `original_id` are cleaned to minimize sliver triangles before export.
5. **Triangle-Run Extraction**: Calling `.to_mesh()` returns `run_original_id` & `run_index`, letting us partition output triangles back into exact single-material submeshes with **100% material fidelity** even across complex boolean cuts!

### Stage 3: Semantic & `<= 18,000`-Tri Auto-Chunking (`trimesh`)
Because Roblox requires **1 material per `MeshPart`** and **`<= 20,000` triangles per `MeshPart`**:
1. Group extracted triangles by `(building_id, semantic_layer, material_id)` — e.g.:
   - `Hotel_Exterior_FlutedStucco`
   - `Hotel_Exterior_TrimBrass`
   - `Hotel_Exterior_Glass`
   - `Hotel_Floor01_WallsPlaster`
   - `Hotel_Floor01_FloorTerrazzo`
   - `Hotel_Roof_PatinaCopper`
2. **Budget Split Check**: If any chunk exceeds **`18,000` triangles** OR **`1,024` studs** extent:
   - First split cleanly along **Story boundaries** (`Y` floor planes) or **Wing IDs**.
   - If still over budget, recursively bisect along the longest bounding-box axis (BVH/spatial plane split) into clean numbered sub-chunks (`_01`, `_02`, ...).
3. **Instancing & Deduplication**: Repeated identical non-merged props (e.g., 40 dining chairs, 24 streetlamps, 16 palm trees) export as **shared glTF Mesh references across multiple Nodes** (reducing `.glb` file size dramatically and enabling Roblox mesh asset deduplication!).

### Stage 4: Hard-Surface Crease Normals, Dual UVs & Tangents
1. **Dihedral Crease Splitting**:
   - Architectural meshes need crisp 90° wall corners *and* smooth curved columns/arches/domes.
   - Compute face normals; split vertices along any edge whose dihedral angle exceeds `crease_angle_deg` (default `38°`, configurable per mesh: `25°` for crisp moldings, `60°` for domes/columns).
   - Compute area-weighted vertex normals for smooth groups.
2. **Dual UV Mapping Strategy**:
   - **Mode A — World-Space Stud-Calibrated Box UVs (Default for Masonry, Plaster, Concrete, Wood, Tile, Paving, Metal)**:
     - Project each triangle onto the dominant axis plane (`XY`, `ZY`, or `XZ`) based on its face normal, scaled by `1.0 / material.tile_studs` (e.g., `1 UV repeat = 8.0 studs`).
     - **Huge Win**: Adjacent walls, corners, pillars, and CSG-cut window jambs share **exact 1:1 brick/plaster alignment** with zero UV stretching and zero `xatlas` seam distortion!
     - Floor/wall orientation rule: vertical faces keep `+Y` mapped strictly to `+V` (upright courses/grain); horizontal slabs align with primary wing axes.
   - **Mode B — `xatlas` Packed Unique UVs (Used for Bespoke Hero Trims, Custom Baked AO Meshes, and Signage Quads)**:
     - `xatlas.parametrize(verts, faces)` with `padding = 4` px at target atlas resolution (`1024`/`2048`), ensuring zero UV overlap (`ZERO_UV = 0`).
3. **Explicit `TANGENT` Generation (`VEC4`)**:
   - Compute Lengyel per-triangle tangent/bitangent basis from `(pos, uv, normal)`, orthogonalize via Gram-Schmidt, store handedness sign `w ∈ {-1.0, +1.0}`, and emit explicit `TANGENT` accessors in `.glb` so Roblox normal maps render without shading seam artifacts.

---

## 3. Exact Walkable Interior Collision Algorithm (Invisible Collision Hybrid)

Relying on Roblox `PreciseConvexDecomposition` on multi-room building meshes causes physics lag and doorway snagging. Instead, Forge compiles an **exact minimal primitive collision layer** directly from the semantic IR *before* visual merging:

### 3.1 Wall-With-Openings 2D Interval Decomposition
For every walkable exterior/interior wall of length `L`, height `H`, and thickness `T` containing openings `{[u0, u1] × [v0, v1]}` (doors, windows, archways):
1. Collect all unique horizontal cut coordinates `U = sorted({0, L} ∪ {u0, u1})` and vertical cut coordinates `V = sorted({0, H} ∪ {v0, v1})`.
2. Build a 2D boolean occupancy grid of cells `(i, j)` where `occupied = True` iff cell center does NOT lie inside any opening.
3. Run **greedy maximal-rectangle merging** across occupied cells (merging horizontal runs first, then identical-span vertical strips).
4. Emit **one invisible anchored `Part`** (`Transparency = 1`, `CanCollide = true`, `CastShadow = false`) per merged solid rectangle!

**Example**: A 40-stud wall with 1 doorway and 2 windows decomposes into just **6 razor-sharp box colliders** — leaving an exact `100%` unobstructed opening at the doorway and solid sills/headers above and below the windows!

### 3.2 Floor Slab & Stairwell Void Decomposition
- Identical 2D maximal-rectangle decomposition on the horizontal `(X, Z)` floor slab minus any `stairwell` / `elevator` / `atrium_void` cutouts.
- Zero players falling through seams or colliding with invisible floor covers over stairwells.

### 3.3 Smooth Staircase Collision
- Visual staircase mesh shows every detailed step tread, nosing, stringer, and baluster.
- Collision layer emits **one smooth `WedgePart` ramp** along the stair pitch (plus flat `Part` landings and railing box barriers) so Roblox R15 humanoids glide smoothly up and down stairs at full walkspeed with zero step-jitter!

### 3.4 Curved & Irregular Wall Colliders
- Curved walls/arches subdivide into chordal `Part` segments (`<= 12°` per segment, `1` box per chord) so curved hallways remain smooth and low-cost.

---

## 4. Packaging & Roblox Studio Delivery Formats

Every compiled asset outputs a clean, self-contained bundle in `artifacts/exports/<project_slug>/`:

```text
artifacts/exports/grand_meridian_hotel/
├── Grand_Meridian_Hotel.glb          # Binary glTF 2.0 (Meters, embedded PBR + ORM + Normals + Emissive)
├── Grand_Meridian_Hotel_Overlay.luau # Spawns exact Collision/, Interactive/, Lighting/, SurfaceGui/
├── Grand_Meridian_Hotel_Full.rbxm    # Optional Lune-serialized binary (Parts mode or Collision+Interactive shell)
├── manifest.json                     # Exact bounding box, chunk tri counts, material map, pivot=(0,0,0)
└── textures/                         # Loose 1024/2048px PNGs for inspection / manual SurfaceAppearance
    ├── fluted_stucco_Color.png
    ├── fluted_stucco_Normal.png
    ├── fluted_stucco_Roughness.png
    ├── fluted_stucco_Metalness.png
    └── signage_marquee_Emissive.png
```

### Three Delivery Modes to Roblox Studio
1. **Local 3D Importer + Overlay (Zero API Key Required)**:
   - User (or AI guide) imports `Grand_Meridian_Hotel.glb` via Roblox Studio 3D Importer (`Scale Unit = Meter`, `Import at Origin`).
   - Forge sends `Grand_Meridian_Hotel_Overlay.luau` via **StudioMCP** (or user runs it) — automatically tagging all imported `MeshPart`s `CanCollide = false` (`CollisionFidelity = Box`) and attaching the pixel-aligned `Collision/`, `Interactive/` (working hinged doors!), and `Lighting/` folders directly inside the same `Model`!
2. **One-Click Cloud + StudioMCP (Optional Open Cloud `FORGE_ROBLOX_API_KEY`)**:
   - Forge uploads `Grand_Meridian_Hotel.glb` to `POST https://apis.roblox.com/assets/v1/assets` (`assetType = "Model"`), polls until `done = true`, receives `assetId`, and calls StudioMCP `execute_luau` to load `rbxassetid://<id>` into `Workspace` + attach the `Collision` / `Interactive` / `Lighting` overlay in a single atomic step!
3. **Legacy Native Parts Mode (Fast Greybox / Pure Luau)**:
   - Preserved 100% for quick blockout tests or scenes under `10,000` parts where zero mesh upload is needed.

---

## 5. Compiler Telemetry & Hard Validation Gates

Every `compile_asset` run returns structured telemetry so AI knows exact game-readiness:
```json
{
  "project": "Grand Meridian Hotel",
  "input_primitives": 7482,
  "output_meshparts": 26,
  "total_triangles": 94120,
  "max_chunk_triangles": 14820,
  "collision_primitives": 148,
  "interactive_instances": 34,
  "light_instances": 22,
  "pbr_material_sets": 7,
  "glb_size_mb": 4.82,
  "watertight_chunks": "26/26",
  "budget_status": "PASS"
}
```
Any chunk exceeding `18,000` triangles, `2,048` studs, non-manifold edges, or missing UVs triggers an immediate hard compiler error before export.
