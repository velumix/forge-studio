# Phase 5 Prompt — In-App Procedural PBR Texture Engine, Trim Sheets, `TintMask` & Viewport PBR

> **Status:** Pending  
> **Prerequisites:** Phase 4 complete (`docs/phases/phase-4.md`)  
> **Next Phase:** [docs/phases/phase-6.md](phase-6.md) *(already created in `docs/phases/`)*

---

## Copy-Pasteable Agent Prompt

```markdown
You are implementing **Phase 5** of **Forge Studio v2** in `c:\Users\c0dec\OneDrive\Desktop\PythonCode` (`velumix/forge-studio`).

### 1. Read the Specs & Completed Phase 4 Files First
Read:
- `AGENTS.md`
- `docs/ROADMAP.md` (Phase 5)
- `docs/phases/README.md`
- `docs/TEXTURE_ENGINE_SPEC.md` (Full spec — Hybrid GPU/CPU baker, 24 architectural materials, ORM packing, signage & window atlases, Master Trim Sheet, `TintMask`, viewport PBR upgrade)
- `docs/GTA_REALISM_SPEC.md` (Sections 3 & 4.1 — 5-layer "Sandwich" weathering stack, wetness puddles, shared Urban Decal Atlas)
- `docs/GAME_PERFORMANCE_SPEC.md` (Section 3 — VRAM caps, Trim Sheets, `AlphaMode.TintMask`, opaque upper-floor window atlases)
- Existing code: `forge/compiler/*`, `forge/renderer.py`, `forge/glsl/object.frag`, `forge/studio.py`.

### 2. Phase 5 Objective
Generate studio-grade, seamless, GTA-weathered **PBR texture sets** (`ColorMap`, OpenGL `NormalMap`, `ORM` / `RoughnessMap` / `MetalnessMap`, `EmissiveMap`), **Master Architectural Trim Sheets**, **Urban Decal Atlases**, and **Dynamic Signage Atlases** directly inside Forge Studio — embedded in `.glb` exports and rendered 1:1 in Forge Studio's ModernGL viewport and Roblox `SurfaceAppearance`.

### 3. Required Deliverables
1. **Hybrid PBR Synthesis Engine (`forge/textures/`)**
   - `forge/textures/gpu_baker.py` & `forge/textures/cpu_baker.py`: Periodic seamless ModernGL offscreen FBO baker (`~3–8 ms` per `1024×1024` set) with deterministic vectorized NumPy CPU fallback + content-addressed disk cache (`data/texture_cache/`).
   - `forge/textures/materials.py`: Implement the **32-material hero architectural catalog** at `2048×2048` hero default (optional `4096×4096` showcase & `1024×1024` block tier) — including masonry, fluted stucco, cast concrete, limestone, travertine, veined marble, glazed ceramic tile, Shou Sugi Ban timber, brushed metals, **real transparent/fluted-frosted/stained-leaded/dichroic glass**, and pool water caustics — with the **5-layer GTA weathering stack** (`weathering`, `wetness` puddle mask, macro sun-bleaching, roughness breakup, ground splash-back grime, downward rain streaks, cavity AO) + `from_image.py` bespoke image-to-PBR map extractor.
   - `forge/textures/trim_sheet.py`: 6-band horizontal **Master Architectural Trim Sheet** + **`AlphaMode.TintMask`** grayscale reusable base maps (alpha channel isolates tintable faces from mortar/seams for 80–90% Roblox VRAM savings!).
   - `forge/textures/signage.py`: FreeType/Pillow dynamic **Signage & Marquee Atlas** generator (Color + Bevel Normal + Emissive halo — replacing hundreds of cylinder lettering parts with 1 quad!).
   - `forge/textures/windows.py`: Opaque reflective **4×4 Interior Window Atlas** (`Transparency = 0` + warm/cool curtains/blinds/emissive) for non-enterable upper skyscraper floors.
   - `forge/textures/decals.py`: Shared `1024×1024` **Urban Decal Atlas** (oil stains, asphalt cracks, manholes, storm grates, wall rain drips, vents, alley posters).
2. **Compiler & `.glb` / Open Cloud Integration (`forge/compiler/export.py`, `forge/studio.py`)**
   - Pack aligned `Color` (sRGB), OpenGL `+Y` `Normal`, `ORM` (`R=AO, G=Roughness, B=Metalness`), and `Emissive` textures directly inside `.glb` exports (preserving non-zero flat Metalness/Roughness maps so metals never turn plastic in Roblox!) and save unpacked PNGs in `textures/`.
   - Add optional **Roblox Open Cloud Assets API** uploader (`FORGE_ROBLOX_API_KEY`) in `forge/studio.py` to upload `.glb` models asynchronously and spawn the aligned `rbxassetid://` model + `_Overlay.luau` via StudioMCP when explicitly requested.
3. **ModernGL Viewport PBR Upgrade (`forge/renderer.py`, `forge/glsl/object.frag`)**
   - Bind generated PBR material sets via `GL_TEXTURE_2D_ARRAY` with mipmaps + 8x anisotropic filtering and Cook-Torrance GGX shading (using sampled albedo, tangent-space normals, roughness, metalness, AO, and emissive) while keeping sky, shadows, coastal wet reflections, bloom, and `cut_y` cutaways intact.

### 4. Verification & Exit Gate
- Add tests in `tests/test_textures.py` verifying seamless edge continuity, identical resolution across all maps in a set, calibrated albedo range (no clipped pure `#000000`/`#FFFFFF`), OpenGL `+Y` normal polarity, non-zero metallic channel preservation, `TintMask` alpha separation, cache hits, and `.glb` embedded texture roundtrip.
- Run `uv run python -m pytest -q` and `uv run ruff check .` until 100% green.
- Render and visually inspect a **`material_sheet`** macro + **`exterior_sheet`** (`los_santos_day`, `vice_city_golden`, `neon_rain_night` with `wetness=0.6`) confirming crisp normal relief, weathered masonry, wet puddle specular reflections, and glowing marquee signage.
- Mark Phase 5 complete in `docs/ROADMAP.md` and `docs/phases/README.md`, commit cleanly, and stop.

### 5. Handoff to Next Phase
Once Phase 5 is verified and committed, proceed next to **`docs/phases/phase-6.md`** (already created inside `docs/phases/`) to build the Automated R15/Performance QA Auditor (`forge_audit_scene`), City-Scale District Composer, Roblox Realistic Lighting Preset exporter, Desktop UX polish, and Universal MCP Extension Installer.
```
