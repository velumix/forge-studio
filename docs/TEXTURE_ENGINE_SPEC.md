# In-App Procedural PBR Texture & Signage Engine Specification

**Status:** Engineering Specification (Pre-Implementation)  
**Target Module:** `forge/textures/*`, `forge/renderer.py`, `forge/glsl/object.frag`  
**Mission:** Generate seamless, physically calibrated PBR texture sets (`ColorMap`, `NormalMap`, `RoughnessMap`, `MetalnessMap`, `EmissiveMap`) and crisp custom signage atlases **entirely inside Forge Studio** (zero Blender/Substance dependency), achieving 1:1 visual parity between the Forge desktop viewport and Roblox Studio `SurfaceAppearance`.

---

## 1. Dual-Engine Synthesis Architecture (GPU Fast Path + CPU Deterministic Fallback)

Forge Studio already ships with **ModernGL 3.3** and **NumPy/Pillow**. Rather than choosing between slow CPU loops or GPU-only fragility, `forge/textures/` uses a clean dual-path architecture:

1. **Primary Fast Path — Offscreen ModernGL GLSL Baker (`forge/textures/gpu_baker.py`)**:
   - Uses a standalone OpenGL 3.3 FBO with Multiple Render Targets (`MRT`: `layout(location=0)` Albedo+Height, `location=1` ORM [AO/Roughness/Metalness], `location=2` Emissive) plus a 2nd-pass periodic Scharr/Sobel height-to-normal shader.
   - Bakes a full **`1024×1024` 5-map PBR set in ~3–8 ms** (`2048×2048` in ~15–25 ms) — instantaneous even during interactive slider scrubbing!
   - All noise functions use **periodic torus-wrapped gradients (`mod(cell, period)`)** so every texture tiles seamlessly across `U` and `V` with zero edge seams.
2. **Deterministic CPU Fallback (`forge/textures/cpu_baker.py`)**:
   - Pure vectorized `numpy` + `Pillow` implementation for headless CI environments without a GPU driver, plus all **2D vector/typography atlases** (signage, marquees, storefront awnings, road markings, window-curtain atlases).
3. **Content-Addressed Disk & Memory Cache (`data/texture_cache/`)**:
   - Cache key: `sha256(generator_version + material_id + resolution + sorted_params_json)[:16]`.
   - Repeated builds, blueprint patches, and exports load cached PNGs in `< 2 ms`.

---

## 2. PBR Map Conventions & Roblox / glTF 2.0 Parity

Every generated texture set obeys strict color-space and channel contracts so assets look identical across Forge Studio, glTF viewers, and Roblox Studio:

| Output File / glTF Slot | Color Space | Channel Layout | Resolution Tiers |
| --- | --- | --- | --- |
| `*_Color.png` (`baseColorTexture`) | **sRGB** (8-bit RGB/RGBA) | Base albedo tinted by Blueprint palette + subtle `15–25%` cavity AO baked into grooves/mortar | `1024` (city block) / **`2048` (hero default)** / **`4096` (showcase)** |
| `*_Normal.png` (`normalTexture`) | **Linear** (8-bit RGB) | **OpenGL tangent-space (`+Y` up)**, neutral `(128, 128, 255)`, multi-scale periodic Scharr filter from float32 heightfield | Matched 1:1 with Color |
| `*_ORM.png` (`occlusionTexture` + `metallicRoughnessTexture`) | **Linear** (8-bit RGB) | **R = AO**, **G = Roughness**, **B = Metalness** (single packed image for `.glb`!) | Matched 1:1 with Color |
| `*_Roughness.png` & `*_Metalness.png` | **Linear** (8-bit L) | Unpacked grayscale maps for Roblox `SurfaceAppearance` inspection & custom scripts | Matched 1:1 with Color |
| `*_Emissive.png` (`emissiveTexture`) | **sRGB** (8-bit RGB) | Self-illuminated neon lettering, lit upper-floor windows, backlit frosted panels, marquee bulbs (`0,0,0` where unlit) | Matched 1:1 with Color |

### Hero Quality & Extensibility Architecture
- **Substance-Inspired Multi-Scale Node Graph**: Combines macro world-scale weathering, meso structural patterns (mortar joints, Voronoi cracks, warped FBM marble veins, brick chip masks, plank grain), and micro surface grain (brushed anisotropy, stone pitting, plaster trowel stipple) so textures stay tack-sharp even when a player walks right up to a wall!
- **Image-to-PBR Material Extractor (`forge/textures/from_image.py`)**: Allows Forge Studio (or an AI image tool) to feed in *any* seamless bespoke hero artwork (e.g., ornate stained glass, custom Art Deco frieze, hand-painted mural, exotic marble slab) and automatically synthesize physically calibrated **multi-frequency OpenGL Normal, Roughness, Metalness, and Cavity AO maps** aligned to the exact same pixel grid!

