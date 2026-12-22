# GitHub Copilot Instructions — Forge Studio

Forge Studio is a Python + PySide6 + ModernGL + MCP architectural creation engine, mesh compiler, and in-app PBR texture generator for Roblox Studio.

## Specification Documents
Read the relevant spec before implementing any v2 module:
- `docs/ARCHITECTURE.md` — High-level system architecture & directory layout
- `docs/BLUEPRINT_DSL_SPEC.md` — Declarative Blueprint DSL v2.0 & `forge.arch` SDK
- `docs/MESH_COMPILER_SPEC.md` — `manifold3d` CSG, `<= 18k`-tri auto-chunking, UVs, walkable collisions & `.glb` export
- `docs/TEXTURE_ENGINE_SPEC.md` — In-app procedural PBR texture & signage atlas engine
- `docs/AI_EXTENSION_SPEC.md` — MCP v2 tools, `ToolAnnotations`, headless `ImageContent` renders, live IPC & QA rules
- `docs/ROADMAP.md` — Phased milestones and exit gates

## Verification & Standards
- Run `uv run python -m pytest -q` and `uv run ruff check .` after changes.
- Keep existing `plugins/*.py` generators and baseline tests 100% green.
- Enforce Roblox hard caps: `<= 18,000` triangles per `MeshPart`, `1` material per `MeshPart`, OpenGL `+Y` normal maps, meters (`studs * 0.28`) `.glb` export, and invisible primitive collision proxies for walkable interiors.
- When using Forge Studio as an AI extension via MCP: build via Blueprint DSL (`forge_create_blueprint` / `forge_patch_blueprint`), inspect with `forge_render_views` (all sides + interior cutaways), pass `forge_audit_scene`, and finish with `forge_compile_and_export`.
