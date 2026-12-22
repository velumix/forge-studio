"""Check physical channels, atlas layouts, repeatability and seam behavior."""

import numpy as np
import pytest
from PIL import Image

from forge.textures import decals, from_image, signage, trim_sheet, windows


@pytest.mark.parametrize("generator", [trim_sheet, windows, decals])
def test_atlas_grid_and_repeatability(generator):
    maps = generator.bake(256)
    repeat = generator.bake(256)
    for name, img in maps.maps().items():
        assert img.size == (256, 256)
        assert img.tobytes() == repeat.maps()[name].tobytes()
    rgb = np.asarray(maps.color)[..., :3]
    assert 32 <= rgb.min() < rgb.max() <= 235
    normal = np.asarray(maps.normal, dtype=float) / 127.5 - 1
    assert np.allclose(np.linalg.norm(normal, axis=2), 1, atol=0.01)


def test_trim_profiles_tint_is_independent_of_albedo():
    maps = trim_sheet.bake(256)
    r, g, b, alpha = np.asarray(maps.color).transpose(2, 0, 1)
    assert np.array_equal(r, g) and np.array_equal(g, b)
    assert alpha.min() == 0 and alpha.max() == 255
    for img in maps.maps().values():
        pixels = np.asarray(img)
        assert np.array_equal(pixels[:, 0], pixels[:, -1])
    assert len(trim_sheet.BANDS) == 6
    for band, (a, b) in trim_sheet.BANDS.items():
        rows = slice(round(a * 256), round(b * 256))
        m = np.asarray(maps.metalness)[rows]
        assert (m.mean() > 0.5 * 255) == (band not in ("plinth", "cornice"))
        assert np.ptp(np.asarray(maps.normal)[rows, :, 1]) > 24


def test_window_cells_are_opaque_glossy_and_varied():
    maps = windows.bake(256)
    assert maps.color.mode == "RGB"
    assert maps.roughness.getextrema() == (20, 20)
    colors = []
    for row in range(4):
        for col in range(4):
            cell = maps.emissive.crop(
                (col * 64, row * 64, (col + 1) * 64, (row + 1) * 64)
            )
            r, _, b = np.asarray(cell).mean(axis=(0, 1))
            colors.append("warm" if r > b else "cool" if b > r else "dark")
    assert [colors.count(m) for m in ("warm", "cool", "dark")] == [6, 3, 7]
    pixels = np.asarray(maps.color)
    assert np.array_equal(pixels[:, 0], pixels[:, -1])
    assert np.array_equal(pixels[0], pixels[-1])


def test_all_decals_have_transparent_gutters_and_coverage():
    maps = decals.bake(256)
    for i, name in enumerate(decals.CELLS):
        row, col = divmod(i, 4)
        cell = maps.color.crop((col * 64, row * 128, (col + 1) * 64, (row + 1) * 128))
        left, top, right, bottom = cell.getchannel("A").getbbox()
        assert 0 < left < right < 64 and 0 < top < bottom < 128, name


def test_marquee_emission_follows_text_and_respects_neon_switch():
    lit = signage.bake("Azúra 3!", 256, aspect=5)
    assert lit.emissive.getbbox()
    assert lit.metalness.getextrema()[1] > 180
    assert len(np.unique(np.asarray(lit.emissive)[..., 0])) > 100
    assert np.ptp(np.asarray(lit.normal)[..., 1]) > 50
    dark = signage.bake("Azúra 3!", 256, aspect=5, neon=False)
    assert dark.emissive.getbbox() is None
    assert lit.color.tobytes() == dark.color.tobytes()
    portrait = signage.bake("HOTEL", 256, aspect=0.25)
    assert portrait.emissive.tobytes() != lit.emissive.tobytes()
    with pytest.raises(ValueError):
        signage.bake("   ", 256)


def test_extractor_preserves_registration_and_open_gl_polarity(tmp_path):
    pixels = np.full((60, 112, 4), 50, dtype="u1")
    pixels[24:42, 12:98, :3] = 212
    pixels[..., 3] = np.arange(112)
    image = Image.fromarray(pixels)
    artwork = tmp_path / "relief.png"
    image.save(artwork)
    maps = from_image.bake(artwork, metalness=0.92)
    assert all(i.size == image.size for i in maps.maps().values())
    assert maps.color.tobytes() == image.tobytes()
    assert maps.metalness.getextrema() == (235, 235)
    n = np.asarray(maps.normal)
    assert n[24, 50, 1] > 128 > n[41, 50, 1]
    assert n[31, 12, 0] < 128 < n[31, 97, 0]
    assert maps.orm.getchannel("R").getextrema()[0] < 240
    assert maps.roughness.getextrema()[0] < maps.roughness.getextrema()[1]
    blank = from_image.bake(Image.new("RGB", (30, 30), "white"))
    assert blank.normal.getpixel((9, 12)) == (128, 128, 255)
    assert blank.color.getpixel((2, 3)) == (235, 235, 235)
