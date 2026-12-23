"""Unit tests for the supercharged Forge Studio system tray companion."""

import ctypes
import sys
from ctypes import wintypes
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication

from forge import core
from forge.desktop import (
    HOTKEY_ID,
    HOTKEY_LABEL,
    WM_HOTKEY,
    GlobalHotkey,
    Tray,
    set_startup_enabled,
    startup_command,
    startup_enabled,
)
from forge.window import Window


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication(["tests", "-platform", "offscreen"])


@pytest.fixture
def tray_env(app, monkeypatch, tmp_path):
    monkeypatch.setattr(core, "DB", tmp_path / "tray.db")
    settings = QSettings(str(tmp_path / "tray.ini"), QSettings.IniFormat)
    win = Window(auto_connect=False)
    win.run_job = Mock()
    tray = Tray(win, settings=settings, enable_hotkey=False)
    win.tray = tray
    tray.refresh_status()
    yield win, tray, settings
    tray.cleanup()
    win.saved = (win.kind, win.params)
    win.close()
    win.deleteLater()
    app.processEvents()


def test_startup_command_prefers_venv_pythonw(tmp_path):
    pythonw = tmp_path / ".venv" / "Scripts" / "pythonw.exe"
    pythonw.parent.mkdir(parents=True)
    pythonw.write_bytes(b"")
    cmd = startup_command(tmp_path)
    assert cmd == f'"{pythonw}" -m forge --tray'


def test_startup_registry_roundtrip_mocked(monkeypatch, tmp_path):
    if sys.platform != "win32":
        pytest.skip("Windows-only registry startup test")
    import winreg

    store = {}

    class FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(winreg, "OpenKey", lambda *args, **kwargs: FakeKey())

    def fake_query(key, name):
        if name not in store:
            raise FileNotFoundError(name)
        return store[name], winreg.REG_SZ

    def fake_set(key, name, reserved, kind, value):
        store[name] = value

    def fake_delete(key, name):
        if name not in store:
            raise FileNotFoundError(name)
        del store[name]

    monkeypatch.setattr(winreg, "QueryValueEx", fake_query)
    monkeypatch.setattr(winreg, "SetValueEx", fake_set)
    monkeypatch.setattr(winreg, "DeleteValue", fake_delete)

    assert not startup_enabled()
    assert set_startup_enabled(True, root=tmp_path)
    assert startup_enabled()
    assert "--tray" in store["ForgeStudio"]
    assert not set_startup_enabled(False)
    assert not startup_enabled()


def test_global_hotkey_registration_and_wm_hotkey_dispatch(app, monkeypatch):
    if sys.platform != "win32":
        pytest.skip("Windows-only RegisterHotKey test")
    fake_user32 = SimpleNamespace(
        RegisterHotKey=Mock(return_value=1),
        UnregisterHotKey=Mock(return_value=1),
    )
    hk = GlobalHotkey()
    monkeypatch.setattr(hk, "_user32", lambda: fake_user32)
    fired = []
    hk.triggered.connect(lambda: fired.append(True))

    assert hk.start()
    assert hk.active
    fake_user32.RegisterHotKey.assert_called_once()

    # Matching WM_HOTKEY message triggers the signal.
    msg = wintypes.MSG()
    msg.message = WM_HOTKEY
    msg.wParam = HOTKEY_ID
    handled, result = hk.nativeEventFilter(
        b"windows_generic_MSG", ctypes.addressof(msg)
    )
    assert handled is True and result == 0
    assert fired == [True]

    # Non-matching ID or message is ignored.
    msg.wParam = HOTKEY_ID + 1
    assert hk.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg)) == (
        False,
        0,
    )
    assert len(fired) == 1

    hk.stop()
    assert not hk.active
    fake_user32.UnregisterHotKey.assert_called_once()


def test_global_hotkey_handles_conflict_gracefully(app, monkeypatch):
    if sys.platform != "win32":
        pytest.skip("Windows-only RegisterHotKey test")
    fake_user32 = SimpleNamespace(
        RegisterHotKey=Mock(return_value=0),
        UnregisterHotKey=Mock(return_value=1),
    )
    hk = GlobalHotkey()
    monkeypatch.setattr(hk, "_user32", lambda: fake_user32)
    assert not hk.start()
    assert not hk.active


