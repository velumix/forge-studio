"""Configure the local Forge MCP server without replacing other editor settings."""

import argparse
import json
import os
import re
import stat
import tempfile
import tomllib
from collections.abc import MutableMapping
from pathlib import Path

import tomlkit

_ROOT = Path(__file__).resolve().parents[1]
_CLIENTS = {
    "cursor": (".cursor/mcp.json", ".cursor/rules/forge-studio.mdc"),
    "vscode": (".vscode/mcp.json", ".github/copilot-instructions.md"),
    "codex": ("config.toml", "AGENTS.md"),
    "claude": (".mcp.json", "AGENTS.md"),
}
_BEGIN = "<!-- forge-studio:begin -->"
_END = "<!-- forge-studio:end -->"
_PROMPT = """## Forge Studio building & Roblox Studio workflow

1. Start buildings fast with `forge_compose_blueprint` (or `forge_create_blueprint`) and refine with `forge_patch_blueprint` + `forge_inspect_space`. For standalone 3D props, vehicles, monuments, or kitbash models, use `forge_build_model` (`forge_get_model_schema`). Reserve `forge_author_plugin` for unusual parametric landmarks.
2. Save snapshots with `forge_checkpoint` before risky edits. Inspect `forge_render_views` with `views="exterior_sheet"`, `views="interior_sheet"`, `show_qa=True`, `focus_node="..."`, or side-by-side `forge_compare_views`.
3. Run `forge_audit_scene` (and `forge_auto_fix` to heal door/stair/connectivity/budget defects automatically) until the report has zero errors.
4. Finish with `forge_compile_and_export` for optimized PBR .glb meshes of at most 18,000 triangles each and a walkable collision overlay, or deploy directly with `roblox_send_forge_model`.
5. For live Roblox Studio scripts & models, inspect first with `roblox_list_studios`, `roblox_explore_tree`, `roblox_search_scripts`, and `roblox_read_script`. Author undoable scripts/models with `roblox_write_script`, `roblox_patch_script`, `roblox_create_tree`, `roblox_sync_scripts`, `roblox_modify_instance`, `roblox_insert_asset`, or `roblox_execute_luau`, and verify with `roblox_playtest`, `roblox_console`, and `roblox_screenshot`. Get explicit permission (`confirmed=True`) before modifying Roblox Studio."""
_CURSOR_HEADER = """---
description: Design and validate Roblox architecture with Forge Studio
alwaysApply: true
---

"""


def _rules(source, cursor):
    block = f"{_BEGIN}\n{_PROMPT}\n{_END}"
    if _BEGIN in source or _END in source:
        if (
            source.count(_BEGIN) != 1
            or source.count(_END) != 1
            or source.index(_END) < source.index(_BEGIN)
        ):
            raise ValueError("Ambiguous Forge rules markers")
        return (
            source[: source.index(_BEGIN)]
            + block
            + source[source.index(_END) + len(_END) :]
        )
    prefix = (
        source + ("\n" if source.endswith("\n") else "\n\n")
        if source
        else (_CURSOR_HEADER if cursor else "")
    )
    return prefix + block + "\n"


def _mapping(value):
    if not isinstance(value, MutableMapping):
        raise TypeError("Expected an MCP server object")
    return value


def _check_transport(server):
    if "url" in server or server.get("type", "stdio") != "stdio":
        raise ValueError("A remote MCP server already uses the name forge")


def _toml(source, entry):
    doc = tomlkit.parse(source)
    if "mcp_servers" not in doc:
        doc["mcp_servers"] = tomlkit.table()
    servers = _mapping(doc["mcp_servers"])
    if "forge" not in servers:
        servers["forge"] = (
            tomlkit.inline_table()
            if isinstance(servers, tomlkit.items.InlineTable)
            else tomlkit.table()
        )
    forge = _mapping(servers["forge"])
    _check_transport(forge)
    if all(forge.get(k) == v for k, v in entry.items()):
        return source
    forge.update(entry)
    result = tomlkit.dumps(doc)
    if tomllib.loads(result) != doc.unwrap():
        raise ValueError("Could not safely round-trip Codex settings")
    return result


