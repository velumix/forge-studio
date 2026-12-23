"""Embedded PNG optimizations must preserve direct channel access and all samples."""

from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from forge.compiler.textures import _png


def _original(image):
    before = BytesIO()
    image.save(before, "PNG", compress_level=7)
    return before.getvalue()


@pytest.mark.parametrize("channel", ["Color", "Normal", "ORM", "Emissive"])
def test_lossless_embedded_maps(channel):
    rng = np.random.default_rng(77)
    size = (137, 143)
    if channel == "Color":
        tint = rng.integers(155, 172, size, dtype=np.uint8)
        alpha = rng.integers(0, 256, size, dtype=np.uint8)
        data = np.stack([tint, tint, tint, alpha], axis=-1)
    else:
        data = rng.integers(0, 4, (*size, 3), dtype=np.uint8)
    image = Image.fromarray(data)
    encoded = _png(image, channel)
    assert len(encoded) <= len(_original(image))
    if channel == "Emissive":
        assert len(encoded) < len(_original(image))
    with Image.open(BytesIO(encoded)) as check:
        check.verify()
    with Image.open(BytesIO(encoded)) as result:
        assert result.mode == image.mode and result.size == image.size
        np.testing.assert_array_equal(np.asarray(result), data)


def test_png_preserves_transparency_metadata_and_skips_tiny_maps():
    rng = np.random.default_rng(16)
    image = Image.fromarray(rng.integers(0, 4, (128, 128, 3), dtype=np.uint8))
    image.info["transparency"] = (1, 2, 3)
    assert _png(image, "Emissive") == _original(image)
    flat = Image.new("RGB", (256, 256), (128, 128, 255))
    assert _png(flat, "Normal") == _original(flat)
