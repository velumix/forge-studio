# Forge Studio

Build Roblox scenes locally with Python, inspect the generated parts and Luau, and send a model to an open Studio place when you're ready.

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

1. Start with **Hotel Azura** for a single Miami hotel or **Ocean Drive** for three hotels along a palm-lined boulevard. Drag to orbit, right-drag to pan, and scroll to zoom. Press **F** to reset the camera or **F11** to hide both sidebars. The person icon moves to street level. The sun or moon switches between daylight and sunset.
2. Change the floors, palette or seed. **Parts** searches by name or material and sorts by column. **Luau** shows the source generated for the current model at the origin.
3. **Ctrl+Shift+S** saves a copy. **Ctrl+S** updates the current project. **Ctrl+N** creates a project using the selected generator's defaults. Changing generator replaces the current design in memory. Undo with **Ctrl+Z** and redo with **Ctrl+Y**.
4. Use **Save preview** for a PNG without interface controls, **Scene report** for bounds and material counts, or **Ctrl+E** for a standalone Luau file.

Projects live in `data/projects.db`. SQLite stores the generator ID, parameters, palette and seed. Keep the corresponding Python plugins with your database. Changes to generator code can change the geometry of saved projects. Export Luau to preserve an exact build. To use a different database, set `FORGE_DB` for both the desktop app and the optional MCP server.

The two original Miami designs draw on [Miami Beach Art Deco architecture](https://mdpl.org/design-style/art-deco-design-style/). The default models are ready to import as [Hotel Azura](artifacts/roblox/Hotel%20Azura.rbxm) and [Ocean Drive](artifacts/roblox/Ocean%20Drive.rbxm). The same folder contains their Luau sources. The other sample projects are **Cedar Heights**, **Harbor District** and **Willow Park**.

## Send a model to Studio

Enable **Studio as MCP server** in Studio's Assistant settings and open a place in Edit mode. Use the refresh icon beside **Roblox MCP**. The green indicator shows a place detected on the last check. Forge opens a new local stdio session for each action. See [Roblox's connection guide](https://create.roblox.com/docs/studio/mcp) for setup.

**Send to Studio** opens a review dialog. Choose the target and enter the position in studs. Select an empty location because the default origin can overlap existing geometry. **Insert model** rechecks the selected place and its mode, then builds one new anchored model in Workspace. Duplicate names receive a numeric suffix. Each folder holds at most 500 parts. Inspect Explorer before retrying a timed-out send. Forge does not automatically save or publish the place.

The built-in generators create static exterior models. Exports include the structures, landscaping, materials, neon and local lights. The sky, distant skyline, added surroundings, reflections and glow in the viewport are preview effects. Use the buildings icon to hide the surrounding scenery. Your Studio place controls its lighting and environment.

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

## Optional MCP server for AI clients

Forge can also expose its own project library to a local client. Start the stdio server through the client's configuration. Use this project's absolute path as the working directory, the project's `.venv/Scripts/python.exe` as the command and `["-m", "forge.server"]` as arguments. [forge.mcp.example.json](forge.mcp.example.json) is configured for this workspace. No global client settings are changed.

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
uv run python -m tests.preview
uv run python -m tests.tray
```

The tests use temporary project databases. Set `FORGE_LUNE` to an absolute Lune executable path to include five optional Luau execution tests against local Roblox objects. Run `uv run python -m tests.package_models` with Lune to rebuild the two Miami exports and verify the saved binaries. The preview check opens the app briefly and writes images to `artifacts/previews/`. Pass `--connect` to include read-only Studio discovery. The tray check needs a desktop with a working system tray and tests reopening Forge from a second process.
