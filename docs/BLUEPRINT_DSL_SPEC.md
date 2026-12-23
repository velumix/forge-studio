# Blueprint DSL v2.0 & `forge.arch` SDK Specification

**Status:** Engineering Specification (Pre-Implementation)  
**Target Modules:** `forge/ir.py`, `forge/arch/*`, `forge/blueprint/*`  
**Design Principle:** *LLMs author architectural intent, topology, and rhythm — deterministic solvers compute exact coordinates, wall joints, boolean cutouts, and stair math.*

---

## 1. Why Topology-First Beats Raw Coordinates for AI

2024–2026 spatial reasoning benchmarks (`FloorplanQA`, FPVI) demonstrate a consistent failure mode in LLM-driven 3D generation: models produce plausible high-level architectural concepts, yet fail when computing raw `(x, y, z)` coordinates across dozens of adjacent rooms, balconies, and roof slopes—creating overlapping rooms, floating parapets, blocked doorways, and unwalkable stairs.

Forge Studio solves this with a **Two-Layer Hybrid Authoring System**:
1. **Declarative Blueprint DSL (`.forge.json` / YAML)** — Schema-validated via Pydantic v2. Uses **edge attachments**, **rhythmic facade bay grammars** (inspired by CGA Shape Grammars), and **BSP/grid floorplan subdivision** so zero gaps or overlaps can occur by construction.
2. **`forge.arch` Python SDK** — The exact same high-level geometric builder primitives invoked by the Blueprint compiler, exposed cleanly for bespoke custom landmarks (`plugins/*.py`) when an AI needs custom curves, asymmetric towers, or algorithmic facades beyond standard Blueprint fields.

---

## 2. Units, Axes & Roblox Humanoid Reference Standards

