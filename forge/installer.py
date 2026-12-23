"""Native Windows installer & uninstaller for Forge Studio.

Generates a real multi-DPI .ico, creates Start Menu & Desktop shortcuts, registers
Start-with-Windows (in tray) + Add/Remove Programs, and wires MCP across every AI editor.
Because double-clicking raw .cmd scripts like it's MS-DOS 6.22 is beneath us.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from . import core
from .desktop import set_startup_enabled, startup_command
from .install import install as install_mcp

APP_NAME = "Forge Studio"
APP_VERSION = "2.1.0"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ForgeStudio"
ICO_PATH = core.ROOT / "assets" / "forge.ico"


def _pythonw(root: Path) -> Path:
    venv = root / ".venv" / "Scripts" / "pythonw.exe"
    if venv.is_file():
        return venv
    cur = Path(sys.executable)
    sib = cur.with_name("pythonw.exe")
    return sib if sib.is_file() else cur


def _python(root: Path) -> Path:
    venv = root / ".venv" / "Scripts" / "python.exe"
    return venv if venv.is_file() else Path(sys.executable)


def _ps_escape(text: str) -> str:
    return text.replace("'", "''")


def _desktop_dir() -> Path:
    # Respect Windows/OneDrive KnownFolder redirection instead of assuming %USERPROFILE%\Desktop.
    if sys.platform == "win32":
        out = subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "[Environment]::GetFolderPath('Desktop')",
            ],
            text=True,
        ).strip()
        if out:
            return Path(out)
    return Path.home() / "Desktop"


def _start_menu_dir() -> Path:
    appdata = os.getenv("APPDATA")
    if appdata:
        return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    return Path.home()


def _create_shortcut(lnk: Path, target: Path, args: str, cwd: Path, ico: Path, desc: str):
    lnk.parent.mkdir(parents=True, exist_ok=True)
    ps = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{_ps_escape(str(lnk))}'); "
        f"$s.TargetPath = '{_ps_escape(str(target))}'; "
        f"$s.Arguments = '{_ps_escape(args)}'; "
        f"$s.WorkingDirectory = '{_ps_escape(str(cwd))}'; "
        f"$s.IconLocation = '{_ps_escape(str(ico))},0'; "
        f"$s.Description = '{_ps_escape(desc)}'; "
        "$s.Save()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        check=True,
        capture_output=True,
    )


def _register_uninstall(root: Path, ico: Path):
    if sys.platform != "win32":
        return
    import winreg

    uninstaller = root / "Uninstall Forge Studio.cmd"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
        for name, val in (
            ("DisplayName", APP_NAME),
            ("DisplayVersion", APP_VERSION),
            ("Publisher", APP_NAME),
            ("InstallLocation", str(root)),
            ("DisplayIcon", f"{ico},0"),
            ("UninstallString", f'"{uninstaller}"'),
            ("QuietUninstallString", f'"{_python(root)}" -m forge.installer --uninstall'),
        ):
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, val)
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)


def _unregister_uninstall():
    if sys.platform != "win32":
        return
    import winreg

    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except FileNotFoundError:
        pass


def _register_antigravity_mcp(root: Path) -> Path | None:
    cfg_path = Path.home() / ".gemini" / "antigravity" / "mcp_config.json"
    if not cfg_path.parent.exists():
        return None
    data = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    servers = data.setdefault("mcpServers", {})
    entry = {
        "command": str(_python(root)),
        "args": ["-m", "forge.server"],
        "cwd": str(root),
    }
    if servers.get("forge") == entry:
        return None
    servers["forge"] = entry
    cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return cfg_path


def _stop_running_forge():
    if sys.platform != "win32":
        return
    # Gently kill stale pythonw -m forge instances so the new install doesn't just wake an old zombie binary.
    ps = (
        "Get-CimInstance Win32_Process | "
        "Where-Object { $_.Name -match '^pythonw?\\.exe$' -and $_.CommandLine -match '-m\\s+forge(\\s|$)' -and $_.ProcessId -ne "
        + str(os.getpid())
        + " } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        check=False,
        capture_output=True,
    )


def install_desktop(
    *,
    root: Path | None = None,
    desktop_shortcut: bool = True,
    startup: bool = True,
    mcp: bool = True,
    launch: bool = False,
    tray_only: bool = False,
) -> dict:
    """Install Forge Studio cleanly as a native Windows desktop + tray app."""
    from .theme import write_ico

    base = Path(root or core.ROOT).resolve()
    ico = write_ico(base / "assets" / "forge.ico")
    exe = _pythonw(base)
    created = []

    if sys.platform == "win32":
        start_lnk = _start_menu_dir() / f"{APP_NAME}.lnk"
        _create_shortcut(
            start_lnk,
            exe,
            "-m forge",
            base,
            ico,
            "Forge Studio — Architectural 3D Engine & Roblox Studio MCP",
        )
        created.append(str(start_lnk))
        if desktop_shortcut:
            desk_lnk = _desktop_dir() / f"{APP_NAME}.lnk"
            _create_shortcut(
                desk_lnk,
                exe,
                "-m forge",
                base,
                ico,
                "Forge Studio — Architectural 3D Engine & Roblox Studio MCP",
            )
            created.append(str(desk_lnk))
        set_startup_enabled(startup, root=base)
        _register_uninstall(base, ico)

    mcp_paths = []
    if mcp:
        mcp_paths = [str(p) for p in install_mcp("all", workspace=base)]
        ag = _register_antigravity_mcp(base)
        if ag:
            mcp_paths.append(str(ag))

    if launch:
        _stop_running_forge()
        args = ["-m", "forge", "--tray"] if tray_only else ["-m", "forge"]
        creationflags = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
        subprocess.Popen(
            [str(exe), *args],
            cwd=str(base),
            creationflags=creationflags,
            close_fds=True,
        )

    return {
        "version": APP_VERSION,
        "root": str(base),
        "icon": str(ico),
        "startup": startup_command(base) if startup else None,
        "shortcuts": created,
        "mcp_updated": mcp_paths,
        "launched": launch,
    }


def uninstall_desktop(*, root: Path | None = None) -> dict:
    """Remove shortcuts, startup entry, and Add/Remove Programs registration (preserves user projects)."""
    removed = []
    if sys.platform == "win32":
        _stop_running_forge()
        for lnk in (
            _start_menu_dir() / f"{APP_NAME}.lnk",
            _desktop_dir() / f"{APP_NAME}.lnk",
        ):
            if lnk.exists():
                lnk.unlink()
                removed.append(str(lnk))
        set_startup_enabled(False)
        _unregister_uninstall()
    return {"removed": removed, "projects_preserved": True}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Install or uninstall Forge Studio on Windows (icon, shortcuts, startup tray, MCP)."
    )
    parser.add_argument("--uninstall", action="store_true", help="Remove Windows integration")
    parser.add_argument("--no-desktop", action="store_true", help="Skip Desktop shortcut")
    parser.add_argument("--no-startup", action="store_true", help="Skip Start-with-Windows tray entry")
    parser.add_argument("--no-mcp", action="store_true", help="Skip MCP client config updates")
    parser.add_argument("--launch", action="store_true", help="Restart and launch Forge Studio after install")
    parser.add_argument("--tray", action="store_true", help="When used with --launch, start hidden in tray")
    args = parser.parse_args(argv)

    if args.uninstall:
        res = uninstall_desktop()
        print("Uninstalled Forge Studio integration (saved projects preserved).")
        for item in res["removed"]:
            print("  Removed:", item)
        return 0

    res = install_desktop(
        desktop_shortcut=not args.no_desktop,
        startup=not args.no_startup,
        mcp=not args.no_mcp,
        launch=args.launch,
        tray_only=args.tray,
    )
    print(f"Installed {APP_NAME} v{res['version']} from {res['root']}")
    print("  Icon:", res["icon"])
    for s in res["shortcuts"]:
        print("  Shortcut:", s)
    if res["startup"]:
        print("  Startup (tray):", res["startup"])
    for m in res["mcp_updated"]:
        print("  MCP updated:", m)
    if res["launched"]:
        print("  Launched Forge Studio.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