def test_tray_menu_status_projects_and_moods(tray_env):
    win, tray, _ = tray_env
    win.studios = [{"name": "Downtown (placeId:123)", "mode": "Edit", "id": "s1"}]
    tray.refresh_status()
    tray._populate_menu()

    assert "Hotel Azura" in tray.status_project_action.text()
    assert "Connected (Downtown)" in tray.status_studio_action.text()
    assert "Connected (Downtown)" in tray.toolTip()
    assert tray._badge_state == "connected"

    # Switch project via tray menu.
    project_actions = {a.text(): a for a in tray.projects_menu.actions()}
    assert "Cedar Heights" in project_actions
    project_actions["Cedar Heights"].trigger()
    assert win.name == "Cedar Heights"

    # Switch lighting mood via tray menu.
    tray.mood_actions["neon_rain_night"].trigger()
    assert win.view.mood == "neon_rain_night"

    # Trigger Studio refresh via tray.
    tray.scan_action.trigger()
    win.run_job.assert_called_once()


def test_tray_toggle_window_and_notifications(tray_env, monkeypatch, tmp_path):
    win, tray, settings = tray_env
    monkeypatch.setattr(tray, "isVisible", lambda: True)
    shown = []
    monkeypatch.setattr(
        tray, "showMessage", lambda title, msg, *args: shown.append((title, msg))
    )

    # Background MCP update fires toast when hidden and unfocused.
    win.hide()
    win.handle_command({"cmd": "project_updated", "name": "Hotel Azura"})
    assert len(shown) == 1
    assert shown[0][0] == "MCP Sync"
    assert "Hotel Azura" in shown[0][1]

    # Muting notifications suppresses toasts and persists preference.
    tray.toggle_notifications(False)
    assert not tray.notifications_enabled
    assert settings.value("tray/notifications") in (False, "false")
    win.handle_command({"cmd": "project_updated", "name": "Cedar Heights"})
    assert len(shown) == 1

    # Re-enable and verify export toast click opens export folder.
    tray.toggle_notifications(True)
    export_dir = tmp_path / "export_out"
    export_dir.mkdir()
    opened_urls = []
    monkeypatch.setattr(
        QDesktopServices, "openUrl", lambda url: opened_urls.append(url.toLocalFile())
    )
    assert tray.notify("Export Complete", "12 mesh nodes", folder=export_dir)
    tray._toast_clicked()
    assert len(opened_urls) == 1
    assert opened_urls[0].replace("\\", "/").endswith("export_out")

    # toggle_window hides when visible + active, opens otherwise.
    monkeypatch.setattr(win, "isVisible", lambda: True)
    monkeypatch.setattr(win, "isMinimized", lambda: False)
    monkeypatch.setattr(win, "isActiveWindow", lambda: True)
    hidden = []
    monkeypatch.setattr(win, "hide", lambda: hidden.append(True))
    tray.toggle_window()
    assert hidden == [True]


def test_tray_background_build_notifies_when_hidden(tray_env, app, monkeypatch, tmp_path):
    from forge.compiler import export
    from forge.ir import SceneGraph
    from forge.qa import audit_scene

    win, tray, _ = tray_env
    monkeypatch.setattr(tray, "isVisible", lambda: True)
    shown = []
    monkeypatch.setattr(
        tray, "showMessage", lambda title, msg, *args: shown.append((title, msg))
    )
    result = audit_scene(SceneGraph.from_legacy_scene(win.scene))
    monkeypatch.setattr(
        export, "compile_asset", Mock(return_value={"mesh_nodes": 7, "audit": result})
    )
    monkeypatch.setattr(core, "ROOT", tmp_path)

    win.hide()
    tray.compile_action.trigger()
    assert tray._badge_state == "busy"
    task = win.build_job
    assert task.wait(15000)
    app.processEvents()

    assert tray._last_export_dir is not None
    assert any("Export Complete" in title for title, _ in shown)
    assert any("7 mesh nodes" in msg for _, msg in shown)


def test_tray_hotkey_toggle_updates_tooltip(tray_env, monkeypatch):
    if sys.platform != "win32":
        pytest.skip("Windows-only hotkey UI test")
    _, tray, _ = tray_env
    monkeypatch.setattr(tray.hotkey, "start", lambda: _activate(tray.hotkey, True))
    monkeypatch.setattr(tray.hotkey, "stop", lambda: _activate(tray.hotkey, False))

    tray.toggle_hotkey(True)
    assert tray.hotkey.active
    assert HOTKEY_LABEL in tray.toolTip()

    tray.toggle_hotkey(False)
    assert not tray.hotkey.active
    assert HOTKEY_LABEL not in tray.toolTip()


def _activate(hk, state):
    hk.active = state
    return state
