"""Spatial and batching contracts for the shipped district and civic landmarks."""

from collections import Counter
from pathlib import Path

import pytest

from forge import blueprint, core
from forge.arch import Building
from forge.blueprint.compiler import compile_blueprint
from forge.compiler.chunker import build_chunks
from forge.ir import Room


def showcase(name):
    file = Path(__file__).parents[1] / "examples" / f"{name}.forge.json"
    graph = compile_blueprint(blueprint.read_file(file))
    assert len(graph.to_preview_parts()) < core.MAX_PARTS
    return graph


def test_shared_avenue_and_occupied_shopfronts():
    graph = showcase("vice_downtown_block")
    buildings = [n for n in graph.site.children if isinstance(n, Building)]
    assert 4 <= len(buildings) <= 6
    assert len({b.style for b in buildings}) == len(buildings)
    elements = Counter(v.name for v in graph.volumes())
    assert elements["Terrain pad"] == 1
    assert elements["Intersection"] == 1
    assert elements["Sidewalk"] == elements["Road"] == 2
    assert elements["Road detail"] == 8
    assert elements["Sign cabinet"] >= len(buildings)
    fronts = []
    for b in buildings:
        wing = b.wings["main"]
        fronts.append(wing.base.bounds[3])
        ground, *upper = wing.stories
        assert any(
            isinstance(r, Room) and r.metadata["furniture"] for r in ground.children
        )
        assert any(
            o["side"] == "south" and o["kind"] == "DoorOpening"
            for o in ground.metadata["openings"]
        )
        assert all(not s.enterable for s in upper)
        assert all(
            v.transparency == 0
            for s in upper
            for v in s.elements
            if getattr(v, "name", "") == "Recessed glazing"
        )
    assert len(set(fronts)) == 1
    chunks = list(build_chunks(graph))
    assert len(chunks) < 120
    assert sum(max(1, len(c.instances)) for c in chunks) < 120
    assert sum(c.layer == "Glass" for c in chunks) <= 4
    assert all(len(c.faces) <= 18000 for c in chunks)


def test_asymmetric_wings_have_shared_openings_and_furnished_suites():
    graph = showcase("grand_meridian_hotel")
    for name in ("Arch molding", "Vault rib"):
        beads = [v for v in graph.volumes() if v.name == name]
        assert beads and all(v.shape == "SweptProfile" for v in beads)
    profiles = {v.name for v in graph.volumes() if v.shape == "BeveledBox"}
    assert {
        "Countertop",
        "Door casing",
        "Stepped crown",
        "Projecting sill",
        "Cornice",
    } <= profiles
    hotel = next(n for n in graph.nodes() if isinstance(n, Building))
    tower = hotel.wings["tower"]
    assert all(s.enterable for s in tower.stories)
    for side, opposite, wing_name in (
        ("east", "west", "ballroom"),
        ("west", "east", "palm_court"),
    ):
        annex = hotel.wings[wing_name]

        def passage(wing, edge):
            return next(
                o
                for o in wing.stories[0].metadata["openings"]
                if o["side"] == edge and o["kind"] == "ArchOpening" and o["sill"] == 0
            )

        a, b = passage(tower, side), passage(annex, opposite)
        assert a["position"][1:] == pytest.approx(b["position"][1:])
        assert a["width"] == b["width"] >= 6
    assert all(s.metadata["stairs"] for s in tower.stories[:-1])
    for story in tower.stories[1:]:
        suites = [
            r for r in story.children if isinstance(r, Room) and r.program == "suite"
        ]
        assert len(suites) == 2
        assert all(
            any(f["preset"] == "bed" for f in r.metadata["furniture"]) for r in suites
        )


def test_civic_colonnade_and_occupied_reading_rooms():
    graph = showcase("civic_library")
    elements = Counter(v.name for v in graph.volumes())
    assert elements["Column"] == 6 and elements["Tympanum"] == 2
    assert elements["Dome rib"] and elements["Open folio"]
    assert (
        elements["Fanlight arch"]
        and elements["Fanlight muntin"] == 5 * elements["Fanlight arch"]
    )
    assert elements["Dome drum"] == 1
    for v in graph.volumes():
        if v.name in ("Column", "Dome drum", "Echinus"):
            assert v.shape == "Revolved"
        if v.name == "Column":
            assert v.material_id == "travertine"
    rooms = [
        r for r in graph.nodes() if isinstance(r, Room) and r.program == "reading_room"
    ]
    assert len(rooms) == 4
    for room in rooms:
        assert {f["preset"] for f in room.metadata["furniture"]} >= {"bookcase", "desk"}
