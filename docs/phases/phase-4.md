# Phase 4 Prompt — Production Mesh Compiler, GPU Instancing, Walkable Collisions & SLIM Export

> **Status:** Pending  
> **Prerequisites:** Phase 3 complete (`docs/phases/phase-3.md`)  
> **Next Phase:** [docs/phases/phase-5.md](phase-5.md) *(already created in `docs/phases/`)*

---

## Copy-Pasteable Agent Prompt

```markdown
You are implementing **Phase 4** of **Forge Studio v2** in `c:\Users\c0dec\OneDrive\Desktop\PythonCode` (`velumix/forge-studio`).

### 1. Read the Specs & Completed Phase 3 Files First
Read:
- `AGENTS.md`
- `docs/ROADMAP.md` (Phase 4)
- `docs/phases/README.md`
- `docs/MESH_COMPILER_SPEC.md` (Full spec — `manifold3d` CSG + `original_id`, `<= 18k`-tri chunking, dual UVs/tangents, 2D wall collision decomposition, `.glb` Meters scale, `_Overlay.luau`)
- `docs/GAME_PERFORMANCE_SPEC.md` (Sections 2, 4, 5 — Dual-Track Shell + GPU Instancing, opaque vs transparent glass separation, `Exterior [Atomic/SLIM]` vs `Interior [Nonatomic]`, `CanQuery`/`CanTouch`/`CastShadow` hygiene)
- Existing code: `forge/ir.py`, `forge/blueprint/*`, `forge/core.py`, `forge/server.py`.

### 2. Phase 4 Objective
Eliminate the "one billion parts" problem by compiling complex multi-story enterable `SceneGraph` buildings into **game-ready, watertight, low-draw-call Roblox `MeshPart` hierarchies** (combining CSG-merged macro shells with GPU-instanced modular kits), crisp UVs/tangents, exact walkable invisible collision proxies, and clean `.glb` + `_Overlay.luau` + `manifest.json` bundles.

### 3. Required Deliverables
1. **Dependencies (`pyproject.toml`)**
   - Add `manifold3d`, `trimesh`, `xatlas`, `pygltflib` (`uv lock` / `uv sync`).
2. **Dual-Track CSG & Instancing Compiler (`forge/compiler/`)**
   - `forge/compiler/csg.py`: Convert macro structural solids to `manifold3d.Manifold` marked with `.as_original()` for 100% `original_id` material provenance; subtract `BooleanCutout` openings (+0.02 stud penetration margin); union touching co-group solids to eliminate hidden interior faces; extract single-material triangle runs cleanly.
   - `forge/compiler/instancing.py`: Detect repeated modular kit elements (`count >= 3` sharing `instance_key` + `material_id` — windows, balconies, columns, lamps, chairs, HVAC units, trees) and emit shared glTF Mesh definitions referenced across multiple Nodes for Roblox GPU instancing.
   - `forge/compiler/chunker.py`: Enforce strict Roblox budgets (`1` material per `MeshPart`, `<= 18,000` triangles, `<= 1,024` studs chunk extent); split cleanly along story/wing boundaries before spatial bisection; apply dihedral crease normal splitting (default `38°`).
   - `forge/compiler/uv.py`: World-space stud-calibrated box UVs for tiling masonry/plaster/wood/metal (exact upright `+V` alignment across corners) + `xatlas` gutter-padded packing for bespoke hero trims/signage + explicit Lengyel `VEC4` `TANGENT` generation.
   - `forge/compiler/collision.py`: Exact **2D maximal-rectangle interval decomposition** for walls-with-openings and floor-slabs-with-stairwells + smooth `WedgePart` stair ramp colliders + chordal curved-wall boxes (`Transparency=1`, `CastShadow=false`, `CanCollide=true`, `CanQuery=true`, `CanTouch=false`).
   - `forge/compiler/export.py`:
     - Export binary glTF 2.0 **`.glb`** in **Meters (`studs * 0.28`)** with `pivot = (0, 0, 0)`, clean `Exterior` / `Interior` node hierarchy, UVs, normals, and `TANGENT`s.
     - Generate **`_Overlay.luau`** setting `Exterior.ModelStreamingMode = Atomic`, `Exterior.LevelOfDetail = SLIM`, `Interior.ModelStreamingMode = Nonatomic`, stripping `CanCollide`/`CanQuery`/`CanTouch` on visual `MeshPart`s, setting smart `CastShadow` & `RenderFidelity`, and placing aligned `Collision/`, `Interactive/` (working `HingeConstraint` doors), and `Lighting/` folders.
     - Emit `manifest.json` telemetry (input primitives -> output `MeshPart`s, max chunk tris, instanced draw-call estimate, collision count, watertight verification, `.glb` MB size).
3. **MCP Tool Integration (`forge/server.py`)**
   - Add `forge_compile_and_export` returning full compiler telemetry + export paths.

### 4. Verification & Exit Gate
- Add tests in `tests/test_compiler.py` verifying:
  - Watertight `manifold3d` boolean wall-minus-door/window cutouts preserve `original_id` materials cleanly.
  - Every exported `.glb` mesh chunk has `<= 18,000` tris, `1` material, valid UVs (`ZERO_UV == 0`), valid `VEC4` tangents, and exact `0.28` stud-to-meter scaling roundtrip via `trimesh`/`pygltflib`.
  - 2D wall collision decomposition leaves 100% open voids at doorways and solid coverage around walls/sills/headers; staircase colliders generate smooth wedges.
  - Showcase building compiles from `> 3,000` primitives down to `<= 40` `MeshPart`s + instanced kit nodes cleanly under 20 MB.
- Run `uv run python -m pytest -q` and `uv run ruff check .` until 100% green.
- Mark Phase 4 complete in `docs/ROADMAP.md` and `docs/phases/README.md`, commit cleanly, and stop.

### 5. Handoff to Next Phase
Once Phase 4 is verified and committed, proceed next to **`docs/phases/phase-5.md`** (already created inside `docs/phases/`) to build the In-App Procedural PBR Texture Engine, Master Trim Sheets, Roblox `AlphaMode.TintMask`, GTA 5-layer weathering & wetness puddles, dynamic signage atlases, and ModernGL viewport PBR upgrade.
```
