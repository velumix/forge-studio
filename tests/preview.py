"""Render the application itself for local visual checks. Does not send to Studio."""

import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from forge import core
from forge.panels import SendDialog
from forge.theme import CSS
from forge.window import Window

OUTPUT = core.ROOT / "artifacts" / "previews"
OUTPUT.mkdir(exist_ok=True, parents=True)


def capture(widget, name):
    image = widget.grab().scaledToWidth(widget.width(), Qt.SmoothTransformation)
    assert image.save(str(OUTPUT / name))


with tempfile.TemporaryDirectory() as tmp:
    core.DB = Path(tmp) / "demo.db"
    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(CSS)
    win = Window(auto_connect="--connect" in sys.argv)
    win.resize(1440, 854)
    win.show()

    def grab():
        print(
            "GL",
            win.view.ctx.error if win.view.ctx else "unavailable",
            win.entries,
            flush=True,
        )
        capture(win, "app.png")
        with patch.object(
            QFileDialog,
            "getSaveFileName",
            return_value=(str(OUTPUT / "snapshot.png"), ""),
        ):
            win.run_extension(win.tools["snapshot"])
        QTest.mousePress(win.view, Qt.LeftButton, pos=QPoint(120, 180))
        QTest.mouseMove(win.view, QPoint(170, 190))
        QTest.mouseRelease(win.view, Qt.LeftButton, pos=QPoint(170, 190))
        print("Camera", win.view.yaw, win.view.pitch, flush=True)
        win.switch("city")
        win.resize(1160, 700)
        QTimer.singleShot(350, second)

    def second():
        capture(win, "compact.png")
        win.switch("park")
        QTimer.singleShot(350, third)

    def third():
        capture(win, "park.png")
        win.undo()
        win.undo()
        win.choose_tab(1)
        QTimer.singleShot(250, fourth)

    def fourth():
        capture(win, "parts.png")

        def capture_dialog(name):
            dlg = app.activeModalWidget()
            capture(dlg, name)
            dlg.reject()

        QTimer.singleShot(240, lambda: capture_dialog("report.png"))
        win.run_extension(win.tools["report"])
        win.choose_tab(2)
        QTest.qWait(150)
        capture(win, "code.png")
        dlg = SendDialog(
            win,
            [{"name": "Example (placeId: 1234)", "mode": "Edit", "id": "1234"}],
            win.name,
            len(win.scene.parts),
        )
        QTimer.singleShot(240, lambda: capture_dialog("dialog.png"))
        dlg.exec()
        win.choose_tab(0)
        print("Final GL", win.view.ctx.error, flush=True)
        win.close()

    QTimer.singleShot(4800 if "--connect" in sys.argv else 650, grab)
    QTimer.singleShot(18000, app.quit)
    app.exec()
