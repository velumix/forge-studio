"""Check the shared foliage substrate through the preview, sheet and GLB paths."""

from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from PIL import Image

from forge import core, view
from forge.arch import Site
from forge.compiler.chunker import build_chunks
from forge.compiler.export import GLB
from forge.compiler.textures import Textures, plan_sizes
from forge.headless import render_views
from forge.ir import SceneGraph
from forge.renderer import MaterialLayers
from forge.textures import canopy, resolve


def test_canopy_tile_has_aligned_seamless_relief_and_roughness():
    maps = canopy.bake(128, 17)
    for image in maps.maps().values():
        a = np.asarray(image)
        assert image.size == (128, 128)
        np.testing.assert_array_equal(a[0], a[-1])
        np.testing.assert_array_equal(a[:, 0], a[:, -1])
    assert np.ptp(np.asarray(maps.color)[:, :, :3]) > 60
    assert maps.color.getchannel("A").getextrema() == (255, 255)
    normals = np.asarray(maps.normal) / 127.5 - 1
    assert np.std(normals[:, :, :2]) > 0.04
    np.testing.assert_allclose(np.linalg.norm(normals, axis=-1), 1, atol=0.01)
    assert np.ptp(np.asarray(maps.roughness)) > 40
    assert np.ptp(np.asarray(maps.orm)[:, :, 0]) > 40
    assert not maps.metalness.getbbox() and not maps.emissive.getbbox()
    assert maps.color.tobytes() != canopy.bake(128, 18).color.tobytes()
    assert maps.color.tobytes() == canopy.bake(128, 17).color.tobytes()


@pytest.mark.parametrize("size", [31, 1025])
def test_canopy_rejects_invalid_sizes(size):
    with pytest.raises(ValueError):
        canopy.bake(size)


def test_preview_shares_a_single_layer_without_adding_legacy_spray():
    g = SceneGraph(seed=38)
    Site(g, 80, 80).add_tree(0, 0, "cypress").add_tree(12, 0, "oak")
    scene = g.to_scene()
    state = SimpleNamespace()
    view.prepare(state, scene, "blueprint")
    assert resolve("leaf_canopy") == "leaf_canopy"
    assert state.material_ids.count("leaf_canopy") == 1
    assert ("Spray", False) not in state.data
    layer = state.material_ids.index("leaf_canopy") + 1
    leaves = [p for p in scene.parts if p.material_id == "leaf_canopy"]
    rows = np.concatenate(list(state.data.values()))
    assert len(rows) == len(scene.parts)
    assert np.count_nonzero(rows[:, -1] == 9 + 32 * layer) == len(leaves) > 1
    legacy = core.Part("Bush", (0, 0, 0), (1, 1, 1), "477B3A", "LeafyGrass", "Ball")
    packed, _ = view.pack_preview([legacy], False, {})
    assert ("Spray", False) in packed


def test_uploaded_layers_use_tint_and_the_physical_canopy_tile():
    ctx = Mock(max_anisotropy=1)
    ctx.texture_array.side_effect = [Mock() for _ in range(4)]
    program = {name: Mock() for name in (*MaterialLayers.names, "material_info")}
    layers = MaterialLayers(ctx, program)
    layers.use(("leaf_canopy",), 38, 0, 0, {})
    settings = np.frombuffer(
        program["material_info"].write.call_args.args[0], dtype="f4"
    )
    assert settings[:2] == pytest.approx([canopy.TILE_STUDS, 1])
    expected = canopy.bake(512, 38)
    for layer, image in zip(
        layers.arrays,
        (expected.color, expected.normal, expected.orm, expected.emissive),
        strict=True,
    ):
        assert (
            layer.write.call_args.args[0]
            == image.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes()
        )


def test_leaf_only_material_sheet_shows_plant_color_and_preserves_the_cache():
    graph = SceneGraph(seed=38)
    graph.site.box(
        "Hedge",
        0,
        1,
        0,
        5,
        2,
        2,
        "228B32",
        "LeafyGrass",
        material_id="leaf_canopy",
        role="foliage",
    )
    raw = canopy.bake(512, graph.seed).color.tobytes()
    result = render_views(graph, views="material_sheet", width=384, height=224)
    with Image.open(BytesIO(result.png)) as im:
        pixels = np.asarray(im.convert("RGB"))[45:, :-2]
        assert pixels[:, :, 1].std() > 12
        assert pixels[:, :, 1].mean() > 2 * pixels[:, :, 0].mean()
    assert canopy.bake(512, graph.seed).color.tobytes() == raw


def test_plant_glb_embeds_the_same_grid_and_physical_scale(tmp_path):
    graph = SceneGraph(seed=38)
    Site(graph, 80, 80).add_tree(0, 0, "cypress")
    chunks = [c for c in build_chunks(graph) if c.material == "leaf_canopy"]
    assert len(chunks) == 1
    assert plan_sizes(graph, ["leaf_canopy"], 4096) == {"leaf_canopy": 512}
    textures = Textures(graph, chunks, tmp_path, 256)
    assert textures.tiles["leaf_canopy"] == canopy.TILE_STUDS
    glb = GLB("Canopy", textures)
    glb.add(chunks[0])
    (material,) = glb.doc["materials"]
    assert (
        material["extras"]["forgeTexture"] == "leaf_canopy"
        and material["extras"]["tintMask"]
    )
    expected = canopy.bake(256, graph.seed).maps()
    assert len(glb.doc["images"]) == 4
    for image in glb.doc["images"]:
        buffer = glb.doc["bufferViews"][image["bufferView"]]
        start = buffer["byteOffset"]
        with Image.open(
            BytesIO(glb.data[start : start + buffer["byteLength"]])
        ) as embedded:
            name = image["name"].removeprefix("leaf_canopy_")
            np.testing.assert_array_equal(
                np.asarray(embedded), np.asarray(expected[name])
            )
