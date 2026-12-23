"""Check exact per-corner GLB data after sharing repeated shading frames."""

import numpy as np
from pygltflib import GLTF2

from forge.compiler import export
from forge.compiler.chunker import build_chunks
from forge.ir import SceneGraph

from .test_compiler import array, verify


def _corners(file, primitive):
    indices = array(file, primitive.indices).ravel()
    for key in ("POSITION", "NORMAL", "TANGENT", "TEXCOORD_0"):
        yield array(file, getattr(primitive.attributes, key))[indices].tobytes()
    color = file.accessors[primitive.attributes.COLOR_0]
    view = file.bufferViews[color.bufferView]
    rgba = np.frombuffer(
        file.binary_blob(),
        "u1",
        count=color.count * 4,
        offset=view.byteOffset + (color.byteOffset or 0),
    )
    yield rgba.reshape(-1, 4)[indices].tobytes()


def test_shared_frames_only_under_pressure_and_exact_after_reindexing(monkeypatch):
    graph = SceneGraph("Rails")
    for i, material in enumerate(("Metal", "Wood", "Plastic")):
        for j in range(9 - i):
            graph.box(
                "Rail",
                i * 4,
                5,
                j * 3,
                1 + i,
                2,
                1,
                "FAFE75" if j % 2 else "823500",
                material,
                role="trim",
                rotation=(0, i * 13 if j < 2 else 0, 0),
            )
    chunks = list(build_chunks(graph))
    ordinary = export.GLB(graph.name)
    for chunk in chunks:
        ordinary.add(chunk)
    before = ordinary.binary()
    assert export._encode(graph.name, chunks, None) == before
    monkeypatch.setattr(export, "MAX_FILE", len(before) - 1)
    (after,) = export._files(graph.name, chunks, None)
    assert len(after) < len(before)
    assert after == export._encode(graph.name, chunks, None)
    old = GLTF2().load_from_bytes(before)
    new = GLTF2().load_from_bytes(after)
    verify(new)
    assert new.nodes == old.nodes and new.materials == old.materials
    assert sorted(v.byteStride for v in new.bufferViews if v.byteStride) == [12, 16]
    assert any(a.byteOffset for a in new.accessors)
    for a, b in zip(old.meshes, new.meshes, strict=True):
        assert a.name == b.name
        assert list(_corners(old, a.primitives[0])) == list(
            _corners(new, b.primitives[0])
        )
