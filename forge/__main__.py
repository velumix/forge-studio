"""Run from the project root with python -m forge."""

import sys

from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from . import core
from .desktop import Session, Tray, restore


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Forge Studio")
    session = Session(core.DB)
    try:
        if not session.start():
            return 0
        app.aboutToQuit.connect(session.stop)
        # A second launch only needs to wake the existing editor.
        from .theme import CSS
        from .window import Window

        app.setStyle("Fusion")
        app.setStyleSheet(CSS)
        win = Window(auto_connect="--offline" not in sys.argv)
        session.command.connect(win.handle_command)
        if QSystemTrayIcon.isSystemTrayAvailable():
            win.tray = Tray(win)
            app.aboutToQuit.connect(win.tray.hide)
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
