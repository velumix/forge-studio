from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from forge import core, preview_cache
from forge.geometry import bounds, wedge
from forge.headless import render_views
from forge.ir import LegacySceneAdapter, SceneGraph


@pytest.mark.parametrize("name", ["azura", "apartment", "city", "drive", "park"])
def test_legacy_roundtrip(name):
    scene = core.discover()[name].generate({})
    graph = LegacySceneAdapter.from_legacy_scene(scene)
    assert graph.floor_elevations == scene.floor_elevations
    assert graph.to_preview_parts() == scene.parts


@pytest.mark.parametrize("corner,faces", [(False, 8), (True, 6)])
def test_mesh_winding_and_bounds(corner, faces):
    mesh = wedge(corner)
    assert len(mesh) == faces * 3
    center = mesh[:, :3].mean(axis=0)
    assert ((mesh[:, :3] - center) * mesh[:, 3:6]).sum(axis=1).min() > 0
    scene = core.Scene()
    scene.box(
        "Ramp",
        1,
        3,
        1,
        6,
        6,
        6,
        "FFDDEE",
        shape="CornerWedge" if corner else "Wedge",
        rotation=(45, 0, 0),
    )
    lo, hi = bounds(scene.parts)
    assert lo[1] == pytest.approx(3 - 3 * np.sqrt(2))
    assert hi[1] == pytest.approx(3)
    assert "Wedge" in core.luau(scene, "Ramp")


def test_holes_propagate_through_visual_and_collision_and_cached_preview():
    g = SceneGraph()
    v = g.extrude(
        "Floor",
        [(-8, -8), (8, -8), (8, 4), (4, 8), (-8, 8)],
        0,
        1,
        "ABA272",
        collide=True,
    )
    v.cut("StairwellCutout", (1, 0, 0), (6, 2, 6))
    g.sweep(
        "Molding",
        [(0, 0), (0.2, 0), (0.2, 0.4), (0, 0.4)],
        [(1, 4, 1), (4, 4, 1), (4, 4, 6)],
        "FFEEDD",
    )
    g.light("Art light", (1, 3, 4), range=65, kind="SpotLight")
    assert g.lights[0].range == 32
    scene = g.to_scene()
    assert scene.parts[0].triangles and scene.parts[1].shape == "Mesh"
    assert scene.collisions
    for c in scene.collisions:
        assert (
            abs(c.position[0] - 1) >= 3 + c.size[0] / 2
            or abs(c.position[2]) >= 3 + c.size[2] / 2
        )
    cached = preview_cache.decode(preview_cache.encode(scene, "custom"))
    assert cached.scene == scene
    assert cached.view["light_count"] == 1
    photo = Image.open(
        BytesIO(render_views(g, views="hero", width=384, height=288).png)
    )
    assert np.std(np.asarray(photo.convert("RGB"))) > 10


def test_repeated_opening_on_rotated_wall():
    g = SceneGraph()
    wall = g.box(
        "West", 4, 6, 0, 30, 12, 1, "987654", rotation=(0, 90, 0), collide=True
    )
    wall.cut("DoorOpening", (-5, -1, 0), (6, 10, 2))
    wall.cut("WindowOpening", (6, 1, 0), (5, 6, 2))
    hulls = g.collisions
    assert sum(np.prod(h.size) for h in hulls) == pytest.approx(270)
    assert all(
        c.can_collide and c.can_query and not c.can_touch and not c.cast_shadow
        for c in hulls
    )
    assert all(not s.can_collide for s in g.volumes())
