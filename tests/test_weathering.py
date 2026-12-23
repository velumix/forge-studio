"""Exterior finish regressions at the same scale as the live viewport."""

import numpy as np
import pytest

from forge.textures.materials import bake


def test_grade_stains_only_affect_exposed_vertical_stone():
    from forge.compiler.chunker import Chunk
    from forge.compiler.textures import Textures

    xyz = np.array([[3.0, 1.0, 5.0], [3.0, 10.0, 5.0], [4.0, 1.0, 5.0]])
    normals = np.array([[0, 0, 1], [0, 0, 1], [0, 1, 0]])
    base = np.tile([0.9, 0.8, 0.7, 0.6], (3, 1))
    stone = Chunk(
        "Pier", "Exterior", "Limestone", "Shell", xyz, np.array([[0, 1, 2]]), base[:1]
    )
    binder = Textures.__new__(Textures)
    binder.signs = {}

    def shade(amount):
        binder.weathering = amount
        color = base.copy()
        binder.coordinates(stone, None, None, normals, color)
        return color

    aged = shade(0.85)
    assert np.all(aged[0, :3] < aged[1, :3])
    np.testing.assert_array_equal(aged[2], base[2])
    np.testing.assert_array_equal(aged[:, 3], base[:, 3])
    np.testing.assert_array_equal(shade(0), base)
    stone.group = "Interior"
    np.testing.assert_array_equal(shade(1), base)
    stone.group, stone.instances = "Exterior", ("local",)
    np.testing.assert_array_equal(shade(1), base)


def _sample(name, wear=0.35):
    # 512 intervals plus the repeated seam texel. The eight courses land
    # exactly on rows, so the measurement includes the grout centers.
    return bake(name, 513, backend="cpu", cache=False, weathering=wear, tint_mask=True)


@pytest.mark.parametrize("finish", ["ashlar_limestone", "cast_concrete"])
def test_mineral_joints_are_recessed_and_keep_their_color(finish):
    maps = _sample(finish)
    color = np.asarray(maps.color)
    alpha = color[..., 3]
    cavity, face = alpha < 200, alpha == 255
    # Narrow joints must survive an importer premultiplying the tint mask.
    assert 0.01 < cavity.mean() < 0.055 and alpha.min() > 100
    assert color[cavity, 0].mean() < color[face, 0].mean()
    roughness = np.asarray(maps.roughness)
    assert roughness[cavity].mean() > roughness[face].mean() + 10
    assert np.asarray(maps.orm)[cavity, 0].mean() < 230


def test_honed_travertine_keeps_horizontal_bedding_without_black_pits():
    maps = _sample("travertine", wear=0)
    value = np.asarray(maps.color, dtype=float)[..., 0]
    across, along = (np.abs(np.diff(value, axis=i)).mean() for i in (0, 1))
    assert across > along * 1.3
    assert 5 < value.std() < 12 and value.min() > 140
    assert 0.5 < np.asarray(maps.normal)[..., :2].std() < 2.5


def test_painted_stucco_deposits_affect_sheen_without_repeating_a_waterline():
    clean, aged = (_sample("smooth_stucco", wear) for wear in (0, 1))
    difference = (
        np.asarray(aged.color, dtype=float)[..., 0] - np.asarray(clean.color)[..., 0]
    )
    assert difference.min() < -15 and difference.max() > 15
    assert difference[0].mean() > -10
    assert np.asarray(aged.roughness).std() > np.asarray(clean.roughness).std()
    # The paint changes color and roughness without displacing its substrate.
    np.testing.assert_array_equal(np.asarray(clean.normal), np.asarray(aged.normal))
    assert (
        _sample("smooth_plaster", wear=1).roughness.tobytes()
        == _sample("smooth_plaster", wear=0).roughness.tobytes()
    )
