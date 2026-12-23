"""One local stdio session per action so Studio can restart independently."""

import asyncio
import json
import os
import re
import sys
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path

VALID_SCRIPT_TYPES = ("Script", "LocalScript", "ModuleScript")
VALID_DATAMODELS = ("Edit", "Client", "Server")
VALID_PLAY_ACTIONS = ("play", "run", "stop")

# Yes, Roblox Studio really requires a local batch file over stdio like it's 1998.
# One session per call so when Studio inevitably crashes or restarts, Forge doesn't die with it.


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


async def call_raw(client, name, **args):
    result = await client.call_tool(name, arguments=args)
    if result.isError:
        output = "\n".join(c.text for c in result.content if c.type == "text").strip()
        raise RuntimeError(output[:800] or f"{name} failed")
    return result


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


async def _assert_edit_mode(client, studio_id):
    state = await call(client, "get_studio_state", studio_id=studio_id)
    if not re.search(r"Current Studio Mode:\s*Edit\b", state) or not re.search(
        r"Available DataModels:[^\n]*\bEdit\b", state
    ):
        raise RuntimeError(
            "Studio is no longer ready for an Edit operation. Refresh and retry."
        )
    return state


async def resolve_studio(client, studio_id=None, *, require_edit=False):
    """Select an open Studio window (auto-selecting when unambiguous) and verify mode."""
    studios = await _studios(client)
    if not studios:
        raise RuntimeError(
            "No open Roblox Studio places found. Open a place with Studio MCP enabled."
        )
    if studio_id:
        current = next((s for s in studios if s["id"] == studio_id), None)
        if not current:
            names = ", ".join(f"{s['name']} ({s['id']})" for s in studios)
            raise RuntimeError(
                f"Studio instance {studio_id!r} not found. Open studios: {names}"
            )
    else:
        candidates = (
            [s for s in studios if s["mode"] == "Edit"] if require_edit else studios
        )
        if len(candidates) == 1:
            current = candidates[0]
        elif not candidates:
            raise RuntimeError(
                "No Roblox Studio instance is currently in Edit mode."
            )
        else:
            names = ", ".join(
                f"{s['name']} [{s['mode']}] (id={s['id']})" for s in candidates
            )
            raise RuntimeError(
                f"Multiple Studio windows are open. Pass studio_id: {names}"
            )
    if require_edit:
        if current["mode"] != "Edit":
            raise RuntimeError(
                f"Studio {current['name']!r} is in {current['mode']} mode, not Edit mode."
            )
        await _assert_edit_mode(client, current["id"])
    return current


def luau_long_string(text: str) -> str:
    """Encode arbitrary text as an injection-safe Luau long bracket string."""
    n = 1
    while True:
        eq = "=" * n
        if f"]{eq}]" not in text and f"[{eq}[" not in text:
            # Luau strips the first newline immediately after `[=[`, preserving text verbatim.
            return f"[{eq}[\n{text}]{eq}]"
        n += 1


def split_instance_path(path: str) -> list[str]:
    """Split an Explorer path like 'ServerScriptService/Doors/Controller' into segments."""
    clean = str(path or "").strip()
    if not clean:
        raise ValueError("Instance path cannot be empty.")
    sep = "/" if "/" in clean else "."
    parts = [seg.strip() for seg in clean.split(sep) if seg.strip()]
    if parts and parts[0].lower() == "game":
        parts = parts[1:]
    if not parts:
        raise ValueError("Specify a service or instance path beneath game.")
    return parts


def _luau_segments(segments: list[str]) -> str:
    return "{" + ", ".join(luau_long_string(seg) for seg in segments) + "}"


def _luau_undo_wrap(recording_name: str, body: str) -> str:
    return f"""
local CHS = game:GetService("ChangeHistoryService")
local HttpService = game:GetService("HttpService")
local _rec = CHS:TryBeginRecording({luau_long_string(recording_name)}, {luau_long_string(recording_name)})
local _ok, _res = pcall(function()
{body}
end)
if _rec then
    CHS:FinishRecording(
        _rec,
        _ok and Enum.FinishRecordingOperation.Commit or Enum.FinishRecordingOperation.Cancel
    )
end
if not _ok then
    error(_res, 0)
end
return _res
"""


_LUAU_RESOLVE_HELPER = """
local function _resolve(segments, createFolders)
    local cur = game
    for i, seg in ipairs(segments) do
        local nxt = nil
        if i == 1 then
            local ok, svc = pcall(function() return game:GetService(seg) end)
            if ok and svc then
                nxt = svc
            else
                nxt = game:FindFirstChild(seg)
            end
        else
            nxt = cur:FindFirstChild(seg)
        end
        if not nxt then
            if createFolders and i > 1 then
                nxt = Instance.new("Folder")
                nxt.Name = seg
                nxt.Parent = cur
            else
                return nil, seg, i
            end
        end
        cur = nxt
    end
    return cur, nil, #segments
end
"""


def _extract_luau_json(raw: str):
    """Parse JSON returned by execute_luau (which may wrap output with quotes or labels)."""
    text = raw.strip()
    for candidate in (text,):
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, str):
                return json.loads(parsed)
            return parsed
        except ValueError:
            pass
    # Look for a JSON object/array embedded after `Result:` or output prefixes.
    for start_char, end_char in (("{", "}"), ("[", "]")):
        lo = text.find(start_char)
        hi = text.rfind(end_char)
        if lo != -1 and hi > lo:
            chunk = text[lo : hi + 1]
            try:
                return json.loads(chunk)
            except ValueError:
                try:
                    return json.loads(chunk.replace('\\"', '"'))
                except ValueError:
                    pass
    return {"raw": text}


