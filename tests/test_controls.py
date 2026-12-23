"""The arcade controls fit the cabinet and leave the game legible."""

import numpy as np
import pytest

from forge.arch.furnishings import dress
from forge.compiler.csg import combine
from forge.geometry import rotations
from forge.ir import Room


def _cabinet(yaw, *, detailed=True):
    room = Room("games", (-20, -20, 20, 20), "arcade")
    room.metadata.update(interior_fitout=detailed)
    dress(room, "arcade", 0, 0, 0, yaw)
    return room.elements


@pytest.mark.parametrize("yaw", [0, 37, 90, 180])
def test_joystick_sightline_and_switch_support(yaw):
    parts = _cabinet(yaw)
    rotation = rotations([(0, yaw, 0)])[0]

    def local(name):
        batch = [v for v in parts if v.name == name]
        return combine(batch, union=False).vertices @ rotation

    grip = local("Stick grip")
    screen = local("Arcade glass")
    # Project the grip onto the face of the glass from a centred player.
    eye = np.array((0, 5, 4))
    rays = grip - eye
    scale = (screen[:, 2].max() - eye[2]) / rays[:, 2]
    image = eye + rays * scale[:, None]
    assert image[:, 0].max() < -0.50
    assert local("Joystick")[:, 1].max() >= grip[:, 1].min()
    caps = [p for p in parts if p.name == "Player button"]
    wells = [p for p in parts if p.name == "Button well"]
    assert len(wells) == len({p.color for p in caps}) == 3
    for cap, well in zip(caps, wells, strict=True):
        assert cap.position[::2] == well.position[::2]
        top = combine([well], union=False).vertices[:, 1].max()
        assert combine([cap], union=False).vertices[:, 1].min() == pytest.approx(top)
    assert local("Coin slot")[:, 2].min() == pytest.approx(
        local("Reject switch")[:, 2].max()
    )
    assert local("Coin return")[:, 1].min() == pytest.approx(
        local("Catch tray")[:, 1].max()
    )


def test_arcade_preserves_display_cells_and_budget():
    full = _cabinet(0)
    simple = _cabinet(0, detailed=False)
    for items in (full, simple):
        assert [v.name for v in items if v.collide] == ["Cabinet base"]
        assert [v.print_cell for v in items if v.print_cell is not None] == [18, 31]
    assert not any(v.triangles for v in simple)
    mesh = combine(full, union=False)
    assert mesh.watertight and len(mesh.faces) <= 1196