### Critical Roblox PBR Guardrails
- **Identical Grid Rule**: All maps bound to one `SurfaceAppearance` / glTF material MUST share exact pixel dimensions (`W × H`).
- **Non-Zero Flat Map Preservation**: If a material has constant metallic (e.g., `brushed_brass` with `Metalness = 0.92`), we ALWAYS emit a valid `MetalnessMap` / `ORM` blue channel (never omit or zero-fill it, which turns Roblox metals into matte plastic!).
- **Calibrated Dielectric Albedo**: Never bake pure `#000000` (clamp dark masonry/asphalt `>= sRGB 32` / linear `0.015`) or pure `#FFFFFF` (clamp white stucco/plaster `<= sRGB 235` / linear `0.83`) so Roblox Future lighting and shadows retain clean dynamic range.
- **Mipmap & Anti-Aliasing Safe Grout**: Mortar joints, panel reveals, and wood seams keep minimum width `>= 3 px` at `1024px` resolution so mipmapping at distance doesn't shimmer or vanish.

---

## 3. Launch Architectural PBR Material Catalog (24 Parametric Generators)

Every material accepts `tint` (hex color from the Blueprint palette), `wear` (`0.0–1.0`), `scale_studs` (world studs per UV tile), and `seed`:

| Family | Material ID | Tile (Studs) | Roughness Range | Metalness | Key Height/Normal Features |
| --- | --- | --- | --- | --- | --- |
| **Masonry** | `running_brick` | `8 × 8` | Brick `0.55–0.72`, Mortar `0.90` | `0.0` | Half-offset courses, recessed mortar, per-brick hue/tilt variation |
| **Masonry** | `flemish_brick` | `8 × 8` | `0.55–0.90` | `0.0` | Alternating stretcher/header bond for historic facades |
| **Masonry** | `ashlar_limestone` | `12 × 12` | `0.62–0.78` | `0.0` | Chamfered stone blocks, subtle fossil/grain pitting, crisp V-joints |
| **Masonry** | `travertine` | `10 × 10` | `0.42–0.65` | `0.0` | Horizontal sedimentary pores, honed satin polish |
| **Masonry** | `cast_concrete` | `12 × 12` | `0.72–0.88` | `0.0` | Formwork panel seams, tie-rod dimples, vertical water-streak wear |
| **Masonry** | `cmu_block` | `8 × 8` | `0.82–0.94` | `0.0` | Coarse aggregate bump, sharp mortar joints |
| **Facade** | `smooth_stucco` | `8 × 8` | `0.76–0.88` | `0.0` | Fine trowel micro-relief, warm tonal variation |
| **Facade** | `fluted_stucco` | `6 × 6` | `0.68–0.84` | `0.0` | Art Deco vertical/horizontal speed-line flutes & crisp grooves |
| **Facade** | `terracotta_ribbed` | `6 × 6` | `0.36–0.52` | `0.0` | Glazed ceramic sheen, vertical architectural ribs |
| **Facade** | `clapboard_siding` | `8 × 8` | `0.58–0.74` | `0.0` | Overlapping beveled horizontal boards + wood grain |
| **Roof/Site** | `standing_seam_metal` | `8 × 8` | `0.32–0.46` | `0.88` | Crisp raised vertical lock-seams + subtle oil-canning wave |
| **Roof/Site** | `patina_copper` | `8 × 8` | Copper `0.28`, Patina `0.74` | `0.92 -> 0.15` | Oxidized verdigris streaks pooling inside seam cavities |
| **Roof/Site** | `clay_barrel_tile` | `6 × 6` | `0.58–0.76` | `0.0` | Scalloped Mediterranean terracotta courses |
| **Roof/Site** | `asphalt_road` | `16 × 16` | `0.78–0.92` | `0.0` | Fine aggregate sparkle, subtle tire wear tracks, micro-cracks |
| **Roof/Site** | `limestone_paver` | `10 × 10` | `0.66–0.82` | `0.0` | Modular plaza paving grid with bevel joints & moss/dirt wear |
| **Interior** | `terrazzo_cream` | `8 × 8` | `0.22–0.34` | `0.0` | Polished speckled marble aggregate chips + brass divider strips |
| **Interior** | `hardwood_oak` | `8 × 8` | `0.34–0.50` | `0.0` | Staggered planks, directional wood fiber grain, beveled seams |
| **Interior** | `herringbone_wood` | `6 × 6` | `0.32–0.46` | `0.0` | 45° chevron/herringbone parquet for lobbies & suites |
| **Interior** | `subway_tile` | `4 × 4` | Tile `0.18`, Grout `0.88` | `0.0` | Glossy glazed ceramic bevel tiles |
| **Interior** | `smooth_plaster` | `8 × 8` | `0.78–0.86` | `0.0` | Clean interior matte paint with subtle roller stipple |
| **Metal** | `brushed_brass` | `4 × 4` | `0.24–0.36` | `0.95` | Directional brushed anisotropy normal/roughness streaks |
| **Metal** | `anodized_bronze` | `4 × 4` | `0.28–0.40` | `0.90` | Warm architectural curtain-wall mullion finish |
| **Metal** | `blackened_steel` | `4 × 4` | `0.36–0.52` | `0.88` | Industrial structural beam & railing finish |
| **Metal** | `champagne_aluminum` | `4 × 4` | `0.20–0.32` | `0.96` | Sleek modern luxury trim, soffit panels & elevator cabs |
| **Luxury/Hero** | `veined_marble` | `10 × 10` | `0.10–0.22` | `0.0` | Domain-warped Calacatta/Nero mineral veins + mirror-honed polish |
| **Luxury/Hero** | `glazed_ceramic_tile` | `4 × 4` | Tile `0.12`, Grout `0.85` | `0.0` | Rich emerald/cobalt/ivory undulating handmade ceramic glaze |
| **Luxury/Hero** | `shou_sugi_ban` | `6 × 6` | `0.55–0.78` | `0.0` | Charred Japanese cedar alligator-grain relief + satin wood sheen |
| **Luxury/Hero** | `woven_carpet` | `4 × 4` | `0.86–0.95` | `0.0` | Geometric hotel/lobby weave micro-normal + soft sheen breakup |
| **Glazing** | `architectural_glass` | `8 × 8` | `0.04–0.10` | `0.05` | True transparent refractive/reflective glazing with subtle pane wave normal |
| **Glazing** | `fluted_frosted_glass` | `4 × 4` | `0.22–0.38` | `0.04` | Vertical reeded/fluted translucent glass catching dramatic backlit glow |
| **Glazing** | `stained_leaded_glass` | `8 × 8` | Glass `0.10`, Lead `0.45` | `0.0 / 0.85` | Jewel-toned geometric/gothic leaded glass with raised metal came normals |
| **Glazing** | `dichroic_glass` | `8 × 8` | `0.06–0.14` | `0.35` | Iridescent color-shifting modern facade/canopy accent glazing |
| **Water** | `pool_water_caustic` | `8 × 8` | `0.04–0.08` | `0.02` | Translucent rippling pool/fountain water normal + caustic shimmer |

