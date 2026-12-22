"""Plugin controls, the geometry table, and export review."""

import re

from PySide6.QtCore import (
    QAbstractTableModel,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QSyntaxHighlighter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QComboBox,
    QDialog,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from . import core
from .theme import Swatch, Toggle, box, btn, label, rule, symbol


def number(lo, hi, value=0):
    n = QSpinBox()
    n.setRange(lo, hi)
    n.setValue(value)
    n.setAlignment(Qt.AlignCenter)
    n.setFixedHeight(27)
    n.setButtonSymbols(QAbstractSpinBox.NoButtons)
    n.setKeyboardTracking(False)
    return n


class Inspector(QWidget):
    edit_document = Signal()
    changed = Signal(str, object)
    reset = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedWidth(278)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header, row = box(True, (19, 0, 13, 0), 9, "bar")
        header.setFixedHeight(48)
        row.addWidget(symbol("sliders-horizontal", 19))
        row.addWidget(label("Inspector", "title"))
        row.addStretch()
        reset = btn("arrow-counter-clockwise", tip="Reset generator to defaults")
        reset.clicked.connect(self.reset.emit)
        row.addWidget(reset)
        layout.addWidget(header)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(self.scroll)

    def build(self, plugin, settings):
        self.controls = {}
        self.swatches = {}
        content, col = box(False, (19, 20, 19, 20), 11)
        from .blueprint import generator

        if plugin is generator:
            col.addWidget(label("BLUEPRINT   /   2.0", "category"))
            col.addWidget(
                label(
                    settings.get("style", "art_deco").replace("_", " ").title(), "title"
                )
            )
            edit = btn("code", "Edit blueprint")
            edit.clicked.connect(self.edit_document.emit)
            col.addWidget(edit)
            for building in settings["buildings"]:
                col.addWidget(rule())
                col.addWidget(label(building["id"], "title"))
                for wing in building["wings"]:
                    col.addWidget(label(wing["id"], "category"))
                    for story in wing["stories"]:
                        n = story.get("repeat", 1)
                        col.addWidget(
                            label(
                                f"{story.get('id') or 'Floor'}   ·   {n} × {story.get('height', 12):g} studs"
                            )
                        )
            col.addStretch()
            self.scroll.setWidget(content)
            return
        col.addWidget(label("PARAMETERS", "category"))
        for key, c in plugin.controls.items():
            if type(c.default) is bool:
                continue
            r, group = box()
            cap, head = box(True)
            name = c.label.replace(" (%)", "")
            head.addWidget(label(name))
            head.addStretch()
            suffix = (
                "%"
                if c.label.endswith("(%)")
                else "studs"
                if key in ("width", "depth", "size")
                else ""
            )
            if suffix:
                head.addWidget(label(suffix + "  ", "dim"))
            spin = number(c.low, c.high, settings[key])
            spin.setAccessibleName(name)
            spin.setFixedWidth(48)
            head.addWidget(spin)
            group.addWidget(cap)
            slider = QSlider(Qt.Horizontal)
            slider.setRange(c.low, c.high)
            slider.setValue(settings[key])
            slider.setAccessibleName(name)
            slider.setCursor(Qt.PointingHandCursor)
            slider.setFixedHeight(19)
            slider.valueChanged.connect(spin.setValue)
            spin.valueChanged.connect(slider.setValue)
            spin.valueChanged.connect(lambda value, k=key: self.changed.emit(k, value))
            self.controls[key] = spin
            group.addWidget(slider)
            col.addWidget(r)
        col.addSpacing(1)
        col.addWidget(rule())
        col.addSpacing(1)
        cap, head = box(True)
        head.addWidget(label("PALETTE", "category"))
        head.addStretch()
        self.palette_name = label(settings["palette"], "dim")
        head.addWidget(self.palette_name)
        col.addWidget(cap)
        palette, group = box(True, gap=4)
        for name in core.PALETTES:
            w = Swatch(name)
            w.setChecked(name == settings["palette"])
            w.clicked.connect(lambda checked, n=name: self.pick(n))
            self.swatches[name] = w
            group.addWidget(w)
        col.addWidget(palette)
        bools = [k for k, c in plugin.controls.items() if type(c.default) is bool]
        if bools:
            col.addSpacing(2)
            col.addWidget(rule())
            col.addSpacing(1)
            col.addWidget(label("DETAILS", "category"))
            group, stack = box(gap=3)
            for key in bools:
                toggle = Toggle(plugin.controls[key].label)
                toggle.setChecked(settings[key])
                toggle.toggled.connect(
                    lambda checked, k=key: self.changed.emit(k, checked)
                )
                self.controls[key] = toggle
                stack.addWidget(toggle)
            col.addWidget(group)
        col.addWidget(rule())
        row, h = box(True, gap=5)
        h.addWidget(label("Seed"))
        h.addStretch()
        seed = number(0, core.SEED.high, settings["seed"])
        seed.setFixedWidth(79)
        seed.setAccessibleName("Seed")
        seed.valueChanged.connect(lambda value: self.changed.emit("seed", value))
        h.addWidget(seed)
        self.controls["seed"] = seed
        roll = btn("dice-five", tip="Randomize seed", kind="tool", size=21)
        from random import randrange

        roll.clicked.connect(lambda: seed.setValue(randrange(core.SEED.high + 1)))
        h.addWidget(roll)
        col.addWidget(row)
        col.addStretch()
        self.scroll.setWidget(content)

    def pick(self, name):
        self.palette_name.setText(name)
        for k, w in self.swatches.items():
            w.setChecked(k == name)
        self.changed.emit("palette", name)


class PartsModel(QAbstractTableModel):
    columns = (
        "Part",
        "Material",
        "Color",
        "Position (X, Y, Z)",
        "Size (X, Y, Z)",
        "Shape",
        "Rotation (°)",
        "Transparency",
    )
    fields = (
        "name",
        "material",
        "color",
        "position",
        "size",
        "shape",
        "rotation",
        "transparency",
    )

    def __init__(self, parent):
        super().__init__(parent)
        self.parts = []
        self.source = []
        self.query = ""
        self.order = Qt.AscendingOrder
        self.column = 0

    def replace(self, parts):
        self.source = parts
        self.rebuild()

    def filter(self, query):
        self.query = query.strip().casefold()
        self.rebuild()

    def sort(self, column, order):
        self.column = column
        self.order = order
        self.rebuild()

    def rebuild(self):
        # Sort typed values in bulk instead of crossing Qt/Python for each comparison.
        from operator import attrgetter

        rows = self.source
        if self.query:
            rows = [
                p
                for p in rows
                if self.query in p.name.casefold()
                or self.query in p.material.casefold()
            ]
        if self.column >= 0:
            rows = sorted(
                rows,
                key=attrgetter(self.fields[self.column]),
                reverse=self.order == Qt.DescendingOrder,
            )
        self.beginResetModel()
        self.parts = rows
        self.endResetModel()

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.parts)

    def columnCount(self, parent=None):
        return len(self.columns)

    def headerData(self, i, orient, role):
        if role == Qt.DisplayRole:
            return self.columns[i] if orient == Qt.Horizontal else str(i + 1)

    def data(self, index, role):
        if not index.isValid():
            return
        part = self.parts[index.row()]
        c = index.column()
        if role == Qt.DecorationRole and c == 2:
            return QColor("#" + part.color)
        if role == Qt.DisplayRole:
            if c in (0, 1, 2, 5):
                return getattr(part, self.fields[c])
            if c == 7:
                return f"{part.transparency:.0%}"
            return ",  ".join(
                f"{v:.2f}".rstrip("0").rstrip(".")
                for v in getattr(part, self.fields[c])
            )


