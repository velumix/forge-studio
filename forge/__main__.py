"""Run from the project root with python -m forge."""

import ctypes
import sys
from contextlib import suppress

from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from . import core
from .desktop import Session, Tray, restore


def _set_windows_app_id():
    # Tell Windows this is Forge Studio, not some random "pythonw.exe" orphan,
    # so taskbar icons, Start Menu pinning, and tray toasts actually wear our badge.
    if sys.platform == "win32":
        with suppress(OSError, AttributeError):
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "ForgeStudio.App.2"
            )


def main():
    root = str(core.ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    _set_windows_app_id()
    app = QApplication(sys.argv)
    app.setApplicationName("Forge Studio")
    app.setOrganizationName("ForgeStudio")
    session = Session(core.DB)
    try:
        if not session.start():
            return 0
        app.aboutToQuit.connect(session.stop)
        # A second launch only needs to wake the existing editor.
        from .theme import CSS, mark
        from .window import Window

        app.setWindowIcon(mark())
        app.setStyle("Fusion")
        app.setStyleSheet(CSS)
        win = Window(auto_connect="--offline" not in sys.argv)
        session.command.connect(win.handle_command)
        if QSystemTrayIcon.isSystemTrayAvailable():
            # Critical: without this, closing ANY popup dialog while hidden in the tray
            # convinces Qt that "the last window closed" and silently murders the whole app.
            app.setQuitOnLastWindowClosed(False)
            win.tray = Tray(win)
            app.aboutToQuit.connect(win.tray.cleanup)
            session.opened.connect(win.tray.open)
        else:
            session.opened.connect(lambda: restore(win))
    except Exception as e:
        QMessageBox.critical(None, "Forge could not start", str(e))
        raise
    if not win.tray or "--tray" not in sys.argv:
        restore(win)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
