# Forge Studio 2.0

Design an enterable building or a streetscape using a JSON or YAML blueprint, the Python architecture SDK, or an MCP client. Inspect the floors, check walking routes, and compile a textured GLB with a separate Roblox collision and interaction overlay.

![Grand Meridian Hotel in the Forge renderer at golden hour](docs/gallery/grand_meridian_hotel.png)

## Explore the showcases

In the desktop editor, choose **Build → New from showcase** and name the new project. The gallery creates a copy and leaves the source file untouched.

| Blueprint | What to inspect |
| --- | --- |
| [Grand Meridian Hotel](examples/grand_meridian_hotel.forge.json) | Enter from the marquee, cross the lobby into either wing, then follow the return stairs through three guest floors. |
| [Civic Library](examples/civic_library.forge.json) | Six columns frame the main entry. A central stair connects furnished reading rooms beneath a ribbed dome. |
| [Vice Downtown Block](examples/vice_downtown_block.forge.json) | Four buildings share sidewalks, roads and a street corner. Enter the ground floors. The upper floors use opaque window atlases for distance detail. |

[Library preview](docs/gallery/civic_library.png) · [Night street preview](docs/gallery/vice_downtown_block.png) · [Measured results and web review](docs/PHASE_6_REVIEW.md)

## Inspect the geometry up close

Open a blueprint and use **Build → Model detail**. **Beveled exterior details** rounds street-level trim and adds architectural profiles to supported roofs, entrances and arches. **Interior finishes and furniture** adds fitted woodwork, ceiling trim and shaped furniture in furnished rooms. Toggle either setting to compare from the same camera position. Undo and redo work before saving. All three showcases enable both settings. Older blueprints retain their previous settings until you opt in.

The same switches are available to MCP clients through `forge_patch_blueprint` with a `set_realism` edit.

```json
{"op":"set_realism","updates":{"exterior_bevels":true,"interior_fitout":true}}
```

In the Python SDK, edge radii use studs in the part's local coordinates. A single segment produces a chamfer. An axial profile can round the corners of a thin slab and add a smaller bevel along both rims.

```python
from forge.arch import Bevel
from forge.ir import SceneGraph

site = SceneGraph().site
site.box("Stone top", 0, 3.55, 0, 9, 0.26, 3, "E7D8C3", "Marble",
         bevel=Bevel(0.81, "y", rim=0.065, segments=7), role="furniture", collide=True)
site.revolve("Baluster", (6, 0, 0), [(0.45, 0), (0.5, 0.2), (0.38, 3), (0.43, 3.2)],
             "D4BE97", "Limestone", segments=64, role="trim")
```

Beveled boxes retain rectangular collision proxies. Cut openings in the structural wall and add the detailed trim separately. Turned profiles use increasing heights and positive radii. Add explicit primitive colliders to turned objects that block movement. Use **Build → Compile & Export** for the mesh geometry.

Run `uv run python -m tests.render_detail` for sixteen 1920×1080 views in `artifacts/renders/`. To compare edits, render once with `--label before`, make the changes and rerun with `--label after`. Repeat `--view` to select several angles.

| Camera | Details to check |
| --- | --- |
| `--view counter` | Curved reception desk, guest ledger, mail slots and brass trim |
| `--view canopy` | Hotel entrance, pitched café umbrellas, stone planters and flowering shrubs |
| `--view planter --view palm --view indoor` | Cupped hibiscus flowers, trailing myrtle, coconut palm crowns and the lounge planter |
| `--view oak --view cypress` | Library shade trees, hedges and ground cover |
| `--view reading` | Lamp pivots, curved green shades, open books and page edges |
| `--view portico` | Library arches, limestone joints and planted forecourt |
| `--view bistro` | Upholstered chair backs, hollow cups, handles and folded napkins |

For a palm beside an entrance, set `"detail": true` on the palm in the blueprint's tree list. This gives the crown 17 fronds with 816 modeled leaflets. The compact version uses 9 fronds with 150 leaflets for more distant trees. Changing palm detail preserves the seeded placement of neighboring plants.

