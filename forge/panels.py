"""Plugin controls, the geometry table, and export review."""

import os
import re

from PySide6.QtCore import (
    QAbstractTableModel,
    QSettings,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QSyntaxHighlighter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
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
    blueprint_changed = Signal(tuple, object)
    changed = Signal(str, object)
    reset = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedWidth(292)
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
        self.bp_controls = {}

    def _combo(self, items, current, on_change):
        combo = QComboBox()
        for value in items:
            combo.addItem(value.replace("_", " ").title(), value)
        idx = combo.findData(current)
        if idx >= 0:
            combo.setCurrentIndex(idx)
        combo.currentIndexChanged.connect(
            lambda i: on_change(combo.itemData(i)) if i >= 0 else None
        )
        return combo

    def _build_blueprint(self, col, settings):
        from random import randrange

        from .blueprint.styles import STYLES
        from .textures.materials import CATALOG

        self.bp_controls = {}
        col.addWidget(label("BLUEPRINT   /   2.0", "category"))
        edit = btn("code", "Edit Raw JSON…")
        edit.clicked.connect(self.edit_document.emit)
        col.addWidget(edit)

        def emit(path, value):
            self.blueprint_changed.emit(path, value)

        # Architecture global selectors
        col.addWidget(rule())
        col.addWidget(label("ARCHITECTURE", "category"))
        for title, field, options, default in [
            ("Style", "style", list(STYLES), "art_deco"),
            (
                "Glass",
                "glass_mode",
                ["real_glass", "hybrid_glass", "opaque_atlas"],
                "real_glass",
            ),
            ("Batching", "batch_mode", ["hybrid", "static"], "hybrid"),
            (
                "Context",
                "site_context",
                ["urban", "waterfront", "park", "campus", "studio"],
                "urban",
            ),
        ]:
            row, h = box(True, gap=6)
            h.addWidget(label(title))
            h.addStretch()
            combo = self._combo(
                options,
                settings.get(field, default),
                lambda val, f=field: emit((f,), val),
            )
            combo.setFixedWidth(154)
            h.addWidget(combo)
            col.addWidget(row)
            self.bp_controls[field] = combo

        row, h = box(True, gap=5)
        h.addWidget(label("Seed"))
        h.addStretch()
        seed = number(0, 999999, int(settings.get("seed", 42)))
        seed.setFixedWidth(79)
        seed.valueChanged.connect(lambda value: emit(("seed",), int(value)))
        h.addWidget(seed)
        self.bp_controls["seed"] = seed
        roll = btn("dice-five", tip="Randomize seed", kind="tool", size=21)
        roll.clicked.connect(lambda: seed.setValue(randrange(100000)))
        h.addWidget(roll)
        col.addWidget(row)

        # Realism & Atmosphere
        realism = settings.get("realism") or {}
        col.addWidget(rule())
        col.addWidget(label("REALISM & ATMOSPHERE", "category"))

        mood_row, mh = box(True, gap=6)
        mh.addWidget(label("Mood"))
        mh.addStretch()
        mood_combo = self._combo(
            [
                "los_santos_day",
                "vice_city_golden",
                "neon_rain_night",
                "overcast_coastal",
            ],
            realism.get("mood", "vice_city_golden"),
            lambda val: emit(("realism", "mood"), val),
        )
        mood_combo.setFixedWidth(154)
        mh.addWidget(mood_combo)
        col.addWidget(mood_row)
        self.bp_controls["realism.mood"] = mood_combo

        for title, key, default in [
            ("Weathering", "weathering", 0.35),
            ("Wetness", "wetness", 0.45),
        ]:
            pct = round(float(realism.get(key, default)) * 100)
            block, stack = box()
            cap, head = box(True)
            head.addWidget(label(title))
            head.addStretch()
            readout = label(f"{pct}%", "dim")
            head.addWidget(readout)
            stack.addWidget(cap)
            slider = QSlider(Qt.Horizontal)
            slider.setRange(0, 100)
            slider.setValue(pct)
            slider.setCursor(Qt.PointingHandCursor)
            slider.setFixedHeight(19)

            def _on_unit(val, k=key, r=readout):
                r.setText(f"{val}%")
                emit(("realism", k), round(val / 100.0, 2))

            slider.valueChanged.connect(_on_unit)
            stack.addWidget(slider)
            col.addWidget(block)
            self.bp_controls[f"realism.{key}"] = slider

        for title, key, options, default in [
            (
                "Rooftop",
                "rooftop_greebles",
                ["none", "minimal", "standard", "rich"],
                "standard",
            ),
            (
                "Street",
                "street_dressing",
                ["none", "minimal", "standard", "lively"],
                "none",
            ),
        ]:
            row, h = box(True, gap=6)
            h.addWidget(label(title))
            h.addStretch()
            combo = self._combo(
                options,
                realism.get(key, default),
                lambda val, k=key: emit(("realism", k), val),
            )
            combo.setFixedWidth(154)
            h.addWidget(combo)
            col.addWidget(row)
            self.bp_controls[f"realism.{key}"] = combo

        toggles, tcol = box(gap=3)
        for title, key in [
            ("Interior Fitout", "interior_fitout"),
            ("Exterior Bevels", "exterior_bevels"),
            ("Urban Decals", "decals"),
            ("Back Alley Detail", "back_alley_detail"),
        ]:
            toggle = Toggle(title)
            toggle.setChecked(bool(realism.get(key, False)))
            toggle.toggled.connect(
                lambda checked, k=key: emit(("realism", k), bool(checked))
            )
            tcol.addWidget(toggle)
            self.bp_controls[f"realism.{key}"] = toggle
        col.addWidget(toggles)

        # Palette & Materials
        palette = settings.get("palette") or {}
        if palette:
            col.addWidget(rule())
            col.addWidget(label("PALETTE SLOTS", "category"))
            for slot, hex_color in palette.items():
                row, h = box(True, gap=6)
                h.addWidget(label(slot.replace("_", " ").title()))
                h.addStretch()
                clean = hex_color if hex_color.startswith("#") else "#" + hex_color

                def _swatch_css(code):
                    c = QColor(code)
                    lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
                    fg = "#111" if lum > 140 else "#f6f7f9"
                    return (
                        f"background:{code}; color:{fg}; font:11px 'Consolas'; "
                        f"font-weight:700; border:1px solid #485263; border-radius:5px;"
                    )

                swatch = QPushButton(clean.upper())
                swatch.setFixedSize(96, 26)
                swatch.setCursor(Qt.PointingHandCursor)
                swatch.setStyleSheet(_swatch_css(clean))

                def _pick_color(checked=False, s=slot, initial=clean, button=swatch):
                    chosen = QColorDialog.getColor(
                        QColor(initial), self, f"Choose {s} color"
                    )
                    if chosen.isValid():
                        code = chosen.name().upper()
                        button.setText(code)
                        button.setStyleSheet(_swatch_css(code))
                        emit(("palette", s), code)

                swatch.clicked.connect(_pick_color)
                h.addWidget(swatch)
                col.addWidget(row)
                self.bp_controls[f"palette.{slot}"] = swatch

        materials = settings.get("materials") or {}
        if materials:
            col.addWidget(rule())
            col.addWidget(label("MATERIAL SLOTS", "category"))
            mat_names = sorted(CATALOG)
            for slot, mat_id in materials.items():
                row, h = box(True, gap=6)
                h.addWidget(label(slot.replace("_", " ").title()))
                h.addStretch()
                options = mat_names if mat_id in CATALOG else [mat_id, *mat_names]
                combo = self._combo(
                    options, mat_id, lambda val, s=slot: emit(("materials", s), val)
                )
                combo.setFixedWidth(154)
                h.addWidget(combo)
                col.addWidget(row)
                self.bp_controls[f"materials.{slot}"] = combo

        # Buildings, Wings & Stories (live repeat & height editing)
        for bi, building in enumerate(settings.get("buildings", ())):
            col.addWidget(rule())
            col.addWidget(label(building["id"], "title"))
            for wi, wing in enumerate(building.get("wings", ())):
                col.addWidget(label(wing["id"], "category"))
                for si, story in enumerate(wing.get("stories", ())):
                    story_name = story.get("id") or f"Floor {si + 1}"
                    row, h = box(True, gap=5)
                    h.addWidget(label(story_name))
                    h.addStretch()

                    rep = number(1, 64, int(story.get("repeat", 1)))
                    rep.setFixedWidth(42)
                    rep.setToolTip("Story repeat count")
                    rep.valueChanged.connect(
                        lambda val, b=bi, w=wi, s=si: emit(
                            ("buildings", b, "wings", w, "stories", s, "repeat"),
                            int(val),
                        )
                    )
                    h.addWidget(rep)
                    h.addWidget(label("×", "dim"))

                    ht = QDoubleSpinBox()
                    ht.setRange(6.0, 64.0)
                    ht.setDecimals(1)
                    ht.setSingleStep(1.0)
                    ht.setValue(float(story.get("height", 12)))
                    ht.setAlignment(Qt.AlignCenter)
                    ht.setButtonSymbols(QAbstractSpinBox.NoButtons)
                    ht.setKeyboardTracking(False)
                    ht.setFixedSize(50, 27)
                    ht.setToolTip("Floor height in studs")
                    ht.valueChanged.connect(
                        lambda val, b=bi, w=wi, s=si: emit(
                            ("buildings", b, "wings", w, "stories", s, "height"),
                            round(float(val), 2),
                        )
                    )
                    h.addWidget(ht)
                    h.addWidget(label("st", "dim"))
                    col.addWidget(row)
                    self.bp_controls[f"buildings.{bi}.wings.{wi}.stories.{si}.repeat"] = rep
                    self.bp_controls[f"buildings.{bi}.wings.{wi}.stories.{si}.height"] = ht

        col.addStretch()

    def _build_model(self, col, settings):
        self.bp_controls = {}
        col.addWidget(label("3D MODEL   /   1.0", "category"))
        edit = btn("code", "Edit Model JSON…")
        edit.clicked.connect(self.edit_document.emit)
        col.addWidget(edit)

        def emit(path, value):
            self.blueprint_changed.emit(path, value)

        col.addWidget(rule())
        col.addWidget(label("LOOK & GROUNDING", "category"))
        mood_row, mh = box(True, gap=6)
        mh.addWidget(label("Mood"))
        mh.addStretch()
        mood_combo = self._combo(
            ["los_santos_day", "vice_city_golden", "neon_rain_night"],
            settings.get("mood", "vice_city_golden"),
            lambda val: emit(("mood",), val),
        )
        mood_combo.setFixedWidth(154)
        mh.addWidget(mood_combo)
        col.addWidget(mood_row)
        self.bp_controls["mood"] = mood_combo

        ground = Toggle("Auto-Ground at Y = 0")
        ground.setChecked(bool(settings.get("ground", True)))
        ground.toggled.connect(lambda checked: emit(("ground",), bool(checked)))
        col.addWidget(ground)
        self.bp_controls["ground"] = ground

        for title, key, default in [
            ("Weathering", "weathering", 0.25),
            ("Wetness", "wetness", 0.15),
        ]:
            pct = round(float(settings.get(key, default)) * 100)
            block, stack = box()
            cap, head = box(True)
            head.addWidget(label(title))
            head.addStretch()
            readout = label(f"{pct}%", "dim")
            head.addWidget(readout)
            stack.addWidget(cap)
            slider = QSlider(Qt.Horizontal)
            slider.setRange(0, 100)
            slider.setValue(pct)
            slider.setCursor(Qt.PointingHandCursor)
            slider.setFixedHeight(19)

            def _on_unit(val, k=key, r=readout):
                r.setText(f"{val}%")
                emit((k,), round(val / 100.0, 2))

            slider.valueChanged.connect(_on_unit)
            stack.addWidget(slider)
            col.addWidget(block)
            self.bp_controls[key] = slider

        col.addWidget(rule())
        col.addWidget(label("COMPOSITION", "category"))
        col.addWidget(label(f"Parts: {len(settings.get('parts', ()))}", "dim"))
        col.addWidget(label(f"Groups: {len(settings.get('groups', ()))}", "dim"))
        col.addWidget(label(f"Lights: {len(settings.get('lights', ()))}", "dim"))
        col.addStretch()

    def build(self, plugin, settings):
        self.controls = {}
        self.swatches = {}
        self.bp_controls = {}
        content, col = box(False, (19, 20, 19, 20), 11)
        from .blueprint import generator as bp_gen
        from .modeler import generator as model_gen
        from .world import generator as world_gen

        if plugin is bp_gen:
            self._build_blueprint(col, settings)
            self.scroll.setWidget(content)
            return
        if plugin is model_gen:
            self._build_model(col, settings)
            self.scroll.setWidget(content)
            return
        if plugin is world_gen:
            col.addWidget(label("WORLD DISTRICT   /   1.0", "category"))
            edit = btn("code", "Edit World JSON…")
            edit.clicked.connect(self.edit_document.emit)
            col.addWidget(edit)
            col.addWidget(rule())
            col.addWidget(label("PLACED ASSETS", "category"))
            for item in settings.get("placements", ()):
                pos = item.get("position", [0, 0, 0])
                col.addWidget(
                    label(
                        f"{item.get('project')}  ·  ({pos[0]:g}, {pos[2]:g})  {item.get('yaw', 0):g}°"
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


class PublishDialog(QDialog):
    """One-click Open Cloud PBR GLB upload + StudioMCP spawn & walkable overlay dialog."""

    def __init__(self, parent, targets, title):
        super().__init__(parent)
        self.setWindowTitle("Publish Compiled Bundle to Studio")
        self.setFixedWidth(496)
        self._settings = QSettings("ForgeStudio", "ForgeStudio")
        col = QVBoxLayout(self)
        col.setContentsMargins(24, 24, 24, 24)
        col.setSpacing(12)
        col.addWidget(label("Compile & Publish PBR Bundle?", "dialog"))
        desc = label(
            f"{title}  ·  Audits QA, compiles watertight PBR .glb, uploads to Open Cloud, "
            "spawns in Workspace, and installs walkable collisions, doors & elevators."
        )
        desc.setWordWrap(True)
        col.addWidget(desc)
        col.addWidget(rule())

        col.addWidget(label("ROBLOX STUDIO  /  EDIT MODE", "category"))
        self.targets = QComboBox()
        self.targets.setFixedHeight(34)
        for target in targets:
            self.targets.addItem(target["name"], target)
        if len(targets) > 1:
            self.targets.setPlaceholderText("Select a Studio window")
            self.targets.setCurrentIndex(-1)
        col.addWidget(self.targets)

        col.addWidget(label("OPEN CLOUD CREDENTIALS", "category"))
        cred_row, ch = box(True, gap=8)
        self.creator_id = QLineEdit(str(self._settings.value("publish/creator_id", "")))
        self.creator_id.setPlaceholderText("Numeric User ID or Group ID")
        self.creator_id.setFixedHeight(32)
        ch.addWidget(self.creator_id, 2)
        self.owner_kind = QComboBox()
        self.owner_kind.addItem("User", False)
        self.owner_kind.addItem("Group", True)
        self.owner_kind.setCurrentIndex(
            1 if str(self._settings.value("publish/is_group", "false")).lower() == "true" else 0
        )
        self.owner_kind.setFixedHeight(32)
        ch.addWidget(self.owner_kind, 1)
        col.addWidget(cred_row)

        env_key = os.getenv("FORGE_ROBLOX_API_KEY", "")
        saved_key = str(self._settings.value("publish/api_key", ""))
        self.api_key = QLineEdit(env_key or saved_key)
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.setPlaceholderText(
            "Open Cloud API Key (or set FORGE_ROBLOX_API_KEY)"
        )
        self.api_key.setFixedHeight(32)
        col.addWidget(self.api_key)

        self.remember_key = Toggle("Remember API key in local settings")
        self.remember_key.setChecked(bool(saved_key))
        col.addWidget(self.remember_key)

        opt_row, oh = box(True, gap=10)
        oh.addWidget(label("Texture Resolution"))
        oh.addStretch()
        self.resolution = QComboBox()
        for res in (1024, 2048, 4096):
            self.resolution.addItem(f"{res} × {res}", res)
        saved_res = int(self._settings.value("publish/resolution", 2048))
        idx = self.resolution.findData(saved_res)
        self.resolution.setCurrentIndex(idx if idx >= 0 else 1)
        self.resolution.setFixedWidth(130)
        oh.addWidget(self.resolution)
        col.addWidget(opt_row)

        col.addWidget(label("BASE POSITION  /  STUDS", "category"))
        pos, prow = box(True, gap=8)
        self.xyz = []
        for axis in "XYZ":
            prow.addWidget(label(axis))
            spin = number(-100000, 100000)
            spin.setAccessibleName(axis)
            prow.addWidget(spin, 1)
            self.xyz.append(spin)
        col.addWidget(pos)

        buttons, brow = box(True, gap=9)
        brow.addStretch()
        cancel = btn(text="Cancel", kind="outline")
        cancel.clicked.connect(self.reject)
        cancel.setDefault(True)
        brow.addWidget(cancel)
        self.confirm = btn(
            "cloud-arrow-up", "Compile & Publish", kind="primary", color="#21160e"
        )
        self.confirm.setAutoDefault(False)
        self.confirm.clicked.connect(self._accept_and_store)
        brow.addWidget(self.confirm)
        col.addWidget(buttons)

        self.targets.currentIndexChanged.connect(self._sync_ready)
        self.creator_id.textChanged.connect(self._sync_ready)
        self.api_key.textChanged.connect(self._sync_ready)
        self._sync_ready()

    def _sync_ready(self):
        # Refuse to let someone fire an Open Cloud request with garbage input and blame Forge.
        ready = (
            self.targets.currentIndex() >= 0
            and bool(re.fullmatch(r"[1-9][0-9]*", self.creator_id.text().strip()))
            and bool(self.api_key.text().strip())
        )
        self.confirm.setEnabled(ready)

    def _accept_and_store(self):
        self._settings.setValue("publish/creator_id", self.creator_id.text().strip())
        self._settings.setValue(
            "publish/is_group", "true" if self.owner_kind.currentData() else "false"
        )
        self._settings.setValue("publish/resolution", int(self.resolution.currentData()))
        if self.remember_key.isChecked():
            self._settings.setValue("publish/api_key", self.api_key.text().strip())
        else:
            self._settings.remove("publish/api_key")
        self.accept()


class CommandPalette(QDialog):
    """Ctrl+K fuzzy command launcher for power users who hate hunting through submenus."""

    def __init__(self, parent, commands: list[tuple[str, str, object]]):
        super().__init__(parent)
        self.setWindowTitle("Forge Command Palette")
        self.setFixedSize(540, 420)
        self._all = commands
        self.chosen = None

        col = QVBoxLayout(self)
        col.setContentsMargins(16, 16, 16, 16)
        col.setSpacing(10)
        self.query = QLineEdit()
        self.query.setPlaceholderText(
            "Type a command, project, archetype, mood, or Studio action…"
        )
        self.query.setFixedHeight(36)
        col.addWidget(self.query)

        self.list = QListWidget()
        self.list.setStyleSheet(
            "QListWidget { background:#12161d; border:1px solid #303744; border-radius:6px; padding:4px; }"
            "QListWidget::item { padding:7px 10px; border-radius:4px; }"
            "QListWidget::item:selected { background:#3b2b26; color:#ff9a66; }"
        )
        col.addWidget(self.list, 1)

        hint = label("↑/↓ Navigate   ·   Enter Run   ·   Esc Close", "dim")
        col.addWidget(hint)

        self.query.textChanged.connect(self._filter)
        self.query.returnPressed.connect(self._run_selected)
        self.list.itemActivated.connect(lambda _: self._run_selected())
        self._filter("")
        self.query.setFocus()

    def _filter(self, text: str):
        needle = text.strip().lower()
        tokens = needle.split()
        self.list.clear()
        for category, title, callback in self._all:
            hay = f"{category} {title}".lower()
            if all(tok in hay for tok in tokens):
                item = QListWidgetItem(f"[{category}]   {title}")
                item.setData(Qt.UserRole, callback)
                self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _run_selected(self):
        item = self.list.currentItem()
        if item is not None:
            self.chosen = item.data(Qt.UserRole)
            self.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Down, Qt.Key_Up) and self.list.count():
            row = self.list.currentRow()
            step = 1 if event.key() == Qt.Key_Down else -1
            self.list.setCurrentRow((row + step) % self.list.count())
            event.accept()
            return
        super().keyPressEvent(event)
