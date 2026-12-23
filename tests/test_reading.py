"""Fit of the printed pages, green lamp hood and their supporting surfaces."""

import numpy as np
import pytest

from forge.arch.reading import reading_table
from forge.arch.site import _Kit
from forge.compiler.csg import combine
from forge.geometry import rotations
from forge.ir import Room


@pytest.mark.parametrize("yaw", [0, 28, 90, 180])
def test_reading_fittings_follow_their_rotated_table(yaw):
    room = Room("Stacks", (-12, -12, 12, 12), "reading_room")
    origin = (4, 7, -3)
    reading_table(_Kit(room, *origin, yaw, role="furniture"))
    pieces = room.elements
    assert all(not item.collide and item.merge_group == "Interior" for item in pieces)
    mesh = combine(pieces, union=False)
    assert mesh.watertight and len(mesh.faces) * 8 < 10_000
    rotation = rotations([(0, yaw, 0)])[0]

    def local(name):
        items = [p for p in pieces if p.name == name]
        return (combine(items, union=False).vertices - origin) @ rotation

    for base, top in (
        ("Reading mat", "Leather binding"),
        ("Leather binding", "Open folio"),
    ):
        assert local(base)[:, 1].max() == pytest.approx(local(top)[:, 1].min())
    ink = local("Printed lines")
    across = np.abs(ink[:, 2] - 0.15)
    assert across.min() > 0.15 and across.max() < 0.41
    page_y = 3.207 - (across - 0.15) * 0.011 / 0.26
    # The thin printed rectangles penetrate the pages only by half their thickness.
    np.testing.assert_allclose(np.abs(ink[:, 1] - page_y), 0.0025, atol=0.00001)

    hood, ends, bulb = (
        local(name) for name in ("Banker shade", "Shade end", "Reading bulb")
    )
    assert bulb[:, 1].min() > hood[:, 1].min()
    assert bulb[:, 1].max() < hood[:, 1].max()
    for end in (np.min, np.max):
        z = end(hood[:, 2])
        assert end(bulb[:, 2]) == pytest.approx(z)
        # The end plate follows every point of the outer ellipse with no
        # protruding corners and no crescent openings above the pivots.
        cap = ends[np.isclose(ends[:, 2], z)]
        assert len(cap) == 13
        for point in cap:
            assert np.linalg.norm(hood - point, axis=1).min() < 0.00001
