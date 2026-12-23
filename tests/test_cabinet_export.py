"""Keep backlit illustrations inside one shared print set at export."""

from PIL import Image

from forge.compiler.chunker import build_chunks
from forge.compiler.export import GLB
from forge.compiler.textures import Textures
from forge.ir import SceneGraph


def test_illustrated_displays_share_color_and_leave_the_case_unlit(tmp_path):
    graph = SceneGraph()
    for i, cell in enumerate((18, 31, 39)):
        panel = graph.box(
            "Panel",
            i * 4,
            3,
            0,
            3,
            2,
            0.1,
            "FFFFFF",
            "Plastic",
            role="furniture",
            material_id="print_atlas",
        )
        panel.print_cell = cell
    chunks = list(build_chunks(graph))
    textures = Textures(graph, chunks, tmp_path, 1024)
    assert textures.sizes == {"print_atlas": 1024}
    with Image.open(tmp_path / "print_atlas_Emissive.png") as source:
        assert source.size == (1024, 1024) and source.getbbox()
    glb = GLB("Cabinet", textures)
    for chunk in chunks:
        glb.add(chunk)
    assert len(glb.doc["images"]) == 3
    mats = {m["name"]: m for m in glb.doc["materials"]}
    assert "emissiveTexture" not in mats["print_atlas_Trim"]
    for kind, gain in (("crt", 0.825), ("marquee", 0.477)):
        mat = mats[f"print_atlas_{kind}_Trim"]
        assert mat["emissiveTexture"] == mat["pbrMetallicRoughness"]["baseColorTexture"]
        assert mat["emissiveFactor"] == [gain] * 3
