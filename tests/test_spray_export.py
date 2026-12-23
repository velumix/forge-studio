"""Card silhouettes, UV orientation, shared materials and hard-cutout export."""

from dataclasses import replace
from io import BytesIO

import numpy as np
import pytest
from PIL import Image
from pygltflib import GLTF2

from forge import sprays
from forge.arch import Building
from forge.compiler.chunker import MAX_EXTENT, MAX_TRIS, build_chunks
from forge.compiler.export import GLB
from forge.compiler.overlay import _finish, generate_overlay
from forge.compiler.textures import Textures
from forge.geometry import rotations
from forge.ir import SceneGraph, SolidVolume
from tests.test_compiler import array, verify


def _plant(graph, cell, x, rotation=(0, 0, 0)):
    return graph.site.add(
        SolidVolume(
            "Leaf fan",
            (x, 2, 5),
            (1.4, 2.1, 0.075),
            "FFFFFF",
            "Grass",
            "SweptProfile",
            rotation,
            role="foliage",
            instance_key="fan",
            material_id="spray_atlas",
            spray_cell=cell,
            triangles=sprays.TRIANGLES,
        )
    )


def test_spray_cards_keep_both_sides_and_tangents_on_their_own_cells():
    graph = SceneGraph(seed=82)
    cards = [_plant(graph, cell, cell * 6, (17, 93 * cell, -12)) for cell in range(4)]
    (c,) = build_chunks(graph)
    assert not c.instances and c.layer == "Foliage" and _finish(c) is None
    assert len(c.faces) == 4 * len(sprays.FACES)
    binary = GLB("Four branches")
    binary.add(c)
    scene = GLTF2.load_from_bytes(binary.binary())
    verify(scene)
    p = scene.meshes[0].primitives[0]
    ids = array(scene, p.indices).reshape(4, 8, 3)
    uv = array(scene, p.attributes.TEXCOORD_0)[ids]
    tangent = array(scene, p.attributes.TANGENT)[ids]
    normals = array(scene, p.attributes.NORMAL)[ids]
    for i, card in enumerate(cards):
        expected = sprays.uv(i)
        np.testing.assert_allclose(uv[i], expected[sprays.FACES], atol=1e-6)
        # A locally aligned U vector projects along the physical card width
        # on both faces. Opposite normals need opposite tangent handedness.
        axes = rotations([card.rotation])[0]
        assert (tangent[i, ..., :3] @ axes[:, 0] > 0.99).all()
        assert (normals[i, :4] @ axes[:, 2] > 0.99).all()
        assert (normals[i, 4:] @ axes[:, 2] < -0.99).all()
        assert set(tangent[i, :4, :, 3].ravel()) == {-1}
        assert set(tangent[i, 4:, :, 3].ravel()) == {1}


def test_mask_is_preserved_through_glb_and_studio_overlay(tmp_path):
    graph = SceneGraph(seed=42)
    _plant(graph, sprays.BLOOM, -1)
    (chunk,) = build_chunks(graph)
    textures = Textures(graph, [chunk], tmp_path, 2048)
    assert textures.sources == textures.sizes == {"spray_atlas": 512}
    binary = GLB("Bloom", textures)
    binary.add(chunk)
    (material,) = binary.doc["materials"]
    assert material["alphaMode"] == "MASK" and material["alphaCutoff"] == 0.4
    assert material["extras"] == {"forgeTexture": "spray_atlas", "tintMask": False}
    color = next(im for im in binary.doc["images"] if im["name"] == "spray_atlas_Color")
    view = binary.doc["bufferViews"][color["bufferView"]]
    start = view["byteOffset"]
    with Image.open(BytesIO(binary.data[start : start + view["byteLength"]])) as image:
        assert image.size == (512, 512)
        assert image.getchannel("A").getextrema() == (0, 255)
    text = generate_overlay(graph, "Bloom", [], chunks=[chunk])
    card = text.split('mesh.Name:find("_spray_atlas_") then')[1].split("elseif")[0]
    assert "mesh.Transparency = 0" in card
    assert "surface.AlphaMode = Enum.AlphaMode.Transparency" in card
    assert "TintMask" not in card


@pytest.mark.parametrize("mode", ("static", "district", "single"))
def test_canopy_cores_share_grass_only_with_showcase_sprays(mode):
    graph = SceneGraph()
    if mode == "district":
        Building(graph, "north")
        Building(graph, "south")
        for i in range(5):
            graph.site.box("Post", i * 3, 0, 8, 1, 2, 1, "283C34", instance_key="post")
    elif mode == "static":
        graph.metadata["batch_mode"] = "static"
    core = graph.site.box(
        "Core",
        0,
        2,
        5,
        2,
        3,
        2,
        "50741D",
        "LeafyGrass",
        role="foliage",
        material_id="leaf_canopy",
        instance_key="crown",
    )
    for x in (4, 8):
        graph.site.add(replace(core, position=(x, 2, 5)))
    assert "leaf_canopy" in {c.material for c in build_chunks(graph)}
    _plant(graph, sprays.MYRTLE, 1)
    chunks = {c.material: c for c in build_chunks(graph)}
    assert ("leaf_canopy" in chunks) == (mode == "single")
    assert chunks["spray_atlas"].layer == "Foliage"
    assert core.material_id == "leaf_canopy"
    if mode != "single":
        grass = chunks["Grass"]
        assert not grass.instances and grass.rgba[0, 1] > grass.rgba[0, 0]
    if mode == "district":
        assert len(chunks["Concrete"].instances) == 5


def test_large_beds_split_between_cards_without_clipping_the_atlas():
    graph = SceneGraph()
    count = MAX_TRIS // len(sprays.FACES) + 1
    for i in range(count):
        _plant(graph, i % 4, i * 0.02)
    _plant(graph, sprays.OAK, -MAX_EXTENT - 3)
    chunks = list(build_chunks(graph))
    assert len(chunks) > 1
    assert sum(len(c.faces) for c in chunks) == (count + 1) * len(sprays.FACES)
    for c in chunks:
        assert len(c.faces) <= MAX_TRIS and len(c.faces) % len(sprays.FACES) == 0
        assert np.ptp(c.vertices, axis=0).max() <= MAX_EXTENT
        assert len(c.vertex_uv) == len(c.vertices)
        assert (c.vertex_uv > 0).all() and (c.vertex_uv < 1).all()