async def _exec_luau(client, studio_id, code, *, datamodel="Edit", timeout=45):
    if datamodel not in VALID_DATAMODELS:
        raise ValueError(f"datamodel must be one of {VALID_DATAMODELS}")
    return await call(
        client,
        "execute_luau",
        studio_id=studio_id,
        datamodel_type=datamodel,
        code=code,
        timeout=timeout,
    )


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
    await _assert_edit_mode(client, current["id"])
    output = await _exec_luau(client, current["id"], code, datamodel="Edit", timeout=45)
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


async def list_studios():
    async with asyncio.timeout(15):
        async with session() as client:
            return await _studios(client)


async def get_console(studio_id=None):
    async with asyncio.timeout(20):
        async with session() as client:
            target = await resolve_studio(client, studio_id)
            output = await call(
                client, "get_console_output", studio_id=target["id"]
            )
            return {"studio": target, "output": output}


async def explore_tree(
    root_path="game",
    *,
    query=None,
    class_name=None,
    max_depth=3,
    max_results=120,
    studio_id=None,
):
    max_depth = max(1, min(int(max_depth), 12))
    max_results = max(1, min(int(max_results), 500))
    async with asyncio.timeout(25):
        async with session() as client:
            target = await resolve_studio(client, studio_id)
            # Prefer fast structured Luau inspection so output is deterministic JSON.
            segments = (
                []
                if str(root_path).strip().lower() in ("", "game")
                else split_instance_path(root_path)
            )
            q_lit = luau_long_string((query or "").lower())
            cls_lit = luau_long_string(class_name or "")
            code = f"""
local HttpService = game:GetService("HttpService")
{_LUAU_RESOLVE_HELPER}
local segs = {_luau_segments(segments)}
local root = game
if #segs > 0 then
    local found, missing = _resolve(segs, false)
    if not found then
        error("Instance not found at segment: " .. tostring(missing), 0)
    end
    root = found
end
local q = {q_lit}
local cls = {cls_lit}
local maxDepth = {max_depth}
local maxResults = {max_results}
local out = {{}}
local truncated = false
local SERVICES = {{"Workspace","ReplicatedStorage","ServerScriptService","ServerStorage","StarterGui","StarterPack","StarterPlayer","Lighting","SoundService","ReplicatedFirst","Teams"}}

local function visit(inst, depth, path)
    if #out >= maxResults then
        truncated = true
        return
    end
    local okName, name = pcall(function() return inst.Name end)
    local okCls, cname = pcall(function() return inst.ClassName end)
    if not okName or not okCls then return end
    local curPath = path == "" and name or (path .. "/" .. name)
    local matchQ = q == "" or string.find(string.lower(name), q, 1, true) ~= nil
    local matchC = cls == "" or cname == cls or inst:IsA(cls)
    if depth > 0 and matchQ and matchC then
        local kids = inst:GetChildren()
        table.insert(out, {{
            path = curPath,
            name = name,
            class = cname,
            children = #kids,
        }})
    end
    if depth < maxDepth then
        local list = (inst == game) and {{}} or inst:GetChildren()
        if inst == game then
            for _, sname in ipairs(SERVICES) do
                local okS, svc = pcall(function() return game:GetService(sname) end)
                if okS and svc then table.insert(list, svc) end
            end
        end
        for _, child in ipairs(list) do
            visit(child, depth + 1, inst == game and "" or curPath)
            if truncated then break end
        end
    end
end
visit(root, 0, #segs > 0 and table.concat(segs, "/") or "")
return HttpService:JSONEncode({{
    root = #segs > 0 and table.concat(segs, "/") or "game",
    count = #out,
    truncated = truncated,
    items = out,
}})
"""
            raw = await _exec_luau(client, target["id"], code, datamodel="Edit")
            return {"studio": target, **_extract_luau_json(raw)}


async def inspect_object(path: str, *, studio_id=None):
    segments = split_instance_path(path)
    async with asyncio.timeout(25):
        async with session() as client:
            target = await resolve_studio(client, studio_id)
            code = f"""
local HttpService = game:GetService("HttpService")
local CollectionService = game:GetService("CollectionService")
{_LUAU_RESOLVE_HELPER}
local inst, missing = _resolve({_luau_segments(segments)}, false)
if not inst then
    error("Instance not found at segment: " .. tostring(missing), 0)
end
local info = {{
    path = table.concat({_luau_segments(segments)}, "/"),
    name = inst.Name,
    class = inst.ClassName,
    attributes = inst:GetAttributes(),
    tags = CollectionService:GetTags(inst),
    children = {{}},
}}
for _, c in ipairs(inst:GetChildren()) do
    table.insert(info.children, {{name = c.Name, class = c.ClassName}})
end
if inst:IsA("BasePart") then
    local p, s = inst.Position, inst.Size
    info.position = {{p.X, p.Y, p.Z}}
    info.size = {{s.X, s.Y, s.Z}}
    info.anchored = inst.Anchored
    info.can_collide = inst.CanCollide
    info.material = inst.Material.Name
    info.transparency = inst.Transparency
    info.color = inst.Color:ToHex()
elseif inst:IsA("Model") then
    local cf, sz = inst:GetBoundingBox()
    local pv = inst:GetPivot().Position
    info.pivot = {{pv.X, pv.Y, pv.Z}}
    info.bounds_center = {{cf.Position.X, cf.Position.Y, cf.Position.Z}}
    info.bounds_size = {{sz.X, sz.Y, sz.Z}}
    info.primary_part = inst.PrimaryPart and inst.PrimaryPart.Name or nil
elseif inst:IsA("LuaSourceContainer") then
    local src = inst.Source or ""
    local lines = 1
    for _ in string.gmatch(src, "\\n") do lines += 1 end
    info.line_count = lines
    info.char_count = #src
    if inst:IsA("BaseScript") then
        info.enabled = inst.Enabled
        info.run_context = tostring(inst.RunContext)
    end
end
return HttpService:JSONEncode(info)
"""
            raw = await _exec_luau(client, target["id"], code, datamodel="Edit")
            return {"studio": target, **_extract_luau_json(raw)}


