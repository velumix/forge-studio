"""No installer test reads or writes the real home directory or editor settings."""

import json
import os
import tomllib
from pathlib import Path

import pytest

from forge.install import install, main


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def test_cli_dry_run_and_install_all(tmp_path, capsys, monkeypatch):
    root = tmp_path / "Forge Café with spaces"
    home = tmp_path / "codex"
    monkeypatch.setenv("CODEX_HOME", str(home))
    args = ["--client", "all", "--workspace", str(root)]
    main(args + ["--dry-run"])
    assert capsys.readouterr().out.count("Would update") == 7
    assert not home.exists() and not root.exists()
    main(args)
    assert capsys.readouterr().out.count("Updated") == 7
    for file, key in (
        (".cursor/mcp.json", "mcpServers"),
        (".vscode/mcp.json", "servers"),
        (".mcp.json", "mcpServers"),
    ):
        entry = json.loads((root / file).read_bytes())[key]["forge"]
        assert entry["args"] == ["-m", "forge.server"]
        assert entry["cwd"] == str(root)
        path = Path(entry["command"])
        assert path.is_absolute() and path.parent.parent == root / ".venv"
        assert path.name == ("python.exe" if os.name == "nt" else "python")
        if key == "servers":
            assert entry["type"] == "stdio"
    assert (
        tomllib.loads((home / "config.toml").read_text("utf-8"))["mcp_servers"]["forge"]
        == entry
    )
    for file in (
        "AGENTS.md",
        ".github/copilot-instructions.md",
        ".cursor/rules/forge-studio.mdc",
    ):
        text = (root / file).read_text("utf-8")
        assert all(
            word in text
            for word in (
                "forge_patch_blueprint",
                "exterior_sheet",
                "interior_sheet",
                "forge_audit_scene",
                "forge_compile_and_export",
            )
        )
        if file.endswith(".mdc"):
            assert text.startswith("---\n") and "alwaysApply: true" in text
    assert not install("all", root, codex_home=home)


def test_preserve_jsonc_rules_and_other_servers(tmp_path):
    config = tmp_path / ".vscode/mcp.json"
    rules = tmp_path / ".github/copilot-instructions.md"
    unrelated = (
        '"other": {"url":"https://host/v1,}/*a*/","values":[1,2,3,]}, // keep this'
    )
    source = (
        '{\r\n /* editor */ "inputs": [], "servers": {\r\n'
        + unrelated
        + '\r\n"forge":{"command":"old","env":{"LANG":"fr"}},\r\n},\r\n}'
    )
    _write(config, "\ufeff" + source)
    _write(rules, "# Existing instructions\r\n")
    install("vscode", tmp_path, codex_home=tmp_path / "home")
    text = config.read_bytes().decode("utf-8")
    assert text.startswith("\ufeff{\r\n /* editor */")
    assert unrelated in text and '"LANG": "fr"' in text and '"old"' not in text
    assert rules.read_bytes().startswith(b"# Existing instructions\r\n")
    assert not install("vscode", tmp_path, codex_home=tmp_path / "home")


@pytest.mark.parametrize(
    "source",
    [
        "[mcp_servers.other]\ncommand='python'  # keep\n",
        "mcp_servers = { other={command='python'} } # keep\n",
        "mcp_servers.other.command = 'python' # keep\nmcp_servers.forge.command = 'old'\n",
        "[mcp_servers.other]\ncommand='python' # keep\n[mcp_servers.forge.env]\nLANG='fr'\n",
    ],
)
def test_codex_preserves_existing_tables_and_comments(tmp_path, source):
    home = tmp_path / "home"
    config = home / "config.toml"
    _write(config, "model='custom'\n" + source)
    install("codex", tmp_path, codex_home=home)
    text = config.read_text("utf-8")
    assert "model='custom'" in text and "# keep" in text
    result = tomllib.loads(text)["mcp_servers"]
    assert result["other"] == {"command": "python"}
    assert result["forge"]["args"] == ["-m", "forge.server"]
    if "LANG" in source:
        assert result["forge"]["env"] == {"LANG": "fr"}
    assert not install("codex", tmp_path, codex_home=home)


@pytest.mark.parametrize(
    ("file", "bad"),
    [
        (".mcp.json", "{bad json"),
        (".mcp.json", '{"mcpServers":[]}'),
        (".mcp.json", '{"mcpServers":{"forge":{"url":"http://example.org"}}}'),
        (".mcp.json", '{"other":1,"other":2}'),
        ("home/config.toml", "[broken"),
        ("home/config.toml", "mcp_servers=42"),
        ("AGENTS.md", "<!-- forge-studio:begin -->"),
    ],
)
def test_invalid_input_prevents_writes_for_all_clients(tmp_path, file, bad):
    _write(tmp_path / file, bad)
    with pytest.raises(ValueError):
        install("all", tmp_path, codex_home=tmp_path / "home")
    assert not (tmp_path / ".cursor").exists()
    assert (tmp_path / file).read_bytes() == bad.encode("utf-8")


def test_rule_refresh_preserves_unmanaged_text(tmp_path):
    rules = tmp_path / "AGENTS.md"
    _write(
        rules,
        "Intro\n<!-- forge-studio:begin -->old<!-- forge-studio:end -->\nKeep this",
    )
    install("claude", tmp_path, codex_home=tmp_path / "home")
    text = rules.read_text("utf-8")
    assert text.startswith("Intro\n") and text.endswith("\nKeep this")
    assert "old" not in text and "forge_create_blueprint" in text
