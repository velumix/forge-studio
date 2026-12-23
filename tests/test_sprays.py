"""Cross-check branch coverage, planting and the GPU depth pass."""

from types import SimpleNamespace

import moderngl
import numpy as np
import pytest

from forge import renderer, sprays, view
from forge.arch import Site
from forge.arch.botany import _branch
from forge.arch.site import _Kit, _planter
from forge.geometry import rotations
from forge.ir import SceneGraph
from forge.textures import canopy
from forge.textures.sprays import bake


def test_tree_bark_repeats_cleanly_and_replaces_planks_on_trunks():
    g = SceneGraph()
    site = Site(g, 100, 100)
    for i, species in enumerate(("palm", "cypress", "oak")):
        site.add_tree(0, 20 * i, species)
    wood = [p for p in g.volumes() if p.role == "foliage" and p.material == "Wood"]
    assert {v.name for v in wood} >= {
        "Cypress trunk",
        "Coconut trunk",
        "Trunk",
        "Bough",
    }
    assert all(v.material_id == "tree_bark" for v in wood)
    atlas = canopy.bark(256, 271)
    for image in atlas.maps().values():
        x = np.asarray(image)
        np.testing.assert_array_equal(x[0], x[-1])
        np.testing.assert_array_equal(x[:, 0], x[:, -1])
    assert np.std(np.asarray(atlas.color)[..., :3]) > 10
    assert np.ptp(np.asarray(atlas.normal)[..., :2]) > 35


def test_four_branch_cells_have_open_space_and_separate_pbr_detail():
    atlas = bake()
    assert all(image.size == (512, 512) for image in atlas.maps().values())
    assert not atlas.emissive.getbbox() and not atlas.metalness.getbbox()
    assert (
        bake().color.tobytes() == atlas.color.tobytes() != bake(seed=19).color.tobytes()
    )
    for i in range(4):
        x, y = i % 2 * 256, i // 2 * 256
        tile = np.s_[y : y + 256, x : x + 256]
        r, g, _, a = np.asarray(atlas.color)[tile].astype(float).transpose(2, 0, 1)
        mask = a >= 102
        assert 0.24 < mask.mean() < 0.67
        assert not mask[[0, -1], :].any() and not mask[:, [0, -1]].any()
        assert (
            ((r > 1.5 * g) & mask).sum() > 500
            if i == sprays.BLOOM
            else not ((r > 1.5 * g) & mask).any()
        )
        assert np.std(np.asarray(atlas.normal)[tile][mask, :2]) > 4
        assert np.ptp(np.asarray(atlas.roughness)[tile][mask]) > 10


def test_every_spray_shares_a_draw_and_preserves_the_cell():
    g = SceneGraph()
    site = Site(g, 80, 80).add_tree(-18, 4, "oak").add_tree(-8, 4, "cypress")
    _planter(_Kit(g.site, 3, 1, 4), site.rng, 5)
    state = SimpleNamespace()
    view.prepare(state, g.to_scene(), "blueprint")
    items = [p for p in g.volumes() if p.spray_cell is not None]
    batches = [r for key, r in renderer._mesh_batches(state.data) if key[0] == "Branch"]
    assert len(batches) == 1
    rows = batches[0]
    assert rows.shape == (len(items), 14)
    packed = rows[:, -1].astype(int)
    assert set(packed >> 12) == set(range(4))
    np.testing.assert_array_equal(packed >> 12, [p.spray_cell for p in items])
    assert np.all((packed & 31) == 18)
    assert np.all(rows[:, 9] == 1)


@pytest.mark.parametrize("yaw", [0, 90, 145, 180, -70])
def test_branch_rotation_holds_the_root_on_the_stem(yaw):
    g = SceneGraph()
    k = _Kit(g.site, 17, 4, -6, yaw)
    _branch(k, "Leaves", sprays.OAK, 2, 1, 0.75, -0.32, "FFFFFF")
    (stem,) = g.volumes()
    up = rotations([stem.rotation])[0][:, 1]
    np.testing.assert_allclose(
        stem.position - 0.46 * stem.size[1] * up, (k.x, k.y, k.z), atol=1e-6
    )


def test_depth_pass_matches_leaf_shapes_on_both_sides():
    ctx = moderngl.create_context(standalone=True, require=330)
    try:
        engine = renderer.Renderer(ctx)
        engine.materials.use(("spray_atlas",), 42, 0, 0, {})
        depth = ctx.depth_texture((256, 256))
        framebuffer = ctx.framebuffer(depth_attachment=depth)
        framebuffer.use()
        ctx.enable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        engine.shadow["camera"].write(renderer.upload(np.eye(4)))
        engine.shadow["cut_y"].value = 0
        g = SceneGraph()
        _branch(
            _Kit(g.site, 0, -0.92, 0), "Crown", sprays.CYPRESS, 2, 2, 0, 0, "FFFFFF"
        )
        parts = renderer.pack(g.to_preview_parts(), {"spray_atlas": 1})
        engine.prepare(parts, 10)
        shape = engine.meshes["Branch", False]
        alpha = np.asarray(bake().color)[256:, :256, 3]
        index = np.floor(128 + (np.arange(256) + 0.5 - 128) * 0.98).astype(int)
        expected = alpha[np.ix_(index, index)] >= 102
        for reverse in (False, True):
            if reverse:
                parts["Branch", False][0, 11] = np.pi
                shape.update(parts["Branch", False])
                expected = expected[:, ::-1]
            framebuffer.clear(depth=1)
            shape.shadow.render(instances=1)
            covered = (
                np.frombuffer(depth.read(), dtype="f4").reshape(256, 256)[::-1] < 0.9
            )
            assert (covered != expected).mean() < 0.04
    finally:
        ctx.release()
