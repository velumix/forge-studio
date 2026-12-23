"""Cases keep their returns supported and their print anchored to each spine."""

import numpy as np
import pytest

from forge.arch.furnishings import dress
from forge.compiler.csg import combine
from forge.geometry import part_bounds
from forge.ir import Room


def _case(x=0, *, detailed=True):
    room = Room("reference", (-12, -12, 12, 12))
    room.metadata["interior_fitout"] = detailed
    dress(room, "bookcase", x, 0, 0, 0)
    return room.elements


@pytest.mark.parametrize("origin", [-6, -3, 0, 2, 5])
def test_bindings_stay_in_the_case_and_rest_on_shelves_or_other_books(origin):
    parts = _case(origin)
    books = [v for v in parts if v.name == "Book spine"]
    shelves = [v for v in parts if v.name == "Shelf"]
    assert sum(abs(v.rotation[2]) == 90 for v in books) == 3
    assert sum(0 < abs(v.rotation[2]) < 90 for v in books) == 1
    low, high = part_bounds(books)
    assert (low.min(axis=0) >= [origin - 2.28, 0.31999, -0.52]).all()
    assert (high.max(axis=0) <= [origin + 2.28, 6.4, 0.70]).all()
    bottoms, tops = part_bounds(shelves)
    rows = tops[:, 1].searchsorted(low[:, 1] + 1e-5) - 1
    for i in range(4):
        indices = np.where(rows == i)[0]
        assert len({books[n].print_cell for n in indices}) == len(indices)
        assert high[indices, 1].max() <= bottoms[i + 1, 1]
    # The projected boxes of upright, stacked and angled books may touch,
    # but must not intersect. A tilted book also touches a neighbour.
    overlap = np.minimum(high[:, None], high) - np.maximum(low[:, None], low)
    assert (overlap.min(axis=-1) > 1e-5).sum() == len(books)
    for i, book in enumerate(books):
        other = overlap[i]
        if abs(book.rotation[2]) == 90 and low[i, 1] > tops[rows[i], 1] + 1e-5:
            assert np.any((abs(low[i, 1] - high[:, 1]) < 1e-5) & (other[:, 0] > 0.75))
        else:
            assert low[i, 1] == pytest.approx(tops[rows[i], 1])
        if 0 < abs(book.rotation[2]) < 90:
            assert np.any((abs(other[:, 0]) < 1e-5) & (other[:, 1] > 0.6))


def test_printed_spines_are_closed_lightweight_and_position_seeded():
    full = _case()
    assert full == _case()
    assert not any(v.name == "Foil label" for v in full)
    books = [v for v in full if v.name == "Book spine"]
    mesh = combine(books, union=False)
    assert mesh.watertight and len(mesh.faces) <= 16 * len(books)
    assert all(v.material_id == "print_atlas" and not v.collide for v in books)
    assert all(v.print_cell in range(16) for v in books)
    assert all(v.preview().print_cell == v.print_cell for v in books)
    plain = _case(detailed=False)
    assert not any(v.print_cell is not None or v.triangles for v in plain)
    assert [v for v in full if v.collide] == [v for v in plain if v.collide]
