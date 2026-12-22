# Forge Studio v2 — Phased Implementation Prompts & Tracker

This folder contains the self-contained, execution-ready implementation prompts for every phase of **Forge Studio v2**. Each phase document chains directly into the next phase so an AI agent or engineer can execute cleanly one phase at a time with strict verification gates.

## Phase Overview

| Phase | Title | Status | Primary Specs | Prompt Document |
| --- | --- | --- | --- | --- |
| **Phase 0** | Repository Foundation, Deep Specs & Universal AI Packaging | ✅ Done | All `docs/*.md` | Completed in `main` |
| **Phase 1** | Visual Closed-Loop MCP, Cinematic Moods, Cutaways & Live Desktop Sync | ✅ Done | [AI_EXTENSION_SPEC.md](../AI_EXTENSION_SPEC.md), [GTA_REALISM_SPEC.md](../GTA_REALISM_SPEC.md) | [phase-1.md](phase-1.md) |
| **Phase 2** | Semantic Scene IR, `forge.arch` Parametric SDK & GTA Architectural Depth | ✅ Done | [BLUEPRINT_DSL_SPEC.md](../BLUEPRINT_DSL_SPEC.md), [BUILDING_PHILOSOPHY.md](../BUILDING_PHILOSOPHY.md), [GTA_REALISM_SPEC.md](../GTA_REALISM_SPEC.md), [GAME_PERFORMANCE_SPEC.md](../GAME_PERFORMANCE_SPEC.md) | [phase-2.md](phase-2.md) |
| **Phase 3** | Declarative Blueprint DSL v2.0, Surgical Patching & Hybrid Plugin Authoring | ✅ Done | [BLUEPRINT_DSL_SPEC.md](../BLUEPRINT_DSL_SPEC.md), [AI_EXTENSION_SPEC.md](../AI_EXTENSION_SPEC.md) | [phase-3.md](phase-3.md) |
| **Phase 4** | Production Mesh Compiler, GPU Instancing, Walkable Collisions & SLIM Export | ✅ Done | [MESH_COMPILER_SPEC.md](../MESH_COMPILER_SPEC.md), [GAME_PERFORMANCE_SPEC.md](../GAME_PERFORMANCE_SPEC.md) | [phase-4.md](phase-4.md) |
| **Phase 5** | In-App Procedural PBR Texture Engine, Trim Sheets, `TintMask` & Viewport PBR | ✅ Done | [TEXTURE_ENGINE_SPEC.md](../TEXTURE_ENGINE_SPEC.md), [GTA_REALISM_SPEC.md](../GTA_REALISM_SPEC.md), [GAME_PERFORMANCE_SPEC.md](../GAME_PERFORMANCE_SPEC.md) | [phase-5.md](phase-5.md) |
| **Phase 6** | Automated R15/Perf QA, City-Scale Composition, Lighting Presets & Installer | ✅ Done | [AI_EXTENSION_SPEC.md](../AI_EXTENSION_SPEC.md), [GAME_PERFORMANCE_SPEC.md](../GAME_PERFORMANCE_SPEC.md), [GTA_REALISM_SPEC.md](../GTA_REALISM_SPEC.md) | [phase-6.md](phase-6.md) |

## Verification

The [2.0.0 release review](../PHASE_6_REVIEW.md) includes the measured results, visual gallery and limits of the local checks.

## How to Use
1. Start a fresh session and paste (or point the agent at) the current `docs/phases/phase-N.md` prompt.
2. Require every exit gate (`pytest`, `ruff`, and visual/render proof) to pass before marking the phase ✅ Done in this table and [docs/ROADMAP.md](../ROADMAP.md).
3. Commit cleanly on `main` (or a phase branch), then continue directly with the next phase prompt linked at the bottom of the file.
