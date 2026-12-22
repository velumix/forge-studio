"""Desktop shell. The project state is a generator key and its settings."""

import asyncio
import re
import sqlite3
from contextlib import closing
from copy import deepcopy
from datetime import datetime
from importlib import import_module
from pathlib import Path
from tempfile import mkdtemp
from time import monotonic, perf_counter

from PySide6.QtCore import QSignalBlocker, QSize, Qt, QThread, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidgetAction,
)

from . import blueprint, core, studio
from .addons import reload_addons
from .moods import MOODS
from .panels import CodePane, Inspector, PartsPane, SendDialog
from .preview_cache import Snapshot
from .theme import DIM, ORANGE, TEXT, box, btn, icon, label, mark, rule, symbol
from .view import defaults
from .viewport import Viewport


class StudioTask(QThread):
    def __init__(self, target=None, code=None):
        super().__init__()
        self.target = target
        self.code = code
        self.result = None
        self.error = None

    def run(self):
        try:
            self.result = asyncio.run(studio.request(self.target, self.code))
        except Exception as exc:  # noqa: BLE001 - Transport failures cross a thread boundary.
            self.error = studio.error_text(exc)


class BuildTask(QThread):
    """Compile or audit a snapshot while the viewport remains interactive."""

    def __init__(self, window, export):
        super().__init__(window)
        self.export = export
        self.name, self.mood = window.name, window.view.mood
        self.params = deepcopy(window.params)
        self.plugin = window.plugins[window.kind]
        self.messages = []

    def run(self):
        try:
            from .ir import SceneGraph
            from .qa import audit_scene

            scene = self.plugin.generate(self.params)
            graph = scene.graph or SceneGraph.from_legacy_scene(scene, self.name)
            qa = audit_scene(graph)
            if self.export and qa["passed"]:
                from .compiler.export import compile_asset

                root = core.ROOT / "artifacts" / "exports"
                root.mkdir(parents=True, exist_ok=True)
                slug = re.sub("[^a-z0-9]+", "_", self.name.lower()).strip("_")
                folder = mkdtemp(prefix=(slug or "asset") + "_", dir=root)
                report = compile_asset(graph, self.name, folder, mood=self.mood)
                qa = report["audit"]
                self.messages.append(
                    f"Exported {report['mesh_nodes']} mesh nodes and overlay to {folder}"
                )
            elif self.export:
                self.messages.append("Export paused. Resolve QA errors first.")
            for item in qa["errors"] + qa["warnings"]:
                self.messages.append(
                    f"{item['code']} · {item['node']} · {item['message']} {item['suggested_patch']}"
                )
            stats = qa["metrics"]
            self.messages.append(
                f"{self.name} · QA {qa['score']}/100 · {len(qa['errors'])} errors, "
                f"{len(qa['warnings'])} warnings · ~{stats['estimated_draw_calls']} draws · "
                f"~{stats['estimated_vram_mb']:g} MiB textures"
            )
        except Exception as exc:  # noqa: BLE001 - Send worker failures to the activity feed.
            self.messages.append(f"Build failed for {self.name} · {exc}")


def seed_library(plugins):
    # Deleted examples must stay deleted across editor restarts.
    with closing(core.connect()) as db:
        db.execute("CREATE TABLE IF NOT EXISTS forge_meta(key TEXT PRIMARY KEY)")
        if db.execute("SELECT 1 FROM forge_meta WHERE key='samples_v1'").fetchone():
            return
    existing = core.projects()
    samples = (
        []
        if existing
        else [
            ("Willow Park", "park", {"seed": 71, "palette": "Forest"}),
            ("Harbor District", "city", {"seed": 12, "palette": "Glacier"}),
            ("Cedar Heights", "apartment", {}),
        ]
    )
    # Install the new waterfront examples once, keeping saved user edits intact.
    for name, kind, changes in samples + [
        ("Ocean Drive", "drive", {}),
        ("Hotel Azura", "azura", {}),
    ]:
        if name in existing:
            continue
        if kind in plugins:
            try:
                core.save(name, kind, plugins[kind].defaults() | changes)
            except sqlite3.IntegrityError:
                pass
    with closing(core.connect()) as db, db:
        db.execute("INSERT OR IGNORE INTO forge_meta VALUES ('samples_v1')")