Street oaks carry clusters of leaves at the branch tips and forks. The planter uses curved myrtle shoots and individual cupped blossoms with stems and projecting stamens. These plants share a single `spray_atlas` with the cypresses. Its color map uses alpha to cut gaps between leaves. The overlay sets this material to `AlphaMode.Transparency` with mesh transparency at zero. If you see solid rectangles in Studio, check that the importer retained the alpha channel and the overlay ran on the imported model. In Blender Cycles, allow 64 transparent bounces for close views through dense crowns.

The exporter keeps full-size source maps in `textures/` beside the GLB and may reduce embedded maps to meet the import budget. The overlay restores one representative tint per textured batch if Studio discards vertex color. Fine color differences within a batch can look different in Studio.

## Start on Windows

Double-click **Forge Studio.cmd**. The workspace already has a Python environment. On a fresh checkout, the launcher uses `uv` and `uv.lock` to install dependencies. The 3D viewport requires OpenGL 3.3 and a graphics driver that supports it.

From the project directory in PowerShell, you can also use these commands.

```powershell
uv sync --frozen
uv run python -m forge
```

Use `uv run python -m forge --offline` to skip the initial Studio check. The refresh button remains available.

## Keep your session open

On Windows, **Close** and **Minimize** hide Forge in the notification area. Click the orange Forge icon near the clock or launch **Forge Studio.cmd** again to return to the same editor. Windows may put the icon under the chevron. Each project database gets its own session. Use `& ".\Forge Studio.cmd" --tray` in PowerShell to start with the editor hidden.

- The current project, camera, unsaved edits and undo history stay in memory. Project polling pauses while hidden and resumes when you reopen Forge. A Studio send already in progress can finish in the background.
- **Ctrl+R** or **Reload generators and tools** in the tray menu picks up local Python add-on changes. A failed import or incompatible edit leaves the working version in place. Check **Activity** for details.
- Right-click the tray icon and choose **Quit Forge Studio**, or press **Ctrl+Q** in the editor. Forge asks about unsaved edits before exiting. Save with **Ctrl+S** to keep changes across restarts. On systems without a tray, closing the window exits normally.

## First project

1. Start with **Hotel Azura** for a single Miami hotel or **Ocean Drive** for three hotels along a palm-lined boulevard. Drag to orbit, right-drag to pan, and scroll to zoom. Press **F** to reset the camera or **F11** to hide both sidebars. The person icon moves to street level. The light button cycles three moods. Choose a specific one in **Build → Mood Selector**.
2. Change the floors, palette or seed. **Parts** searches by name or material and sorts by column. **Luau** shows the source generated for the current model at the origin.
3. **Ctrl+Shift+S** saves a copy. **Ctrl+S** updates the current project. **Ctrl+N** creates a project using the selected generator's defaults. Changing generator replaces the current design in memory. Undo with **Ctrl+Z** and redo with **Ctrl+Y**.
4. Use **Save preview** for a PNG without interface controls, **Scene report** for bounds and material counts, or **Ctrl+E** for a standalone Luau file.

Projects live in `data/projects.db`. SQLite stores the generator ID, parameters, palette and seed. Keep the corresponding Python plugins with your database. Changes to generator code can change the geometry of saved projects. Export Luau to preserve an exact build. To use a different database, set `FORGE_DB` for both the desktop app and the optional MCP server.

