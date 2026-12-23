"""Keep the physical lobby finishes and the shared print coordinates in step."""

import numpy as np
import pytest

from forge.arch.fitout import _gallery, _panel_builder
from forge.compiler.chunker import build_chunks
from forge.geometry import rotations
from forge.ir import Room, SceneGraph
from forge.textures import print_atlas
from tests.test_district import showcase


@pytest.mark.parametrize("side", range(4))
def test_waterfront_print_is_upright_and_faces_into_the_room(side):
    graph = SceneGraph()
    bounds = (-12, -12, 12, 12)
    room = graph.site.add(Room("Gallery", bounds, "lobby"))
    room.metadata["furniture"] = []
    panel = _panel_builder(room, bounds, 0, side)
    assert _gallery(room, panel, side, bounds, 0, 18, 14, True)
    (art,) = (v for v in graph.volumes() if v.name == "Waterfront print")
    assert art.print_cell == print_atlas.WATERFRONT and not art.collide
    rotation = rotations([art.rotation])[0]
    normal = rotation[:, 2]
    assert np.dot(normal, art.position) < -11
    (printed,) = (c for c in build_chunks(graph) if c.material == "print_atlas")
    local = (printed.vertices[printed.faces] - art.position) @ rotation
    front = np.all(local[:, :, 2] > 0, axis=1)
    assert front.sum() == 2
    rect = print_atlas.rectangles()[art.print_cell]
    uv = (printed.corner_uv[front] - rect[:2]) / rect[2:]
    expected = local[front, :, :2] / (art.size[0], -art.size[1]) + 0.5
    np.testing.assert_allclose(uv, expected, atol=1e-5)


def test_marquees_keep_the_screen_headings_when_the_atlas_is_repacked():
    rects = print_atlas.rectangles()
    assert len(rects) == print_atlas.WATERFRONT + 1
    for i, title in enumerate(print_atlas.GAMES):
        header = rects[31 + i]
        screen = rects[18 + i]
        np.testing.assert_array_equal(header[:3], screen[:3])
        assert header[3] == pytest.approx(screen[3] / 5), title
    x, y, w, h = rects[print_atlas.WATERFRONT]
    region = (
        round(512 * x),
        round(512 * y),
        round(512 * (x + w)),
        round(512 * (y + h)),
    )
    maps = print_atlas.bake()
    assert not maps.emissive.crop(region).getbbox()
    assert np.std(maps.color.crop(region)) > 38


def test_circulation_sign_keeps_readable_orientation_in_export():
    (sign,) = (
        v for v in showcase("civic_library").volumes() if v.name == "Circulation sign"
    )
    graph = SceneGraph()
    graph.site.add(sign)
    (chunk,) = build_chunks(graph)
    local = (chunk.vertices[chunk.faces] - sign.position) @ rotations([sign.rotation])[
        0
    ]
    front = np.all(local[:, :, 2] > 0, axis=1)
    assert front.sum() == 2
    box = print_atlas.rectangles()[print_atlas.CIRCULATION]
    uv = (chunk.corner_uv[front] - box[:2]) / box[2:]
    # Clockwise storage puts the sign's top edge on the right of the atlas.
    expected = local[front, :, 1::-1] / (sign.size[1], sign.size[0]) + 0.5
    np.testing.assert_allclose(uv, expected, atol=1e-5)


@pytest.mark.parametrize(
    "slug", ("grand_meridian_hotel", "civic_library", "vice_downtown_block")
)
def test_stone_inlay_sits_flush_below_the_walking_surface_tolerance(slug):
    volumes = list(showcase(slug).volumes())
    (field,) = (v for v in volumes if v.name == "Verde field")
    rays = [v for v in volumes if v.name == "Compass ray"]
    assert len(rays) == 32
    assert len({v.color for v in rays}) == 2
    floor = field.position[1] - field.size[1] / 2
    for v in rays:
        assert v.material_id == "Marble" and not v.collide
        assert v.position[1] - v.size[1] / 2 == pytest.approx(floor + field.size[1])
        assert v.position[1] + v.size[1] / 2 < floor + 0.05