async def read_script(path: str, *, start_line=None, end_line=None, studio_id=None):
    segments = split_instance_path(path)
    async with asyncio.timeout(25):
        async with session() as client:
            target = await resolve_studio(client, studio_id)
            code = f"""
local HttpService = game:GetService("HttpService")
{_LUAU_RESOLVE_HELPER}
local inst, missing = _resolve({_luau_segments(segments)}, false)
if not inst then
    error("Script not found at segment: " .. tostring(missing), 0)
end
if not inst:IsA("LuaSourceContainer") then
    error("Instance is a " .. inst.ClassName .. ", not a Script/LocalScript/ModuleScript.", 0)
end
return HttpService:JSONEncode({{
    path = table.concat({_luau_segments(segments)}, "/"),
    class = inst.ClassName,
    enabled = inst:IsA("BaseScript") and inst.Enabled or nil,
    source = inst.Source or "",
}})
"""
            raw = await _exec_luau(client, target["id"], code, datamodel="Edit")
            data = _extract_luau_json(raw)
            source = data.get("source", "")
            lines = source.splitlines()
            total = len(lines)
            lo = max(1, int(start_line)) if start_line is not None else 1
            hi = min(total, int(end_line)) if end_line is not None else total
            sliced = "\n".join(lines[lo - 1 : hi]) if total else ""
            return {
                "studio": target,
                "path": data.get("path", "/".join(segments)),
                "class": data.get("class"),
                "enabled": data.get("enabled"),
                "total_lines": total,
                "start_line": lo,
                "end_line": hi,
                "source": sliced,
            }


async def search_scripts(
    query: str, *, root_path="game", case_sensitive=False, max_matches=80, studio_id=None
):
    if not str(query).strip():
        raise ValueError("Search query cannot be empty.")
    max_matches = max(1, min(int(max_matches), 250))
    segments = (
        []
        if str(root_path).strip().lower() in ("", "game")
        else split_instance_path(root_path)
    )
    async with asyncio.timeout(30):
        async with session() as client:
            target = await resolve_studio(client, studio_id)
            q_val = query if case_sensitive else query.lower()
            code = f"""
local HttpService = game:GetService("HttpService")
{_LUAU_RESOLVE_HELPER}
local segs = {_luau_segments(segments)}
local root = game
if #segs > 0 then
    local found, missing = _resolve(segs, false)
    if not found then error("Root not found: " .. tostring(missing), 0) end
    root = found
end
local needle = {luau_long_string(q_val)}
local caseSensitive = {"true" if case_sensitive else "false"}
local maxMatches = {max_matches}
local matches = {{}}
local scanned = 0
local SERVICES = {{"Workspace","ReplicatedStorage","ServerScriptService","ServerStorage","StarterGui","StarterPack","StarterPlayer","ReplicatedFirst"}}

local function fullPath(inst)
    local parts = {{}}
    local cur = inst
    while cur and cur ~= game do
        table.insert(parts, 1, cur.Name)
        cur = cur.Parent
    end
    return table.concat(parts, "/")
end

local function scan(container)
    for _, inst in ipairs(container:GetDescendants()) do
        if #matches >= maxMatches then return end
        if inst:IsA("LuaSourceContainer") then
            scanned += 1
            local src = inst.Source or ""
            local lineNo = 0
            for line in string.gmatch(src .. "\\n", "(.-)\\n") do
                lineNo += 1
                local hay = caseSensitive and line or string.lower(line)
                if string.find(hay, needle, 1, true) then
                    table.insert(matches, {{
                        path = fullPath(inst),
                        class = inst.ClassName,
                        line = lineNo,
                        text = string.sub(line, 1, 200),
                    }})
                    if #matches >= maxMatches then return end
                end
            end
        end
    end
end

if root == game then
    for _, sname in ipairs(SERVICES) do
        local ok, svc = pcall(function() return game:GetService(sname) end)
        if ok and svc then scan(svc) end
    end
else
    if root:IsA("LuaSourceContainer") then
        local parent = root.Parent
        if parent then scan(parent) end
    else
        scan(root)
    end
end
return HttpService:JSONEncode({{scanned_scripts = scanned, matches = matches}})
"""
            raw = await _exec_luau(client, target["id"], code, datamodel="Edit")
            return {"studio": target, **_extract_luau_json(raw)}