def _unique(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Duplicate JSON key in configuration")
    return value


def _jsonc(source):
    """Mask VS Code comments and trailing commas, retaining original text offsets."""

    def mask(match):
        token = match[0]
        return token if token.startswith('"') else " " * len(token)

    string = r'"(?:[^"\\]|\\.)*"'
    text = re.sub(string + r"|//[^\n]*|/\*.*?\*/", mask, source, flags=re.DOTALL)
    return re.sub(string + r"|,(?=\s*[}\]])", mask, text)


def _member(text, start, key):
    """Locate a value span in a previously validated object, including nested keys."""
    decode = json.JSONDecoder().raw_decode
    i = start + 1
    while True:
        while text[i] in " \t\r\n,":
            i += 1
        if text[i] == "}":
            return None
        name, i = decode(text, i)
        i = text.index(":", i) + 1
        while text[i].isspace():
            i += 1
        begin = i
        _, i = decode(text, i)
        if name == key:
            return begin, i


def _json(source, key, entry):
    source = source if source.strip() else "{}\n"
    text = _jsonc(source)
    config = _mapping(json.loads(text, object_pairs_hook=_unique))
    servers = _mapping(config.get(key, {}))
    forge = _mapping(servers.get("forge", {}))
    _check_transport(forge)
    if all(forge.get(k) == v for k, v in entry.items()):
        return source
    # Splice exactly one value. Comments, key order and whitespace elsewhere
    # remain byte-for-byte intact, including JSONC comments and trailing commas.
    root = text.index("{")
    span = _member(text, root, key)
    start = span[0] if span else root
    target = _member(text, start, "forge") if span else None
    prefix = "    " if span else "  "
    merged = forge | entry
    value = merged if span else {"forge": merged}
    encoded = json.dumps(value, ensure_ascii=False, indent=2).replace(
        "\n", "\n" + prefix
    )
    if target:
        result = source[: target[0]] + encoded + source[target[1] :]
    else:
        comma = "," if (servers if span else config) else ""
        prop = json.dumps("forge" if span else key)
        insert = f"\n{prefix}{prop}: {encoded}{comma}"
        if source[start + 1 : start + 2] != "\n":
            insert += "\n" + prefix[:-2]
        result = source[: start + 1] + insert + source[start + 1 :]
    config[key] = servers
    servers["forge"] = merged
    if json.loads(_jsonc(result), object_pairs_hook=_unique) != config:
        raise ValueError("Could not safely round-trip editor settings")
    return result


def _replace(path, expected, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temp = Path(output.name)
    try:
        temp.write_bytes(content)
        if (
            path.is_symlink()
            or (path.read_bytes() if path.exists() else None) != expected
        ):
            raise ValueError(f"Settings changed during installation at {path}")
        if expected is not None:
            temp.chmod(stat.S_IMODE(path.stat().st_mode))
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def install(client, workspace=None, *, codex_home=None, dry_run=False):
    """Return the paths updated, or the proposed changes for a dry run."""
    if client not in (*_CLIENTS, "all"):
        raise ValueError("Unknown MCP client")
    root = Path(workspace or _ROOT).expanduser().resolve()
    home = (
        Path(codex_home or os.getenv("CODEX_HOME") or Path.home() / ".codex")
        .expanduser()
        .resolve()
    )
    python = (
        root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    server = {"command": str(python), "args": ["-m", "forge.server"], "cwd": str(root)}
    changes = {}
    for name in _CLIENTS if client == "all" else [client]:
        config, rules = _CLIENTS[name]
        for file in (config, rules):
            base = home if file == "config.toml" else root
            path = base / file
            if path in changes:
                continue
            if path.is_symlink() or not path.resolve().is_relative_to(base):
                raise ValueError(f"Refusing redirected configuration path {path}")
            old = path.read_bytes() if path.exists() else None
            data = old or b""
            try:
                encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
                source = data.decode(encoding)
                newline = "\r\n" if "\r\n" in source else "\n"
                source = source.replace("\r\n", "\n")
                if file == rules:
                    text = _rules(source, name == "cursor")
                elif name == "codex":
                    text = _toml(source, server)
                elif name == "vscode":
                    text = _json(source, "servers", {"type": "stdio", **server})
                else:
                    text = _json(source, "mcpServers", server)
                if source != text:
                    changes[path] = (old, text.replace("\n", newline).encode(encoding))
            except (ValueError, TypeError, tomlkit.exceptions.TOMLKitError) as exc:
                raise ValueError(f"Check the configuration in {path} ({exc})") from exc
    # Validate every target before writing anything, even for --client all.
    if not dry_run:
        for path, (old, new) in changes.items():
            _replace(path, old, new)
    return list(changes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", required=True, choices=(*_CLIENTS, "all"))
    parser.add_argument(
        "--workspace",
        type=Path,
        help="Forge Studio checkout (default: current installation)",
    )
    parser.add_argument(
        "--codex-home", type=Path, help="Override CODEX_HOME, normally ~/.codex"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List proposed changes without writing files",
    )
    args = parser.parse_args(argv)
    try:
        paths = install(**vars(args))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    for path in paths:
        print("Would update" if args.dry_run else "Updated", path)
    if not paths:
        print("Forge Studio is already configured.")


if __name__ == "__main__":
    main()