class PartsPane(QWidget):
    def __init__(self):
        super().__init__()
        col = QVBoxLayout(self)
        col.setContentsMargins(12, 12, 12, 12)
        search = QLineEdit()
        search.setClearButtonEnabled(True)
        search.setPlaceholderText("Filter by name or material")
        search.setFixedHeight(33)
        col.addWidget(search)
        self.table = QTableView()
        self.table.setStyleSheet(
            "QTableView {background:#151a22; border:0; selection-background-color:#444047;}"
        )
        self.model = PartsModel(self)
        search.textChanged.connect(self.model.filter)
        self.table.setModel(self.model)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.AscendingOrder)
        self.table.horizontalHeader().setStretchLastSection(True)
        for c, w in enumerate((140, 118, 94, 178, 164, 82, 150, 106)):
            self.table.setColumnWidth(c, w)
        col.addWidget(self.table)


class LuauHighlighter(QSyntaxHighlighter):
    keywords = re.compile(
        r'\b(local|while|do|for|in|if|then|end|function|return|not|or|true|false)\b|"[^"]*"|--.*'
    )

    def highlightBlock(self, text):
        if text.startswith('    {"'):
            return
        for m in self.keywords.finditer(text):
            color = {'"': "#a5d7a3", "-": "#7a8da7"}.get(m[0][0], "#eb9c79")
            self.setFormat(m.start(), len(m[0]), QColor(color))


