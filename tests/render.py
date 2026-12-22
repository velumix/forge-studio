"""Local high-detail screenshot and OpenGL smoke test. No Studio connection."""

import sys
from pathlib import Path
from time import perf_counter

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

from forge.core import discover
from forge.viewport import Viewport

if __name__ == "__main__":
    app = QApplication([])
    v = Viewport()
    out = Path("artifacts/previews")
    out.mkdir(parents=True, exist_ok=True)
    v.failed.connect(lambda msg: print(msg, flush=True))
    v.resize(1024, 774)
    models = discover()
    v.show()

    def capture():
        try:
            for kind in sys.argv[1:] or models:
                start = perf_counter()
                scene = models[kind].generate({})
                v.set_scene(scene, kind)
                v.home()
                gen = perf_counter() - start
                v.evening = False
                image = v.grabFramebuffer()
                image.scaledToWidth(1100, Qt.SmoothTransformation).save(
                    str(out / f"new-{kind}.png")
                )
                print(
                    kind,
                    len(scene.parts),
                    round(1000 * gen, 1),
                    "ms",
                    v.ctx.error,
                    flush=True,
                )
                v.evening = True
                v.grabFramebuffer().scaledToWidth(1000, Qt.SmoothTransformation).save(
                    str(out / f"sunset-{kind}.png")
                )
                v.street_level()
                v.grabFramebuffer().scaledToWidth(1100, Qt.SmoothTransformation).save(
                    str(out / f"street-{kind}.png")
                )
        finally:
            app.quit()

    QTimer.singleShot(160, capture)
    app.exec()