async def write_script(
    path: str,
    source: str,
    *,
    script_type: str = "Script",
    enabled: bool = True,
    create_folders: bool = True,
    studio_id=None,
    confirmed: bool = False,
):
    if confirmed is not True:
        raise PermissionError(
            "Pass confirmed=True after user approval before writing a script in Roblox Studio."
        )
    if script_type not in VALID_SCRIPT_TYPES:
        raise ValueError(f"script_type must be one of {VALID_SCRIPT_TYPES}")
    segments = split_instance_path(path)
    if len(segments) < 2:
        raise ValueError(
            "Script path must include a service and name, e.g. 'ServerScriptService/DoorController'."
        )
    parent_segs, script_name = segments[:-1], segments[-1]
    async with asyncio.timeout(30):
        async with session() as client:
            target = await resolve_studio(client, studio_id, require_edit=True)
            body = f"""
{_LUAU_RESOLVE_HELPER}
local parent, missing = _resolve({_luau_segments(parent_segs)}, {"true" if create_folders else "false"})
if not parent then
    error("Parent container not found at segment: " .. tostring(missing), 0)
end
local name = {luau_long_string(script_name)}
local existing = parent:FindFirstChild(name)
local created = false
if existing then
    if not existing:IsA("LuaSourceContainer") then
        error("Target path already exists as " .. existing.ClassName .. ", not a script.", 0)
    end
else
    existing = Instance.new({luau_long_string(script_type)})
    existing.Name = name
    existing.Parent = parent
    created = true
end
existing.Source = {luau_long_string(source)}
if existing:IsA("BaseScript") then
    existing.Enabled = {"true" if enabled else "false"}
end
return HttpService:JSONEncode({{
    path = table.concat({_luau_segments(segments)}, "/"),
    class = existing.ClassName,
    created = created,
    bytes = #existing.Source,
}})
"""
            code = _luau_undo_wrap(f"Forge Write Script: {script_name}", body)
            raw = await _exec_luau(client, target["id"], code, datamodel="Edit")
            return {"studio": target, **_extract_luau_json(raw)}


async def patch_script(
    path: str,
    edits: list[dict],
    *,
    studio_id=None,
    confirmed: bool = False,
):
    """Apply surgical find-and-replace edits atomically to an existing Studio script."""
    if confirmed is not True:
        raise PermissionError(
            "Pass confirmed=True after user approval before patching a script in Roblox Studio."
        )
    if not isinstance(edits, list) or not edits:
        raise ValueError("Provide a non-empty list of {target, replacement} edits.")
    for item in edits:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("target"), str)
            or not item["target"]
            or not isinstance(item.get("replacement"), str)
        ):
            raise ValueError(
                "Each edit must contain non-empty string 'target' and string 'replacement'."
            )
    current = await read_script(path, studio_id=studio_id)
    updated = current["source"]
    applied = 0
    for idx, item in enumerate(edits):
        target_str = item["target"]
        repl = item["replacement"]
        count = updated.count(target_str)
        if count == 0:
            raise ValueError(
                f"Edit #{idx + 1} target text was not found in {current['path']}."
            )
        if item.get("replace_all"):
            updated = updated.replace(target_str, repl)
            applied += count
        else:
            if count > 1:
                raise ValueError(
                    f"Edit #{idx + 1} target matched {count} times in {current['path']}. "
                    "Provide more surrounding context or set replace_all=true."
                )
            updated = updated.replace(target_str, repl, 1)
            applied += 1
    result = await write_script(
        current["path"],
        updated,
        script_type=current.get("class") or "Script",
        enabled=True if current.get("enabled") is None else bool(current["enabled"]),
        create_folders=False,
        studio_id=current["studio"]["id"],
        confirmed=True,
    )
    return result | {"edits_applied": applied}


async def modify_instance(
    path: str,
    *,
    action: str = "update",
    new_name: str | None = None,
    parent_path: str | None = None,
    position: tuple[float, float, float] | None = None,
    rotation: tuple[float, float, float] | None = None,
    properties: dict | None = None,
    attributes: dict | None = None,
    add_tags: list[str] | None = None,
    remove_tags: list[str] | None = None,
    studio_id=None,
    confirmed: bool = False,
):
    """Update, pivot/move, reparent, clone, or delete an instance/model in Roblox Studio."""
    if confirmed is not True:
        raise PermissionError(
            "Pass confirmed=True after user approval before modifying instances in Roblox Studio."
        )
    if action not in ("update", "clone", "delete"):
        raise ValueError("action must be 'update', 'clone', or 'delete'.")
    segments = split_instance_path(path)
    parent_segs = split_instance_path(parent_path) if parent_path else None
    payload = {
        "action": action,
        "new_name": new_name,
        "position": list(position) if position is not None else None,
        "rotation": list(rotation) if rotation is not None else None,
        "properties": properties or {},
        "attributes": attributes or {},
        "add_tags": list(add_tags or ()),
        "remove_tags": list(remove_tags or ()),
    }
    async with asyncio.timeout(30):
        async with session() as client:
            target = await resolve_studio(client, studio_id, require_edit=True)
            body = f"""
local CollectionService = game:GetService("CollectionService")
{_LUAU_RESOLVE_HELPER}
local inst, missing = _resolve({_luau_segments(segments)}, false)
if not inst then
    error("Instance not found at segment: " .. tostring(missing), 0)
end
local cfg = HttpService:JSONDecode({luau_long_string(json.dumps(payload))})
if cfg.action == "delete" then
    local oldName, oldCls = inst.Name, inst.ClassName
    inst:Destroy()
    return HttpService:JSONEncode({{deleted = true, name = oldName, class = oldCls}})
end
if cfg.action == "clone" then
    local copy = inst:Clone()
    if not copy then error("Instance is not archivable/cloneable.", 0) end
    copy.Parent = inst.Parent
    inst = copy
end
if {"true" if parent_segs else "false"} then
    local p, pmiss = _resolve({_luau_segments(parent_segs or [])}, true)
    if not p then error("Destination parent not found: " .. tostring(pmiss), 0) end
    inst.Parent = p
end
if cfg.new_name and #cfg.new_name > 0 then
    inst.Name = cfg.new_name
end
if cfg.position or cfg.rotation then
    local pos = cfg.position
    local rot = cfg.rotation or {{0, 0, 0}}
    local curCF = inst:IsA("PVInstance") and inst:GetPivot() or CFrame.new()
    local targetPos = pos and Vector3.new(pos[1], pos[2], pos[3]) or curCF.Position
    local targetCF = CFrame.new(targetPos) * CFrame.Angles(math.rad(rot[1]), math.rad(rot[2]), math.rad(rot[3]))
    if inst:IsA("PVInstance") then
        inst:PivotTo(targetCF)
    end
end
for k, v in pairs(cfg.properties) do
    if k == "Color" and type(v) == "string" then
        inst.Color = Color3.fromHex(v)
    elseif k == "Material" and type(v) == "string" then
        inst.Material = Enum.Material[v]
    elseif k == "Size" and type(v) == "table" and #v == 3 then
        inst.Size = Vector3.new(v[1], v[2], v[3])
    else
        inst[k] = v
    end
end
for k, v in pairs(cfg.attributes) do
    inst:SetAttribute(k, v)
end
for _, tag in ipairs(cfg.add_tags) do
    CollectionService:AddTag(inst, tag)
end
for _, tag in ipairs(cfg.remove_tags) do
    CollectionService:RemoveTag(inst, tag)
end
return HttpService:JSONEncode({{
    action = cfg.action,
    name = inst.Name,
    class = inst.ClassName,
    parent = inst.Parent and inst.Parent.Name or nil,
}})
"""
            code = _luau_undo_wrap(f"Forge {action.title()}: {segments[-1]}", body)
            raw = await _exec_luau(client, target["id"], code, datamodel="Edit")
            return {"studio": target, **_extract_luau_json(raw)}