---

## 4. Specialized Procedural Atlases (Huge Geometry Savers!)

### 4.1 Dynamic Signage & Marquee Atlas (`forge/textures/signage.py`)
Currently, `plugins/_lettering.py` builds every letter (`AZURA`, `OASIS`, `HOTEL`) out of **20–40 individual cylinder/ball parts** (hundreds of parts per sign!).
- **v2 Atlas Approach**:
  - Renders arbitrary UTF-8 strings (any font weight, Art Deco geometric display, serif civic carving, neon tube glow, storefront awnings, street signs) using **Pillow + bundled OFL fonts** onto a crisp `1024×1024` (or `2048×512`) atlas:
    - `ColorMap`: Painted backing plate + letter face + subtle drop shadow / bevel highlight.
    - `NormalMap`: Raised 3D channel-letter bevel or carved V-groove stone inscription!
    - `RoughnessMap` / `MetalnessMap`: Metallic trim letters on matte backing.
    - `EmissiveMap`: Crisp bloom-ready neon core + soft halo spill onto the backing plate!
  - **Impact**: Replaces **600+ parts** with **1 quad (`2` triangles)** while supporting lowercase, numbers, punctuation, symbols, and icons! (3D physical lettering remains available as an opt-in hero option for close-up marquee shots.)

