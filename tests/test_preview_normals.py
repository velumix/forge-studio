"""Custom solids should catch the same highlights in Forge and in the GLB."""

from dataclasses import replace

import moderngl
import numpy as np
import pytest

from forge import core, preview_cache
from forge.arch import Bevel
from forge.compiler.uv import prepare
from forge.geometry import smooth_meshes
from forge.renderer import Renderer, pack


def _shader_normals(data, size):
    normals = data[:, 3:6] / size
    return normals / np.linalg.norm(normals, axis=1, keepdims=True)


@pytest.mark.parametrize("bevel", [Bevel(0.09, "y", rim=0.04), Bevel(0.09)])
def test_eased_corners_match_export_at_nonuniform_scale(bevel):
    size = (1.5, 0.3, 2.0)
    corners = bevel.triangles(size)
    vertices, indices = np.unique(corners, axis=0, return_inverse=True)
    _, expected, _, _ = prepare(vertices * size, indices.reshape(-1, 3))
    (data,) = smooth_meshes([(corners, size)])
    np.testing.assert_array_equal(data[:, :3], np.asarray(corners, dtype="f4"))
    np.testing.assert_allclose(_shader_normals(data, size), expected, atol=1e-6)
    assert np.all(data[:, 6] == 1)
    # Both curved normals and undistorted flat faces must still be present.
    assert np.any(np.max(np.abs(expected), axis=1) < 0.95)
    assert np.any(np.abs(expected[:, 1]) > 0.9999)


def test_cached_mesh_reuses_matching_profiles_and_separates_hard_edges():
    # The same pair of faces bends by 26.6 or 63.4 degrees depending on Z scale.
    corners = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 0, 0), (0, 0, 0), (0, -1, 0.5))
    panel = core.Part(
        "Panel", (0, 2, 0), (1, 1, 1), "CF984C", "Wood", "Mesh", triangles=corners
    )
    rotated = replace(panel, position=(3, 2, 0), rotation=(0, 90, 0))
    stretched = replace(panel, position=(6, 2, 0), size=(1, 1, 4))
    scene = core.Scene([panel, stretched, rotated])
    scene.box("Base", 0, 0, 0, 20, 1, 10, "ACACAC")
    snapshot = preview_cache.decode(preview_cache.encode(scene, "custom"))
    assert snapshot.scene == scene
    data = snapshot.view["data"]
    assert len(data[corners, False]) == 3
    context = moderngl.create_context(standalone=True, require=330)
    try:
        renderer = Renderer(context)
        renderer.prepare(data, 10)
        shared = renderer.meshes[corners, False, panel.size]
        crease = renderer.meshes[corners, False, stretched.size]
        assert shared.count == 2 and crease.count == 1
        assert renderer.meshes["Block", False].count == 1
        for mesh, size, smooth in (
            (shared, panel.size, True),
            (crease, stretched.size, False),
        ):
            rows = np.frombuffer(mesh.geo.read(), dtype="f4").reshape(-1, 7)
            normals = _shader_normals(rows, size)
            assert np.allclose(normals[0], normals[4]) == smooth
        renderer.prepare(pack([panel]), 10)
        assert renderer.meshes[corners, False, panel.size] is shared
        assert (corners, False, stretched.size) not in renderer.meshes
        assert context.error == "GL_NO_ERROR"
    finally:
        context.release()