async def insert_marketplace_asset(
    asset_id: int | str,
    *,
    parent_path: str = "Workspace",
    position: tuple[float, float, float] | None = None,
    name: str | None = None,
    studio_id=None,
    confirmed: bool = False,
):
    if confirmed is not True:
        raise PermissionError(
            "Pass confirmed=True after user approval before inserting an asset into Roblox Studio."
        )
    digits = re.sub(r"^rbxassetid://", "", str(asset_id).strip())
    if not re.fullmatch(r"[1-9][0-9]*", digits):
        raise ValueError("Provide a valid numeric Roblox asset ID.")
    parent_segs = split_instance_path(parent_path)
    async with asyncio.timeout(45):
        async with session() as client:
            target = await resolve_studio(client, studio_id, require_edit=True)
            pos_code = (
                f"local pos = Vector3.new({position[0]}, {position[1]}, {position[2]})"
                if position is not None
                else "local pos = nil"
            )
            name_lit = luau_long_string(name or "")
            body = f"""
local InsertService = game:GetService("InsertService")
{_LUAU_RESOLVE_HELPER}
local parent, missing = _resolve({_luau_segments(parent_segs)}, true)
if not parent then error("Parent not found: " .. tostring(missing), 0) end
local container = InsertService:LoadAsset({digits})
local children = container:GetChildren()
local targetObj = (#children == 1) and children[1] or container
targetObj.Parent = parent
if targetObj ~= container then container:Destroy() end
local customName = {name_lit}
if #customName > 0 then targetObj.Name = customName end
{pos_code}
if pos and targetObj:IsA("PVInstance") then
    targetObj:PivotTo(CFrame.new(pos))
end
return HttpService:JSONEncode({{
    asset_id = {digits},
    name = targetObj.Name,
    class = targetObj.ClassName,
    parent = parent.Name,
    descendants = #targetObj:GetDescendants(),
}})
"""
            code = _luau_undo_wrap(f"Forge Insert Asset {digits}", body)
            raw = await _exec_luau(client, target["id"], code, datamodel="Edit")
            return {"studio": target, **_extract_luau_json(raw)}


async def run_luau(
    code: str,
    *,
    datamodel: str = "Edit",
    timeout: int = 45,
    undo_label: str | None = None,
    studio_id=None,
    confirmed: bool = False,
):
    if confirmed is not True:
        raise PermissionError(
            "Pass confirmed=True after user approval before executing Luau in Roblox Studio."
        )
    if not isinstance(code, str) or not code.strip():
        raise ValueError("Provide non-empty Luau code.")
    if datamodel not in VALID_DATAMODELS:
        raise ValueError(f"datamodel must be one of {VALID_DATAMODELS}")
    timeout = max(5, min(int(timeout), 120))
    async with asyncio.timeout(timeout + 15):
        async with session() as client:
            target = await resolve_studio(
                client, studio_id, require_edit=(datamodel == "Edit")
            )
            script = (
                _luau_undo_wrap(undo_label, code)
                if (undo_label and datamodel == "Edit")
                else code
            )
            output = await _exec_luau(
                client, target["id"], script, datamodel=datamodel, timeout=timeout
            )
            return {"studio": target, "datamodel": datamodel, "output": output}


async def playtest(action: str, *, studio_id=None, confirmed: bool = False):
    if confirmed is not True:
        raise PermissionError(
            "Pass confirmed=True after user approval before controlling Roblox Studio playtest."
        )
    mode = str(action).strip().lower()
    if mode not in VALID_PLAY_ACTIONS:
        raise ValueError(f"action must be one of {VALID_PLAY_ACTIONS}")
    async with asyncio.timeout(30):
        async with session() as client:
            target = await resolve_studio(client, studio_id)
            output = await call(
                client,
                "start_stop_play",
                studio_id=target["id"],
                mode=mode,
            )
            return {"studio": target, "action": mode, "output": output}


async def capture_screenshot(studio_id=None):
    async with asyncio.timeout(30):
        async with session() as client:
            target = await resolve_studio(client, studio_id)
            result = await call_raw(client, "screen_capture", studio_id=target["id"])
            return {"studio": target, "content": list(result.content)}