class Window(QMainWindow):
    def __init__(self, *, auto_connect=True):
        super().__init__()
        self.setWindowIcon(mark())
        self.setMinimumSize(1030, 660)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(
            min(1500, round(screen.width() * 0.91)),
            min(940, round(screen.height() * 0.91)),
        )
        errors = {}
        self.plugins = core.discover(errors)
        self.plugins["blueprint"] = blueprint.generator
        self.extensions = import_module("extensions")
        self.tools = self.extensions.discover(errors)
        if not self.plugins:
            raise RuntimeError(f"No working generators found: {errors}")
        self.kind = self.name = None
        self.params = {}
        self.entries = []
        self.past, self.future = [], []
        self.job = None
        self.tray = None
        self.build_job = None
        self.exiting = False
        self.studios = []
        self.mcp_error = ""
        self.last_edit = (None, 0)
        self.update_timer = QTimer(self, singleShot=True, interval=35)
        self.update_timer.timeout.connect(self.generate)
        self.secondary_timer = QTimer(self, singleShot=True, interval=120)
        self.secondary_timer.timeout.connect(self.refresh_tab)
        main, layout = box()
        self.setCentralWidget(main)
        layout.addWidget(self.header())
        body, row = box(True)
        layout.addWidget(body, 1)
        row.addWidget(self.sidebar())
        row.addWidget(rule(True))
        row.addWidget(self.center(), 1)
        row.addWidget(rule(True))
        self.inspector = Inspector()
        self.inspector.changed.connect(self.edit)
        self.inspector.edit_document.connect(self.edit_blueprint)
        self.inspector.reset.connect(self.reset_values)
        row.addWidget(self.inspector)
        layout.addWidget(self.footer())
        self.bindings()
        seed_library(self.plugins)
        self.library = {}
        self.refresh_library()
        for key, value in errors.items():
            self.log(f"Skipped {key}: {value}")
        for name, (key, params) in self.library.items():
            if key in self.plugins and self.load(name):
                break
        if not self.library:
            self.new_draft()
        elif self.name is None:
            raise ValueError(
                "No saved projects use available generators. Check the plugins folder."
            )
        if auto_connect:
            QTimer.singleShot(200, self.scan)
        self.poll = QTimer(self, interval=3000)
        self.poll.timeout.connect(self.sync_library)

    def showEvent(self, event):
        super().showEvent(event)
        self.sync_library()
        self.poll.start()

    def hideEvent(self, event):
        self.poll.stop()
        super().hideEvent(event)

    def bindings(self):
        for key, fn in [
            ("Ctrl+S", self.save),
            ("Ctrl+Shift+S", self.save_as),
            ("Ctrl+N", self.new_project),
            ("Ctrl+Z", self.undo),
            ("Ctrl+Y", self.redo),
            ("Ctrl+Shift+Z", self.redo),
            ("Ctrl+E", self.export),
            ("Ctrl+Shift+E", lambda: self.build(True)),
            ("Ctrl+Shift+A", lambda: self.build(False)),
            ("Ctrl+R", self.reload_tools),
            ("Ctrl+Q", self.quit_editor),
            ("F", self.view.home),
            ("F11", self.focus_preview),
        ]:
            QShortcut(QKeySequence(key), self).activated.connect(fn)

    def header(self):
        bar, row = box(True, (18, 0, 18, 0), 9, "header")
        bar.setFixedHeight(64)
        logo = label()
        logo.setPixmap(mark().pixmap(QSize(32, 32), self.devicePixelRatioF()))
        row.addWidget(logo)
        brand = label("Forge Studio", "brand")
        brand.setFixedWidth(140)
        row.addWidget(brand)
        row.addSpacing(4)
        line = rule(True)
        line.setFixedHeight(28)
        row.addWidget(line)
        row.addSpacing(5)
        row.addWidget(symbol("folder-open", 19))
        self.project_label = label("", "strong")
        self.project_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.project_label.setMaximumWidth(260)
        row.addWidget(self.project_label)
        self.menu_btn = btn("caret-down", tip="Project actions", size=14)
        self.menu_btn.clicked.connect(self.project_menu)
        row.addWidget(self.menu_btn)
        row.addStretch(2)
        self.undo_btn = btn("arrow-u-up-left", tip="Undo  ·  Ctrl+Z", size=19)
        self.undo_btn.clicked.connect(self.undo)
        row.addWidget(self.undo_btn)
        self.redo_btn = btn("arrow-u-up-right", tip="Redo  ·  Ctrl+Y", size=19)
        self.redo_btn.clicked.connect(self.redo)
        row.addWidget(self.redo_btn)
        row.addSpacing(2)
        line = rule(True)
        line.setFixedHeight(24)
        row.addWidget(line)
        self.save_btn = btn("floppy-disk", "Save", "Save project  ·  Ctrl+S", "flat")
        self.save_btn.clicked.connect(self.save)
        row.addWidget(self.save_btn)
        self.build_btn = btn(
            "cube", "Build", "Run QA or compile an asset bundle", "outline", 17, TEXT
        )
        self.build_menu = QMenu(self)
        self.qa_action = self.build_menu.addAction(
            "Run Architectural && Perf QA    Ctrl+Shift+A"
        )
        self.qa_action.triggered.connect(lambda: self.build(False))
        self.compile_action = self.build_menu.addAction(
            "Compile && Export (.glb + PBR + Overlay)    Ctrl+Shift+E"
        )
        self.compile_action.triggered.connect(lambda: self.build(True))
        moods = self.build_menu.addMenu("Mood Selector")
        self.mood_actions = {}
        for mood in MOODS:
            action = moods.addAction(mood.replace("_", " ").title())
            action.setCheckable(True)
            action.triggered.connect(lambda checked, key=mood: self.set_mood(key))
            self.mood_actions[mood] = action
        self.build_menu.addAction("Floor Cutaway").triggered.connect(self.section_menu)
        self.build_menu.addAction("Collision Hull Overlay").triggered.connect(
            lambda: self.hulls.toggle()
        )
        self.build_menu.addSeparator()
        gallery = self.build_menu.addMenu("New from showcase")
        for path in sorted((core.ROOT / "examples").glob("*.forge.json")):
            title = path.name.removesuffix(".forge.json").replace("_", " ").title()
            gallery.addAction(title).triggered.connect(
                lambda checked, source=path: self.showcase(source)
            )
        self.build_menu.addAction("AI Activity Feed").triggered.connect(self.show_log)
        self.build_btn.clicked.connect(
            lambda: self.build_menu.popup(
                self.build_btn.mapToGlobal(self.build_btn.rect().bottomLeft())
            )
        )
        row.addWidget(self.build_btn)
        exp = btn(
            "download-simple",
            "Export",
            "Export Luau file  ·  Ctrl+E",
            "outline",
            17,
            TEXT,
        )
        exp.clicked.connect(self.export)
        row.addWidget(exp)
        self.send = btn(
            "arrow-up-right",
            "Send to Studio",
            "Review and insert model in Studio",
            "primary",
            18,
            "#21160f",
        )
        self.send.clicked.connect(self.review)
        row.addWidget(self.send)
        return bar

    def showcase(self, path):
        if not self.maybe_save():
            return
        try:
            doc = blueprint.read_file(path)
            name, accepted = QInputDialog.getText(
                self, "New from showcase", "Project name", text=doc["name"]
            )
            if accepted:
                self.store_as(name.strip(), doc, kind="blueprint")
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Cannot open showcase", str(exc))

    def build(self, export):
        if self.build_job or not self.flush():
            return
        self.qa_action.setEnabled(False)
        self.compile_action.setEnabled(False)
        self.log(("Compiling " if export else "Auditing ") + self.name)
        self.build_job = BuildTask(self, export)
        self.build_job.finished.connect(self.build_completed)
        self.build_job.start()

    def build_completed(self):
        task = self.build_job
        self.build_job = None
        self.qa_action.setEnabled(True)
        self.compile_action.setEnabled(True)
        for message in task.messages:
            self.log(message)
        task.deleteLater()
        if self.isVisible() and not QApplication.activeModalWidget():
            self.show_log()

    def project_menu(self):
        m = QMenu(self)
        for text, func in [
            ("New project    Ctrl+N", self.new_project),
            ("Save a copy    Ctrl+Shift+S", self.save_as),
            ("Export Luau    Ctrl+E", self.export),
        ]:
            m.addAction(text).triggered.connect(func)
        m.addSeparator()
        m.addAction("Import blueprint…").triggered.connect(self.import_blueprint)
        if self.kind == "blueprint":
            m.addAction("Export blueprint…").triggered.connect(self.export_blueprint)
        m.addAction("Reload generators and tools    Ctrl+R").triggered.connect(
            self.reload_tools
        )
        if self.tray:
            m.addAction("Hide to tray").triggered.connect(self.hide)
        m.addAction("Quit Forge Studio    Ctrl+Q").triggered.connect(self.quit_editor)
        m.exec(self.menu_btn.mapToGlobal(self.menu_btn.rect().bottomLeft()))
        m.deleteLater()

    def import_blueprint(self):
        if not self.maybe_save():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Import blueprint", "", "Blueprint (*.forge.json *.json *.yaml *.yml)"
        )
        if path:
            try:
                doc = blueprint.read_file(path)
                scene = blueprint.generator.generate(doc)
                self.remember()
                self.apply_state(("blueprint", doc), scene)
                self.view.home()
                self.log(
                    "Imported as an edit. Use Save a copy to create a separate project."
                )
            except Exception as exc:  # noqa: BLE001 - Preserve the active project on malformed input.
                QMessageBox.warning(self, "Cannot open blueprint", str(exc))

    def export_blueprint(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export blueprint",
            self.name + ".forge.json",
            "Blueprint (*.forge.json)",
        )
        if path:
            try:
                self.log("Exported " + blueprint.write_file(path, self.params).name)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "Export failed", str(exc))

    def edit_blueprint(self):
        import json

        win = QDialog(self)
        win.setWindowTitle("Edit blueprint")
        win.resize(720, 650)
        layout = QVBoxLayout(win)
        source = QPlainTextEdit(json.dumps(self.params, indent=2, ensure_ascii=False))
        layout.addWidget(source)
        apply = btn("check", "Apply changes")

        def commit():
            try:
                doc = blueprint.parse(source.toPlainText())
                scene = blueprint.generator.generate(doc)
            except Exception as exc:  # noqa: BLE001 - Keep the editor open for corrections.
                QMessageBox.warning(win, "Check blueprint", str(exc))
                return
            self.remember()
            self.apply_state(("blueprint", doc), scene)
            win.accept()

        apply.clicked.connect(commit)
        layout.addWidget(apply)
        win.exec()

    def quit_editor(self):
        if self.tray:
            self.tray.quit()
        else:
            self.close()

    def reload_tools(self):
        try:
            with reload_addons() as (plugins, extensions, tools):
                plugins["blueprint"] = blueprint.generator

                def validate(state):
                    key, params = state
                    if key not in plugins:
                        raise ValueError(f"The current session needs generator {key}.")
                    return key, plugins[key].validated(params)

                state = validate((self.kind, self.params))
                saved = validate(self.saved)
                past = [validate(entry) for entry in self.past]
                future = [validate(entry) for entry in self.future]
                start = perf_counter()
                scene = plugins[self.kind].generate(state[1])
                cost = perf_counter() - start
        except Exception as exc:  # noqa: BLE001 - Retain the working editor during a broken edit.
            self.log(f"Reload failed: {exc}")
            QMessageBox.warning(
                self, "Kept the previous generators and tools", str(exc)
            )
            return

        self.plugins, self.extensions, self.tools = plugins, extensions, tools
        self.saved, self.past, self.future = saved, past, future
        old, connection = self.rail, self.connection
        hidden = old.isHidden()
        old.parentWidget().layout().replaceWidget(old, self.sidebar())
        old.hide()
        old.deleteLater()
        self.rail.setVisible(not hidden)
        self.refresh_btn.setEnabled(self.job is None)
        self.connection.setText(connection.text())
        self.connection.setToolTip(connection.toolTip())
        self.connection.setIcon(connection.icon())
        self.refresh_library(force=True)
        self.apply_state(state, scene, cost)
        self.log(f"Reloaded {len(plugins)} generators and {len(tools)} tools")

    def sidebar(self):
        self.rail, col = box(kind="rail")
        self.rail.setFixedWidth(213)
        upper, stack = box(False, (12, 21, 12, 15), 4)
        heading, h = box(True, (8, 0, 6, 7))
        h.addWidget(label("GENERATORS", "category"))
        h.addStretch()
        h.addWidget(label(str(len(self.plugins)), "number"))
        stack.addWidget(heading)
        self.generators = {}
        priority = {"azura": 0, "drive": 1}
        for key in sorted(self.plugins, key=lambda k: priority.get(k, 2)):
            plugin = self.plugins[key]
            b = btn(
                plugin.icon, " " + plugin.title, "Switch to " + plugin.title, "nav", 20
            )
            b.setCheckable(True)
            b.setFixedHeight(35)
            b.clicked.connect(lambda checked, k=key: self.switch(k))
            self.generators[key] = b
            stack.addWidget(b)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(upper)
        scroll.setFixedHeight(min(upper.sizeHint().height() + 1, 261))
        col.addWidget(scroll)
        col.addWidget(rule())
        head, h = box(True, (20, 10, 10, 6), 1)
        h.addWidget(label("PROJECTS", "category"))
        h.addStretch()
        new = btn("plus", tip="New project  ·  Ctrl+N")
        new.clicked.connect(self.new_project)
        h.addWidget(new)
        col.addWidget(head)
        self.project_list = QScrollArea()
        self.project_list.setWidgetResizable(True)
        self.project_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        col.addWidget(self.project_list, 3)
        if self.tools:
            col.addWidget(rule())
            section, commands = box(False, (12, 14, 12, 12), 3)
            heading = label("  TOOLS", "category")
            commands.addWidget(heading)
            commands.addSpacing(3)
            for tool in self.tools.values():
                action = btn(
                    tool.icon, tool.title, tool.__doc__ or tool.title, "project", 18
                )
                action.clicked.connect(
                    lambda checked, extension=tool: self.run_extension(extension)
                )
                commands.addWidget(action)
            scroller = QScrollArea()
            scroller.setWidgetResizable(True)
            scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroller.setWidget(section)
            scroller.setFixedHeight(min(section.sizeHint().height() + 2, 142))
            col.addWidget(scroller)
        col.addWidget(rule())
        card, v = box(False, (17, 15, 13, 16), 7)
        line, row = box(True, gap=6)
        row.addWidget(symbol("broadcast", 18))
        row.addWidget(label("Roblox MCP", "strong"))
        row.addStretch()
        self.refresh_btn = btn(
            "arrows-clockwise", tip="Refresh Studio connections", size=17
        )
        self.refresh_btn.clicked.connect(self.scan)
        row.addWidget(self.refresh_btn)
        v.addWidget(line)
        self.connection = btn(
            "circle-fill", "Offline", "Studio connection details", "flat", 9
        )
        self.connection.setStyleSheet(
            "text-align:left;padding-left:1px; font-size:12px;"
        )
        self.connection.setFixedHeight(25)
        self.connection.clicked.connect(self.connection_details)
        v.addWidget(self.connection)
        col.addWidget(card)
        return self.rail

    def center(self):
        content, col = box()
        tabs, row = box(True, (10, 0, 10, 0), 4, "bar")
        tabs.setFixedHeight(48)
        self.tabs = []
        for i, (name, title) in enumerate(
            [("cube", "Viewport"), ("stack", "Parts"), ("code", "Luau")]
        ):
            b = btn(name, title, kind="tab", size=17)
            b.setCheckable(True)
            b.setFixedHeight(47)
            b.clicked.connect(lambda checked, n=i: self.choose_tab(n))
            row.addWidget(b)
            self.tabs.append(b)
        row.addStretch()
        self.view = Viewport()
        self.view.failed.connect(lambda msg: self.log("OpenGL error: " + msg))
        self.street_btn = btn("person-simple", tip="View from street level")
        self.street_btn.clicked.connect(self.view.street_level)
        row.addWidget(self.street_btn)
        self.context_btn = btn(
            "buildings", tip="Surrounding city and street  ·  Preview only"
        )
        self.context_btn.setCheckable(True)
        self.context_btn.setChecked(True)
        self.context_btn.toggled.connect(self.toggle_surroundings)
        row.addWidget(self.context_btn)
        self.sun = btn("sun", tip="Cycle lighting mood")
        self.sun.setCheckable(True)
        self.sun.clicked.connect(self.cycle_mood)
        row.addWidget(self.sun)
        self.cut_btn = btn("scissors", tip="Floor Cutaway  ·  Preview only")
        self.cut_btn.setCheckable(True)
        self.cut_btn.clicked.connect(self.section_menu)
        row.addWidget(self.cut_btn)
        self.cut_menu = QMenu(self)
        panel, controls = box(False, (12, 8, 12, 8), 7)
        controls.addWidget(label("Section height in studs", "strong"))
        self.cut_height = QDoubleSpinBox()
        self.cut_height.setRange(0, 12000)
        self.cut_height.setSpecialValueText("Off")
        self.cut_height.setSingleStep(0.5)
        self.cut_height.valueChanged.connect(self.set_section)
        self.cut_slider = QSlider(Qt.Horizontal)
        self.cut_slider.setMinimumWidth(150)
        self.cut_slider.valueChanged.connect(lambda v: self.cut_height.setValue(v / 2))
        controls.addWidget(self.cut_slider)
        controls.addWidget(self.cut_height)
        reset = btn(text="Show full building", kind="outline")
        reset.clicked.connect(lambda: self.cut_height.setValue(0))
        controls.addWidget(reset)
        action = QWidgetAction(self.cut_menu)
        action.setDefaultWidget(panel)
        self.cut_menu.addAction(action)
        self.grid = btn("grid-four", tip="Show ground grid")
        self.grid.setCheckable(True)
        self.grid.setChecked(False)
        self.grid.toggled.connect(self.toggle_grid)
        row.addWidget(self.grid)
        self.hulls = btn(
            "cube", tip="Collision Hull Overlay  ·  Highlight walkable geometry"
        )
        self.hulls.setCheckable(True)
        self.hulls.toggled.connect(self.toggle_hulls)
        row.addWidget(self.hulls)
        self.home_btn = btn("crosshair", tip="Reset camera  ·  F")
        self.home_btn.clicked.connect(self.view.home)
        row.addWidget(self.home_btn)
        self.focus_btn = btn("arrows-out-simple", tip="Toggle focus mode  ·  F11")
        self.focus_btn.clicked.connect(self.focus_preview)
        row.addWidget(self.focus_btn)
        col.addWidget(tabs)
        self.pages = QStackedWidget()
        self.parts = PartsPane()
        self.code = CodePane()
        self.code.copy.clicked.connect(self.copy_luau)
        for w in (self.view, self.parts, self.code):
            self.pages.addWidget(w)
        col.addWidget(self.pages, 1)
        self.tabs[0].setChecked(True)
        overlay = QVBoxLayout(self.view)
        overlay.setContentsMargins(16, 18, 16, 18)
        overlay.addStretch()
        zoom, h = box(True, 3, 1, "float")
        zoom.setFixedSize(128, 37)
        for direction in (-1, 1):
            if direction == 1:
                self.percent = btn(text="100%", tip="Reset zoom", kind="flat")
                self.percent.setFixedSize(53, 29)
                self.percent.clicked.connect(lambda: self.view.set_zoom(1))
                self.view.zoom_changed.connect(lambda v: self.percent.setText(f"{v}%"))
                h.addWidget(self.percent)
            b = btn(
                "minus" if direction < 0 else "plus",
                tip="Zoom out" if direction < 0 else "Zoom in",
                size=15,
            )
            b.setFixedSize(29, 29)
            b.clicked.connect(
                lambda checked, d=direction: self.view.set_zoom(self.view.zoom * 1.2**d)
            )
            h.addWidget(b)
        overlay.addWidget(zoom, 0, Qt.AlignRight)
        return content

    def footer(self):
        bar, row = box(True, (12, 0, 17, 0), 9, "footer")
        bar.setFixedHeight(35)
        self.history_btn = btn(
            "terminal-window",
            "Activity",
            "AI Activity Feed and session history",
            "flat",
            16,
        )
        self.history_btn.clicked.connect(self.show_log)
        row.addWidget(self.history_btn)
        sep = rule(True)
        sep.setFixedHeight(14)
        row.addWidget(sep)
        self.status = label("", "dim")
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.status, 1)
        self.hint = label(
            "Drag to orbit   ·   Right-drag to pan   ·   Scroll to zoom", "dim"
        )
        row.addWidget(self.hint)
        row.addStretch()
        row.addWidget(symbol("cube", 15))
        self.total = label("", "mono")
        row.addWidget(self.total)
        row.addSpacing(6)
        row.addWidget(symbol("lightning", 15))
        self.timing = label("", "mono")
        row.addWidget(self.timing)
        return bar

    def choose_tab(self, index):
        for i, b in enumerate(self.tabs):
            b.setChecked(i == index)
        self.pages.setCurrentIndex(index)
        for w in (
            self.home_btn,
            self.grid,
            self.hulls,
            self.hint,
            self.sun,
            self.cut_btn,
            self.context_btn,
            self.street_btn,
        ):
            w.setVisible(index == 0)
        self.flush()
        self.refresh_tab()

    def refresh_tab(self):
        self.secondary_timer.stop()
        if self.pages.currentIndex() == 1:
            self.parts.model.replace(self.scene.parts)
        if self.pages.currentIndex() == 2:
            try:
                self.code.refresh(core.luau(self.scene, self.name))
            except ValueError as exc:
                self.code.refresh("-- " + str(exc))

    def toggle_hulls(self, enabled):
        self.view.show_collisions = enabled
        self.view.set_scene(self._scene, self.kind)

    def toggle_grid(self, enabled):
        self.view.grid = enabled
        self.view.update()

    def toggle_surroundings(self, enabled):
        self.view.surroundings = enabled
        self.view.update()

    def set_light(self, evening):
        self.set_mood(MOODS[1] if evening else MOODS[0])

    def cycle_mood(self):
        self.set_mood(MOODS[(MOODS.index(self.view.mood) + 1) % len(MOODS)])

    def set_mood(self, mood):
        self.view.mood = mood
        for key, action in self.mood_actions.items():
            action.setChecked(key == mood)
        self.sun.setChecked(self.view.evening)
        self.sun.setIcon(icon(("sun", "sun-horizon", "cloud-rain")[MOODS.index(mood)]))
        self.sun.setToolTip(mood.replace("_", " ").title() + "  ·  Cycle lighting mood")

    def section_menu(self):
        self.cut_btn.setChecked(self.view.cut_y > 0)
        self.cut_menu.popup(self.cut_btn.mapToGlobal(self.cut_btn.rect().bottomLeft()))
        self.cut_height.setFocus()
        self.cut_height.selectAll()

    def set_section(self, height):
        self.cut_btn.setChecked(height > 0)
        title = f"Section at {height:g} studs" if height > 0 else "Floor Cutaway"
        self.cut_btn.setToolTip(title + "  ·  Preview only")
        self.view.set_cut_y(height)
        with QSignalBlocker(self.cut_slider):
            self.cut_slider.setValue(round(height * 2))

    def preview_image(self):
        self.choose_tab(0)
        if self.view.ctx is None:
            raise RuntimeError("A working OpenGL preview is needed.")
        self.view.refine.stop()
        self.view.update()
        return self.view.grabFramebuffer()

    def run_extension(self, tool):
        if not self.flush():
            return
        context = self.extensions.Context(
            self,
            self.name,
            self.kind,
            self.params.copy(),
            tuple(self.scene.parts),
            self.preview_image,
        )
        try:
            result = tool.run(context)
            if result:
                self.log(str(result))
        except Exception as exc:  # noqa: BLE001 - Isolate user extensions from the workspace.
            self.log(f"{tool.title} failed: {exc}")
            QMessageBox.warning(self, tool.title, str(exc))

    def focus_preview(self):
        flag = self.rail.isHidden()
        self.rail.setVisible(flag)
        self.inspector.setVisible(flag)
        self.focus_btn.setIcon(icon("arrows-out-simple" if flag else "arrows-in"))

    def handle_command(self, payload):
        cmd = payload["cmd"]
        if cmd != "ping":
            detail = payload.get("name", payload.get("plugin", ""))
            self.log(f"MCP · {cmd.replace('_', ' ')} {detail}".strip())
        if cmd == "set_view":
            if "cut_y" in payload:
                self.cut_height.setValue(max(0, payload["cut_y"] or 0))
            if "mood" in payload:
                self.set_mood(payload["mood"])
            elif "evening" in payload:
                self.set_light(payload["evening"])
        elif cmd == "plugins_reloaded":
            self.reload_tools()
        elif cmd in ("project_updated", "project_deleted", "reload_project"):
            self.sync_library(payload["name"] if payload.get("focus") else None)

    def new_draft(self):
        kind = next(iter(self.plugins))
        self.name = "Untitled"
        self.saved = (kind, self.plugins[kind].defaults())
        self.past.clear()
        self.future.clear()
        self.apply_state(self.saved)
        self.view.home()
        self.log("No saved projects. Save to create a new project.")

    def sync_library(self, focus=None):
        """Apply committed writes on IPC or on the fallback poll, never over local edits."""
        if self.exiting:
            return
        previous = self.library.get(self.name)
        self.refresh_library()
        active = self.library.get(self.name)
        target = focus if focus in self.library else self.name
        if active == previous and target == self.name:
            return
        if (self.kind, self.params) != self.saved or QApplication.activeModalWidget():
            self.log("Project library updated. Your current edits are still open.")
            return
        if target not in self.library:
            target = next(
                (n for n, (k, _) in self.library.items() if k in self.plugins), None
            )
        if target is None:
            self.new_draft()
        elif self.load(target, live=True) and focus and self.pages.currentIndex():
            self.choose_tab(0)

    def refresh_library(self, *, force=False):
        current = core.projects()
        if not force and tuple(self.library) == tuple(current):
            self.library = current
            return
        self.library = current
        content, col = box(False, (12, 0, 12, 0), 3)
        self.projects = {}
        for name in current:
            title = content.fontMetrics().elidedText(name, Qt.ElideRight, 136)
            b = btn("folder-simple", title, name, "project", 17)
            b.setFixedHeight(36)
            b.setCheckable(True)
            b.setChecked(name == self.name)
            b.clicked.connect(lambda checked, n=name: self.open_project(n))
            self.projects[name] = b
            col.addWidget(b)
        col.addStretch()
        self.project_list.setWidget(content)

    def load(self, name, *, live=False):
        kind, params = self.library[name]
        if kind not in self.plugins:
            self.log("Missing generator: " + kind)
            return False
        same = self.name == name and self.kind == kind
        try:
            start = perf_counter()
            values = self.plugins[kind].validated(params)
            snapshot = None
            if live:
                try:
                    snapshot = core.live_preview(name, kind, params)
                except Exception as exc:  # noqa: BLE001 - A transient cache is never authoritative.
                    self.log(f"Rebuilding preview: {exc}")
            scene = snapshot or self.plugins[kind].generate(values)
            cost = perf_counter() - start
        except Exception as exc:  # noqa: BLE001 - A plugin failing to load cannot block other projects.
            self.log(f"Could not open {name}: {exc}")
            return False
        self.name = name
        self.saved = (kind, values)
        self.past.clear()
        self.future.clear()
        if kind == "blueprint":
            self.past = core.history(name)
            self.apply_state(self.saved, scene, cost)
            if not same:
                self.view.home()
        elif live and same:
            self.params = values
            self.last_edit = (None, 0)
            with QSignalBlocker(self.inspector):
                for key, control in self.inspector.controls.items():
                    if type(values[key]) is bool:
                        control.setChecked(values[key])
                    else:
                        control.setValue(values[key])
                self.inspector.pick(values["palette"])
            self.generate(scene, cost)
            self.update_actions()
        else:
            self.apply_state(self.saved, scene, cost)
            self.cut_height.setValue(0)
            self.view.home()
        self.log("Opened " + name)
        return True

    def open_project(self, name):
        if (
            (name != self.name or self.externally_changed())
            and self.maybe_save()
            and not self.load(name)
        ):
            QMessageBox.warning(self, "Cannot open project", self.entries[-1])
        self.update_actions()

    def ask_name(self, title):
        name, ok = QInputDialog.getText(self, title, "Project name")
        return name.strip() if ok else None

    def new_project(self):
        if not self.maybe_save():
            return
        name = self.ask_name("New project")
        if name is not None:
            self.store_as(name, self.plugins[self.kind].defaults())

    def save_as(self):
        if not self.flush():
            return
        name = self.ask_name("Save a copy")
        if name is not None:
            self.store_as(name, self.params)

    def store_as(self, name, params, *, kind=None):
        try:
            core.save(name, kind or self.kind, params)
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Name in use", "Choose a different project name.")
            return
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Cannot save project", str(exc))
            return
        self.refresh_library()
        self.load(name)

    def externally_changed(self):
        if self.name not in self.library:
            return self.name != "Untitled"
        kind, params = self.library[self.name]
        if kind == "blueprint":
            return (kind, params) != self.saved
        return (
            kind not in self.plugins
            or (kind, self.plugins[kind].defaults() | params) != self.saved
        )

    def save(self):
        if not self.flush():
            return False
        self.refresh_library()
        if self.externally_changed():
            answer = QMessageBox.question(
                self,
                "Project changed outside Forge",
                "The saved project changed or was deleted. Save your version over it?",
                QMessageBox.Save | QMessageBox.Cancel,
                QMessageBox.Cancel,
            )
            if answer != QMessageBox.Save:
                return False
        try:
            core.save(self.name, self.kind, self.params, replace=True)
        except sqlite3.Error as exc:
            QMessageBox.warning(self, "Cannot save project", str(exc))
            return False
        self.saved = (self.kind, self.params)
        self.last_edit = (None, 0)
        self.refresh_library()
        self.update_actions()
        self.log("Saved " + self.name)
        return True

    def maybe_save(self):
        if (self.kind, self.params) == self.saved:
            return True
        choice = QMessageBox.question(
            self,
            "Unsaved changes",
            f"Save changes to {self.name}?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save,
        )
        return choice == QMessageBox.Discard or (
            choice == QMessageBox.Save and self.save()
        )

    def update_actions(self):
        dirty = (self.kind, self.params) != self.saved
        self.setWindowTitle(f"{self.name}{' *' if dirty else ''}  —  Forge Studio")
        self.project_label.setText(
            self.project_label.fontMetrics().elidedText(self.name, Qt.ElideRight, 220)
            + ("   •" if dirty else "")
        )
        self.project_label.setToolTip(self.name + (" (unsaved)" if dirty else ""))
        self.undo_btn.setEnabled(bool(self.past))
        self.redo_btn.setEnabled(bool(self.future))
        for k, b in self.generators.items():
            b.setChecked(k == self.kind)
        for n, b in self.projects.items():
            b.setChecked(n == self.name)

    def remember(self, key=None):
        last, t = self.last_edit
        if key is None or key != last or monotonic() - t > 0.48:
            self.past.append((self.kind, self.params))
            self.past = self.past[-100:]
        self.future.clear()
        self.last_edit = (key, monotonic())

    def edit(self, key, value):
        if self.params[key] == value:
            return
        self.remember(key if type(value) is int else None)
        self.params = self.params | {key: value}
        self.update_actions()
        if not self.update_timer.isActive():
            self.update_timer.start()

    def switch(self, kind):
        if kind != self.kind:
            self.remember()
            self.apply_state((kind, self.plugins[kind].defaults()))
            self.view.home()
        self.choose_tab(0)
        self.update_actions()

    def reset_values(self):
        defaults = self.plugins[self.kind].defaults()
        if defaults != self.params:
            self.remember()
            self.apply_state((self.kind, defaults))

    def apply_state(self, state, scene=None, cost=0):
        previous = self.kind
        self.kind, self.params = state
        if previous != self.kind:
            self.set_light(defaults(self.kind).evening)
            self.cut_height.setValue(0)
        self.last_edit = (None, 0)
        if self.kind == "blueprint":
            mood = self.params.get("realism", {}).get("mood")
            if mood in MOODS:
                self.set_mood(mood)
        self.inspector.build(self.plugins[self.kind], self.params)
        self.generate(scene, cost)
        self.update_actions()

    def undo(self):
        if self.past:
            self.future.append((self.kind, self.params))
            self.apply_state(self.past.pop())

    def redo(self):
        if self.future:
            self.past.append((self.kind, self.params))
            self.apply_state(self.future.pop())

    @property
    def scene(self):
        return self._scene.scene if isinstance(self._scene, Snapshot) else self._scene

    def generate(self, scene=None, cost=0):
        self.update_timer.stop()
        start = perf_counter()
        self.valid = False
        try:
            self._scene = scene or self.plugins[self.kind].generate(self.params)
            self.view.set_scene(self._scene, self.kind)
            with QSignalBlocker(self.cut_slider):
                self.cut_slider.setMaximum(
                    max(1, int(2 * self.view.center[1] + self.view.extent[1]) + 1)
                )
        except Exception as e:  # noqa: BLE001 - Preserve undo and let users fix generator errors.
            self.total.setText("Invalid scene")
            self.log("Generation failed: " + str(e))
            return False
        self.valid = True
        count = (
            self._scene.count
            if isinstance(self._scene, Snapshot)
            else len(self.scene.parts)
        )
        self.total.setText(f"{count:,} parts")
        self.timing.setText(f"{(perf_counter() - start + cost) * 1000:.1f} ms")
        self.timing.setToolTip("Time to generate the scene and prepare instance data")
        if self.pages.currentIndex() != 0:
            self.secondary_timer.start()
        return True

    def flush(self):
        if self.update_timer.isActive():
            self.generate()
        return self.valid

    def log(self, msg):
        self.entries.append(datetime.now().strftime("%H:%M:%S") + "   " + msg)
        self.status.setToolTip(msg)
        self.status.setText(
            self.status.fontMetrics().elidedText(
                msg, Qt.ElideRight, max(240, self.status.width())
            )
        )

    def show_log(self):
        win = QDialog(self)
        win.setWindowTitle("AI Activity Feed  ·  Session history")
        win.resize(580, 350)
        layout = QVBoxLayout(win)
        history = QPlainTextEdit()
        history.setReadOnly(True)
        history.setPlainText("\n".join(self.entries))
        history.verticalScrollBar().setValue(history.verticalScrollBar().maximum())
        layout.addWidget(history)
        win.exec()

    def copy_luau(self):
        if self.flush():
            try:
                QApplication.clipboard().setText(core.luau(self.scene, self.name))
            except ValueError as exc:
                QMessageBox.warning(self, "Cannot copy source", str(exc))
                return
            self.log("Luau copied to clipboard")

    def export(self):
        if not self.flush():
            return
        title = re.sub(r"[^\w -]", "_", self.name)
        path, _ = QFileDialog.getSaveFileName(
            self, "Export model source", title + ".luau", "Luau (*.luau)"
        )
        if path:
            try:
                Path(path).write_text(
                    core.luau(self.scene, self.name), encoding="utf-8"
                )
                self.log("Exported " + Path(path).name)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "Export failed", str(exc))

    def show_connection(self, text, color):
        self.connection.setIcon(icon("circle-fill", color))
        title = self.connection.fontMetrics().elidedText(text, Qt.ElideRight, 155)
        self.connection.setText("  " + title.replace("&", "&&"))
        self.connection.setToolTip(text + "  ·  Connection details")

    def scan(self):
        if self.job:
            return
        self.show_connection("Checking Studio…", ORANGE)
        self.run_job(StudioTask())

    def run_job(self, task):
        self.job = task
        self.send.setEnabled(False)
        self.refresh_btn.setEnabled(False)
        task.finished.connect(self.completed)
        task.start()

    def completed(self):
        task = self.job
        self.job = None
        task.deleteLater()
        if self.exiting:
            QApplication.instance().quit()
            return
        self.send.setEnabled(True)
        self.refresh_btn.setEnabled(True)
        if task.target is not None:
            self.send.setText("  Send to Studio")
            title = "Check Studio before retrying" if task.error else "Model inserted"
            detail = task.error or task.result[:500]
            self.log(detail)
            if self.tray and not self.isVisible():
                self.tray.showMessage(title, detail)
            elif task.error:
                QMessageBox.warning(self, title, detail)
            else:
                QMessageBox.information(self, title, detail)
            self.scan()
            return
        self.studios = task.result or []
        self.mcp_error = task.error or ""
        if self.studios:
            count = len(self.studios)
            text = (
                self.studios[0]["name"].split(" (placeId:")[0]
                if count == 1
                else f"{count} open places"
            )
            self.show_connection(text, "#64ddb0")
            self.log("Studio detected  ·  " + text)
        else:
            self.show_connection("Studio offline", DIM)
            self.log(task.error or "No open Studio places")

    def connection_details(self):
        if self.studios:
            msg = "\n".join(f"{s['mode']}    {s['name']}" for s in self.studios)
        else:
            msg = "Open a place in Studio and enable Studio as an MCP server in Assistant settings. Refresh the connection in Forge."
            if self.mcp_error:
                msg += "\n\n" + self.mcp_error
        QMessageBox.information(self, "Roblox Studio MCP", msg)

    def review(self):
        if self.job or not self.flush():
            return
        targets = [s for s in self.studios if s["mode"] == "Edit"]
        if not targets:
            QMessageBox.information(
                self,
                "No editable place",
                "Open a place in Edit mode with Studio MCP enabled. Use the refresh button next to Roblox MCP to check again.",
            )
            self.scan()
            return
        review = SendDialog(self, targets, self.name, len(self.scene.parts))
        if review.exec() != QDialog.Accepted:
            return
        target = review.targets.currentData()
        if not target:
            return
        try:
            source = core.luau(
                self.scene, self.name, tuple(w.value() for w in review.xyz)
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot send source", str(exc))
            return
        self.log("Sending " + self.name + " to " + target["name"])
        self.send.setText("  Sending…")
        self.run_job(StudioTask(target, source))

    def closeEvent(self, event):
        if self.build_job:
            event.ignore()
            self.log("Wait for the current build to finish before quitting")
            return
        if self.job and self.job.target is not None:
            event.ignore()
            self.log("Waiting for Studio to confirm the insertion")
            return
        if not self.maybe_save():
            event.ignore()
            return
        if self.job:
            self.exiting = True
            QApplication.instance().setQuitOnLastWindowClosed(False)
        event.accept()
