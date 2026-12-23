"""Exercise the local workflow without opening a window or using real Studio."""

from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QMessageBox,
    QPushButton,
)

from forge import core
from forge.panels import SendDialog
from forge.window import Window

FIRST = {"name": "First", "mode": "Edit", "id": "one", "placeId": 13745245092}
SECOND = {"name": "Second", "mode": "Edit", "id": "two"}


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication(["tests", "-platform", "offscreen"])


@pytest.fixture
def win(app, monkeypatch, tmp_path):
    monkeypatch.setattr(core, "DB", tmp_path / "demo.db")
    w = Window(auto_connect=False)
    assert w.kind == "azura" and w.view.evening and w.view.site[2] == 4
    assert "Ocean Drive" in w.projects
    w.projects["Cedar Heights"].click()
    w.run_job = Mock()
    yield w
    w.saved = w.kind, w.params
    w.close()
    w.deleteLater()
    app.processEvents()


def test_blueprint_detail_toggles_rebuild_and_undo_without_overwriting_projects(win):
    assert not win.detail_menu.isEnabled()
    win.switch("blueprint")
    assert win.detail_menu.isEnabled()
    original = win.params
    exterior = win.detail_actions["exterior_bevels"]
    fitout = win.detail_actions["interior_fitout"]
    win.view.set_zoom(2)
    exterior.trigger()
    assert win.params["realism"]["exterior_bevels"] and win.valid
    assert any(v.shape == "BeveledBox" for v in win.scene.graph.volumes())
    assert win.view.zoom == 2
    fitout.trigger()
    assert win.params["realism"] == {"interior_fitout": True, "exterior_bevels": True}
    win.undo()
    assert exterior.isChecked() and not fitout.isChecked()
    win.undo()
    assert win.params == original and not exterior.isChecked()
    win.redo()
    assert exterior.isChecked()
    assert core.projects()["Cedar Heights"][0] == "apartment"


def test_change_save_reopen(win):
    assert win.kind == "apartment"
    default = win.params.copy()
    win.inspector.controls["floors"].setValue(9)
    win.inspector.swatches["Glacier"].click()
    win.inspector.controls["greenery"].click()
    assert win.save()
    expected = win.scene
    assert win.params == default | {
        "floors": 9,
        "palette": "Glacier",
        "greenery": False,
    }
    win.projects["Willow Park"].click()
    assert win.kind == "park"
    win.projects["Cedar Heights"].click()
    assert win.scene == expected
    assert not win.past


def test_edit_history(win):
    win.inspector.controls["depth"].setValue(44)
    win.inspector.controls["depth"].setValue(52)
    win.undo_btn.click()
    assert win.params["depth"] == 32
    win.redo_btn.click()
    assert win.params["depth"] == 52
    win.generators["city"].click()
    assert win.kind == "city"
    win.undo()
    assert win.kind == "apartment"
    assert win.params["depth"] == 52
    win.reset_values()
    assert win.params == win.plugins["apartment"].defaults()


def test_unsaved_prompt_and_copy(win, monkeypatch):
    win.edit("floors", 10)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Cancel)
    win.projects["Willow Park"].click()
    assert win.name == "Cedar Heights"
    assert win.projects[win.name].isChecked()
    monkeypatch.setattr(win, "ask_name", lambda *args: "Study")
    win.save_as()
    assert core.projects()["Study"][1]["floors"] == 10
    assert core.projects()["Cedar Heights"][1]["floors"] == 5


def test_tabs_and_export(win, tmp_path, monkeypatch):
    win.tabs[1].click()
    model = win.parts.model
    assert model.rowCount() == len(win.scene.parts)
    model.filter("glass")
    assert 0 < model.rowCount() < len(win.scene.parts)
    assert all(p.material == "Glass" or "glass" in p.name.lower() for p in model.parts)
    win.tabs[2].click()
    path = tmp_path / "model.luau"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(path), ""))
    win.export()
    assert (
        path.read_text(encoding="utf-8")
        == win.code.text.toPlainText()
        == core.luau(win.scene, win.name)
    )
    win.tabs[0].click()
    win.view.set_zoom(5)
    win.home_btn.click()
    assert win.view.zoom == 1


def test_target_selection_and_cancel(win, monkeypatch):
    dialog = SendDialog(win, [FIRST, SECOND], win.name, 32)
    confirm = next(
        b for b in dialog.findChildren(QPushButton) if b.objectName() == "primary"
    )
    assert not confirm.isEnabled()
    dialog.targets.setCurrentIndex(1)
    assert confirm.isEnabled()
    assert dialog.targets.currentData() == SECOND
    monkeypatch.setattr(SendDialog, "exec", lambda self: QDialog.Rejected)
    win.studios = [FIRST]
    win.send.click()
    win.run_job.assert_not_called()


def test_confirm_emits_single_job_with_offset(win, monkeypatch):
    def accept(dialog):
        assert dialog.targets.count() == 1
        dialog.xyz[0].setValue(123)
        return QDialog.Accepted

    win.studios = [FIRST, SECOND | {"mode": "Play"}]
    monkeypatch.setattr(SendDialog, "exec", accept)
    win.review()
    win.run_job.assert_called_once()
    task = win.run_job.call_args.args[0]
    assert task.target == FIRST
    assert task.code == core.luau(win.scene, win.name, (123, 0, 0))


