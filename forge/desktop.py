"""Window lifetime and single-instance activation for the desktop app."""

import json
import sys
from pathlib import Path
from tempfile import gettempdir
from time import monotonic, sleep

from PySide6.QtCore import QEvent, QLockFile, QObject, Qt, QTimer, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .ipc import MAX_LINE, notify_desktop, session_name
from .moods import MOODS

__all__ = ["Session", "Tray", "notify_desktop", "restore"]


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


class Tray(QSystemTrayIcon):
    """Hide the editor without closing the project or interrupting a Studio job."""

    def __init__(self, window):
        super().__init__(window.windowIcon(), window)
        self.window = window
        self.quitting = False
        self.menu = QMenu(window)
        self.open_action = self.menu.addAction("Open Forge Studio")
        self.open_action.triggered.connect(self.open)
        self.menu.setDefaultAction(self.open_action)
        self.reload_action = self.menu.addAction("Reload generators and tools")
        self.reload_action.triggered.connect(self.reload_tools)
        self.menu.addSeparator()
        self.quit_action = self.menu.addAction("Quit Forge Studio")
        self.quit_action.triggered.connect(self.quit)
        self.setContextMenu(self.menu)
        self.setToolTip(window.windowTitle())
        window.windowTitleChanged.connect(self.setToolTip)
        self.activated.connect(self._clicked)
        self.messageClicked.connect(self.open)
        window.installEventFilter(self)
        self.show()

    def _clicked(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.open()

    def open(self):
        if not self.quitting:
            restore(self.window)

    def reload_tools(self):
        self.open()
        if not self.quitting and not QApplication.activeModalWidget():
            self.window.reload_tools()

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
        self.hide()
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