### 4.2 Non-Enterable Window-Interior Atlas (`forge/textures/windows.py`)
For upper floors of 20–60 story skyscrapers where `enterable = false`:
- Generates a `4×4` cell tileable atlas of **varied inhabited rooms** (warm lit curtains, lowered Venetian blinds, dark office ceilings, subtle floor lamps) with matched `ColorMap` + `EmissiveMap` + low-roughness specular reflection (`Roughness = 0.08`, **`Transparency = 0` opaque!**).
- Allows a 40-story tower to render rich evening city life on **1 batched opaque `MeshPart`** with **zero transparency overdraw** instead of hundreds of semi-transparent panes!

### 4.3 Master Architectural Trim Sheets & Roblox `AlphaMode.TintMask` (`forge/textures/trim_sheet.py`)
Per [GAME_PERFORMANCE_SPEC.md](GAME_PERFORMANCE_SPEC.md), VRAM is the #1 mobile crash bottleneck in Roblox cities:
- **Horizontal Trim Sheets (`1024×1024` / `2048×2048`)**: Packs 6 seamlessly tiling horizontal architectural bands (plinth/curb, molded cornice with baked bevel normals, window mullion/sill metal, louvers/railings, decorative Art Deco/classical frieze, roof flashing/caps) into **1 shared PBR material** covering ~80% of all building trim.
- **Roblox `SurfaceAppearance.AlphaMode = Enum.AlphaMode.TintMask` Mode**: Generates reusable neutral-grayscale base `ColorMap`s whose **Alpha channel masks tintable surfaces** (e.g., `Alpha = 255` on brick faces, `Alpha = 0` on neutral mortar joints). A 20-building city district can display 20 distinct color palettes via `SurfaceAppearance.Color` while storing **only ONE PBR texture set in GPU VRAM**!

### 4.4 5-Layer GTA "Sandwich" Weathering, Wetness Puddles & Urban Decal Atlas
Per [GTA_REALISM_SPEC.md](GTA_REALISM_SPEC.md), all architectural materials accept `weathering (0.0–1.0)` and `wetness (0.0–1.0)`:
- **5-Layer Procedural Stack**: Base substrate -> macro sun-bleaching noise -> multi-scale roughness breakup -> vertical ground splash-back grime + downward rain streaks below sills/cornices -> cavity AO & edge wear.
- **Wetness Puddle Mask**: On `asphalt_road`, `limestone_paver`, and flat roofs, organic puddle masks drop `Roughness` to `0.05–0.10`, darken wet albedo by `~40%`, and flatten micro-normals for Vice City / GTA post-rain neon reflections!
- **Shared Urban Decal Atlas (`forge/textures/decals.py`)**: One `1024×1024` PBR atlas (oil stains, asphalt cracks, manhole covers, storm grates, wall rain streaks, vent grilles, posters/stickers) placed as zero-collision `+0.025`-stud offset quads (`1` shared draw call across an entire city block).

---

## 5. Viewport PBR Upgrade (`forge/renderer.py` & `forge/glsl/object.frag`)

Currently, `forge/glsl/object.frag` computes hardcoded procedural noise on a single 512px `grain` texture for 16 integer `surface` IDs. To achieve **1:1 preview-to-Roblox fidelity** without sacrificing Forge Studio's blistering frame rate:

1. **Texture2DArray Material Binding**:
   - Pack all active scene PBR materials (`N <= 32`) into three OpenGL `GL_TEXTURE_2D_ARRAY` textures (`albedo_array`, `normal_array`, `orm_array`, `emissive_array`) at `512×512` (viewport preview) or `1024×1024` (high-res screenshot).
   - Keep `GL_LINEAR_MIPMAP_LINEAR` + anisotropic filtering (`8x`) so brick courses and fluted stucco look razor-sharp at oblique street-level angles!
2. **Tangent-Space Normal Perturbation & GGX PBR Lighting**:
   - Upgrade `object.frag` lighting from Blinn-Phong (`pow(dot(N, H), ...)`) to clean **Cook-Torrance GGX** using sampled `albedo`, perturbed `normal`, `roughness = orm.g`, `metalness = orm.b`, `ao = orm.r`, and `emissive` — while keeping Forge's gorgeous sky, coastal reflections, sunset bloom, and screen-space contact AO (`finish.frag`) intact!
3. **Section Cutaway Uniform (`uniform float cut_y`)**:
   - Add a 2-line clip check in `object.frag`: `if (cut_y > 0.0 && world.y > cut_y) discard;` (plus optional subtle floor-cut rim tint) so both the desktop **Floor Cutaway Slider** and the MCP **`render_views(cut_y=...)`** tool let users and AI inspect enterable interiors like an architectural doll-house!
