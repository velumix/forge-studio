"""Live MCP previews retain atlas addresses when the desktop rebuilds overlays."""

import json
from io import BytesIO

import numpy as np
import pytest

from forge import core, preview_cache, sprays
from forge.ir import CollisionPrimitive
from forge.view import collision_view, pack_preview


def _panel(cell):
    return core.Part(
        "Print",
        (cell, 1, 0),
        (2, 1, 0.1),
        "FFFFFF",
        "Plastic",
        material_id="print_atlas",
        print_cell=cell,
    )


def _spray(cell):
    return core.Part(
        "Branch",
        (cell, 3, 0),
        (1, 2, 0.05),
        "A6BF82",
        "Plastic",
        "Mesh",
        triangles=sprays.TRIANGLES,
        material_id="spray_atlas",
        spray_cell=cell,
    )


def test_repacking_cached_collision_overlay_preserves_print_and_branch_variants():
    scene = core.Scene(
        [_panel(0), _panel(50), _spray(0), _spray(3)],
        collisions=[CollisionPrimitive("Base", (0, 0, 0), (12, 1, 2))],
    )
    cached = preview_cache.decode(preview_cache.encode(scene, "blueprint"))
    assert cached.scene == scene
    expected, ids = pack_preview(collision_view(scene), True, {})
    actual, cached_ids = pack_preview(collision_view(cached.scene), True, {})
    assert cached_ids == ids == ("print_atlas_hd", "spray_atlas")
    assert actual.keys() == expected.keys()
    for key in expected:
        np.testing.assert_array_equal(actual[key], expected[key])


@pytest.mark.parametrize("part", [_panel(0), _spray(0), None])
def test_legacy_styles_rebuild_only_if_atlas_addresses_are_missing(part):
    scene = core.Scene()
    scene.box("Floor", 0, 0, 0, 12, 1, 2, "888888")
    if part is not None:
        scene.parts.append(part)
    with np.load(BytesIO(preview_cache.encode(scene, "blueprint"))) as frame:
        arrays = dict(frame)
    meta = json.loads(str(arrays["metadata"]))
    meta[0] = [style[:7] for style in meta[0]]
    arrays["metadata"] = json.dumps(meta)
    legacy = BytesIO()
    np.savez(legacy, **arrays)
    cached = preview_cache.decode(legacy.getvalue())
    if part is not None:
        assert cached is None
    else:
        assert cached.scene == scene
