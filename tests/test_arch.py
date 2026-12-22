from io import BytesIO

import numpy as np
from PIL import Image

from forge import core
from forge.arch import Building, FloorPlan, Footprint
from forge.headless import render_views
from forge.ir import Room, SceneGraph, Story


def test_attached_wings_and_stacked_setback():
    b = Building(SceneGraph(), "hotel")
    a = b.add_wing("base", Footprint.rect(50, 40), origin=(3, 4))
    a.add_stories(2, height=14, setback=2)
    wing = b.add_wing("west", Footprint.rect(20, 10), attach=("base", "west", "front"))
    assert wing.bounds[2:] == (a.base.bounds[0], a.base.bounds[3])
    tower = b.add_wing(
        "tower", Footprint.rect(16, 16), attach=("base", "top", "center")
    )
    assert tower.add_story().y == 29


def test_partition_topology_and_threshold():
    wing = Building(SceneGraph(), "b").add_wing("main", Footprint.rect(60, 38))
    plan = FloorPlan(
        wing.add_story(),
        {
            "split": "x",
            "zones": ["living", {"split": "z", "zones": ["study", "bedroom"]}],
        },
    )
    assert len(plan.shared) == 3
    plan.connect("living", "study", width=5.5)
    assert (
        sum(len(v.cutouts) for v in plan.story.elements if hasattr(v, "cutouts")) == 1
    )
    assert (
        sum(
            (x1 - x0) * (z1 - z0)
            for x0, z0, x1, z1 in (r.bounds for r in plan.rooms.values())
        )
        == 58 * 36
    )


def test_showcase_stacks_and_overlay():
    plugin = core.discover()["meridian_corner"]
    scene = plugin.generate({})
    graph = scene.graph
    stories = [s for s in graph.nodes() if isinstance(s, Story)]
    assert len(stories) == 4
    assert len(scene.parts) < core.MAX_PARTS
    assert sum(c.shape == "Wedge" for c in scene.collisions) >= 6
    for i, s in enumerate(stories):
        assert len([c for c in s.children if isinstance(c, Room)]) == 7
        assert len(s.metadata["connections"]) >= 6
        if i:
            assert s.slab.cutouts[0].kind == "StairwellCutout"
        if i < 3:
            flight = s.metadata["stairs"][0]
            assert (
                flight["rise"] <= 1.2
                and flight["run"] >= 1.1
                and flight["width"] >= 5.5
            )
            assert flight["headroom"] >= 6

    def render(hulls):
        data = render_views(
            scene,
            "meridian_corner",
            "top",
            cut_y=23,
            show_collisions=hulls,
            width=512,
            height=384,
        )
        return np.array(Image.open(BytesIO(data.png)).convert("RGB"), dtype=float)

    assert np.mean(np.abs(render(True) - render(False))) > 5
