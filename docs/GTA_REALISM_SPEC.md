# GTA-Grade Architectural Realism & Cinematic Visuals Specification

**Status:** Engineering & Art Direction Specification  
**Applies To:** `forge/arch/*`, `forge/blueprint/*`, `forge/textures/*`, `forge/renderer.py`, `forge/studio.py`  
**Goal:** Elevate Forge Studio buildings from "clean procedural blocks" to **lived-in, photorealistic, GTA V / GTA VI (Vice City / Los Santos)-caliber urban environments** that render beautifully in both Forge's ModernGL viewport and **Roblox Studio's Unified Realistic Lighting + PBR `SurfaceAppearance` pipeline** — while staying strictly within the mobile/PC performance budgets in [GAME_PERFORMANCE_SPEC.md](GAME_PERFORMANCE_SPEC.md).

---

## 1. Why Procedural Buildings Look "Fake" vs. Why GTA Looks Real

| Visual Dimension | Sterile Procedural Building | GTA V / GTA VI Realism Standard |
| --- | --- | --- |
| **Silhouette & Depth** | Flat walls with painted-on windows; empty flat roofs. | **Tripartite composition** (heavy base plinth, recessed rhythm shaft, detailed cornice + cluttered mechanical roof); `0.6–1.2` stud window reveals catching real sunlight shadows. |
| **Material Surface** | Uniform matte color + even roughness ("plastic toy look"). | **5-Layer "Sandwich" PBR Weathering**: macro sun-bleaching, roughness breakup (matte dust vs satin wear vs glossy wet puddles), cavity AO, bottom ground splash-back grime, and downward rain streaks below sills & ledges. |
| **Human Imperfection** | Identical curtains, identical window light, grid-locked props. | Randomized blind drops, warm (`2700K`) vs cool (`5000K`) room depth, slight natural prop rotation jitter (`±2°–8°`), varied awnings & signage wear. |
| **Ground & Roof Storytelling** | Bare sidewalk slabs and empty roof planes. | **Curb-clustered street dressing** (hydrants, meters, bollards, trash bins, café patios, storm grates, decals) + **rooftop engineering greebles** (HVAC chillers, ducts, roof bulkheads, water towers, vents, tar stains). |
| **Lighting & Atmosphere** | Flat gray default ambient; lifeless matte metals. | **Roblox Realistic Lighting** (`EnvironmentDiffuseScale = 1`, `EnvironmentSpecularScale = 1`), golden-hour atmospheric smog/haze (`Atmosphere.Haze = 1.8–2.2`), filmic `ColorCorrection`, thresholded `Bloom` (`1.1`), and wet-asphalt specular reflections. |

---

## 2. Pillar 1: Architectural Depth & Tripartite Proportion Rules

Realism starts with geometry that catches real sun and bounce shadows—even before textures load:

1. **Mandatory Tripartite Vertical Hierarchy (Base / Shaft / Crown)**
   - **Base (Ground Level, `0–16` studs):** Heavier structural material (limestone, cast concrete, rusticated stone), grounded `1.2–2.2` stud **base plinth / geometry skirt** hiding wall-to-sidewalk seams, recessed entry vestibules (`2.5–4.5` studs deep), storefront kickplates, brass kick-rails, and projecting fabric/metal awnings or marquees.
   - **Shaft (Upper Floors):** Deep **recessed window reveals (`0.6–1.2` studs)** — NEVER flush glass! Every bay includes a projecting **window sill (`+0.35` studs)**, **lintel/eyebrow sunshade (`+0.6–1.8` studs)**, and vertical structural rhythm (piers, pilasters, mullions, stringcourses).
   - **Crown (Roofline):** Molded projecting **cornice (`+1.0–2.2` studs)**, stepped parapet walls (`3.5–5.5` studs tall) with **beveled metal/stone coping caps**, and a populated rooftop plane.
2. **Facade Life & Asymmetry Pass (`forge.arch.walls`)**
   - Per-window deterministic seeded variation:
     - Blind drop height (`0%` open, `25%`, `50%`, `75%`, or asymmetric left/right curtains)
     - Interior lighting mix (`40%` warm residential `2700K–3200K`, `15%` cool office `4800K`, `45%` shaded dark blue-slate interior)
     - Secondary facade attachments (style-driven): projecting balconies with glass/iron railings, fire escapes on brick side/rear facades, wall-mounted conduit pipes & rain downspouts tucked into inside corners, window AC boxes on older residential wings.

---

## 3. Pillar 2: The 5-Layer "Sandwich" Procedural PBR Weathering Stack

