"""Time local pipe delivery, editor updates and actual frame presentation on a desktop."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from forge import core
from forge.desktop import Session, notify_desktop
from forge.theme import CSS
from forge.window import Window


def measure(window, session):
    times = {}

    def receive(command):
        times["received"] = perf_counter()
        window.handle_command(command)
        times["prepared"] = perf_counter()

    def on_swap():
        if "prepared" in times:
            times.setdefault("presented", perf_counter())

    session.command.connect(receive)
    window.view.frameSwapped.connect(on_swap)
    window.poll.stop()
    print("Post-commit milliseconds to pipe delivery, viewport update, frame swap")
    for name in ("Hotel Azura", "Ocean Drive", "Cedar Heights"):
        window.open_project(name)
        QTest.qWait(400)
        for i in range(3):
            params = window.params | {"seed": 200 + i}
            scene = window.plugins[window.kind].generate(params)
            core.save(name, window.kind, params, replace=True, preview=scene)
            times.clear()
            start = perf_counter()
            assert notify_desktop({"cmd": "project_updated", "name": name})
            while "presented" not in times:
                assert perf_counter() - start < 3
                QApplication.processEvents()
            print(
                name,
                *(round((t - start) * 1000, 2) for t in times.values()),
                flush=True,
            )
            assert window.params == params and window.scene == scene
            assert window.view.ctx.error == "GL_NO_ERROR"
            QTest.qWait(220)


def main():
    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(CSS)
    with TemporaryDirectory() as tmp:
        core.DB = Path(tmp) / "editor.db"
        session = Session(core.DB)
        assert session.start()
        window = Window(auto_connect=False)
        window.resize(1200, 760)
        window.show()
        try:
            assert QTest.qWaitForWindowExposed(window)
            measure(window, session)
        finally:
            session.stop()
            window.close()


if __name__ == "__main__":
    main()
