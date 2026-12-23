"""Close-up ceramic profiles and place settings on the detailed café tables."""

import numpy as np
import pytest

from forge.arch.site import _Kit
from forge.arch.tableware import espresso, place_setting
from forge.compiler.csg import combine
from forge.ir import Room


def _setting(x=0):
    room = Room("test", (-15, -15, 15, 15), "cafe")
    place_setting(_Kit(room, x, 3, -5, 37, "furniture"))
    return {v.name: v for v in room.elements}


def test_glaze_matches_handle_and_the_tabletop_stays_in_budget():
    items = _setting()
    for name in ("Demitasse", "Saucer", "Cup handle"):
        piece = items[name]
        assert (piece.material, piece.material_id) == ("SmoothPlastic", "porcelain")
        assert piece.instance_key and not piece.collide
        if name != "Cup handle":
            mesh = combine([piece], union=False)
            rim = mesh.vertices[
                np.isclose(mesh.vertices[:, 1], mesh.vertices[:, 1].max())
            ]
            radius = np.linalg.norm((rim - piece.position)[:, ::2], axis=1)
            assert np.count_nonzero(np.isclose(radius, radius.max())) >= 24
    assert items["Menu"].material_id == "print_atlas"
    assert {_setting(x)["Menu"].print_cell for x in range(8)} == {16, 17}
    assert "Foil title" not in items
    mesh = combine(items.values(), union=False)
    assert mesh.watertight and len(mesh.faces) <= 1_000


def test_teaspoon_bowl_rests_on_folded_linen():
    items = _setting()
    spoon = combine([items["Teaspoon"]], union=False)
    cloth = combine([items["Folded napkin"]], union=False)
    assert spoon.vertices[:, 1].min() == pytest.approx(cloth.vertices[:, 1].max())
    assert np.ptp(spoon.vertices[:, 1]) > 0.03


def test_terrace_preserves_its_opaque_batch_and_cheaper_profile():
    room = Room("test", (-15, -15, 15, 15))
    espresso(_Kit(room, 2, 3, 1, 28))
    assert all(v.merge_group == "Exterior" for v in room.elements)
    assert {v.material_id for v in room.elements} == {"SmoothPlastic"}
    mesh = combine(room.elements, union=False)
    assert mesh.watertight and len(mesh.faces) < 400
