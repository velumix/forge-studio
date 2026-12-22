"""Inspect the geometry and material breakdown of the active scene."""

from collections import Counter

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QProgressBar, QVBoxLayout

from forge.geometry import bounds
from forge.theme import box, btn, label, rule

title = "Scene report"
icon = "chart-bar"


def run(context):
    parts = context.parts
    low, high = bounds(parts)
    dims = high - low
    dlg = QDialog(context.parent)
    dlg.setWindowTitle(title)
    dlg.setMinimumWidth(440)
    col = QVBoxLayout(dlg)
    col.setContentsMargins(22, 22, 22, 22)
    col.setSpacing(12)
    col.addWidget(label(context.name, "dialog"))
    col.addWidget(
        label(
            f"{len(parts):,} parts    /    {len({p.color for p in parts})} colors    /    {len({p.name for p in parts})} part names",
            "dim",
        )
    )
    col.addWidget(rule())
    col.addWidget(label("BOUNDS  /  STUDS", "category"))
    col.addWidget(
        label(
            "    ".join(
                f"{axis}  {value:.2f}" for axis, value in zip("XYZ", dims, strict=True)
            ),
            "strong",
        )
    )
    col.addWidget(rule())
    col.addWidget(label("MATERIALS", "category"))
    for material, count in Counter(p.material for p in parts).most_common():
        bar, row = box(True, gap=12)
        name = label(material)
        name.setMinimumWidth(100)
        row.addWidget(name)
        progress = QProgressBar()
        progress.setRange(0, len(parts))
        progress.setValue(count)
        progress.setFixedHeight(6)
        progress.setTextVisible(False)
        progress.setStyleSheet(
            "QProgressBar{background:#343c48;border:none;border-radius:3px;} QProgressBar::chunk{background:#ff935f;border-radius:3px;}"
        )
        row.addWidget(progress, 1)
        n = label(f"{count:,}", "mono")
        n.setAlignment(Qt.AlignRight)
        n.setFixedWidth(52)
        row.addWidget(n)
        col.addWidget(bar)
    close = btn(text="Done", kind="outline")
    close.clicked.connect(dlg.accept)
    col.addSpacing(5)
    col.addWidget(close, 0, Qt.AlignRight)
    dlg.exec()
    dlg.deleteLater()
