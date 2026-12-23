"""Window lifetime, global hotkey, startup, and single-instance activation."""

import ctypes
import json
import sys
from contextlib import suppress
from pathlib import Path
from tempfile import gettempdir
from time import monotonic, sleep

from PySide6.QtCore import (
    QAbstractNativeEventFilter,
    QEvent,
    QLockFile,
    QObject,
    QSettings,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import QActionGroup, QDesktopServices
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QMenu,
    QSystemTrayIcon,
)

from . import core
from .ipc import MAX_LINE, notify_desktop, session_name
from .moods import MOODS
from .theme import mark
from .watcher import ScriptSyncDaemon

__all__ = [
    "GlobalHotkey",
    "Session",
    "Tray",
    "notify_desktop",
    "restore",
    "set_startup_enabled",
    "startup_command",
    "startup_enabled",
]

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "ForgeStudio"
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
VK_F = 0x46
HOTKEY_ID = 0x4647  # 'FG'
HOTKEY_LABEL = "Ctrl+Alt+F"

_BADGE_COLORS = {
    "idle": None,
    "connected": "#64ddb0",
    "busy": "#ffb84d",
    "error": "#ff6b6b",
}


def startup_command(root=None):
    """Build the Windows Run command that launches Forge hidden in the tray."""
    base = Path(root) if root is not None else core.ROOT
    venv_pythonw = base / ".venv" / "Scripts" / "pythonw.exe"
    if venv_pythonw.is_file():
        exe = venv_pythonw
    else:
        current = Path(sys.executable)
        sibling = current.with_name("pythonw.exe")
        exe = sibling if sibling.is_file() else current
    return f'"{exe}" -m forge --tray'


def startup_enabled(*, value_name=RUN_VALUE):
    """Return True when Forge Studio is registered to launch at Windows sign-in."""
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, value_name)
            return isinstance(value, str) and bool(value.strip())
    except OSError:
        return False


def set_startup_enabled(enabled, *, root=None, value_name=RUN_VALUE):
    """Enable or disable launching Forge Studio hidden in the tray on Windows sign-in."""
    if sys.platform != "win32":
        return False
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
    ) as key:
        if enabled:
            winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, startup_command(root))
            return True
        try:
            winreg.DeleteValue(key, value_name)
        except FileNotFoundError:
            pass
        return False


class _HotkeySignals(QObject):
    triggered = Signal()


class GlobalHotkey(QAbstractNativeEventFilter):
    """System-wide Windows hotkey (Ctrl+Alt+F) that works while hidden in the tray."""

    def __init__(
        self,
        *,
        hotkey_id=HOTKEY_ID,
        modifiers=MOD_CONTROL | MOD_ALT | MOD_NOREPEAT,
        vk=VK_F,
    ):
        super().__init__()
        self.hotkey_id = hotkey_id
        self.modifiers = modifiers
        self.vk = vk
        self.active = False
        self._signals = _HotkeySignals()
        self.triggered = self._signals.triggered

    def _user32(self):
        return ctypes.windll.user32

    def start(self):
        if self.active:
            return True
        if sys.platform != "win32":
            return False
        app = QApplication.instance()
        if app is None:
            return False
        try:
            ok = bool(
                self._user32().RegisterHotKey(
                    None, self.hotkey_id, self.modifiers, self.vk
                )
            )
        except Exception:  # noqa: BLE001 - Never block startup if OS hotkey fails.
            return False
        if not ok:
            return False
        app.installNativeEventFilter(self)
        self.active = True
        return True

    def stop(self):
        if not self.active:
            return
        self.active = False
        app = QApplication.instance()
        if app is not None:
            app.removeNativeEventFilter(self)
        if sys.platform == "win32":
            with suppress(OSError, AttributeError):
                self._user32().UnregisterHotKey(None, self.hotkey_id)

    def nativeEventFilter(self, eventType, message):
        if not self.active or bytes(eventType) != b"windows_generic_MSG":
            return False, 0
        try:
            from ctypes import wintypes

            msg = wintypes.MSG.from_address(int(message))
        except Exception:  # noqa: BLE001 - Ignore unexpected native message pointers.
            return False, 0
        if msg.message == WM_HOTKEY and msg.wParam == self.hotkey_id:
            self.triggered.emit()
            return True, 0
        return False, 0