def test_external_projects_and_tools(win):
    core.save("From AI", "park", {"seed": 55})
    win.refresh_library()
    win.projects["From AI"].click()
    assert win.kind == "park"
    assert win.params["seed"] == 55
    assert {"report", "snapshot"} <= win.tools.keys()
    tool = Mock()
    tool.run.return_value = "Done"
    win.run_extension(tool)
    context = tool.run.call_args.args[0]
    assert context.parts == tuple(win.scene.parts)
    context.settings["seed"] = 100
    assert win.params["seed"] == 55
    assert win.entries[-1].endswith("Done")


def test_reload_preserves_edits_and_history(win):
    win.edit("floors", 8)
    win.edit("width", 50)
    win.undo()
    win.view.set_zoom(1.75)
    win.show_connection("Example", "#64ddb0")
    old = win.plugins["apartment"]
    win.reload_tools()
    assert win.plugins["apartment"] is not old
    assert win.params["floors"] == 8 and win.view.zoom == 1.75
    assert win.projects[win.name].isChecked()
    assert win.generators["apartment"].isChecked()
    assert win.connection.text().strip() == "Example"
    assert win.redo_btn.isEnabled()
    win.redo()
    assert win.params["width"] == 50
    win.undo()
    win.undo()
    assert win.params == win.saved[1]


def test_reload_failure_preserves_last_good_modules(win, monkeypatch):
    import sys

    old = sys.modules["plugins.apartment"]
    win.edit("floors", 8)
    original = core.import_module

    def broken(name):
        if name == "plugins.apartment":
            raise SyntaxError("unfinished edit")
        return original(name)

    monkeypatch.setattr(core, "import_module", broken)
    warning = Mock()
    monkeypatch.setattr(QMessageBox, "warning", warning)
    win.reload_tools()
    warning.assert_called_once()
    assert "unfinished edit" in win.entries[-1]
    assert sys.modules["plugins.apartment"] is old
    assert win.plugins["apartment"] is old.plugin
    assert win.params["floors"] == 8 and win.flush()


def test_mood_section_and_legacy_evening(win):
    win.handle_command({"cmd": "set_view", "mood": "neon_rain_night", "cut_y": 12.5})
    assert win.view.cut_y == 12.5 and win.view.night and win.cut_btn.isChecked()
    win.sun.click()
    assert win.view.mood == "los_santos_day"
    win.handle_command({"cmd": "set_view", "evening": True, "cut_y": 0})
    assert win.view.mood == "vice_city_golden" and not win.cut_btn.isChecked()
    win.view.evening = False
    assert not win.view.night and win.view.mood == "los_santos_day"


def test_sync_active_project_and_keep_unsaved_edits(win, monkeypatch):
    params = win.params | {"floors": 8}
    scene = win.plugins[win.kind].generate(params)
    core.save(win.name, win.kind, params, replace=True, preview=scene)
    win.view.set_zoom(2)
    win.handle_command({"cmd": "project_updated", "name": win.name})
    assert win.scene == scene and win.params == params and win.view.zoom == 2
    win.edit("floors", 9)
    core.save(win.name, win.kind, params | {"floors": 10}, replace=True)
    win.sync_library()
    assert win.params["floors"] == 9
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Cancel)
    assert not win.save()
    assert core.projects()[win.name][1]["floors"] == 10


def test_sync_focus_and_delete(win):
    from forge import projects

    win.handle_command({"cmd": "project_updated", "name": "Ocean Drive", "focus": True})
    assert win.name == "Ocean Drive"
    projects.delete(win.name)
    win.handle_command({"cmd": "project_deleted", "name": "Ocean Drive"})
    assert win.name != "Ocean Drive" and "Ocean Drive" not in win.projects
    from forge.window import seed_library

    seed_library(win.plugins)
    assert "Ocean Drive" not in core.projects()


def test_showcase_build_and_mood_menu(win, app, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    from forge import blueprint

    monkeypatch.setattr(
        QInputDialog, "getText", lambda *args, **kwargs: ("My Hotel", True)
    )
    win.showcase(core.ROOT / "examples" / "grand_meridian_hotel.forge.json")
    assert win.kind == "blueprint" and win.name == "My Hotel"
    assert win.params == blueprint.read_file(
        core.ROOT / "examples" / "grand_meridian_hotel.forge.json"
    )
    win.mood_actions["neon_rain_night"].trigger()
    assert win.view.night
    win.qa_action.trigger()
    task = win.build_job
    assert not win.compile_action.isEnabled()
    assert task.wait(15000)
    app.processEvents()
    assert win.build_job is None and win.compile_action.isEnabled()
    assert "0 errors" in win.entries[-1]
    win.handle_command({"cmd": "project_updated", "name": win.name})
    assert any("MCP" in line and win.name in line for line in win.entries)


def test_build_uses_snapshot_and_view_mood(win, app, monkeypatch, tmp_path):
    from forge.compiler import export
    from forge.ir import SceneGraph
    from forge.qa import audit_scene

    result = audit_scene(SceneGraph.from_legacy_scene(win.scene))
    compile_asset = Mock(return_value={"mesh_nodes": 10, "audit": result})
    monkeypatch.setattr(export, "compile_asset", compile_asset)
    monkeypatch.setattr(core, "ROOT", tmp_path)
    win.set_mood("neon_rain_night")
    win.compile_action.trigger()
    task = win.build_job
    win.set_mood("los_santos_day")
    assert task.wait(15000)
    app.processEvents()
    compile_asset.assert_called_once()
    assert compile_asset.call_args.kwargs["mood"] == "neon_rain_night"
    assert any("Exported 10 mesh nodes" in line for line in win.entries)
