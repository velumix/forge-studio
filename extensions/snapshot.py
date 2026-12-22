"""Save the GPU view, without UI overlays, to a local file."""

import re
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

title = "Save preview"
icon = "image"


def run(context):
    filename = re.sub(r"[^\w -]", "_", context.name) + ".png"
    path, _ = QFileDialog.getSaveFileName(
        context.parent, "Save preview", filename, "PNG image (*.png)"
    )
    if not path:
        return None
    image = context.preview()
    if image.isNull() or not image.save(path, "PNG"):
        raise OSError("Could not write the 3D preview to this file.")
    return "Saved " + Path(path).name
