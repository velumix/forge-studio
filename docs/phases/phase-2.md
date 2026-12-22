# Phase 2 Prompt — Semantic Scene IR, `forge.arch` Parametric SDK & GTA Architectural Depth

> **Status:** Pending  
> **Prerequisites:** Phase 1 complete (`docs/phases/phase-1.md`)  
> **Next Phase:** [docs/phases/phase-3.md](phase-3.md) *(already created in `docs/phases/`)*

---

## Copy-Pasteable Agent Prompt

```markdown
You are implementing **Phase 2** of **Forge Studio v2** in `c:\Users\c0dec\OneDrive\Desktop\PythonCode` (`velumix/forge-studio`).

### 1. Read the Specs & Completed Phase 1 Files First
Read:
- `AGENTS.md`
- `docs/ROADMAP.md` (Phase 2)
- `docs/phases/README.md`
- `docs/ARCHITECTURE.md` (Section 2.1 & 2.2)
- `docs/BLUEPRINT_DSL_SPEC.md` (Sections 2, 3, and 5 — heroic 3rd-person R15 standards, footprints, facade grammar, topology-first interiors, `forge.arch` SDK contract)
- `docs/BUILDING_PHILOSOPHY.md` (Vitruvian load paths, Entrance Transition, Compression & Release, 3rd-person scale exaggeration, expressive cantilevers/skybridges/curved glass/panoramic elevators)
- `docs/GAME_PERFORMANCE_SPEC.md` (Section 2, 4 & 5 — Hybrid Shell vs GPU-Instanced Kit tagging, Consolidated Real Transparent Glass, `Exterior` vs `Interior` grouping, `CanQuery`/`CanTouch`/`CastShadow` role metadata)
- `docs/GTA_REALISM_SPEC.md` (Sections 2 & 4 — tripartite depth reveals, facade asymmetry, rooftop greebles, curb-clustered street dressing, rear alley detail)
- Existing code: `forge/core.py`, `forge/geometry.py`, `forge/renderer.py`, `forge/viewport.py`, `forge/headless.py`.

### 2. Phase 2 Objective
Give Forge Studio a **true semantic architectural vocabulary** (`forge/ir.py` + `forge/arch/`) so complex, enterable, GTA-detailed multi-wing buildings and city blocks take **tens of lines of readable Python instead of 1,000+ lines of raw box arithmetic** — while preserving 100% compatibility with all existing plugins and Phase 1 tools/tests.

### 3. Required Deliverables
1. **Semantic Scene Graph (`forge/ir.py`)**
   - Implement the hierarchical IR: `SceneGraph -> Site -> Building -> Wing -> Story -> Zone/Room -> Elements`.
   - Support rich typed elements:
     - `SolidVolume`: `Block`, `Wedge`, `CornerWedge`, `Cylinder`, `Ball`, `ExtrudedPolygon`, `SweptProfile` with `material_id`, `role` (`exterior_shell`, `interior_wall`, `floor_slab`, `roof`, `trim`, `glass_opaque`, `glass_transparent`, `kit_instance`, `furniture`, `foliage`, `decal`), `merge_group`, and `instance_key` (enabling automatic GPU instancing detection for Phase 4!).
     - `BooleanCutout`: `DoorOpening`, `WindowOpening`, `ArchOpening`, `StairwellCutout` attached cleanly to host walls/slabs.
     - `InteractiveInstance`: Hinged/sliding doors (with hinge pivot & swing metadata), `PointLight`/`SpotLight`/`SurfaceLight` (with `shadows: bool` & clamped `range`), `SurfaceGui`/signage descriptors, `TrussPart`, `Beam`, `Seat`, `SpawnLocation`.
     - `CollisionPrimitive`: Semantic invisible `Block`/`Wedge` collider records generated alongside walkable floors, wall-around-opening segments, and staircases.
   - Include a zero-breakage `LegacySceneAdapter` (`SceneGraph.from_legacy_scene` and `SceneGraph.to_preview_parts`) so existing `plugins/*.py` and the Phase 1 renderer/headless pipeline work seamlessly!
2. **`forge.arch` Parametric SDK (`forge/arch/`)**
   - `forge/arch/footprint.py`: `Rect`, `RoundedRect`, `ChamferRect`, `LShape`, `UShape`, `HShape`, `Courtyard`, `Circle`, `Octagon`, `Polygon`, edge attachment solver (`attach(parent, edge, align, overlap, offset)`), and 2D inset/setback helpers.
   - `forge/arch/walls.py`: Hollow exterior & interior walls with **real registered openings**, tripartite Base/Shaft/Crown depth reveals (`0.6–1.2` stud recessed window bays, projecting sills, lintels/eyebrows, cornices, base plinth skirts), curtain walls, storefronts, balconies, arches, colonnades, and seeded facade life (blind drops, warm/cool room lights, downspouts).
   - `forge/arch/roofs.py`: `FlatParapet`, `TerraceParapet`, `Gable`, `Hip`, `Mansard`, `SteppedCrown`, `Dome`, `BarrelVault`, plus GPU-instanced rooftop engineering greebles (stair access bulkhead, clustered HVAC units & ducts, vents, water towers, skylights).
   - `forge/arch/interior.py`: Topology-first `FloorPlan` BSP zone splitter (`split: "x" | "z"` with zero double-wall overlap), automatic room-adjacency `connect(room_a, room_b)` doorway cutout + frame + interactive door generator, R15-compliant `Staircase` builders (`straight`, `l_turn`, `u_turn`, `grand_split`, `spiral` — enforcing `rise <= 1.2`, `run >= 1.1`, `headroom >= 6.0` and auto-cutting upper floor slabs!), `ElevatorShaft`, and wall-anchored modular `furniture` presets.
   - `forge/arch/site.py`: Multi-building parcel placement, roads, curbs, crosswalks, sidewalks, plazas, curb-clustered street dressing (lamps, hydrants, bollards, café tables/umbrellas with natural rotation jitter, planters, trees/palms), rear service alley dressing, and signage frames.
3. **Renderer & Viewport Primitive Upgrade (`forge/geometry.py`, `forge/renderer.py`, `forge/viewport.py`, `forge/window.py`)**
   - Add GPU meshes for `Wedge` and `CornerWedge` (and triangle-soup preview fallback for extruded polygons/arches) so Phase 2 geometry renders accurately in both the interactive viewport and `forge/headless.py`.
   - Support arbitrary `LightSpec` lists from `SceneGraph` (removing hardcoded magic part-name checks for lights) and add a **Collision Overlay** toggle (`show_collisions`) in the desktop UI & headless renderer so walkable collision hulls can be visually audited!
4. **Showcase Proof Plugin (`plugins/meridian_corner.py`)**
   - Build an enterable 4-story Art Deco / urban corner showcase building using `< 140` lines of `forge.arch` (recessed storefront lobby, café + lounge + stairwell, R15 U-turn stairs to upper floors, balconies, rooftop bulkhead & HVAC greebles, curb-clustered streetscape & rear alley detail) proving the SDK works cleanly end-to-end.

### 4. Verification & Exit Gate
- Add thorough unit & visual tests in `tests/test_ir.py` and `tests/test_arch.py` verifying:
  - Footprint attachment alignment (zero unintended seam gaps), BSP room partitioning (zero overlap, 100% wall-shared adjacency), R15 staircase dimensions & upper-slab stairwell cutouts, `Wedge`/`CornerWedge` bounds, and `LegacySceneAdapter` parity.
- Run `uv run python -m pytest -q` and `uv run ruff check .` until 100% green.
- Use `forge/headless.py` to render and visually inspect:
  1. `exterior_sheet` (all 4 sides including rear alley, street level, and `vice_city_golden` mood) of the showcase building,
  2. Per-floor `cut_y` interior cutaways confirming crisp rooms, doorways, and stairs,
  3. `show_collisions=True` overlay confirming clear doorways and smooth stair wedges.
- Mark Phase 2 complete in `docs/ROADMAP.md` and `docs/phases/README.md`, commit cleanly, and stop.

### 5. Handoff to Next Phase
Once Phase 2 is verified and committed, proceed next to **`docs/phases/phase-3.md`** (already created inside `docs/phases/`) to build the Declarative Architectural Blueprint DSL v2.0, surgical JSON/semantic patching (`forge_patch_blueprint`), and sandboxed hybrid plugin authoring (`forge_author_plugin`).
```
