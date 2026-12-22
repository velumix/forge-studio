"""Exercise a real tray, window and second launcher with a disposable database."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from forge import core
from forge.desktop import Session, Tray
from forge.theme import CSS
from forge.window import Window


def check(win):
    assert not win.isVisible()
    win.tray.open_action.trigger()
    assert QTest.qWaitForWindowExposed(win, 3000)
    assert win.isVisible() and win.tray.isVisible()
    if "--startup-only" in sys.argv:
        win.tray.quit_action.trigger()
        return
    win.edit("floors", 6)
    win.view.set_zoom(1.5)
    assert win.flush()
    scene = win.scene
    with patch.object(QMessageBox, "question") as prompt:
        assert not win.close()
        QTest.qWait(80)
        assert not win.isVisible() and not win.poll.isActive()
        assert win.tray.isVisible()
        prompt.assert_not_called()
    core.save("Background project", "park", {})
    win.tray.activated.emit(QSystemTrayIcon.Trigger)
    QTest.qWait(150)
    assert win.isVisible() and win.poll.isActive()
    assert "Background project" in win.projects
    win.showMaximized()
    QTest.qWait(100)
    win.showMinimized()
    QTest.qWait(200)
    assert not win.isVisible()
    subprocess.run(
        [sys.executable, "-m", "forge", "--offline"],
        env=os.environ | {"FORGE_DB": str(core.DB)},
        timeout=8,
        check=True,
    )
    QTest.qWait(300)
    assert win.isVisible() and win.isMaximized() and not win.isMinimized()
    assert win.view.zoom == 1.5 and win.params["floors"] == 6
    assert win.scene is scene and win.past and win.view.ctx.error == "GL_NO_ERROR"
    assert not win.close()
    win.tray.reload_action.trigger()
    QTest.qWait(150)
    assert win.isVisible() and win.scene == scene and win.scene is not scene
    assert win.rail.isVisible() and win.view.zoom == 1.5 and win.past
    assert win.view.ctx.error == "GL_NO_ERROR"
    assert not win.close()
    with patch.object(
        QMessageBox, "question", return_value=QMessageBox.Cancel
    ) as prompt:
        win.tray.quit_action.trigger()
        prompt.assert_called_once()
    assert win.isVisible() and win.tray.isVisible()
    assert not win.close()
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Save):
        win.tray.quit_action.trigger()
    assert not win.tray.isVisible()
    assert core.projects()["Hotel Azura"][1]["floors"] == 6
    print(
        "Verified close, tray restore, minimize, relaunch, edits, camera, undo, Cancel and Save.",
        flush=True,
    )


def main():
    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(CSS)
    assert QSystemTrayIcon.isSystemTrayAvailable()
    with tempfile.TemporaryDirectory() as tmp:
        core.DB = Path(tmp) / "check.db"
        session = Session(core.DB)
        assert session.start()
        app.aboutToQuit.connect(session.stop)
        win = Window(auto_connect=False)
        win.tray = Tray(win)
        session.opened.connect(win.tray.open)
        success = False

        def run():
            nonlocal success
            try:
                check(win)
                success = True
            finally:
                if not success:
                    win.tray.hide()
                    win.saved = (win.kind, win.params)
                    app.exit(1)

        QTimer.singleShot(0, run)
        QTimer.singleShot(18000, lambda: app.exit(1))
        status = app.exec()
        assert success and status == 0
        assert session.start()
        session.stop()


if __name__ == "__main__":
    main()