def _validate_tree_spec(spec: dict, *, depth: int = 0) -> dict:
    """Validate and normalize a declarative Roblox instance tree before shipping it to Luau."""
    if depth > 20:
        raise ValueError("Tree nesting exceeds 20 levels — calm down, this isn't Java enterprise XML.")
    if not isinstance(spec, dict):
        raise TypeError("Each tree node must be a dict with 'class' and 'name'.")
    cls = str(spec.get("class") or "").strip()
    name = str(spec.get("name") or "").strip()
    if not cls or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", cls):
        raise ValueError(f"Invalid Roblox ClassName: {cls!r}")
    if not name or not name.isprintable():
        raise ValueError(f"Invalid instance name: {name!r}")
    children = spec.get("children") or []
    if not isinstance(children, list):
        raise TypeError(f"'children' on {name!r} must be a list.")
    node = {
        "class": cls,
        "name": name,
        "properties": dict(spec.get("properties") or {}),
        "attributes": dict(spec.get("attributes") or {}),
        "tags": [str(t) for t in (spec.get("tags") or ())],
        "children": [_validate_tree_spec(c, depth=depth + 1) for c in children],
    }
    if "source" in spec and spec["source"] is not None:
        node["source"] = str(spec["source"])
    return node


async def create_tree(
    parent_path: str,
    spec: dict | list[dict],
    *,
    replace_existing: bool = False,
    studio_id=None,
    confirmed: bool = False,
):
    """Create a complete Roblox hierarchy (Models, Scripts, Remotes, GUIs) in one atomic Undo step."""
    if confirmed is not True:
        raise PermissionError(
            "Pass confirmed=True after user approval before creating instances in Roblox Studio."
        )
    nodes = (
        [_validate_tree_spec(item) for item in spec]
        if isinstance(spec, list)
        else [_validate_tree_spec(spec)]
    )
    if not nodes:
        raise ValueError("Provide at least one instance spec to create.")
    parent_segs = split_instance_path(parent_path)
    payload = json.dumps({"replace": bool(replace_existing), "nodes": nodes})
    async with asyncio.timeout(45):
        async with session() as client:
            target = await resolve_studio(client, studio_id, require_edit=True)
            # One JSON payload, one ChangeHistoryService recording, zero spaghetti round-trips.
            # Because clicking "Insert Object" 47 times in Studio Explorer is a cry for help.
            body = f"""
local CollectionService = game:GetService("CollectionService")
{_LUAU_RESOLVE_HELPER}
local rootParent, missing = _resolve({_luau_segments(parent_segs)}, true)
if not rootParent then
    error("Parent container not found at segment: " .. tostring(missing), 0)
end
local cfg = HttpService:JSONDecode({luau_long_string(payload)})
local createdCount = 0
local updatedCount = 0

local function applyProps(inst, props)
    for k, v in pairs(props) do
        if k == "Color" and type(v) == "string" then
            inst.Color = Color3.fromHex(v)
        elseif k == "BackgroundColor3" and type(v) == "string" then
            inst.BackgroundColor3 = Color3.fromHex(v)
        elseif k == "TextColor3" and type(v) == "string" then
            inst.TextColor3 = Color3.fromHex(v)
        elseif k == "Material" and type(v) == "string" then
            inst.Material = Enum.Material[v]
        elseif (k == "Size" or k == "Position") and type(v) == "table" and #v == 3 then
            inst[k] = Vector3.new(v[1], v[2], v[3])
        elseif (k == "Size" or k == "Position") and type(v) == "table" and #v == 4 then
            inst[k] = UDim2.new(v[1], v[2], v[3], v[4])
        elseif k == "AnchorPoint" and type(v) == "table" and #v == 2 then
            inst.AnchorPoint = Vector2.new(v[1], v[2])
        else
            inst[k] = v
        end
    end
end

local function buildNode(node, parent)
    local inst = parent:FindFirstChild(node.name)
    if inst and cfg.replace then
        inst:Destroy()
        inst = nil
    end
    if inst and inst.ClassName == node.class then
        updatedCount += 1
    else
        if inst then inst:Destroy() end
        inst = Instance.new(node.class)
        inst.Name = node.name
        inst.Parent = parent
        createdCount += 1
    end
    if node.source ~= nil and inst:IsA("LuaSourceContainer") then
        inst.Source = node.source
    end
    applyProps(inst, node.properties)
    for k, v in pairs(node.attributes) do
        inst:SetAttribute(k, v)
    end
    for _, tag in ipairs(node.tags) do
        CollectionService:AddTag(inst, tag)
    end
    for _, child in ipairs(node.children) do
        buildNode(child, inst)
    end
    return inst
end

local roots = {{}}
for _, node in ipairs(cfg.nodes) do
    local built = buildNode(node, rootParent)
    table.insert(roots, {{name = built.Name, class = built.ClassName}})
end
return HttpService:JSONEncode({{
    parent = table.concat({_luau_segments(parent_segs)}, "/"),
    created = createdCount,
    updated = updatedCount,
    roots = roots,
}})
"""
            code = _luau_undo_wrap(f"Forge Create Tree ({len(nodes)} roots)", body)
            raw = await _exec_luau(client, target["id"], code, datamodel="Edit")
            return {"studio": target, **_extract_luau_json(raw)}


def _classify_luau_file(filename: str) -> tuple[str, str] | None:
    """Map Rojo-style *.server.luau / *.client.luau / *.luau filenames to (name, ClassName)."""
    lower = filename.lower()
    for suffix, cls in (
        (".server.luau", "Script"),
        (".server.lua", "Script"),
        (".client.luau", "LocalScript"),
        (".client.lua", "LocalScript"),
        (".luau", "ModuleScript"),
        (".lua", "ModuleScript"),
    ):
        if lower.endswith(suffix):
            stem = filename[: -len(suffix)]
            return (stem, cls) if stem else None
    return None


