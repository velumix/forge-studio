"""One local stdio session per action so Studio can restart independently."""

import asyncio
import json
import os
import re
import sys
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path


def launcher():
    from mcp import StdioServerParameters

    # Keep the SDK's minimal environment. Never pass project data to the shell.
    if override := os.getenv("FORGE_STUDIO_MCP"):
        exe = Path(override)
        if (
            not exe.is_absolute()
            or exe.drive.startswith("\\\\")
            or (sys.platform == "win32" and exe.suffix.lower() != ".exe")
            or not exe.is_file()
        ):
            raise ValueError(
                "Set FORGE_STUDIO_MCP to the full local path of the StudioMCP executable."
            )
        return StdioServerParameters(command=str(exe))
    if sys.platform == "win32" and os.getenv("LOCALAPPDATA"):
        bat = Path(os.environ["LOCALAPPDATA"]) / "Roblox" / "mcp.bat"
        if bat.is_file():
            # Keep special characters in Windows user names out of cmd's arguments.
            cmd = Path(os.environ["SYSTEMROOT"]) / "System32" / "cmd.exe"
            return StdioServerParameters(
                command=str(cmd), args=["/d", "/c", r".\mcp.bat"], cwd=bat.parent
            )
    if sys.platform == "darwin":
        exe = Path("/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP")
        if exe.is_file():
            return StdioServerParameters(command=str(exe))
    raise FileNotFoundError(
        "Enable the MCP server in Roblox Studio or set FORGE_STUDIO_MCP."
    )


def _error_stream():
    # pythonw.exe runs without an attached console.
    return nullcontext(sys.stderr) if sys.stderr is not None else open(os.devnull, "w")


@asynccontextmanager
async def session():
    from mcp import ClientSession
    from mcp.client.stdio import stdio_client

    with _error_stream() as errlog:
        async with (
            stdio_client(launcher(), errlog=errlog) as streams,
            ClientSession(*streams) as client,
        ):
            await client.initialize()
            yield client


async def call(client, name, **args):
    result = await client.call_tool(name, arguments=args)
    output = "\n".join(c.text for c in result.content if c.type == "text").strip()
    if result.isError:
        raise RuntimeError(output[:800] or f"{name} failed")
    return output


async def _studios(client):
    raw = await call(client, "list_roblox_studios")
    try:
        studios = json.loads(raw)["studios"]
        if (
            not isinstance(studios, list)
            or any(
                not isinstance(s, dict)
                or not all(
                    isinstance(s.get(k), str) and s[k].strip()
                    for k in ("id", "mode", "name")
                )
                for s in studios
            )
            or len({s["id"] for s in studios}) != len(studios)
        ):
            raise ValueError
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(
            "Invalid Studio list. Check the Roblox MCP connection and refresh."
        ) from exc
    return studios


async def perform(client, target=None, code=None):
    if target is None and code is None:
        return await _studios(client)
    if not isinstance(target, dict) or not isinstance(code, str) or not code.strip():
        raise ValueError("Select a Studio target and generate a model before sending.")

    # A window can change place or enter Play while confirmation is open.
    studios = await _studios(client)
    current = next((s for s in studios if s["id"] == target.get("id")), None)
    keys = ("name", "mode", "placeId", "universeId", "file", "persistedToCloud")
    if (
        not current
        or current["mode"] != "Edit"
        or any(current.get(k) != target.get(k) for k in keys)
    ):
        raise RuntimeError(
            "The Studio target changed. Refresh and select an open place in Edit mode."
        )
    state = await call(client, "get_studio_state", studio_id=current["id"])
    if not re.search(r"Current Studio Mode:\s*Edit\b", state) or not re.search(
        r"Available DataModels:[^\n]*\bEdit\b", state
    ):
        raise RuntimeError(
            "Studio is no longer ready for an Edit operation. Refresh and retry."
        )
    output = await call(
        client,
        "execute_luau",
        studio_id=current["id"],
        datamodel_type="Edit",
        code=code,
        timeout=45,
    )
    # Returned text may be wrapped by Studio. An echoed source line is not proof of success.
    if not re.search(r"Forge created .+ \([1-9]\d* parts\)", output):
        raise RuntimeError(
            "Studio did not confirm creation. Check Explorer before retrying. "
            + output[:600]
        )
    return output


async def request(target=None, code=None):
    try:
        async with asyncio.timeout(60 if target is not None else 15):
            async with session() as client:
                return await perform(client, target, code)
    except TimeoutError as exc:
        hint = (
            "Check Explorer before retrying."
            if target is not None
            else "Check that Studio MCP is enabled."
        )
        raise TimeoutError(f"Roblox Studio timed out. {hint}") from exc


def error_text(exc):
    while isinstance(exc, BaseExceptionGroup):
        exc = exc.exceptions[0]
    return str(exc) or type(exc).__name__
