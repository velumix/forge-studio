"""The lobby palm needs closed, attached blades inside its reserved space."""

import numpy as np
import pytest
from manifold3d import Manifold, Mesh64

from forge.arch.furnishings import dress
from forge.compiler.csg import combine
from forge.geometry import part_bounds
from forge.ir import Room


def _palm(x=0, yaw=0, detailed=True):
    room = Room("lobby", (-140, -40, 140, 40))
    room.metadata["interior_fitout"] = detailed
    dress(room, "parlor_palm", x, 1, -15, yaw)
    return room.elements


@pytest.mark.parametrize("x,yaw", [(-98.45, 0), (6, 37), (97.6, 180), (-63.55, 270)])
def test_parlor_palm_stays_within_reservation_and_uses_only_urn_collision(x, yaw):
    items = _palm(x, yaw)
    assert [v for v in items if v.collide] == [
        v for v in _palm(x, yaw, False) if v.collide
    ]
    assert all(v.merge_group == "Interior" and not v.transparency for v in items)
    assert {v.material_id for v in items} == {"Plastic", "Marble"}
    lower, upper = part_bounds(items)
    assert (lower.min(0) >= [x - 1.90, 0.999, -16.90]).all()
    assert (upper.max(0) <= [x + 1.90, 7.5, -13.10]).all()
    mesh = combine(items, union=False)
    assert mesh.watertight and len(mesh.faces) <= 540


def test_parlor_fronds_attach_to_their_stem_and_have_outward_normals():
    items = _palm()
    assert items == _palm()
    stems = [v for v in items if v.name == "Palm stem"]
    fronds = [v for v in items if v.name == "Palm frond"]
    assert len(stems) >= 8
    for stem, frond in zip(stems, fronds, strict=True):
        joined = combine([stem, frond])
        body = Manifold(Mesh64(joined.vertices.copy(), joined.faces.astype("u8")))
        assert body.volume() > 0 and len(body.decompose()) == 1
        # Preview shading uses the original winding before CSG can repair it.
        p, q, r = np.array(frond.triangles).reshape(-1, 3, 3).transpose(1, 0, 2)
        volume = np.einsum("ij,ij->i", np.cross(p, q), r).reshape(-1, 4).sum(1)
        assert len(volume) >= 8 and np.all(volume > 0)


def test_urn_rim_is_open_and_soil_is_recessed():
    parts = {v.name: v for v in _palm()}
    rim = combine([parts["Urn lip"]])
    body = Manifold(Mesh64(rim.vertices.copy(), rim.faces.astype("u8")))
    assert body.genus() == 1 and body.volume() > 0
    soil = combine([parts["Potting soil"]])
    assert (
        rim.vertices[:, 1].min() < soil.vertices[:, 1].max() < rim.vertices[:, 1].max()
    )


def test_palm_locations_vary_the_fronds_while_preserving_the_pot():
    first, second = _palm(), _palm(x=23)
    for a, b in zip(first, second, strict=True):
        if a.name in ("Palm stem", "Palm frond"):
            assert a.triangles != b.triangles
        else:
            assert a.triangles == b.triangles
