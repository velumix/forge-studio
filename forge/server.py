"""Optional, local MCP interface. No Studio writes or arbitrary code execution."""

from sqlite3 import IntegrityError
from typing import Any

from mcp.server.fastmcp import FastMCP

from . import core

app = FastMCP("Forge Studio")
issues: dict[str, str] = {}
plugins = core.discover(issues)


@app.tool()
def generators() -> dict[str, Any]:
    """List installed generator IDs, editable controls, palettes and defaults."""
    return {
        "generators": {
            k: {
                "title": p.title,
                "defaults": p.defaults(),
                "controls": {key: vars(c) for key, c in p.controls.items()},
            }
            for k, p in plugins.items()
        },
        "palettes": list(core.PALETTES),
        "seed_range": [core.SEED.low, core.SEED.high],
        "plugin_errors": issues,
    }


@app.tool()
def list_projects() -> dict[str, Any]:
    """Read saved Forge projects as name to [generator, settings]."""
    return core.projects()


@app.tool()
def create_project(name: str, generator: str, settings: dict) -> dict[str, Any]:
    """Save a new local project without overwriting existing work. No Studio changes."""
    if generator not in plugins:
        raise ValueError(
            f"Unknown generator {generator!r}. Call generators to list available IDs."
        )
    p = plugins[generator]
    params = p.defaults() | settings
    scene = p.generate(params)
    try:
        core.save(name, generator, params)
    except IntegrityError as exc:
        raise ValueError("Project already exists. Choose another name.") from exc
    return {"name": name.strip(), "parts": len(scene.parts)}


@app.tool()
def export_luau(name: str) -> str:
    """Return the source for a saved model. Does not run the source."""
    projects = core.projects()
    if name not in projects:
        raise ValueError(
            f"Unknown project {name!r}. Call list_projects to see saved names."
        )
    kind, params = projects[name]
    if kind not in plugins:
        raise ValueError(f"The project uses an unavailable generator: {kind}")
    return core.luau(plugins[kind].generate(params), name)


if __name__ == "__main__":
    app.run(transport="stdio")