def _suffix_for_script_class(cls: str) -> str:
    return {
        "Script": ".server.luau",
        "LocalScript": ".client.luau",
        "ModuleScript": ".luau",
    }.get(cls, ".luau")


def _collect_local_scripts(local_dir: Path) -> list[dict]:
    """Walk a local directory and pack every Rojo-convention Luau script for atomic Studio sync."""
    if not local_dir.is_dir():
        raise FileNotFoundError(f"Local folder does not exist: {local_dir}")
    entries = []
    for path in sorted(local_dir.rglob("*")):
        if not path.is_file():
            continue
        parsed = _classify_luau_file(path.name)
        if not parsed:
            continue
        stem, cls = parsed
        rel = path.relative_to(local_dir)
        parts = list(rel.parts[:-1])
        # Rojo `init.*.luau` turns the enclosing folder itself into the script container.
        if stem.lower() == "init" and parts:
            script_path = parts
        else:
            script_path = [*parts, stem]
        entries.append(
            {
                "segments": script_path,
                "class": cls,
                "source": path.read_text(encoding="utf-8"),
            }
        )
    return entries


async def sync_folder(
    local_dir: str | Path,
    target_path: str,
    *,
    direction: str = "push",
    delete_missing: bool = False,
    studio_id=None,
    confirmed: bool = False,
):
    """Rojo-style 2-way script folder sync over MCP — zero external Rojo server required."""
    direction = str(direction).strip().lower()
    if direction not in ("push", "pull"):
        raise ValueError("direction must be 'push' or 'pull'.")
    folder = Path(local_dir).expanduser().resolve()
    target_segs = split_instance_path(target_path)

    if direction == "pull":
        # Pulling writes to local disk, not Studio — still guard against accidentally nuking folders.
        async with asyncio.timeout(35):
            async with session() as client:
                target = await resolve_studio(client, studio_id)
                code = f"""
local HttpService = game:GetService("HttpService")
{_LUAU_RESOLVE_HELPER}
local root, missing = _resolve({_luau_segments(target_segs)}, false)
if not root then
    error("Target container not found at segment: " .. tostring(missing), 0)
end
local scripts = {{}}
local function walk(inst, rel)
    for _, child in ipairs(inst:GetChildren()) do
        local nextRel = {{}}
        for _, s in ipairs(rel) do table.insert(nextRel, s) end
        table.insert(nextRel, child.Name)
        local hasScriptChildren = false
        for _, g in ipairs(child:GetDescendants()) do
            if g:IsA("LuaSourceContainer") then hasScriptChildren = true break end
        end
        if child:IsA("LuaSourceContainer") then
            table.insert(scripts, {{
                segments = nextRel,
                class = child.ClassName,
                source = child.Source or "",
                has_children = hasScriptChildren,
            }})
        end
        if child:IsA("Folder") or child:IsA("Model") or hasScriptChildren then
            walk(child, nextRel)
        end
    end
end
walk(root, {{}})
return HttpService:JSONEncode({{scripts = scripts}})
"""
                raw = await _exec_luau(client, target["id"], code, datamodel="Edit")
                data = _extract_luau_json(raw)
        folder.mkdir(parents=True, exist_ok=True)
        written = []
        for item in data.get("scripts", ()):
            segs = [re.sub(r'[<>:"/\\|?*]', "_", s) for s in item["segments"]]
            if not segs:
                continue
            suffix = _suffix_for_script_class(item["class"])
            if item.get("has_children"):
                out_path = folder.joinpath(*segs) / f"init{suffix}"
            else:
                out_path = folder.joinpath(*segs[:-1]) / f"{segs[-1]}{suffix}"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(item.get("source", ""), encoding="utf-8")
            written.append(str(out_path.relative_to(folder)).replace("\\", "/"))
        return {
            "studio": target,
            "direction": "pull",
            "local_dir": str(folder),
            "target_path": "/".join(target_segs),
            "files_written": len(written),
            "files": written,
        }

    # direction == "push": mutate Studio atomically with full Ctrl+Z Undo support.
    if confirmed is not True:
        raise PermissionError(
            "Pass confirmed=True after user approval before pushing scripts into Roblox Studio."
        )
    entries = _collect_local_scripts(folder)
    payload = json.dumps({"delete_missing": bool(delete_missing), "entries": entries})
    async with asyncio.timeout(45):
        async with session() as client:
            target = await resolve_studio(client, studio_id, require_edit=True)
            # Atomic folder push: because copy-pasting 14 ModuleScripts by hand is how people lose their will to live.
            body = f"""
{_LUAU_RESOLVE_HELPER}
local root, missing = _resolve({_luau_segments(target_segs)}, true)
if not root then
    error("Target container not found at segment: " .. tostring(missing), 0)
end
local cfg = HttpService:JSONDecode({luau_long_string(payload)})
local keep = {{}}
local created, updated, deleted = 0, 0, 0

for _, entry in ipairs(cfg.entries) do
    local segs = entry.segments
    local cur = root
    for i = 1, #segs - 1 do
        local seg = segs[i]
        local nxt = cur:FindFirstChild(seg)
        if not nxt then
            nxt = Instance.new("Folder")
            nxt.Name = seg
            nxt.Parent = cur
        end
        keep[nxt] = true
        cur = nxt
    end
    local leaf = segs[#segs]
    local inst = cur:FindFirstChild(leaf)
    if inst and inst.ClassName ~= entry.class then
        -- Promote/demote container (e.g. Folder -> ModuleScript for init.luau) without torching its kids.
        local replacement = Instance.new(entry.class)
        replacement.Name = leaf
        for _, child in ipairs(inst:GetChildren()) do
            child.Parent = replacement
        end
        replacement.Parent = cur
        inst:Destroy()
        inst = replacement
        created += 1
    elseif not inst then
        inst = Instance.new(entry.class)
        inst.Name = leaf
        inst.Parent = cur
        created += 1
    else
        updated += 1
    end
    inst.Source = entry.source
    keep[inst] = true
end

if cfg.delete_missing then
    for _, desc in ipairs(root:GetDescendants()) do
        if desc:IsA("LuaSourceContainer") and not keep[desc] then
            desc:Destroy()
            deleted += 1
        end
    end
end

return HttpService:JSONEncode({{
    created = created,
    updated = updated,
    deleted = deleted,
    total_synced = #cfg.entries,
}})
"""
            code = _luau_undo_wrap(f"Forge Sync Folder: {folder.name}", body)
            raw = await _exec_luau(client, target["id"], code, datamodel="Edit")
            return {
                "studio": target,
                "direction": "push",
                "local_dir": str(folder),
                "target_path": "/".join(target_segs),
                **_extract_luau_json(raw),
            }


