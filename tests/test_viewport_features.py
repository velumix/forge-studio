"""Targeted tests for R15 walkthrough, 3D QA overlays, and Visual Blueprint Inspector."""

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QInputDialog

from forge import core
from forge.core import Part, Scene
from forge.ir import CollisionPrimitive
from forge.qa.overlay import ERROR_COLOR, WARNING_COLOR, qa_markers
from forge.renderer import frame_first_person
from forge.walk import EYE_HEIGHT, WalkController
from forge.window import Window


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication(["tests", "-platform", "offscreen"])


def test_r15_walk_blocks_walls_and_climbs_wedge_stairs():
    # Room with a solid wall at z = -6 and a sloped wedge ramp from z = 2 to z = -6 rising 0 -> 4 studs.
    scene = Scene(
        parts=[Part("Floor", (0, -0.5, 0), (30, 1, 30), "CCCCCC", "Concrete")],
        collisions=[
            CollisionPrimitive("Floor", (0, -0.5, 0), (30, 1, 30)),
            CollisionPrimitive("BlockingWall", (0, 5, -6), (12, 10, 1)),
            CollisionPrimitive(
                "StairRamp", (10, 2, -2), (4, 4, 8), shape="Wedge", rotation=(0, 180, 0)
            ),
        ],
    )
    walker = WalkController()
    walker.load_scene(scene)

    # Walk forward toward the solid wall: must stop before penetrating z = -5.5.
    walker.position[:] = (0.0, 0.0, 0.0)
    walker.yaw = 0.0  # faces -Z
    for _ in range(30):
        walker.step(0.04, forward=1.0)
    assert walker.position[2] > -5.6
    assert walker.eye[1] == pytest.approx(walker.position[1] + EYE_HEIGHT)

    # Walk up the rotated Wedge stair ramp (high end at -Z when rotated 180 deg around Y).
    walker.position[:] = (10.0, 0.0, 3.0)
    walker.yaw = 0.0
    for _ in range(11):
        walker.step(0.04, forward=1.0)
    assert -5.8 <= walker.position[2] <= -3.0
    assert walker.position[1] > 2.5

    # Noclip/fly moves freely in 3D without colliding.
    assert walker.toggle_noclip() is True
    start_y = float(walker.position[1])
    walker.step(0.05, vertical=1.0)
    assert walker.position[1] > start_y + 0.5


def test_first_person_camera_matrix_is_finite():
    camera, _, eye, near, *_ = frame_first_person(
        np.array([0.0, 4.6, 10.0]),
        np.array([40.0, 30.0, 40.0]),
        yaw=15.0,
        pitch=10.0,
        aspect=16 / 9,
    )
    assert camera.shape == (4, 4) and np.all(np.isfinite(camera))
    assert near == pytest.approx(0.25)
    assert np.allclose(eye, [0.0, 4.6, 10.0])


def test_qa_overlay_resolves_coords_nodes_and_fallback():
    scene = Scene(
        parts=[
            Part("Floor", (0, 0, 0), (20, 1, 20), "CCCCCC", "Concrete"),
            Part("Column_A", (4, 5, -3), (2, 10, 2), "DDDDDD", "Concrete"),
        ]
    )
    report = {
        "passed": False,
        "score": 78,
        "errors": [
            {
                "code": "QA_DOOR_CLEARANCE",
                "node": "Main/L1/Lobby",
                "message": "Desk blocks Entry near (2.50, -4.00).",
                "suggested_patch": "Move Desk",
            },
            {
                "code": "QA_GROUNDING",
                "node": "Column_A",
                "message": "Column floats.",
                "suggested_patch": "Drop to ground",
            },
        ],
        "warnings": [
            {
                "code": "QA_VRAM",
                "node": "Scene",
                "message": "Texture memory high.",
                "suggested_patch": "Reuse materials",
            }
        ],
    }
    markers = qa_markers(scene, report)
    # 2 errors (each has volume + beacon) + 1 warning volume = 5 preview markers.
    assert len(markers) == 5
    assert all(m.preview_only and m.material == "Neon" for m in markers)
    assert any(
        m.color == ERROR_COLOR and m.position[0] == pytest.approx(2.5) and m.position[2] == pytest.approx(-4.0)
        for m in markers
    )
    assert any(m.color == ERROR_COLOR and m.position[0] == pytest.approx(4.0) for m in markers)
    assert any(m.color == WARNING_COLOR for m in markers)


def test_visual_blueprint_inspector_edits_and_undo(app, monkeypatch, tmp_path):
    monkeypatch.setattr(core, "DB", tmp_path / "bp.db")
    win = Window(auto_connect=False)
    try:
        monkeypatch.setattr(
            QInputDialog, "getText", lambda *args, **kwargs: ("Meridian Live", True)
        )
        win.showcase(core.ROOT / "examples" / "grand_meridian_hotel.forge.json")
        assert win.kind == "blueprint"

        # Verify visual controls exist for style, realism, palette, and stories.
        assert "style" in win.inspector.bp_controls
        assert "realism.weathering" in win.inspector.bp_controls
        assert "buildings.0.wings.0.stories.0.height" in win.inspector.bp_controls

        # Change style & story height live via Inspector controls.
        style_combo = win.inspector.bp_controls["style"]
        idx = style_combo.findData("modern_glass")
        assert idx >= 0
        style_combo.setCurrentIndex(idx)
        assert win.params["style"] == "modern_glass"

        height_spin = win.inspector.bp_controls["buildings.0.wings.0.stories.0.height"]
        orig_height = float(win.params["buildings"][0]["wings"][0]["stories"][0]["height"])
        height_spin.setValue(orig_height + 2.0)
        assert win.params["buildings"][0]["wings"][0]["stories"][0]["height"] == pytest.approx(
            orig_height + 2.0
        )

        # Undo restores height cleanly.
        win.undo()
        assert win.params["buildings"][0]["wings"][0]["stories"][0]["height"] == pytest.approx(
            orig_height
        )

        # Toggle R15 walk mode & QA 3D overlay cleanly.
        win.walk_btn.click()
        assert win.view.walk_mode is True
        win.walk_btn.click()
        assert win.view.walk_mode is False

        win.qa_btn.click()
        assert win.view.show_qa is True
        assert win.qa_report is not None
    finally:
        win.saved = (win.kind, win.params)
        win.close()
        win.deleteLater()
        app.processEvents()