All Blueprint and `forge.arch` coordinates use **Roblox Studs** (matching existing Forge Studio plugins and Roblox Studio):
- **Right-Handed Y-Up** (matching Roblox Studio & glTF 2.0): `+X` = East/Right, `+Y` = Up, `+Z` = South/Front (facing street/camera).
- **Scale Conversion**: `1 stud = 0.28 meters` (`1 meter = 25/7 ≈ 3.5714 studs`). The `.glb` compiler automatically multiplies by `0.28` for meter-unit glTF 2.0 export (see [MESH_COMPILER_SPEC.md](MESH_COMPILER_SPEC.md)).
- **Roblox R15 + Third-Person Camera Architectural Standards** *(see [BUILDING_PHILOSOPHY.md](BUILDING_PHILOSOPHY.md) Section 3 — scaled ~1.3×–1.5× over real-world metric so Roblox's orbiting 3rd-person camera never snags or feels claustrophobic)*:
  | Element | Hard Minimum (Studs) | Heroic 3rd-Person Default (Studs) |
  | --- | --- | --- |
  | R15 Standing Avatar Bounding Box | `2.0 W × 5.0 H × 1.0 D` | Clearance capsule `2.5 × 5.5 × 2.5` |
  | Interior Doorway Clear Opening | `4.5 W × 7.5 H` | **`5.5 W × 8.5 H`** (double entry: **`10.0 W × 9.5 H`**) |
  | Corridor / Hallway Clear Width | `5.0 W` | **`6.5–8.5 W`** |
  | Standard Enterable Story Height | `10.5` | **`11.5–13.0`** (public lobby/atrium: **`16.0–22.0`**) |
  | Exterior Wall Thickness | `0.8` | `1.0–1.5` (interior partitions: `0.5–0.75`) |
  | Floor Slab Thickness | `0.6` | `0.8–1.2` |
  | Stair Step Rise / Tread Run | Rise `<= 1.2`, Run `>= 1.1` | Rise `0.75–0.9`, Run `1.2–1.5`, Width **`5.5–7.0`** |
  | Stair Headroom Clearance | `6.5` | **`8.0+`** |
  | Balcony / Guardrail Height | `3.2` | `3.5–3.8` |

---

## 3. Blueprint DSL v2.0 Complete Structure

### 3.1 Top-Level Document
```json
{
  "schema_version": "2.0",
  "name": "Grand Meridian Hotel",
  "seed": 42,
  "style": "art_deco",
  "site_context": "waterfront",
  "palette": {
    "primary": "#F5ECD9",
    "secondary": "#E2A68C",
    "trim": "#D6B16A",
    "accent": "#1E6F78",
    "roof": "#3A4E59",
    "glass": "#4B7E94",
    "interior_wall": "#F2EFE9",
    "interior_floor": "#C9B79C"
  },
  "materials": {
    "primary": "fluted_stucco",
    "secondary": "running_brick",
    "trim": "brushed_brass",
    "accent": "terracotta_ribbed",
    "roof": "patina_copper",
    "glass": "architectural_glass",
    "interior_wall": "smooth_plaster",
    "interior_floor": "terrazzo_cream"
  },
  "site": { ... },
  "buildings": [ ... ],
  "signage": [ ... ],
  "realism": {
    "mood": "vice_city_golden",
    "weathering": 0.35,
    "wetness": 0.45,
    "rooftop_greebles": "rich",
    "street_dressing": "lively",
    "decals": true,
    "back_alley_detail": true
  },
  "lighting": { "default_time": "day", "interior_warmth": 2900 }
}
```
*(See [GTA_REALISM_SPEC.md](GTA_REALISM_SPEC.md) for the exact weathering stack, curb-clustered street dressing, rooftop greebles, and Roblox Realistic Lighting mood presets driven by the `realism` block.)*

With `realism.interior_fitout` enabled, `realism.hero_props` defaults to `true` for fitted rooms. Set it to `false` to use the simpler pillows and arcade cabinets with the compact print atlas. The detailed pillows use precomputed cloth shapes, so Forge requires no Blender installation at runtime.
- **Style Presets (`style`)**: Supply coherent defaults for wall thickness, bay spacing, cornice depth, window proportions, muntin profiles, and roof crowns. Any explicit field overrides the preset.
  - Built-in styles: `art_deco`, `modern_glass`, `beaux_arts`, `brutalist`, `brownstone`, `industrial_loft`, `civic_classical`, `japanese_commercial`, `mediterranean`, `gothic_revival`.

### 3.2 Multi-Wing Massing & Attachment Grammar
Complex buildings are composed of **Wings** attached relative to each other — never by guessing coordinates!

```json
"wings": [
  {
    "id": "main_tower",
    "footprint": {
      "shape": "rounded_rect",
      "width": 64,
      "depth": 36,
      "corner_radius": 6
    },
    "origin": [0, 0],
    "stories": [ ... ],
    "roof": { "type": "stepped_crown", "tiers": 3, "spire": true }
  },
  {
    "id": "east_annex",
    "footprint": { "shape": "rect", "width": 28, "depth": 24 },
    "attach": {
      "to": "main_tower",
      "edge": "east",
      "align": "back",
      "overlap": 1.0,
      "offset": 0
    },
    "stories": [ ... ],
    "roof": { "type": "terrace_parapet", "railing": true, "pergola": true }
  }
]
```

**Supported Footprint Shapes (`forge.arch.footprint`)**:
- `rect` (`width`, `depth`)
- `rounded_rect` (`width`, `depth`, `corner_radius`, `corner_segments`)
- `chamfer_rect` (`width`, `depth`, `chamfer`)
- `l_shape` / `u_shape` / `h_shape` / `courtyard` (outer width/depth + wing depth)
- `polygon` (arbitrary 2D CCW stud vertex list `[[x, z], ...]` — supports diagonal corners, octagons, bay projections, and curved arcs via `arc_to` control points)
- `circle` / `ellipse` / `octagon` (rotundas, silos, observation towers, domes)

**Attachment Edges & Alignment**:
- `edge`: `"north"` (`-Z`), `"south"` (`+Z`), `"east"` (`+X`), `"west"` (`-X`), `"top"` (stacks a setback penthouse/tower cleanly onto a parent wing's roof!).
- `align`: `"center"`, `"front"`, `"back"`, `"left"`, `"right"`.
- `overlap`: Positive stud overlap (default `wall_thickness`) guarantees watertight `manifold3d` boolean welding with zero hairline seam leaks!

### 3.3 Story Stacks & CGA-Inspired Facade Grammar
Each wing defines a vertical stack of `stories` (single story or `repeat` group with optional `setback`):

```json
"stories": [
  {
    "id": "ground_lobby",
    "height": 15,
    "enterable": true,
    "facade": {
      "default": {
        "pattern": ["pier", "storefront", "storefront", "pier"],
        "reveal_depth": 1.2,
        "base_plinth": 1.5,
        "cornice": { "projection": 1.4, "height": 1.0 }
      },
      "south": {
        "pattern": ["pier", "storefront", "grand_entry", "storefront", "pier"],
        "marquee": { "depth": 6.5, "width": 22, "text": "MERIDIAN", "neon": true }
      }
    },
    "interior": { ... }
  },
  {
    "id": "guest_floors",
    "repeat": 5,
    "height": 10.5,
    "setback": { "north": 0, "south": 2, "east": 2, "west": 2 },
    "enterable": true,
    "facade": {
      "default": {
        "bay_width": 8.0,
        "bay_type": "recessed_window",
        "window_ratio": [0.68, 0.62],
        "mullions": { "cols": 2, "rows": 1, "transom": true },
        "balcony": { "every_n_bays": 2, "depth": 3.5, "railing": "vertical_bars" },
        "stringcourse": true,
        "eyebrow_ledge": 1.4
      }
    },
    "interior": { "template": "hotel_corridor_floor" }
  }
]
```

**Supported Facade Bay Types**:
- `solid` (blank masonry/concrete with optional rustication/pilasters)
- `window` / `recessed_window` / `arch_window` / `porthole` / `ribbon_window` / `curtain_wall`
- `storefront` (full-height recessed glazing + kickplate + transom)
- `entry` / `grand_entry` / `colonnade_entry` (automatic exterior cutout + recessed vestibule + interactive hinged/revolving door)
- `garage_bay` (sectional overhead door + lintel + bollards)
- `loggia` / `balcony_bay` (recessed or cantilevered slab + railing + French door opening)
- `pier` / `pilaster` / `buttress` (structural vertical accent)

### 3.4 Topology-First Enterable Interior Floorplan Grammar
Rather than manual room coordinates, each enterable story uses **Zone Subdivision + Connectivity**:

```json
"interior": {
  "partition_thickness": 0.6,
  "ceiling_lights": "auto_grid",
  "bedside_lights": true,
  "layout": {
    "split": "z",
    "ratios": [0.35, 0.20, 0.45],
    "zones": [
      {
        "split": "x",
        "ratios": [0.5, 0.5],
        "zones": [
          { "id": "cafe", "program": "cafe", "floor": "hardwood_oak", "furnish": true },
          { "id": "lounge", "program": "lounge", "floor": "terrazzo_cream", "furnish": true }
        ]
      },
      { "id": "corridor", "program": "hallway", "floor": "terrazzo_cream" },
      {
        "split": "x",
        "ratios": [0.28, 0.44, 0.28],
        "zones": [
          { "id": "stair_west", "program": "stairwell" },
          { "id": "atrium", "program": "lobby", "double_height": false, "furnish": true },
          { "id": "office", "program": "office", "furnish": true }
        ]
      }
    ]
  },
  "connections": [
    { "from": "atrium", "to": "corridor", "type": "archway", "width": 10 },
    { "from": "corridor", "to": "cafe", "type": "double_door", "interactive": true },
    { "from": "corridor", "to": "lounge", "type": "open_casing", "width": 8 },
    { "from": "corridor", "to": "stair_west", "type": "door", "interactive": true },
    { "from": "corridor", "to": "office", "type": "door", "interactive": true }
  ],
  "vertical_cores": [
    {
      "room": "stair_west",
      "type": "u_turn_stair",
      "connects_stories": [0, 5],
      "railing": true,
      "auto_cut_slabs": true
    }
  ]
}
```

**Why This Works Effortlessly for AI**:
1. **Zero Overlap / Zero Gaps**: Recursive `split: "x" | "z"` partitions the exact inner wall bounds of the wing/story into touching rectangles. Shared boundaries emit **one single partition wall** (zero double-wall z-fighting!).
2. **Automatic Wall-Edge Adjacency**: `connections: [{"from": "corridor", "to": "cafe"}]` locates the exact shared wall segment between those two rooms, verifies sufficient length (`>= door_width + 1.0`), registers a real `BooleanCutout` in both the visual CSG mesh AND the invisible collision wall, and places the jamb/frame/interactive door leaf!
3. **Automatic Multi-Story Slab Cutouts**: `vertical_cores` (`straight_stair`, `l_turn_stair`, `u_turn_stair`, `grand_split`, `spiral_stair`, `elevator_shaft`, `atrium_void`) automatically cut the matching floor-slab opening on every spanned story, compute R15-compliant step rise (`<= 1.0` stud) and run (`>= 1.25` studs), add handrails, and emit smooth `Wedge` stair colliders!
4. **Wall-Anchored Furnishing**: `furnish: true` or explicit `furniture: [{"preset": "reception_desk", "wall": "north", "offset": 0, "facing": "south"}]` places furniture cleanly inside room bounds without ever clipping through doors or windows!
5. **Non-Enterable Tower Optimization**: Upper stories can set `"enterable": false` (e.g., floors 4–30 of a skyscraper) to automatically switch to ultra-lightweight exterior shells with procedural interior-depth window atlases — keeping total triangles tiny even on 50-story towers!

### 3.5 Roofs, Site & Multi-Building City Blocks
- **Roofs (`forge.arch.roofs`)**: `flat_parapet`, `terrace_parapet`, `gable`, `hip`, `mansard`, `shed`, `stepped_crown`, `dome`, `barrel_vault`, `sawtooth_industrial`. Optional rooftop props: `hvac_units`, `water_tower`, `skylights`, `solar_array`, `helipad`, `rooftop_garden`, `spire`.
- **Site & Districts (`forge.arch.site`)**:
  - `parcels`: Place multiple buildings onto named parcels along a street grid with automatic sidewalk/curb alignment (`front_setback`, `side_setback`).
  - `roads`: Auto-generates asphalt, curbs, double-yellow/dashed lane markings, crosswalks, streetlights, and sidewalks.
  - `plazas` & `parks`: Stepped plinths, fountains, planters, benches, trees (`oak`, `palm`, `cypress`, `hedge`), and walkways.
- **Signage**: `marquee`, `vertical_blade`, `fascia_sign`, `monument_sign`, `billboard` — rendered cleanly onto UV-mapped PBR/Emissive atlases (see [TEXTURE_ENGINE_SPEC.md](TEXTURE_ENGINE_SPEC.md)) or optional 3D neon tubes.

---

## 4. Surgical Patching Protocol (`patch_blueprint`)

AI should never rewrite a 250-line JSON document to change one wing or roof. `patch_blueprint` supports two clean modes:
1. **Standard RFC 6902 JSON Patch** (`op`: `add` | `replace` | `remove` | `move` | `copy`) against any Blueprint path.
2. **High-Level Semantic Actions** (even easier for LLMs):
   - `set_story_count(building_id, wing_id, story_id, repeat)`
   - `add_wing(building_id, wing_spec)`
   - `update_facade(building_id, wing_id, story_id, side, facade_patch)`
   - `add_connection(building_id, wing_id, story_id, from_room, to_room, door_type)`
   - `swap_material(slot, material_id)` / `update_palette(updates)`
   - `set_roof(building_id, wing_id, roof_spec)`

Every patch validates via Pydantic, records an undo snapshot, recompiles the `SceneGraph`, and pushes a live IPC reload to the open Forge Studio desktop window.

---

## 5. `forge.arch` Python SDK Contract (For Bespoke Landmarks)

For iconic one-off buildings that require custom algorithms (twisting towers, parametric bridges, gothic cathedrals, organic pavilions), AI authors a standard plugin using `forge.arch`:

```python
from forge.arch import Building, Footprint, Roof, Site, Staircase, WallSpec
from forge.ir import SceneGraph

def build_custom_museum(seed: int = 42) -> SceneGraph:
    g = SceneGraph(name="Modernist Museum", site_context="urban")
    site = Site(g, width=160, depth=120).add_road("south").add_plaza(steps=3)

    b = Building(g, id="museum", style="modern_glass")
    rotunda = b.add_wing("rotunda", Footprint.circle(radius=26), origin=(0, 0))
    lobby = rotunda.add_story(height=18, enterable=True)
    lobby.facade(WallSpec.curtain_wall(bays=16, mullions="bronze"))
    lobby.cut_opening("south", width=12, height=11, kind="revolving_door")

    east = b.add_wing("gallery_east", Footprint.rect(48, 28), attach=("rotunda", "east", "center"))
    east.add_stories(count=2, height=14, enterable=True, setback=2.0)
    east.set_roof(Roof.sawtooth_skylight(bays=6, material="standing_seam_zinc"))

    b.add_staircase(Staircase.spiral(center=(0, 0), radius=6.5, from_story=0, to_story=2))
    return g
```

Notice how **15 lines of `forge.arch`** replace **1,000+ lines of raw `scene.box()` math** AND automatically produce:
- Watertight CSG geometry with real openings,
- Semantic material grouping,
- Clean `<= 18k`-tri `MeshPart`s + PBR UVs,
- Walkable R15 invisible collision hulls, and
- Discrete interactive doors & lights!
