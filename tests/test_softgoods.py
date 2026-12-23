"""Padded geometry preserves the kit's local frame and collision contract."""

import numpy as np
import pytest

from forge.arch.furnishings import _soft
from forge.arch.site import _Kit
from forge.compiler.csg import combine
from forge.geometry import rotations
from forge.ir import Room


@pytest.mark.parametrize(
    "name,size,rake",
    [
        ("Seat cushion", (2.88, 0.62, 2.44), 0),
        ("Back bolster", (2.88, 2.16, 0.64), 0.16),
        ("Rolled arm", (3.28, 1.2, 0.56), 0),
        ("Accent pillow", (1.26, 1.20, 0.64), 0),
        ("Pillow", (2.99, 0.66, 1.59), 0),
        ("Bolster", (2.63, 0.42, 0.90), 0),
        ("Duvet", (6.84, 0.46, 5.86), 0),
        ("Turnback", (6.78, 0.22, 1.06), 0),
    ],
)
def test_padding_has_closed_rounded_ends_and_local_crown(name, size, rake):
    room = Room("sample", (-10, -10, 10, 10))
    room.metadata["interior_fitout"] = True
    kit = _Kit(room, 4, 1, 3, 37, role="furniture")
    _soft(kit, name, 1, 2, 3, *size, "F4E4C9", rake=rake)
    (piece,) = room.elements
    assert piece.instance_key == name and not piece.collide
    assert piece.size == size and piece.rotation == (0, 37, 0)
    vertices = np.asarray(piece.triangles)
    assert 48 <= len(vertices) // 3 <= 96
    assert np.max(abs(vertices)) <= 0.500001
    assert all(len(np.unique(axis)) >= 5 for axis in vertices.T)
    a, b, c = vertices.reshape(-1, 3, 3).transpose(1, 0, 2)
    assert np.all(np.einsum("ij,ij->i", a, np.cross(b - a, c - a)) > 0)
    mesh = combine([piece], union=False)
    assert mesh.watertight
    local = (mesh.vertices - piece.position) @ rotations([piece.rotation])[0] / size
    np.testing.assert_allclose(
        np.sort(local, axis=0), np.sort(np.unique(vertices, axis=0), axis=0), atol=1e-6
    )


def test_padding_preserves_plain_kit_without_detailed_fitout():
    room = Room("sample", (-10, -10, 10, 10))
    _soft(
        _Kit(room, 0, 0, 0, role="furniture"), "Pillow", 1, 2, 3, 3, 0.6, 1.6, "F4E4C9"
    )
    (piece,) = room.elements
    assert not piece.triangles and piece.shape == "Block"