async def upload_asset(
    path, creator_id, *, group=False, confirmed=False, api_key=None, transport=None
):
    """Create one owned model only after explicit upload confirmation."""
    import httpx

    if confirmed is not True:
        raise PermissionError("Confirm the Roblox upload first")
    path = Path(path)
    key = (api_key or os.getenv("FORGE_ROBLOX_API_KEY") or "").strip()
    if not key or not re.fullmatch(r"[1-9][0-9]*", str(creator_id)):
        raise ValueError("Configure FORGE_ROBLOX_API_KEY and a numeric creator ID")
    if path.suffix.lower() != ".glb" or not 12 <= path.stat().st_size <= 20_000_000:
        raise ValueError("Provide a GLB no larger than 20 MB")
    data = await asyncio.to_thread(path.read_bytes)
    if not data.startswith(b"glTF"):
        raise ValueError("Invalid GLB header")
    creator = {"groupId" if group else "userId": str(creator_id)}
    metadata = {
        "assetType": "Model",
        "displayName": path.stem,
        "description": "Forge Studio",
        "creationContext": {"creator": creator},
    }
    files = {
        "request": (None, json.dumps(metadata), "application/json"),
        "fileContent": (path.name, data, "model/gltf-binary"),
    }
    async with httpx.AsyncClient(
        base_url="https://apis.roblox.com/assets/v1/",
        headers={"x-api-key": key},
        transport=transport,
        timeout=60,
        follow_redirects=False,
    ) as client:
        reply = await client.post("assets", files=files)
        reply.raise_for_status()
        operation = reply.json()
        for attempt in range(32):
            if operation.get("error"):
                raise RuntimeError(
                    "Roblox rejected the asset. Check permissions and moderation status."
                )
            if operation.get("done"):
                asset = str(operation["response"]["assetId"])
                if not re.fullmatch(r"[1-9][0-9]*", asset):
                    raise ValueError("Invalid model ID returned by Roblox")
                return asset
            route = operation.get("path", "")
            if not re.fullmatch(r"operations/[A-Za-z0-9_-]+", route):
                raise ValueError("Unexpected Roblox operation path")
            if attempt:
                await asyncio.sleep(min(attempt, 5))
            reply = await client.get(route)
            reply.raise_for_status()
            operation = reply.json()
    raise TimeoutError(f"Upload still processing. Check {route} before trying again.")


async def publish_bundle(
    report,
    target,
    creator_id,
    *,
    group=False,
    position=None,
    api_key=None,
    confirmed=False,
):
    """Explicit delivery of a locally compiled bundle. Never invoked by previews or exports."""
    if confirmed is not True or target.get("mode") != "Edit":
        raise PermissionError("Confirm the upload and select a place in Edit mode")
    if len(report["files"]) != 1:
        raise ValueError("Import multi-file districts locally")
    overlay = Path(report["overlay"]).read_text(encoding="utf-8")
    move_line = (
        f"root:PivotTo(CFrame.new({position[0]}, {position[1]}, {position[2]}))"
        if position is not None and any(position)
        else ""
    )
    async with session() as client:
        if target not in await _studios(client):
            raise RuntimeError("Studio changed. Confirm the current target first.")
        # Yes, we poll Open Cloud like a desperate ex waiting on a text back. Roblox gives us no webhooks.
        asset = await upload_asset(
            report["glb"], creator_id, group=group, api_key=api_key, confirmed=True
        )
        code = f"""
local root=game:GetService("InsertService"):LoadAsset({asset})
root.Name="Forge_{asset}"
root:SetAttribute("ForgeSource", "rbxassetid://{asset}")
assert(not workspace:FindFirstChild(root.Name), "Model already exists")
root.Parent=workspace
local ok,result=pcall(function()
{overlay.replace("local suppliedRoot = nil", "local suppliedRoot = root", 1)}
end)
if not ok then root:Destroy() error(result) end
{move_line}
return "Forge created "..root.Name.." ("..#root:GetDescendants().." parts)"
"""
        try:
            await perform(client, target, code)
        except Exception as exc:
            raise RuntimeError(
                f"Uploaded {asset}. Studio insertion was not confirmed."
            ) from exc
    return {"asset_id": asset, "uri": "rbxassetid://" + asset}


def error_text(exc):
    while isinstance(exc, BaseExceptionGroup):
        exc = exc.exceptions[0]
    return str(exc) or type(exc).__name__
