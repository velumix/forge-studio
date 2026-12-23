"""Drapery belongs to complete exterior window banks in eligible suites."""

from types import SimpleNamespace

import numpy as np
import pytest
from trimesh import Trimesh

from forge.arch.curtains import suite_curtains
from forge.compiler.csg import combine
from forge.geometry import part_bounds
from forge.ir import Node, Room, SolidVolume
from tests.test_district import showcase


def test_suite_tracks_clear_furniture_and_meet_pleated_headers():
    graph = showcase("grand_meridian_hotel")
    suites = [r for r in graph.nodes() if isinstance(r, Room) and r.program == "suite"]
    assert len(suites) == 6
    for room in suites:
        parts = [p for p in room.walk() if isinstance(p, SolidVolume)]
        drapes = [p for p in parts if p.name == "Gathered curtain"]
        tracks = [p for p in parts if p.name == "Curtain track"]
        assert (len(drapes), len(tracks)) == (4, 2)
        assert len(combine(drapes + tracks, union=False).faces) <= 250
        for p in drapes:
            assert p.material_id == "Fabric" and not p.collide
            mesh = combine([p], union=False)
            assert (
                mesh.watertight
                and Trimesh(mesh.vertices, mesh.faces, process=False).is_volume
            )
            lo, hi = mesh.vertices.min(0), mesh.vertices.max(0)
            assert lo[1] == pytest.approx(room.metadata["floor_y"] + 0.07)
            assert hi[1] == pytest.approx(tracks[0].position[1] - tracks[0].size[1] / 2)
            others = [q for q in parts if q is not p]
            a, b = part_bounds(others)
            overlap = np.all(np.minimum(hi, b) - np.maximum(lo, a) > 1e-5, axis=1)
            assert [q.name for q, hit in zip(others, overlap, strict=True) if hit] == []


@pytest.mark.parametrize("side", ["north", "south", "east", "west"])
def test_only_dress_banks_with_clear_returns(side):
    bounds = (-10, -10, 10, 10)
    room = Room("test", bounds, program="suite")
    window = {
        "side": side,
        "position": (0, 6, 0),
        "width": 9,
        "sill": 2,
        "height": 7,
        "kind": "WindowOpening",
    }
    story = SimpleNamespace(y=0, metadata={"openings": [window]})
    plan = SimpleNamespace(bounds=bounds, story=story, connections=[])

    def dress():
        node = Node("trim")
        suite_curtains(node, room, plan, bounds, 12)
        return node.elements

    track, first, last = dress()
    assert track.name == "Curtain track"
    assert first.name == last.name == "Gathered curtain"
    x, _, z = first.position
    room.metadata["furniture"] = [{"bounds": (x - 1, z - 1, x + 1, z + 1)}]
    assert not dress()
    room.metadata["furniture"] = []
    plan.connections.append({"center": (x, 4, z), "width": 4.5})
    assert not dress()
    plan.connections.clear()
    story.metadata["openings"].append(window | {"kind": "DoorOpening", "sill": 0})
    assert not dress()
