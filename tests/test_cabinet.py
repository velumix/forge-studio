"""Profile, contact and sight-line tests for the detailed arcade cabinets."""

from itertools import combinations

import numpy as np
import pytest

from forge.arch.furnishings import dress
from forge.compiler import csg
from forge.geometry import part_bounds
from forge.ir import Room


def _machine(variant, yaw=0):
    room = Room("arcade", (-24, -20, 24, 20), "arcade")
    room.metadata.update(interior_fitout=True, hero_props=True)
    dress(room, "arcade", 3.5 * variant, 0, 0, yaw)
    return room.elements


@pytest.mark.parametrize("variant", range(5))
def test_cabinet_art_envelope_and_budget(variant):
    kit = _machine(variant)
    assert [v.name for v in kit if v.collide] == ["Cabinet base"]
    assert all(v.instance_key and v.role == "furniture" for v in kit)
    assert [v.print_cell - variant for v in kit if v.print_cell is not None] == [
        18,
        31,
        39,
        46,
        46,
    ]
    mesh = csg.combine(kit, union=False)
    assert mesh.watertight and len(mesh.faces) <= 2100
    points = mesh.vertices - (3.5 * variant, 0, 0)
    assert np.all(abs(points[:, ::2]) <= (1.6, 1.7))
    assert points[:, 1].min() == pytest.approx(0)
    assert sum(v.name == "Coin return" for v in kit) == 2
    assert sum(v.name == "T-molding" for v in kit) == 2


@pytest.mark.parametrize("variant", [0, 1])
def test_side_illustrations_and_assemblies_clear_the_shell(variant):
    kit = _machine(variant)
    lo, hi = part_bounds(kit)
    solids = [
        csg._solid(item, rotation)
        for item, rotation in zip(kit, csg._rotations(kit), strict=True)
    ]
    for i, j in combinations(range(len(kit)), 2):
        if (np.minimum(hi[i], hi[j]) - np.maximum(lo[i], lo[j])).min() > 1e-5:
            assert (solids[i] ^ solids[j]).volume() < 1e-6, (kit[i].name, kit[j].name)
    side = [i for i, p in enumerate(kit) if p.name == "Cabinet side print"]
    cheeks = [i for i, p in enumerate(kit) if p.name == "Cabinet cheek"]
    assert hi[side[0], 0] == pytest.approx(lo[cheeks[0], 0])
    assert lo[side[1], 0] == pytest.approx(hi[cheeks[1], 0])


@pytest.mark.parametrize("yaw", [0, 37, 90, 180])
def test_screen_rake_and_control_mounting_survive_yaw(yaw):
    slopes = []
    for variant in (0, 1):
        kit = _machine(variant, yaw)
        parts = {item.name: item for item in kit}
        crt, title, deck = (
            parts[k] for k in ("Arcade glass", "Game title", "Control panel")
        )
        assert crt.size[0] / crt.size[1] == pytest.approx(4 / 3)
        assert title.size[0] / title.size[1] == pytest.approx(4)
        monitors, marquee, panel = csg._rotations([crt, title, deck])
        slopes.append(monitors[1, 2])
        assert 0.17 < monitors[1, 2] < 0.33
        assert marquee[1, 2] < -0.10
        assert np.ptp(np.array(crt.triangles)[:, 2]) * crt.size[2] > 0.10
        for p in kit:
            if p.name in {"Dust washer", "Start button", "Button well"}:
                # A tilted button must sit flush, even on an oblique wall.
                vertices = csg.combine([p], union=False).vertices
                z = ((vertices - deck.position) @ panel)[:, 2]
                assert z.min() == pytest.approx(deck.size[2] / 2)
    assert abs(slopes[0] - slopes[1]) > 0.09
