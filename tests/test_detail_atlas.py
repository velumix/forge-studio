"""The live four-page texture and exported charts must address the same cloth."""

import numpy as np
import pytest

from forge.arch.pillows import panel_uv
from forge.compiler.chunker import _printed
from forge.textures import print_atlas
from forge.textures.details import REGIONS, bake_detail
from tests.test_pillows import _fitted


def test_print_charts_have_gutters_and_fit_individual_preview_pages():
    used = np.zeros((1024, 1024), dtype=bool)
    for x, y, w, h in np.rint(print_atlas.rectangles(extended=True) * 1024).astype(int):
        assert 2 <= x < x + w <= 1022 and 2 <= y < y + h <= 1022
        assert x // 512 == (x + w) // 512 and y // 512 == (y + h) // 512
        region = used[y - 2 : y + h + 2, x - 2 : x + w + 2]
        assert not region.any()
        region[:] = True


def test_printed_fabric_has_relief_and_no_backlight():
    t = bake_detail(cells=frozenset({37, 38, 44, 45}))
    assert (
        t.color.size == t.normal.size == t.orm.size == t.emissive.size == (1024, 1024)
    )
    assert not t.emissive.getbbox()
    for cell in (37, 38, 44, 45):
        x, y, w, h = REGIONS[cell]
        tile = (x, y, x + w, y + h)
        assert np.std(np.asarray(t.normal.crop(tile))[:, :, 0]) > 2
        assert np.std(np.asarray(t.orm.crop(tile))[:, :, 1]) > 2
    x, y, w, h = REGIONS[18]
    assert len(t.color.crop((x, y, x + w, y + h)).getcolors()) == 1


@pytest.mark.parametrize("preset", ["sofa", "bed"])
def test_exported_folded_panels_retain_the_original_stitch_positions(preset):
    rects = print_atlas.rectangles(extended=True)
    for piece in _fitted(preset, 37):
        uv = panel_uv(piece.print_cell, len(piece.triangles or ()))
        if uv is None:
            continue
        x, y, w, h = rects[piece.print_cell]
        _, _, _, chart = next(_printed([piece], rects))
        projected = (chart.reshape(-1, 2) - (x, y)) / (w, h)
        assert np.abs(np.linalg.det(chart[:, 1:] - chart[:, :1])).min() > 1e-6
        np.testing.assert_allclose(
            np.sort(projected, axis=0), np.sort(uv, axis=0), atol=1e-6
        )
        piece.print_cell = -1
        with pytest.raises(ValueError, match="invalid interior print cell"):
            next(_printed([piece], rects))
