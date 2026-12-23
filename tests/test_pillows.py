"""Player-distance cushion silhouettes and contact with padded surfaces."""

from collections import Counter

import numpy as np
import pytest
from trimesh import Trimesh

from forge.arch.furnishings import dress
from forge.arch.pillows import _pattern, _shell
from forge.compiler.csg import _rotations, _solid
from forge.geometry import smooth_meshes
from forge.ir import Room


@pytest.mark.parametrize("kind", ["square", "sham", "lumbar"])
def test_covers_are_closed_full_and_fit_their_local_uv_square(kind):
    _, _, uv = _pattern(kind)
    edges = uv.reshape(-1, 3, 2)
    assert np.abs(np.linalg.det(edges[:, 1:] - edges[:, :1])).min() > 0.001
    assert uv.min() == 0 and uv.max() == 1
    for variant in range(9):
        points = np.asarray(_shell(kind, variant))
        assert len(points) == len(uv) <= 320 * 3
        # The two sewn panels meet at the same points in both UV and 3D.
        assert len(np.unique(np.c_[points, uv], axis=0)) == len(
            np.unique(points, axis=0)
        )
        assert abs(points).max() <= 0.500001
        mesh = Trimesh(points, np.arange(len(points)).reshape(-1, 3))
        assert mesh.is_volume and mesh.euler_number == 2
        # A filled, tapered pillow sits between an empty envelope and a box.
        assert 0.38 < mesh.volume < 0.63
        assert np.ptp(points[:, 2]) > 0.93
        assert np.abs(points[points[:, 2] > 0.39, :2]).max() < 0.4


@pytest.mark.parametrize(
    "kind,size",
    [
        ("lumbar", (3.45, 1.29, 0.93)),
        ("sham", (3.23, 2.12, 1.06)),
        ("square", (1.64, 1.66, 0.76)),
    ],
)
def test_folds_do_not_split_normals_across_the_embroidered_face(kind, size):
    covers = [(_shell(kind, variant), size) for variant in range(9)]
    for mesh in smooth_meshes(covers):
        face = mesh[mesh[:, 2] > 0.22]
        assert len(np.unique(face[:, :3], axis=0)) == len(
            np.unique(face[:, :6], axis=0)
        )


def _fitted(preset, yaw, *, hero=True, detailed=True):
    room = Room("guest", (-20, -20, 20, 20))
    room.metadata.update(hero_props=hero, interior_fitout=detailed)
    dress(room, preset, 1.6, 17, -2.4, yaw)
    return room.elements


@pytest.mark.parametrize("yaw", [0, 90, -90, 37])
@pytest.mark.parametrize("preset", ["sofa", "bed"])
def test_fitted_covers_lean_on_their_support_without_hitting_hardwood(preset, yaw):
    items = _fitted(preset, yaw)
    pillows = ("Accent pillow", "Pillow", "Bolster")
    cells = Counter(item.print_cell for item in items if item.name in pillows)
    assert cells == ({44: 1, 45: 1} if preset == "sofa" else {37: 2, 38: 1})
    parts = [(v, _solid(v, r)) for v, r in zip(items, _rotations(items), strict=True)]
    for piece, solid in parts:
        if piece.name not in pillows:
            continue
        assert not piece.collide and piece.material_id == "print_atlas"
        touches = set()
        for other, support in parts:
            if piece is other:
                continue
            compression = (solid ^ support).volume() / solid.volume()
            assert compression < 0.04
            if compression > 1e-8:
                touches.add(other.name)
        assert not touches.intersection({"Rolled arm", "Headboard", "Bed frame"})
        if piece.name == "Pillow":
            assert {"Mattress", "Channel panel"} <= touches
        elif piece.name == "Bolster":
            assert {"Turnback", "Pillow"} <= touches
        else:
            assert {"Seat cushion", "Back bolster"} <= touches


def test_pillow_placements_are_stable_and_small_kits_keep_their_materials():
    first = _fitted("sofa", 0)
    assert first == _fitted("sofa", 0)
    left, right = (p for p in first if p.name == "Accent pillow")
    assert left.rotation != right.rotation
    standard = _fitted("sofa", 0, hero=False)
    assert {p.print_cell for p in standard if p.name == "Accent pillow"} == {24, 25}
    plain = _fitted("bed", 0, detailed=False)
    assert all(not p.triangles for p in plain if p.name in {"Pillow", "Bolster"})
