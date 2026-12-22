"""Exercise the actual GLSL pipeline with an offscreen context and PNG readback."""

from io import BytesIO
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageChops

from forge import core, headless
from forge.moods import MOODS
from forge.view import prepare


@pytest.fixture(scope="module")
def hotel():
    return core.discover()["azura"].generate({})


def decode(result, size):
    assert 1000 < len(result.png) < 280_000
    with Image.open(BytesIO(result.png)) as image:
        assert image.format == "PNG"
        assert image.size == size == (result.width, result.height)
        rgb = image.convert("RGB")
        assert np.std(np.asarray(rgb)) > 10
        return rgb


def test_exterior_sheet(hotel):
    result = headless.render_views(hotel, "azura")
    assert result.views == ["hero", "street", "front", "back", "left", "right"]
    assert result.moods == ["vice_city_golden"] + ["los_santos_day"] * 5
    image = decode(result, (1260, 840))
    tiles = []
    for y in (0, 420):
        for x in (0, 420, 840):
            header = image.crop((x + 8, y, x + 312, y + 26)).convert("L")
            assert header.getextrema()[1] > 150
            tile = image.crop((x, y + 28, x + 420, y + 420))
            assert np.std(np.asarray(tile)) > 10
            tiles.append(tile.tobytes())
    assert len(set(tiles)) == 6


def test_interior_sheet(hotel):
    result = headless.render_views(hotel, "azura", "interior_sheet")
    assert result.views == [f"level_{i}" for i in range(1, 5)]
    assert result.cuts == [7.6, 21.1, 31.45, 41.8]
    image = decode(result, (960, 640))
    assert (
        len(
            {
                image.crop((x, y + 28, x + 480, y + 320)).tobytes()
                for x in (0, 480)
                for y in (0, 320)
            }
        )
        == 4
    )


def test_cutaway_removes_geometry_in_fixed_camera(hotel):
    def render(y):
        result = headless.render_views(
            hotel, "azura", "front", cut_y=y, width=420, height=360
        )
        return decode(result, (420, 360))

    full = render(0)
    assert ImageChops.difference(full, render(-1)).getbbox() is None
    clipped = render(12)
    assert np.mean(np.abs(np.asarray(full, dtype=float) - np.asarray(clipped))) > 5


def test_single_camera_and_lighting(hotel):
    def render(mood):
        result = headless.render_views(
            hotel, "azura", (32, 19, 1.2), mood=mood, width=356, height=244
        )
        return np.asarray(decode(result, (356, 244)), dtype=float)

    day, sunset, night = map(render, MOODS)
    assert day.mean() > night.mean()
    assert np.abs(day - sunset).mean() > 5
    assert np.abs(sunset - night).mean() > 5


def test_four_views(hotel):
    views = ["left", "right", "street", "night"]
    result = headless.render_views(hotel, "azura", views)
    assert result.views == views
    decode(result, (960, 640))


@pytest.mark.parametrize(
    "options",
    [
        {"views": []},
        {"views": ["top"] * 7},
        {"views": "unknown"},
        {"views": (3, 91, 1)},
        {"views": (60, 4, 0)},
        {"cut_y": float("nan")},
        {"lighting": "noon"},
        {"mood": "noon"},
        {"width": -2},
        {"height": 8192},
    ],
)
def test_invalid_render(hotel, options):
    with pytest.raises(ValueError):
        headless.render_views(hotel, "azura", **options)


@pytest.mark.parametrize(
    "key,site,angles,zoom",
    [
        ("apartment", 1, (27, 7), 1),
        ("city", 2, (32, 23), 1),
        ("park", 3, (30, 21), 1),
        ("azura", 4, (19, -5), 1.075),
        ("drive", 5, (14, 4), 1.075),
        ("custom", 0, (34, 23), 1),
    ],
)
def test_shared_preview_defaults(hotel, key, site, angles, zoom):
    state = SimpleNamespace()
    prepare(state, hotel, key)
    assert state.site[2] == site and state.default == angles and state.home_zoom == zoom
