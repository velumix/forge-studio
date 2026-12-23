"""Close-up upholstery, textile and drape checks in the local furniture frame."""

import numpy as np
import pytest
from trimesh import Trimesh

from forge.arch.furnishings import dress
from forge.compiler.csg import combine
from forge.geometry import part_bounds
from forge.ir import Room


def _kit(preset, program="lobby"):
    room = Room("sample", (-12, -12, 12, 12), program=program)
    room.metadata["interior_fitout"] = True
    dress(room, preset, 0, 0, 0, 0)
    return room.elements


def test_sofa_closes_back_and_supports_accent_pillows():
    pieces = _kit("sofa")
    (seat,) = (p for p in pieces if p.name == "Seat cushion")
    (back,) = (p for p in pieces if p.name == "Sofa back")
    pillows = [p for p in pieces if p.name == "Accent pillow"]
    assert {p.print_cell for p in pillows} == {24, 25}
    assert all(p.material_id == "print_atlas" for p in pillows)
    assert next(p for p in pieces if p.name == "Rug field").print_cell == 23
    low, high = part_bounds([seat, back, *pillows])
    assert low[1, 0] <= low[0, 0] < 0 < high[0, 0] <= high[1, 0]
    assert low[1, 1] <= low[0, 1] + 1e-6 and high[1, 1] > 3
    assert np.all(low[2:, 1] <= high[0, 1])
    # Yawed corners of the reservation can fall on the arm. The actual
    # filled profile must sit inside the seating surface.
    for cushion in pillows:
        points = combine([cushion], union=False).vertices
        assert points[:, 0].min() >= low[0, 0]
        assert points[:, 0].max() <= high[0, 0]
    assert len(combine(pieces, union=False).faces) <= 936


@pytest.mark.parametrize("name", ("Duvet", "Turnback", "Throw"))
def test_bed_linen_has_closed_fold_and_sits_on_the_mattress(name):
    pieces = _kit("bed", "suite")
    (layer,) = (p for p in pieces if p.name == name)
    assert not layer.collide and layer.material == "Fabric"
    if name == "Throw":
        assert layer.print_cell == 26 and layer.material_id == "print_atlas"
    assert not any(p.name == "Runner braid" for p in pieces)
    mesh = combine([layer], union=False)
    assert mesh.watertight
    assert Trimesh(mesh.vertices, mesh.faces, process=False).is_volume
    if name != "Turnback":
        x, y, _ = mesh.vertices.T
        assert y[np.abs(x) < 1].max() > 2.1
        for side in (-1, 1):
            # Both hems should overhang the frame and fall below the mattress.
            assert y[x * side > 3.43].min() < 1.4
    assert len(combine(pieces, union=False).faces) <= 2_000