def _command(line):
    """Only forward supported fields with the types expected by the window."""
    try:
        msg = json.loads(line.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(msg, dict) or type(msg.get("focus", False)) is not bool:
        return None
    cmd = msg.get("cmd")
    if cmd == "ping":
        return {"cmd": cmd}
    if cmd in ("reload_project", "project_updated", "project_deleted"):
        name = msg.get("name")
        if (
            not isinstance(name, str)
            or not name.isprintable()
            or not 1 <= len(name.strip()) <= 48
        ):
            return None
        if cmd == "reload_project":
            msg["cmd"] = "project_updated"
        msg["name"] = name.strip()
        fields = ("cmd", "name", "focus")
    elif cmd == "plugins_reloaded":
        plugin = msg.get("plugin")
        if not isinstance(plugin, str) or not plugin.isidentifier():
            return None
        fields = ("cmd", "plugin", "focus")
    elif cmd == "set_view" and ("cut_y" in msg or "mood" in msg or "evening" in msg):
        if msg.get("cut_y", 0) is None:
            msg["cut_y"] = 0
        cut = msg.get("cut_y", 0)
        if type(cut) not in (int, float) or not abs(cut) <= 100_000:
            return None
        if "mood" in msg and msg["mood"] not in MOODS:
            return None
        if type(msg.get("evening", False)) is not bool:
            return None
        fields = ("cmd", "cut_y", "mood", "evening", "focus")
    else:
        return None
    return {key: msg[key] for key in fields if key in msg}


class Session(QObject):
    """One desktop per user and database, controlled by local JSON lines."""

    opened = Signal()
    command = Signal(dict)

    def __init__(self, database):
        super().__init__()
        self.name = session_name(database)
        self.lock = QLockFile(str(Path(gettempdir()) / (self.name + ".lock")))
        self.lock.setStaleLockTime(0)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        self.server.newConnection.connect(self._accept)

    def start(self):
        # Windows permits multiple servers on one pipe. Elect a listener before
        # creating the pipe, including when two launchers start simultaneously.
        deadline = monotonic() + 3
        while not self.lock.tryLock(0):
            if self.lock.error() != QLockFile.LockFailedError:
                raise RuntimeError("Could not create the local Forge session lock.")
            client = QLocalSocket()
            client.connectToServer(self.name)
            if client.waitForConnected(300):
                client.disconnectFromServer()
                return False
            if monotonic() >= deadline:
                raise RuntimeError("The running Forge session is not responding.")
            sleep(0.05)
        if sys.platform != "win32":
            QLocalServer.removeServer(self.name)
        if not self.server.listen(self.name):
            self.lock.unlock()
            raise RuntimeError(self.server.errorString())
        return True

    def _accept(self):
        while self.server.hasPendingConnections():
            self._listen(self.server.nextPendingConnection())

    def _listen(self, peer):
        # Let Qt buffer partial lines, including split UTF-8 characters.
        peer.setReadBufferSize(MAX_LINE)
        seen = False

        def read():
            nonlocal seen
            if peer.bytesAvailable():
                seen = True
            while peer.canReadLine():
                line = bytes(peer.readLine(MAX_LINE + 1))
                if not line.endswith(b"\n"):
                    peer.abort()
                    return
                payload = _command(line)
                if payload is None:
                    continue
                if payload["cmd"] != "ping":
                    self.command.emit(payload)
                if payload["cmd"] == "ping" or payload.get("focus"):
                    self.opened.emit()
            if (
                seen
                and peer.state() == QLocalSocket.ConnectedState
                and not peer.bytesAvailable()
            ):
                peer.write(b"1")
            if peer.bytesAvailable() >= MAX_LINE:
                peer.abort()

        def disconnected():
            if self.server.isListening():
                read()
                if not seen:  # Original launchers close without sending data.
                    self.opened.emit()
            peer.deleteLater()

        def expire():
            nonlocal seen
            seen = True  # Idle peers are not launch requests.
            peer.abort()

        peer.readyRead.connect(read)
        peer.disconnected.connect(disconnected)
        QTimer.singleShot(1500, peer, expire)
        if peer.state() == QLocalSocket.UnconnectedState:
            disconnected()
        else:
            read()

    def stop(self):
        self.server.close()
        # Closing a listener leaves accepted connections alive in Qt.
        for peer in self.server.findChildren(QLocalSocket):
            peer.abort()
        self.lock.unlock()


def restore(window):
    was_hidden = window.isHidden()
    if window.isMinimized():
        window.setWindowState(window.windowState() & ~Qt.WindowMinimized)
    window.show()
    if was_hidden and sys.platform == "win32":
        # A launcher using SW_HIDE can suppress the first native ShowWindow
        # even though Qt already reports the editor as visible.
        QTimer.singleShot(200, window, lambda: _check_exposed(window))
    target = QApplication.activeModalWidget() or window
    target.raise_()
    target.activateWindow()


def _check_exposed(window):
    handle = window.windowHandle()
    if (
        window.isVisible()
        and not window.isMinimized()
        and handle
        and not handle.isExposed()
    ):
        window.hide()
        window.show()
        window.activateWindow()


def _bool_setting(settings, key, default):
    raw = settings.value(key, default)
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        return raw.strip().lower() not in ("0", "false", "no", "off", "")
    return bool(raw)


class Tray(QSystemTrayIcon):
    """Always-on tray companion: quick actions, live status, hotkey, and toasts."""

    def __init__(self, window, *, settings=None, enable_hotkey=None):
        super().__init__(window.windowIcon(), window)
        self.window = window
        self.quitting = False
        self._settings = settings or QSettings("ForgeStudio", "ForgeStudio")
        self._badge_state = None
        self._icon_cache = {}
        self._last_error = False
        self._last_export_dir = None
        self._toast_folder = None
        self.notifications_enabled = _bool_setting(
            self._settings, "tray/notifications", True
        )
        self.sync_daemon = ScriptSyncDaemon(self)
        self.sync_daemon.synced.connect(self._on_scripts_synced)
        self.sync_daemon.error.connect(self._on_scripts_sync_error)
        self.sync_daemon.state_changed.connect(lambda _: self.refresh_status())

        self.hotkey = GlobalHotkey()
        self.hotkey.triggered.connect(self.toggle_window)
        want_hotkey = (
            enable_hotkey
            if enable_hotkey is not None
            else (
                _bool_setting(self._settings, "tray/global_hotkey", True)
                and QApplication.platformName() != "offscreen"
            )
        )
        if want_hotkey:
            self.hotkey.start()

        self.menu = QMenu(window)
        self.menu.aboutToShow.connect(self._populate_menu)

        self.status_project_action = self.menu.addAction("Project: —")
        self.status_project_action.setEnabled(False)
        self.status_studio_action = self.menu.addAction("Studio MCP: Offline")
        self.status_studio_action.setEnabled(False)
        self.menu.addSeparator()

        self.open_action = self.menu.addAction("Open Forge Studio")
        self.open_action.triggered.connect(self.open)
        self.menu.setDefaultAction(self.open_action)
        self.hide_action = self.menu.addAction("Hide to Tray")
        self.hide_action.triggered.connect(self.hide_window)
        self.menu.addSeparator()

        self.qa_action = self.menu.addAction("Run Architectural && Perf QA")
        self.qa_action.triggered.connect(lambda: self.run_build(False))
        self.compile_action = self.menu.addAction("Compile && Export (.glb + PBR)")
        self.compile_action.triggered.connect(lambda: self.run_build(True))
        self.publish_action = self.menu.addAction("Publish Bundle to Studio…")
        self.publish_action.triggered.connect(self.publish_bundle)
        self.scan_action = self.menu.addAction("Refresh Roblox Studio MCP")
        self.scan_action.triggered.connect(self.refresh_studio)
        self.exports_action = self.menu.addAction("Open Exports Folder")
        self.exports_action.triggered.connect(self.open_exports_folder)
        self.autosync_action = self.menu.addAction("Auto-Sync Scripts to Studio…")
        self.autosync_action.setCheckable(True)
        self.autosync_action.triggered.connect(self.configure_autosync)
        self.menu.addSeparator()

        self.projects_menu = self.menu.addMenu("Switch Project")
        self.mood_menu = self.menu.addMenu("Lighting Mood")
        self.mood_actions = {}
        mood_group = QActionGroup(self.mood_menu)
        mood_group.setExclusive(True)
        for mood in MOODS:
            action = self.mood_menu.addAction(mood.replace("_", " ").title())
            action.setCheckable(True)
            mood_group.addAction(action)
            action.triggered.connect(lambda checked, m=mood: self.set_mood(m))
            self.mood_actions[mood] = action
        self.menu.addSeparator()

        self.startup_action = None
        self.hotkey_action = None
        if sys.platform == "win32":
            self.startup_action = self.menu.addAction("Start with Windows (in tray)")
            self.startup_action.setCheckable(True)
            self.startup_action.setChecked(startup_enabled())
            self.startup_action.triggered.connect(self.toggle_startup)

            self.hotkey_action = self.menu.addAction(
                f"Global Hotkey ({HOTKEY_LABEL})"
            )
            self.hotkey_action.setCheckable(True)
            self.hotkey_action.setChecked(self.hotkey.active)
            self.hotkey_action.triggered.connect(self.toggle_hotkey)

        self.notify_action = self.menu.addAction("Background Notifications")
        self.notify_action.setCheckable(True)
        self.notify_action.setChecked(self.notifications_enabled)
        self.notify_action.triggered.connect(self.toggle_notifications)
        self.menu.addSeparator()

        self.reload_action = self.menu.addAction("Reload generators and tools")
        self.reload_action.triggered.connect(self.reload_tools)
        self.menu.addSeparator()
        self.quit_action = self.menu.addAction("Quit Forge Studio")
        self.quit_action.triggered.connect(self.quit)

        self.setContextMenu(self.menu)
        window.windowTitleChanged.connect(lambda _: self.refresh_status())
        self.activated.connect(self._clicked)
        self.messageClicked.connect(self._toast_clicked)
        window.installEventFilter(self)
        # Keep the tray alive even if Windows explorer.exe crashes/restarts and drops system tray handles.
        self._keepalive = QTimer(self, interval=4000)
        self._keepalive.timeout.connect(self._ensure_alive)
        if QApplication.platformName() != "offscreen":
            self._keepalive.start()
        self.refresh_status()
        self.show()

    def _ensure_alive(self):
        if (
            not self.quitting
            and QSystemTrayIcon.isSystemTrayAvailable()
            and not self.isVisible()
        ):
            self.show()

    def _clicked(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.open()

    def _toast_clicked(self):
        folder = self._toast_folder
        self._toast_folder = None
        if folder and Path(folder).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
            return
        self.open()

    def _studio_summary(self):
        w = self.window
        if w.job and w.job.target is not None:
            return f"Sending to {w.job.target.get('name', 'Studio')}…"
        if w.job:
            return "Checking…"
        if w.studios:
            count = len(w.studios)
            if count == 1:
                place = w.studios[0]["name"].split(" (placeId:")[0]
                return f"Connected ({place})"
            return f"Connected ({count} places)"
        return "Offline"

    def _badge_for_state(self):
        w = self.window
        if w.build_job or w.job:
            return "busy"
        if self._last_error:
            return "error"
        if w.studios:
            return "connected"
        return "idle"

    def refresh_status(self, *, error=None):
        """Update tray tooltip and live status badge icon."""
        if error is not None:
            self._last_error = bool(error)
        w = self.window
        dirty = (w.kind, w.params) != w.saved
        name = w.name or "Untitled"
        studio_text = self._studio_summary()
        lines = [f"Forge Studio — {name}{' *' if dirty else ''}"]
        lines.append(f"Roblox Studio: {studio_text}")
        if w.build_job:
            mode = "Compiling" if w.build_job.export else "Auditing"
            lines.append(f"Build: {mode} {w.build_job.name}…")
        if self.sync_daemon.active:
            lines.append(
                f"Auto-Sync: {self.sync_daemon.folder.name} → {self.sync_daemon.target_path}"
            )
        if self.hotkey.active:
            lines.append(f"Hotkey: {HOTKEY_LABEL}")
        self.setToolTip("\n".join(lines))

        state = self._badge_for_state()
        if state != self._badge_state:
            self._badge_state = state
            if state not in self._icon_cache:
                self._icon_cache[state] = mark(badge=_BADGE_COLORS[state])
            self.setIcon(self._icon_cache[state])

    def _populate_menu(self):
        w = self.window
        dirty = (w.kind, w.params) != w.saved
        name = w.name or "Untitled"
        kind = w.kind or ""
        self.status_project_action.setText(
            f"Active: {name}{' *' if dirty else ''} ({kind})"
            if kind
            else f"Active: {name}{' *' if dirty else ''}"
        )
        self.status_studio_action.setText(f"Studio MCP: {self._studio_summary()}")

        hotkey_suffix = f"    {HOTKEY_LABEL}" if self.hotkey.active else ""
        self.open_action.setText(
            ("Focus Forge Studio" if w.isVisible() else "Open Forge Studio")
            + hotkey_suffix
        )
        self.hide_action.setEnabled(w.isVisible() and not self.quitting)

        busy = bool(w.build_job)
        self.qa_action.setEnabled(not busy)
        self.compile_action.setEnabled(not busy)
        self.publish_action.setEnabled(not busy and w.job is None)
        self.scan_action.setEnabled(w.job is None)
        self.autosync_action.setChecked(self.sync_daemon.active)
        self.autosync_action.setText(
            f"Stop Auto-Sync ({self.sync_daemon.folder.name})"
            if self.sync_daemon.active
            else "Auto-Sync Scripts to Studio…"
        )

        self.projects_menu.clear()
        w.refresh_library()
        if w.library:
            for project_name in w.library:
                action = self.projects_menu.addAction(project_name)
                action.setCheckable(True)
                action.setChecked(project_name == w.name)
                action.triggered.connect(
                    lambda checked, n=project_name: self.switch_project(n)
                )
        else:
            empty = self.projects_menu.addAction("No saved projects")
            empty.setEnabled(False)

        current_mood = w.view.mood
        for mood, action in self.mood_actions.items():
            action.setChecked(mood == current_mood)

        if self.startup_action is not None:
            self.startup_action.setChecked(startup_enabled())
        if self.hotkey_action is not None:
            self.hotkey_action.setChecked(self.hotkey.active)
        self.notify_action.setChecked(self.notifications_enabled)

    def notify(self, title, message, *, folder=None, level="info", duration_ms=5000):
        """Show a tray toast notification when enabled and tray is visible."""
        if not self.notifications_enabled or not self.isVisible():
            return False
        self._toast_folder = Path(folder) if folder else None
        icon_map = {
            "info": QSystemTrayIcon.Information,
            "warning": QSystemTrayIcon.Warning,
            "error": QSystemTrayIcon.Critical,
        }
        self.showMessage(
            title,
            message,
            icon_map.get(level, QSystemTrayIcon.Information),
            duration_ms,
        )
        return True

    def open(self):
        if not self.quitting:
            restore(self.window)

    def hide_window(self):
        if not self.quitting and self.window.isVisible():
            self.window.hide()

    def toggle_window(self):
        if self.quitting:
            return
        w = self.window
        if w.isVisible() and not w.isMinimized() and w.isActiveWindow():
            w.hide()
        else:
            self.open()

    def switch_project(self, name):
        w = self.window
        if (w.kind, w.params) != w.saved:
            self.open()
        w.open_project(name)
        self.refresh_status()

    def set_mood(self, mood):
        self.window.set_mood(mood)
        self.window.log(f"Tray · mood set to {mood.replace('_', ' ').title()}")

    def run_build(self, export):
        if self.quitting:
            return
        self.window.build(export)
        self.refresh_status()

    def publish_bundle(self):
        if self.quitting:
            return
        self.open()
        self.window.publish_to_studio()
        self.refresh_status()

    def refresh_studio(self):
        if self.quitting:
            return
        self.window.scan()
        self.refresh_status()

    def open_exports_folder(self):
        folder = (
            Path(self._last_export_dir)
            if self._last_export_dir and Path(self._last_export_dir).exists()
            else core.ROOT / "artifacts" / "exports"
        )
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def configure_autosync(self):
        if self.sync_daemon.active:
            self.sync_daemon.stop()
            self.window.log("Stopped background script Auto-Sync daemon.")
            self.refresh_status()
            return
        last_dir = str(self._settings.value("autosync/folder", str(core.ROOT)))
        folder = QFileDialog.getExistingDirectory(
            self.window, "Select local Luau scripts folder to Auto-Sync", last_dir
        )
        if not folder:
            self.autosync_action.setChecked(False)
            return
        default_target = str(
            self._settings.value(
                "autosync/target", "ServerScriptService/ForgeScripts"
            )
        )
        target, ok = QInputDialog.getText(
            self.window,
            "Studio Destination Path",
            "Target Roblox Studio Explorer path (e.g. ServerScriptService/Game):",
            text=default_target,
        )
        if not ok or not target.strip():
            self.autosync_action.setChecked(False)
            return
        self._settings.setValue("autosync/folder", folder)
        self._settings.setValue("autosync/target", target.strip())
        try:
            self.sync_daemon.start(folder, target.strip(), push_now=True)
            self.window.log(
                f"Auto-Sync watching {folder} → {target.strip()}"
            )
        except OSError as exc:
            self.window.log(f"Auto-Sync failed to start: {exc}")
            self.autosync_action.setChecked(False)
        self.refresh_status()

    def _on_scripts_synced(self, res: dict):
        msg = (
            f"Synced {res.get('total_synced', 0)} scripts "
            f"(+{res.get('created', 0)} / ~{res.get('updated', 0)}) → {res.get('target_path', '')}"
        )
        self.window.log("Auto-Sync · " + msg)
        self.notify("Script Auto-Sync", msg)

    def _on_scripts_sync_error(self, msg: str):
        self.window.log(f"Auto-Sync error · {msg}")
        self.notify("Script Auto-Sync Error", msg, level="warning")

    def toggle_startup(self, checked):
        try:
            state = set_startup_enabled(bool(checked))
        except OSError as exc:
            self.window.log(f"Could not update Windows startup: {exc}")
            if self.startup_action is not None:
                self.startup_action.setChecked(startup_enabled())
            return
        self.window.log(
            "Enabled Start with Windows (in tray)"
            if state
            else "Disabled Start with Windows"
        )

    def toggle_hotkey(self, checked):
        if checked:
            ok = self.hotkey.start()
            if not ok:
                self.window.log(
                    f"Could not register global hotkey {HOTKEY_LABEL} (in use by another app)."
                )
                if self.hotkey_action is not None:
                    self.hotkey_action.setChecked(False)
                self._settings.setValue("tray/global_hotkey", False)
                self.refresh_status()
                return
            self._settings.setValue("tray/global_hotkey", True)
            self.window.log(f"Enabled global hotkey {HOTKEY_LABEL}")
        else:
            self.hotkey.stop()
            self._settings.setValue("tray/global_hotkey", False)
            self.window.log(f"Disabled global hotkey {HOTKEY_LABEL}")
        self.refresh_status()

    def toggle_notifications(self, checked):
        self.notifications_enabled = bool(checked)
        self._settings.setValue("tray/notifications", self.notifications_enabled)
        self.window.log(
            "Enabled background tray notifications"
            if self.notifications_enabled
            else "Muted background tray notifications"
        )

    def reload_tools(self):
        self.open()
        if not self.quitting and not QApplication.activeModalWidget():
            self.window.reload_tools()

    def cleanup(self):
        self.sync_daemon.stop()
        self._keepalive.stop()
        self.hotkey.stop()
        self.hide()

    def quit(self):
        if self.quitting:
            return
        w = self.window
        if QApplication.activeModalWidget():
            self.open()
            return
        if (w.kind, w.params) != w.saved or (w.job and w.job.target is not None):
            self.open()
        self.quitting = True
        # Use the normal close path so Cancel, save failures and pending
        # insertions can all veto an explicit quit.
        if not w.close():
            self.quitting = False
            return
        self.cleanup()
        if not w.job:
            QApplication.instance().quit()

    def eventFilter(self, obj, event):
        if obj is self.window and not self.quitting and self.isVisible():
            if (
                event.type() == QEvent.Close
                and not QApplication.instance().isSavingSession()
            ):
                event.ignore()
                obj.hide()
                return True
            if event.type() == QEvent.WindowStateChange and obj.isMinimized():
                QTimer.singleShot(0, self._hide_minimized)
        return False

    def _hide_minimized(self):
        if self.window.isMinimized() and self.isVisible():
            self.window.hide()
