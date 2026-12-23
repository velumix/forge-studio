"""Verify Studio tint selection, GLB storage, and the custom curved entry."""

import numpy as np
import pytest

from forge import blueprint, core
from forge.compiler.chunker import build_chunks
from forge.compiler.export import GLB
from forge.compiler.overlay import _finish
from forge.ir import SceneGraph


def test_area_dominates_triangle_count_and_glb_preserves_vertex_colors():
    graph = SceneGraph()
    graph.box("Panel", 0, 2, 0, 10, 4, 0.2, "B88261", "Wood", role="trim")
    for i in range(12):
        graph.box(
            "Pin", i * 0.4, 2, 0.2, 0.06, 0.06, 0.06, "21485A", "Wood", role="trim"
        )
    (chunk,) = build_chunks(graph)
    assert _finish(chunk) == "B88261"
    binary = GLB("Door")
    binary.add(chunk)
    attr = binary.doc["meshes"][0]["primitives"][0]["attributes"]["COLOR_0"]
    acc = binary.doc["accessors"][attr]
    assert acc["componentType"] == 5121 and acc["normalized"] and acc["type"] == "VEC4"
    view = binary.doc["bufferViews"][acc["bufferView"]]
    colors = np.frombuffer(
        binary.data, dtype=np.uint8, count=acc["count"] * 4, offset=view["byteOffset"]
    ).reshape(-1, 4)
    np.testing.assert_allclose(
        np.unique(colors, axis=0) / 255, np.unique(chunk.rgba, axis=0), atol=0.5 / 255
    )


@pytest.mark.parametrize(
    "material, layer",
    [
        ("signage_1", "Trim"),
        ("decals", "Trim"),
        ("Glass", "Glass"),
        ("Metal", "Glazing"),
        ("Neon", "Sign"),
    ],
)
def test_authored_atlases_and_glass_are_not_tinted(material, layer):
    graph = SceneGraph()
    graph.box("Art", 0, 2, 0, 10, 4, 0.2, "008877", "Wood")
    (chunk,) = build_chunks(graph)
    chunk.material, chunk.layer = material, layer
    assert _finish(chunk) is None


def test_streamline_canopy_has_rounded_lips_and_a_clear_threshold():
    doc = blueprint.read_file(core.ROOT / "examples/grand_meridian_hotel.forge.json")
    graph = blueprint.generator.generate(doc).graph
    courses = [
        v
        for v in graph.volumes()
        if v.name
        in ("Rolled brass canopy lip", "Wraparound brass fillet", "Continuous cove")
    ]
    assert len(courses) == 6
    for v in courses:
        assert len(v.polygon[0]) == 20 and not v.collide
        assert v.position[1] - v.size[1] / 2 > 11