Every architectural material in `forge/textures/` automatically executes a **5-layer Substance-inspired shader stack** controlled by two Blueprint parameters: `weathering` (`0.0` = brand-new luxury, `0.35` = authentic lived-in GTA default, `0.75` = weathered coastal/gritty) and `wetness` (`0.0` = dry, `0.5` = damp after rain, `0.9` = Vice City neon rainstorm):

1. **Layer 1 — Base Substrate & Micro-Relief:** Accurate masonry bond, stucco trowel noise, concrete formwork panels, or wood grain with per-brick/per-plank hue & tilt variation.
2. **Layer 2 — Macro Sun-Bleaching & Tonal Breakup:** Low-frequency world-scale noise (`16–48` stud wavelength) modulating brightness & warmth so large facades never look like a repeating tiled wallpaper.
3. **Layer 3 — Roughness Breakup (Anti-Plastic Pass):** Multi-scale roughness modulation (`±0.14`) so concrete, stucco, brick, and metal catch uneven, natural specular sheen across the surface instead of looking like uniform plastic.
4. **Layer 4 — Directional Gravity Weathering (Baked into Wall/Trim Bands):**
   - **Ground Splash-Back Grime (`V = 0.0 -> 0.18` on Ground-Floor Base Band):** Darkened moisture, urban soot, and mineral staining rising `1.5–3.0` studs up from the sidewalk (`Albedo * 0.65`, `Roughness + 0.12`).
   - **Rain-Runoff Streaks (`V = 0.82 -> 1.00` below Sills/Cornices):** Subtle vertical dark soot trails dripping downward from window sills, parapet coping caps, and HVAC mounts.
   - **Cavity AO & Edge Scuffing:** Darkened crevices/mortar + subtle brighter, rougher wear along exposed corners and door thresholds.
5. **Layer 5 — Dynamic Wetness & Puddle Mask (`wetness > 0.0`):**
   - Generates organic low-frequency puddle basins on `asphalt_road`, `limestone_paver`, and flat roofs:
     - Inside puddles: `Roughness -> 0.05–0.10` (mirror-crisp reflections of neon & sky!), `Albedo * 0.58` (physically accurate wet porous stone/asphalt darkening!), flattened micro-normal (`Normal -> (0.5, 0.5, 1.0)`).
     - Damp rims around puddles: smooth transition band (`Roughness 0.25–0.45`).

---

## 4. Pillar 3: Zero-Cost Urban Decals, Rooftop Greebles & Organic Street Dressing

### 4.1 Shared Urban Decal Atlas (`forge/textures/decals.py`)
One shared `1024×1024` PBR Decal Atlas (1 material draw call across an entire city block!) provides:
- **Street & Sidewalk Decals:** Asphalt crack patches, dark vehicle oil stains in parking bays, storm-drain grates along curbs, manhole covers, worn crosswalk stripes, subtle sidewalk grime rings under trash bins.
- **Wall & Alley Decals:** Rain drip stains under window sills, service-alley vent grilles, electrical warning placards, faded storefront promo posters, subtle brick graffiti/murals in alleyways.
- Emitted as thin, `CanCollide=false`, `CanQuery=false`, `CanTouch=false`, `CastShadow=false` quads offset `+0.025` studs from host surfaces (zero z-fighting!).

### 4.2 Rooftop Engineering Greeble Kit (`forge.arch.roofs`)
Auto-populated on flat/parapet roofs using **GPU-instanced shared kit meshes** (`RenderFidelity = Performance`, `CastShadow = false` on small vents):
- **Roof Access Bulkhead / Stair Penthouse** (anchored over the interior stairwell core!)
- **Clustered HVAC Chiller Units** + short galvanized duct bridges + electrical disconnect boxes
- **Exhaust Vent Mushrooms, Plumbing Vent Stacks, Satellite Dishes & Roof Drain Grates**
- Style-specific landmarks: **Cedar Water Towers** (brick/industrial/downtown), **Pergolas & Planter Lounges** (hotels/apartments), **Billboard Steel Trusses** (commercial strips).

### 4.3 Curb-Clustered Street Dressing (`forge.arch.site`)
Follows Rockstar's **"organic clustering"** rule—props anchor to real urban flow zones rather than scattering randomly:
- **Curb Spine (`0.8–2.5` studs from road edge):** Period-matched streetlamps (`28–40` stud spacing), fire hydrants near corners, parking meters along bays, bollards protecting corners/entrances, trash bins with subtle localized curb-gutter clustering, crosswalk curb ramps.
- **Storefront Apron (`1.5–6.0` studs from facade):** Sidewalk café tables + angled chairs (`±5°` organic jitter) + striped patio umbrellas, low masonry planters with multi-layered foliage + bark mulch, brass menu stands, recessed welcome mats.
- **Side / Rear Service Alley (`-Z` / side setback):** Dumpster enclosure, electrical meter bank + vertical conduit pipes, wall-mounted security cage lamp, rear metal fire door with concrete stoop & yellow safety bollards — ensuring the **back of every building looks just as authentic as the front!**

