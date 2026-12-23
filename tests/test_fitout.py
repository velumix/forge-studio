"""Architectural finishes follow the solved plan and preserve collision voids."""

from pathlib import Path

import numpy as np
import pytest

from forge import blueprint
from forge.blueprint.compiler import compile_blueprint
from forge.compiler.collision import build_collisions
from forge.geometry import part_bounds
from forge.ir import Room, SolidVolume, Story


def _project(interior, upper=None):
    stories = [{"height": 15, "interior": interior}]
    if upper:
        stories.append(upper)
    wing = {"id": "main", "footprint": {"width": 48, "depth": 40}, "stories": stories}
    return {"name": "Gallery", "buildings": [{"id": "wing", "wings": [wing]}]}


def _finishes(graph):
    return [
        v
        for n in graph.nodes()
        if n.id == "Interior fitout"
        for v in n.elements
        if isinstance(v, SolidVolume)
    ]


@pytest.mark.parametrize("axis", ["x", "z"])
def test_opt_in_finishes_keep_the_whole_off_center_doorway_clear(axis):
    project = _project(
        {
            "layout": {"split": axis, "zones": ["gallery", "reading"]},
            "connections": [
                {
                    "from": "gallery",
                    "to": "reading",
                    "type": "double_door",
                    "width": 8,
                    "offset": 3,
                }
            ],
            "ceiling_lights": "auto_grid",
        }
    )
    before = compile_blueprint(project)
    assert not _finishes(before)
    project["realism"] = {"interior_fitout": True}
    graph = compile_blueprint(project)
    finishes = _finishes(graph)
    assert {"Portal cap", "Walnut dado", "Ceiling plaster", "Cove diffuser"} <= {
        v.name for v in finishes
    }
    assert all(
        not v.collide and not v.cast_shadow and v.merge_group == "Interior"
        for v in finishes
    )
    assert build_collisions(graph) == build_collisions(before)
    level = next(s for s in graph.nodes() if isinstance(s, Story))
    (opening,) = level.metadata["connections"]
    center = np.array(opening["center"])
    half = np.array([3.5, opening["height"] / 2, opening["width"] / 2])
    if axis == "z":
        half = half[::-1]
    low, high = part_bounds(finishes)
    assert not np.any(np.all((low < center + half) & (high > center - half), axis=1))
    lamps = [v for v in graph.lights if v.name == "Opal pendant"]
    assert lamps and all(not lamp.shadows and lamp.range <= 23 for lamp in lamps)


def test_fitted_interiors_respect_authored_wall_finish_and_unlit_rooms():
    project = _project({"layout": {"split": "x", "zones": ["east", "west"]}})
    graph = compile_blueprint(
        project
        | {
            "realism": {"interior_fitout": True},
            "materials": {"interior_wall": "travertine"},
            "palette": {"interior_wall": "AC9070"},
        }
    )
    assert any(
        v.name == "Partition" and v.color == "AC9070" and v.material_id == "travertine"
        for v in graph.volumes()
    )
    assert not any(lamp.name == "Opal pendant" for lamp in graph.lights)


def test_no_hung_ceiling_or_inlay_over_an_atrium():
    interior = {
        "layout": {"id": "promenade", "program": "lobby"},
        "vertical_cores": [
            {"type": "atrium_void", "width": 10, "depth": 12},
            {"type": "elevator_shaft", "center": [-15, -9]},
        ],
    }
    project = _project(
        interior, {"height": 14, "interior": {"layout": interior["layout"]}}
    )
    graph = compile_blueprint(project | {"realism": {"interior_fitout": True}})
    low, high = [s for s in graph.nodes() if isinstance(s, Story)]
    assert high.slab.cutouts
    assert not _finishes(low)
    assert any(v.name == "Ceiling plaster" for v in _finishes(high))
    assert not any(v.name == "Medallion rim" for v in _finishes(high))


@pytest.mark.parametrize(
    "example", ["grand_meridian_hotel", "civic_library", "vice_downtown_block"]
)
def test_showcase_materials_and_pendant_clearance(example):
    path = Path(__file__).parents[1] / "examples" / f"{example}.forge.json"
    graph = compile_blueprint(blueprint.read_file(path))
    finishes = _finishes(graph)
    assert {"brushed_brass", "smooth_plaster", "walnut_veneer"} <= {
        v.material_id for v in finishes
    }
    assert sum(v.name == "Medallion rim" for v in finishes) == 1
    for room in (n for n in graph.nodes() if isinstance(n, Room)):
        pieces = _finishes(room)
        if room.program == "stairwell":
            assert not pieces
            continue
        shades = [v for v in pieces if v.name == "Finial"]
        assert shades
        low, _ = part_bounds(shades)
        assert min(low[:, 1]) >= room.metadata["floor_y"] + 9
