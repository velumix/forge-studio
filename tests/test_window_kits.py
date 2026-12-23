"""Window head contact and swept clearance of balcony leaves."""

import numpy as np
import pytest

from forge.arch.walls import WallSpec
from forge.geometry import part_bounds, rotations
from forge.ir import InteractiveInstance
from tests.test_walls import _story


@pytest.mark.parametrize("kind", ["balcony_bay", "loggia"])
@pytest.mark.parametrize("side", ["north", "east", "south", "west"])
def test_french_leaf_clears_both_fixed_panes_during_opening(side, kind):
    g, story = _story()
    cut = story.cut_opening(side, kind=kind, width=7.843, height=9)
    door = next(v for v in g.walk() if isinstance(v, InteractiveInstance))
    assert cut.size[0] == pytest.approx(7.843)
    assert door.size[0] == pytest.approx(4.8)
    rotation = rotations([door.properties["rotation"]])[0]
    panes = [v for v in g.volumes() if v.name == "Balcony sidelight"]
    assert len(panes) == 2
    for pane in panes:
        x = ((np.array(pane.position) - door.position) @ rotation)[0]
        assert abs(x) - pane.size[0] / 2 == pytest.approx(door.size[0] / 2)
    # Overlay leaves have 0.04 clearance per side and raised bronze stiles.
    px, _, pz = (np.array(door.pivot) - door.position) @ rotation
    assert px == pytest.approx(-2.4)
    angle = np.radians(np.arange(door.swing + 1))
    for x in (-2.36, 2.36):
        for z in (-0.135, 0.135):
            edge = px + (x - px) * np.cos(angle) + (z - pz) * np.sin(angle)
            assert edge.min() >= -2.40001 and edge.max() <= 2.40001


@pytest.mark.parametrize("kind", ["balcony_bay", "loggia", "door"])
def test_narrow_or_plain_doors_keep_their_full_opening(kind):
    g, story = _story()
    width = 8 if kind == "door" else 4.9
    story.cut_opening("south", kind=kind, width=width, height=9)
    door = next(v for v in g.walk() if isinstance(v, InteractiveInstance))
    assert door.size[0] == width
    assert door.pivot[0] == pytest.approx(door.position[0] - width / 2)
    assert not any(v.name == "Balcony sidelight" for v in g.volumes())


def test_cove_lights_touch_the_window_head_and_clear_glass_and_blinds():
    g, story = _story(seed=35)
    story.metadata["interior_fitout"] = True
    story.facade(WallSpec())
    volumes = list(g.volumes())
    strips = [v for v in volumes if v.name == "Cove strip"]
    assert strips
    walls = [
        piece
        for host in volumes
        if host.name.endswith("exterior wall")
        for piece in host.pieces()
    ]
    obstacles = [
        v
        for v in volumes
        if v.name
        in {"Recessed glazing", "Roller blind", "Blind hem", "Roman shade pleat"}
    ]
    for solids, support in ((walls, True), (obstacles, False)):
        lo, hi = part_bounds(solids)
        for a, b in zip(*part_bounds(strips), strict=True):
            overlaps = np.minimum(hi, b) - np.maximum(lo, a)
            assert not (overlaps.min(axis=1) > 1e-5).any()
            if support:
                assert np.any(
                    (abs(lo[:, 1] - b[1]) < 1e-5)
                    & (overlaps[:, 0] > 0.01)
                    & (overlaps[:, 2] > 0.01)
                )


@pytest.mark.parametrize("spec", [WallSpec("arch_window"), WallSpec(thickness=0.8)])
def test_no_free_hanging_lights_in_arch_or_shallow_reveal(spec):
    g, story = _story(seed=35)
    story.facade(spec)
    assert not any(v.name == "Cove strip" for v in g.volumes())
