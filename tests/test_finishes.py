"""Check the baked material response at the smallest embedded resolution."""

import numpy as np
from PIL import Image

from forge.compiler.export import compile_asset
from forge.ir import SceneGraph
from forge.textures.materials import bake


def _sample(key):
    return bake(key, 256, backend="cpu", cache=False, tint_mask=True)


def test_terrazzo_polish_chips_and_brass_inlay():
    maps = _sample("terrazzo_cream")
    color = np.asarray(maps.color)
    rough = np.asarray(maps.roughness)
    metal = np.asarray(maps.metalness)
    brass = metal > 225
    assert 0.01 < brass.mean() < 0.05
    assert color[brass, 3].max() < 6
    assert np.all(color[brass, 0] > color[brass, 2])
    assert color[metal == 0, 3].min() == 255
    assert 42 < np.median(rough[metal == 0]) < 60
    assert np.percentile(rough[metal == 0], 95) > 94


def test_vertical_walnut_and_horizontal_brushing():
    veneer = _sample("walnut_veneer")
    assert veneer.color.getchannel("A").getextrema() == (255, 255)
    color = np.asarray(veneer.color, dtype=float)[..., 0]
    across = np.abs(np.diff(color, axis=1)).mean()
    along = np.abs(np.diff(color, axis=0)).mean()
    assert across > 2 * along
    assert np.asarray(veneer.roughness)[color < 140].mean() > 125
    brass = np.asarray(_sample("brushed_brass").normal)
    assert brass[..., 1].std() > 2 * brass[..., 0].std()


def test_polished_marble_contrasts_with_painted_plaster():
    marble = _sample("veined_marble")
    plaster = _sample("smooth_plaster")
    color = np.asarray(marble.color)[..., 0]
    rough = np.asarray(marble.roughness)
    veins = color < 140
    assert 0.01 < veins.mean() < 0.08
    assert rough[veins].mean() > rough[~veins].mean() + 15
    assert np.asarray(plaster.color)[..., 0].std() < 3
    assert np.asarray(plaster.roughness).mean() > 190


def test_export_keeps_millwork_dry_in_a_rainy_scene(tmp_path):
    graph = SceneGraph("Millwork")
    graph.metadata["realism"] = {"wetness": 1}
    graph.box("Panel", 0, 3, 0, 8, 6, 1, "875438", "Wood", material_id="walnut_veneer")
    result = compile_asset(graph, output_dir=tmp_path, resolution=256)
    assert "walnut_veneer" in result["embedded_sizes"]
    dry = bake("walnut_veneer", 256, seed=graph.seed, tint_mask=True, wetness=0)
    for key, expected in dry.maps().items():
        with Image.open(tmp_path / "textures" / f"walnut_veneer_{key}.png") as saved:
            np.testing.assert_array_equal(np.asarray(saved), np.asarray(expected))