The two original Miami designs draw on [Miami Beach Art Deco architecture](https://mdpl.org/design-style/art-deco-design-style/). The default models are ready to import as [Hotel Azura](artifacts/roblox/Hotel%20Azura.rbxm) and [Ocean Drive](artifacts/roblox/Ocean%20Drive.rbxm). The same folder contains their Luau sources. The other sample projects are **Cedar Heights**, **Harbor District** and **Willow Park**.

## Inspect and compile

1. Use **Build → Floor Cutaway** to slice at a world height in studs. Toggle **Collision Hull Overlay** to see the walkable geometry and inspect gaps around doors. These controls affect the preview only.
2. Run **Build → Run Architectural & Perf QA** with **Ctrl+Shift+A**. Open **Activity** to review timestamped project changes, diagnostics and suggested fixes. The twelve checks use architectural metadata when available. A legacy list of parts cannot establish room connectivity.
3. Choose **Build → Compile & Export** with **Ctrl+Shift+E**. Forge works on a snapshot in a background thread, so editing can continue. Desktop builds stop at preflight errors. Each export has its own directory under `artifacts/exports/`. The build log includes the path. The manifest records the post-build audit, mesh counts, triangles, output paths and estimated budgets.
4. For a local Studio import, import all listed GLBs at the origin with **Meter** units and keep mesh names intact. If there are several files, group the imported models under one Model. In Edit mode, select the imported Model and run the generated `*_Overlay.luau` once in the Command Bar. Move the assembled model only after applying the overlay. The separate `LightingPreset.luau` changes place-wide lighting and is optional. Check Studio warnings, materials, walkability and render statistics before publishing.

Blueprint `batch_mode` defaults to `hybrid`, which reuses identical mesh definitions. For fewer imported instances on single landmarks, `static` combines repeated shapes and shares some finishes on small props. Authored PBR materials stay separate. Full source PNGs are in `textures/`. Embedded copies can be smaller to fit the GLB budget. The optional Python `forge.studio.publish_bundle` helper requires explicit confirmation, an Edit-mode target and a configured `FORGE_ROBLOX_API_KEY`. Ordinary builds stay on disk.

## Send a model to Studio

Enable **Studio as MCP server** in Studio's Assistant settings and open a place in Edit mode. Use the refresh icon beside **Roblox MCP**. The green indicator shows a place detected on the last check. Forge opens a new local stdio session for each action. See [Roblox's connection guide](https://create.roblox.com/docs/studio/mcp) for setup.

**Send to Studio** opens a review dialog. Choose the target and enter the position in studs. Select an empty location because the default origin can overlap existing geometry. **Insert model** rechecks the selected place and its mode, then builds one new anchored model in Workspace. Duplicate names receive a numeric suffix. Each folder holds at most 500 parts. Inspect Explorer before retrying a timed-out send. Forge does not automatically save or publish the place.

The five original generators create static exterior models. **Send to Studio** uses the classic part-based workflow. Use the compiled bundle above for textured meshes and interactive interiors. Exports include the structures, landscaping, materials, neon and local lights. The sky, distant skyline, added surroundings, reflections and glow in the viewport are preview effects. Use the buildings icon to hide the surrounding scenery. Your Studio place controls its lighting and environment.

The app uses the installed Roblox launcher on Windows or the standard macOS app path. `FORGE_STUDIO_MCP` can point to a specific local StudioMCP executable.

## Add a generator

Save a file such as `plugins/steps.py` and press **Ctrl+R**. Plugin filenames are persistent IDs. Only install trusted Python code. The desktop and MCP server import generators as normal Python modules. Restart a separate MCP server to pick up changes there.

```python
from forge.core import Control, Plugin

def build(scene, palette, *, seed, count):
    for i in range(count):
        height = 1 + i
        scene.box("Step", 0, height / 2, 2 * i, 8, height, 2, palette[0], "Concrete")

plugin = Plugin("Steps", "stack", {"count": Control("Steps", 6, 1, 24)}, build)
```

`scene.box` takes name, center X/Y/Z, width, height, depth, six-digit RGB hex color and optional Roblox material. Optional keywords include `shape="Block"` (also `"Cylinder"` or `"Ball"`), `rotation=(0, 30, 0)` in XYZ degrees and `transparency=0.25`. Use `scene.rod(name, start, end, diameter, color)` to span two points. Stay within 10,000 parts and use a local `random.Random(seed)` for repeatable variation. Forge supplies sliders for integers, switches for booleans, the seed and the palette.

## Add a desktop tool

Add a Python module in `extensions/` with a title, Phosphor icon name and a function. Press **Ctrl+R** to load it. This example logs a count in **Activity**.

```python
title = "Count windows"
icon = "grid-four"

def run(context):
    count = sum(part.name == "Window" for part in context.parts)
    return f"{context.name} has {count} window parts."
```

The tool receives the project name, generator ID, a copy of settings, immutable part records, a Qt parent widget and a `preview()` function that returns a QImage. See `extensions/report.py` and `extensions/snapshot.py` for examples. Long-running work should use a worker thread.

## MCP setup and authoring

From the checkout, preview configuration changes before choosing a client.

```powershell
uv run forge-mcp-install --client all --dry-run
uv run python -m forge.install --client cursor
```

Supported targets are `cursor`, `vscode`, `codex`, `claude` and `all`. The installer merges a local `forge` stdio server and a marked instructions block. Codex uses `CODEX_HOME` or your home directory's `.codex` folder for its TOML config. The remaining files live in the workspace. Reload your MCP client after setup.

Read `forge://guide/architectural-playbook.md` or choose a prompt such as `design_landmark`, `design_enterable_interior`, `design_city_block` or `visual_critique_loop`.

| Operation | Tools |
| --- | --- |
| Discover and create | `forge_catalog`, `forge_get_schema`, `forge_create_blueprint` |
| Refine a saved plan | `forge_get_project`, `forge_patch_blueprint` with RFC 6902 or semantic edits |
| Inspect | `forge_render_views` with `exterior_sheet`, `interior_sheet` and `material_sheet` |
| Check and export | Read `forge_audit_scene` or `forge://projects/{name}/audit.json`. Repair errors before calling `forge_compile_and_export`. Check the returned manifest audit. |

Use `forge_author_plugin` only with trusted projects. Its AST checks and resource-limited worker reduce risk, but cannot guarantee isolation from hostile Python code. Set `FORGE_ALLOW_PLUGIN_AUTHORING=0` for blueprint-only authoring. Custom worker output is flattened, so use a blueprint for complete room and stair checks.

### Manual setup and classic tools

Forge can also expose its own project library to a local client. Start the stdio server through the client's configuration. Use this project's absolute path as the working directory, the project's `.venv/Scripts/python.exe` as the command and `["-m", "forge.server"]` as arguments. [forge.mcp.example.json](forge.mcp.example.json) shows the server entry.

| Tool | Purpose |
| --- | --- |
| `generators` | List available plugins, settings, bounds and defaults |
| `list_projects` | Read saved projects |
| `create_project` | Create a local project under an unused name |
| `export_luau` | Return generated source for a saved project |

A client can call `create_project` with `{"name":"North Tower","generator":"apartment","settings":{"floors":9,"palette":"Graphite","seed":87}}`. The desktop uses a local pipe to refresh saved edits immediately. It keeps unsaved work open and checks the database every three seconds while visible as a fallback. These tools cannot send models to Studio.

Use `forge_catalog`, `forge_list_projects` and `forge_get_project` for controls and project statistics. The part, glass and light counts are based on exported geometry. Instancing and batching warnings are estimates. Use `forge_update_project` to merge settings and `forge_delete_project` for permanent deletion.

`forge_render_views` returns a JSON summary and a PNG in the same response. It also writes the image to `artifacts/renders/`. Choose `exterior_sheet`, `interior_sheet`, an individual camera, a list of cameras, or a numeric yaw, pitch and zoom triple. Positive `cut_y` values clip above the specified elevation. On an interior sheet the value is relative to each floor, defaulting to 6.5 studs. The scissors button controls section height in the editor. The light button cycles Los Santos Day, Vice City Golden and Neon Rain Night. Read `forge://guide/workflow` for the authoring sequence.

## Verify

```powershell
uv run python -m pytest -q
uv run ruff check .
uv run python -m tests.benchmark_v2
uv run python -m tests.live_sync
uv run python -m tests.preview
uv run python -m tests.tray
```

The tests use temporary project databases. Set `FORGE_LUNE` to an absolute Lune executable path to include optional Luau execution tests against local Roblox objects. Run `uv run python -m tests.package_models` with Lune to rebuild the two Miami exports and verify the saved binaries. The preview check opens the app briefly and writes images to `artifacts/previews/`. Pass `--connect` to include read-only Studio discovery. The tray check needs a desktop with a working system tray and tests reopening Forge from a second process.