---

## 5. Pillar 4: Roblox Studio Cinematic Lighting & Post-Processing Presets

Even a AAA mesh looks dull under flat default Roblox lighting. Forge Studio exports an optional, ready-to-run **`LightingPreset.luau`** tailored to Roblox's **Unified Realistic Lighting** system (`LightingStyle = Realistic`, `PrioritizeLightingQuality = true`).

### Three Built-In GTA-Inspired Roblox Lighting Moods

| Property | `vice_city_golden` (GTA VI Sunset) | `los_santos_day` (GTA V Afternoon) | `neon_rain_night` (Wet Night City) |
| --- | --- | --- | --- |
| `LightingStyle` | `Realistic` | `Realistic` | `Realistic` |
| `PrioritizeLightingQuality` | `true` | `true` | `true` |
| `GlobalShadows` / `ShadowSoftness` | `true` / `0.15` | `true` / `0.12` | `true` / `0.18` |
| `ClockTime` / `GeographicLatitude` | `17.1` / `25.8` (Miami) | `14.5` / `34.0` (LA) | `22.2` / `25.8` |
| `Brightness` / `ExposureCompensation` | `3.0` / `0.22` | `3.3` / `0.25` | `0.85` / `0.15` |
| **`EnvironmentDiffuseScale`** | **`1.0`** *(bounce light!)* | **`1.0`** | **`0.85`** |
| **`EnvironmentSpecularScale`** | **`1.0`** *(PBR reflections!)* | **`1.0`** | **`1.0`** *(wet neon!)* |
| `Ambient` / `OutdoorAmbient` | `(52,40,48)` / `(182,136,120)` | `(48,46,44)` / `(168,154,136)` | `(22,24,38)` / `(30,36,62)` |
| `Atmosphere.Density` / `Offset` | `0.36` / `0.16` | `0.32` / `0.18` | `0.40` / `0.12` |
| `Atmosphere.Haze` / `Glare` | `2.0` / `0.55` | `1.7` / `0.40` | `2.2` / `0.25` |
| `Atmosphere.Color` / `Decay` | `(255,198,158)` / `(186,118,108)` | `(232,226,214)` / `(165,158,148)` | `(48,54,88)` / `(24,28,52)` |
| `ColorCorrection` (`Contrast`/`Sat`/`Tint`) | `0.18` / `0.14` / `(255,228,205)` | `0.16` / `0.10` / `(255,244,230)` | `0.22` / `0.16` / `(225,232,255)` |
| `Bloom` (`Threshold`/`Intensity`/`Size`) | `1.10` / `0.48` / `24` | `1.20` / `0.35` / `20` | `0.95` / `0.62` / `28` |
| `SunRays` (`Intensity`/`Spread`) | `0.20` / `0.72` | `0.14` / `0.65` | `0.0` (disabled) |

> **Why `EnvironmentSpecularScale = 1.0` & `EnvironmentDiffuseScale = 1.0` Are Mandatory:** Without both set to `1.0`, Roblox PBR metals (`brushed_brass`, `anodized_bronze`, `patina_copper`), reflective windows, and wet asphalt puddles lose environment cubemap reflections and fall back to flat dull gray.

---

## 6. Blueprint DSL Realism Controls (3 Lines for AI!)

To make GTA-grade beauty effortless for any AI client, Blueprint v2 exposes a compact `atmosphere` & `realism` block at the root of every project:

```json
"realism": {
  "mood": "vice_city_golden",
  "weathering": 0.35,
  "wetness": 0.45,
  "rooftop_greebles": "rich",
  "street_dressing": "lively",
  "decals": true,
  "back_alley_detail": true
}
```
- `weathering`: `0.0` (pristine) -> `0.35` (GTA lived-in default) -> `0.8` (gritty/aged)
- `wetness`: `0.0` (dry) -> `0.45` (post-rain puddles) -> `0.9` (wet night reflections)
- `rooftop_greebles`: `"none" | "minimal" | "standard" | "rich"`
- `street_dressing`: `"none" | "minimal" | "standard" | "lively"`
- `mood`: `"vice_city_golden" | "los_santos_day" | "neon_rain_night" | "overcast_coastal"` — automatically configures both **Forge Studio's ModernGL viewport** AND the exported **Roblox `LightingPreset.luau`** so what the AI inspects in `forge_render_views` closely previews the final cinematic Roblox look!
