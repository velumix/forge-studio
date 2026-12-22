"""Blueprint input must drive the SDK, collision records and preview together."""

from copy import deepcopy
from pathlib import Path

import pytest

from forge.arch import Building
from forge.blueprint import read_file
from forge.blueprint.compiler import compile_blueprint
from forge.blueprint.schema import Blueprint
from forge.blueprint.styles import STYLES
from forge.ir import InteractiveInstance, SceneGraph, SolidVolume


def _project(**changes):
    wing = {
        "id": "hotel",
        "footprint": {"shape": "rect", "width": 56, "depth": 42},
        "stories": [{"id": "lobby", "height": 15}, {"id": "guest", "height": 12}],
    }
    return {"name": "Aster", "buildings": [{"id": "main", "wings": [wing]}]} | changes


def _wing(graph):
    return next(n for n in graph.site.children if isinstance(n, Building)).wings[
        "hotel"
    ]


@pytest.mark.parametrize("style", STYLES)
def test_styles_apply_to_the_model_without_mutating_the_input(style):
    data = _project(style=style)
    original = deepcopy(data)
    graph = compile_blueprint(data)
    assert isinstance(graph, SceneGraph)
    assert data == original and graph.metadata["style"] == style
    assert (
        graph.to_preview_parts()
        == compile_blueprint(Blueprint.model_validate(data)).to_preview_parts()
    )
    wing = _wing(graph)
    assert any(
        part.color == STYLES[style]["palette"]["primary"] for part in graph.volumes()
    )
    assert any(o["kind"] == "DoorOpening" for o in wing.stories[0].metadata["openings"])
    assert wing.stories[1].slab.cutouts
    assert graph.floor_elevations == (1, 16)


def test_connected_hotel_with_stacked_rooms_and_sign():
    data = _project(
        palette={"primary": "#FEFEDE", "interior_floor": "#996633"},
        materials={"primary": "fluted_stucco", "interior_floor": "hardwood_oak"},
        realism={"mood": "neon_rain_night", "back_alley_detail": True},
        site={
            "width": 140,
            "depth": 110,
            "roads": ["south", {"side": "east", "lamps": False}],
        },
        signage=[{"building": "main", "wing": "hotel", "text": "ASTER", "width": 16}],
    )
    wings = data["buildings"][0]["wings"]
    wings[0]["stories"][1]["repeat"] = 2
    wings.append(
        {
            "id": "annex",
            "footprint": {"width": 24, "depth": 30},
            "attach": {"to": "hotel", "edge": "east", "align": "front", "overlap": 0},
            "stories": [{"height": 15}],
        }
    )
    g = compile_blueprint(data)
    main = g.site.children[0]
    hotel = main.wings["hotel"]
    annex = main.wings["annex"]
    assert hotel.bounds[2:] == (annex.bounds[0], annex.bounds[3])
    for floor, edge in ((hotel.stories[0], "east"), (annex.stories[0], "west")):
        assert any(
            o["side"] == edge and o["kind"] in ("ArchOpening", "DoorOpening")
            for o in floor.metadata["openings"]
        )
    assert g.metadata["mood"] == "neon_rain_night"
    assert len(hotel.stories) == 3
    assert len({s.id for s in hotel.stories}) == 3
    assert any(
        v.color == "FEFEDE" and v.material_id == "fluted_stucco" for v in g.volumes()
    )
    assert any(
        v.color == "996633" and v.material_id == "hardwood_oak" for v in g.volumes()
    )
    assert any(
        isinstance(i, InteractiveInstance) and i.properties.get("text") == "ASTER"
        for i in g.walk()
    )
    assert any(p.name == "Service alley" for p in g.volumes())
    assert len(g.to_scene().parts) < 10000


def test_explicit_floor_plan_and_vertical_core():
    data = _project()
    story = data["buildings"][0]["wings"][0]["stories"][0]
    story["interior"] = {
        "layout": {
            "split": "x",
            "ratios": [0.3, 0.7],
            "zones": [
                {"id": "core", "program": "stairwell"},
                {
                    "id": "reception",
                    "program": "lobby",
                    "furniture": [{"preset": "desk", "wall": "east"}],
                },
            ],
        },
        "connections": [
            {"from": "core", "to": "reception", "type": "double_door", "width": 8}
        ],
        "vertical_cores": [
            {"type": "u_turn_stair", "room": "core", "connects_stories": [0, 1]}
        ],
        "ceiling_lights": "auto_grid",
    }
    graph = compile_blueprint(data)
    low, high = _wing(graph).stories
    assert low.metadata["connections"][0]["width"] == 8
    assert low.metadata["stairs"][0]["bounds"][2] < 0
    assert high.slab.cutouts and graph.lights
    assert any(v.role == "furniture" for v in graph.volumes())
    story["interior"]["vertical_cores"][0]["type"] = "elevator_shaft"
    graph = compile_blueprint(data)
    assert all(s.metadata["elevators"] for s in _wing(graph).stories)


def test_parcel_and_non_enterable_story_setbacks():
    data = _project(
        site={"parcels": [{"id": "east", "x": 20, "z": 0, "width": 72, "depth": 60}]}
    )
    building = data["buildings"][0]
    building["parcel"] = "east"
    building["wings"][0]["stories"][1].update(
        enterable=False, setback={"north": 2, "west": 3}
    )
    low, high = _wing(compile_blueprint(data)).stories
    assert low.footprint.center[0] == 20
    assert high.footprint.width == 53 and high.footprint.depth == 40
    assert not high.children and not high.slab.cutouts


def test_coral_court_dressing_respects_annex_and_front_doors():
    path = Path(__file__).parents[1] / "examples" / "coral_court.forge.json"
    graph = compile_blueprint(read_file(path))
    main = next(n for n in graph.site.children if isinstance(n, Building))
    annex = main.wings["east"]
    assert any(p.name == "Palm well" for p in graph.site.elements)
    doors = [
        opening
        for wing in main.wings.values()
        for opening in wing.stories[0].metadata["openings"]
        if opening["side"] == "south" and opening["kind"] == "DoorOpening"
    ]
    assert doors
    for part in graph.site.elements:
        if not isinstance(part, SolidVolume):
            continue
        x, y, z = part.position
        if y <= 1.2:
            continue
        assert not annex.base.contains(x, z), part.name
        for door in doors:
            px, _, pz = door["position"]
            # Keep the avatar path clear under the overhead sign.
            if pz < z < 43 and y - part.size[1] / 2 < 8:
                assert abs(x - px) >= 2.25, part.name
