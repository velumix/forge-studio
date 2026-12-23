"""Geometric and circulation contracts for the furnished showcase buildings."""

from itertools import combinations

import pytest
from shapely import LineString, box

from forge.arch.interior import FURNITURE, furniture
from forge.compiler.csg import combine
from forge.geometry import part_bounds
from forge.ir import Room, Story
from tests.test_district import showcase


def _check_aisle(graph, y, path):
    """Check a 3.5-stud swept body against only the new furniture proxies."""
    route = LineString(path)
    pieces = [v for v in graph.volumes() if v.role == "furniture" and v.collide]
    low, high = part_bounds(pieces)
    for piece, lo, hi in zip(pieces, low, high, strict=True):
        if lo[1] < y + 6 and hi[1] > y:
            bounds = box(lo[0], lo[2], hi[0], hi[2])
            assert route.distance(bounds) >= 1.75, piece.name


@pytest.mark.parametrize("preset", FURNITURE)
def test_detailed_kits_respect_every_wall_reservation(preset):
    for wall in ("north", "south", "east", "west"):
        room = Room("test", (-17, -14, 17, 14))
        room.metadata.update(floor_y=7, interior_fitout=True)
        x0, z0, x1, z1 = furniture(room, preset, wall=wall)
        low, high = part_bounds(room.elements)
        assert (low.min(0) >= [x0 - 0.0001, 6.9999, z0 - 0.0001]).all()
        assert (high[:, (0, 2)].max(0) <= [x1 + 0.0001, z1 + 0.0001]).all()
        assert all(
            piece.role == "furniture" and piece.instance_key for piece in room.elements
        )
        assert any(piece.collide for piece in room.elements)
        assert combine(room.elements, union=False).watertight


def test_hotel_millwork_backs_onto_the_core_and_preserves_a_clear_suite():
    graph = showcase("grand_meridian_hotel")
    _check_aisle(graph, 1, [(0, 37), (0, -3), (-3.05, -3)])
    _check_aisle(
        graph, 1, [(-48, 6), (-22, 6), (-22, 17), (0, 17), (0, 5.75), (49, 5.75)]
    )
    suites = [r for r in graph.nodes() if isinstance(r, Room) and r.program == "suite"]
    assert len(suites) == 6
    for room in suites:
        x = (room.bounds[0] + room.bounds[2]) / 2
        _check_aisle(
            graph, room.metadata["floor_y"], [(0, -3), (0, 5), (x, 5), (x, -10)]
        )
        placements = room.metadata["furniture"]
        fittings = {item["preset"]: item["wall"] for item in placements}
        assert fittings.keys() >= {"bed", "sofa", "desk", "wardrobe"}
        assert fittings["bed"] == ("east" if room.id == "west" else "west")
        for first, second in combinations(placements, 2):
            a, b, c, d = first["bounds"]
            x, y, u, v = second["bounds"]
            assert c <= x or u <= a or d <= y or v <= b
        fabrics = [v for v in room.elements if v.material == "Fabric"]
        assert any(v.triangles for v in fabrics)
        assert any(v.name == "Wardrobe" and v.collide for v in room.elements)


def test_library_upper_landing_opens_directly_onto_reference():
    graph = showcase("civic_library")
    upper = next(s for s in graph.nodes() if isinstance(s, Story) and s.index == 1)
    opening = next(
        c
        for c in upper.metadata["connections"]
        if {c["from"], c["to"]} == {"grand_stair", "reference"}
    )
    assert opening["type"] == "open_casing"
    assert opening["width"] >= 16
    for side in (-1, 1):
        _check_aisle(
            graph,
            upper.y,
            [
                (side * x, z)
                for x, z in (
                    (6.6, -5.7),
                    (4.9, -4),
                    (4.9, 15),
                    (25.5, 15),
                    (25.5, 4),
                    (24.5, 2),
                    (24.5, -8),
                )
            ],
        )
    for room in upper.children:
        if isinstance(room, Room) and room.program == "reading_room":
            spines = [v for v in room.elements if v.name == "Book spine"]
            assert len(spines) > 100
            assert len({v.color for v in spines}) >= 5


def test_occupied_arcade_and_service_counters():
    graph = showcase("vice_downtown_block")
    for x in (-81, -28, 28, 81):
        _check_aisle(graph, 1, [(x, 20), (x, -8)])
    arcade = next(
        r for r in graph.nodes() if isinstance(r, Room) and r.program == "arcade"
    )
    assert sum(v.name == "Cabinet base" and v.collide for v in arcade.elements) == 5
    assert any(v.name == "Key cabinet" for v in graph.volumes())
    assert any(v.name == "Demitasse" for v in graph.volumes())
