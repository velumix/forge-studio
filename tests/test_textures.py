"""Cross-check baked maps, binary glTF textures, lighting previews and cloud opt-in."""

import asyncio
from io import BytesIO

import httpx
import numpy as np
import pytest
from PIL import Image
from pygltflib import GLTF2

from forge import blueprint, core, studio
from forge.compiler.export import compile_asset
from forge.headless import render_views
from forge.ir import SceneGraph
from forge.textures import materials


def _embedded(file, info):
    image = file.images[file.textures[info.index].source]
    view = file.bufferViews[image.bufferView]
    data = file.binary_blob()[view.byteOffset : view.byteOffset + view.byteLength]
    assert image.mimeType == "image/png"
    return Image.open(BytesIO(data))


def test_brass_roundtrip_keeps_metal_and_tint(tmp_path):
    graph = SceneGraph("Brass")
    graph.box(
        "Letter", 0, 5, 0, 8, 10, 1, "FAC459", "Metal", material_id="brushed_brass"
    )
    report = compile_asset(graph, output_dir=tmp_path, resolution=256)
    file = GLTF2().load(report["glb"])
    mat = file.materials[0]
    pbr = mat.pbrMetallicRoughness
    assert (
        pbr.metallicFactor == 1
        and mat.occlusionTexture.index == pbr.metallicRoughnessTexture.index
    )
    maps = [
        _embedded(file, slot)
        for slot in (
            pbr.baseColorTexture,
            mat.normalTexture,
            mat.occlusionTexture,
            mat.emissiveTexture,
        )
    ]
    assert {im.size for im in maps} == {(256, 256)}
    assert maps[0].mode == "RGBA" and mat.extras["tintMask"]
    metal = maps[2].getchannel("B")
    assert np.asarray(metal).mean() > 150
    path = tmp_path / "textures" / "brushed_brass_Metalness.png"
    assert np.array_equal(np.asarray(metal), np.asarray(Image.open(path)))


def test_compact_marquee_preview_and_export(tmp_path):
    doc = blueprint.read_file(core.ROOT / "examples" / "coral_court.forge.json")
    scene = blueprint.generator.generate(doc)
    result = render_views(scene, views="material_sheet", wetness=0.6)
    assert result.views == ["material_sheet"] and len(result.png) < 300000
    assert np.asarray(Image.open(BytesIO(result.png)).convert("RGB")).std() > 15
    graph = scene.graph
    assert sum(p.preview_only for p in scene.parts) > 20
    report = compile_asset(graph, output_dir=tmp_path, resolution=256)
    file = GLTF2().load(report["glb"])
    sign = next(m for m in file.materials if m.name.startswith("signage_"))
    assert np.asarray(_embedded(file, sign.emissiveTexture)).max() > 160
    assert report["estimated_vram_mb"] < 25


def test_periodic_normal_and_alpha_grid():
    maps = materials.bake("running_brick", 128, tint_mask=True)
    for image in maps.maps().values():
        p = np.asarray(image)
        assert image.size == (128, 128)
        assert np.array_equal(p[:, 0], p[:, -1]) and np.array_equal(p[0], p[-1])
    assert np.asarray(maps.color)[:, :, :3].min() >= 32
    assert np.asarray(maps.color)[:, :, :3].max() <= 235
    assert np.ptp(np.asarray(maps.color)[:, :, 3]) > 128


def test_optional_upload_no_network(tmp_path, monkeypatch):
    path = tmp_path / "House.glb"
    path.write_bytes(b"glTF" + bytes(32))
    monkeypatch.setenv("FORGE_ROBLOX_API_KEY", "test-only")
    calls = []

    async def handle(req):
        calls.append(req.url.path)
        assert req.headers["x-api-key"] == "test-only"
        if req.method == "POST":
            assert b"model/gltf-binary" in req.content and b"groupId" in req.content
            return httpx.Response(200, json={"path": "operations/abc"})
        return httpx.Response(
            200, json={"done": True, "response": {"assetId": "12345"}}
        )

    transport = httpx.MockTransport(handle)
    with pytest.raises(PermissionError):
        asyncio.run(studio.upload_asset(path, 99, transport=transport))
    assert not calls
    assert (
        asyncio.run(
            studio.upload_asset(
                path, 99, confirmed=True, group=True, transport=transport
            )
        )
        == "12345"
    )
    assert calls == ["/assets/v1/assets", "/assets/v1/operations/abc"]