class CodePane(QWidget):
    def __init__(self):
        super().__init__()
        col = QVBoxLayout(self)
        col.setSpacing(0)
        col.setContentsMargins(0, 0, 0, 0)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.highlighter = LuauHighlighter(self.text.document())
        col.addWidget(self.text)
        bar, row = box(True, (12, 9, 12, 9), 8)
        self.info = label("", "dim")
        row.addWidget(self.info, 1)
        self.copy = btn("copy", "Copy Luau", kind="outline", size=16)
        row.addWidget(self.copy)
        col.addWidget(bar)

    def refresh(self, source):
        y = self.text.verticalScrollBar().value()
        self.text.setPlainText(source)
        self.text.verticalScrollBar().setValue(y)
        self.info.setText(
            f"Generated  ·  {self.text.blockCount():,} lines  ·  Read only"
        )


class SendDialog(QDialog):
    def __init__(self, parent, targets, title, total):
        super().__init__(parent)
        self.setWindowTitle("Send to Studio")
        self.setFixedWidth(464)
        col = QVBoxLayout(self)
        col.setContentsMargins(24, 24, 24, 24)
        col.setSpacing(14)
        col.addWidget(label("Insert model into Workspace?", "dialog"))
        desc = label(f"{title}   •   {total:,} anchored parts")
        desc.setWordWrap(True)
        col.addWidget(desc)
        col.addWidget(rule())
        col.addWidget(label("ROBLOX STUDIO  /  EDIT MODE", "category"))
        self.targets = QComboBox()
        self.targets.setFixedHeight(36)
        for target in targets:
            self.targets.addItem(target["name"], target)
        self.targets.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon
        )
        if len(targets) > 1:
            self.targets.setPlaceholderText("Select a Studio window")
            self.targets.setCurrentIndex(-1)
        col.addWidget(self.targets)
        col.addWidget(label("BASE POSITION  /  STUDS", "category"))
        pos, row = box(True, gap=8)
        self.xyz = []
        for axis in "XYZ":
            row.addWidget(label(axis))
            spin = number(-100000, 100000)
            spin.setAccessibleName(axis)
            row.addWidget(spin, 1)
            self.xyz.append(spin)
        col.addWidget(pos)
        msg = label(
            "Creates a new model at this position. Existing models stay in place. Forge won’t save or publish the place.",
            "dim",
        )
        msg.setWordWrap(True)
        col.addWidget(msg)
        buttons, row = box(True, gap=9)
        row.addStretch()
        cancel = btn(text="Cancel", kind="outline")
        cancel.clicked.connect(self.reject)
        cancel.setDefault(True)
        row.addWidget(cancel)
        confirm = btn("arrow-up-right", "Insert model", kind="primary", color="#21160e")
        confirm.setAutoDefault(False)
        confirm.clicked.connect(self.accept)
        confirm.setEnabled(self.targets.currentIndex() >= 0)
        self.targets.currentIndexChanged.connect(lambda i: confirm.setEnabled(i >= 0))
        row.addWidget(confirm)
        col.addWidget(buttons)
