"""glTF face-corner UVs and shading frames at export precision."""

import numpy as np
import pytest
import trimesh
from shapely import Polygon, union_all

from forge.compiler.uv import prepare


def _check(v, f, **options):
    p, n, uv, t = prepare(v, f, **options)
    for data, size in ((p, 3), (n, 3), (uv, 2), (t, 4)):
        assert data.shape == (len(f) * 3, size)
        assert data.dtype == np.float32 and data.flags.c_contiguous
        assert np.isfinite(data).all()
    np.testing.assert_array_equal(p, np.asarray(v, dtype="f4")[f].reshape(-1, 3))
    np.testing.assert_allclose(np.linalg.norm(n, axis=1), 1, atol=1e-4)
    np.testing.assert_allclose(np.linalg.norm(t[:, :3], axis=1), 1, atol=1e-4)
    np.testing.assert_allclose((n * t[:, :3]).sum(axis=1), 0, atol=1e-3)
    assert set(np.unique(t[:, 3])) <= {-1, 1}
    triangles = uv.reshape(-1, 3, 2)
    edges = triangles[:, 1:] - triangles[:, :1]
    assert (np.abs(np.linalg.det(edges)) > 1e-12).all()
    return p, n, uv, t


def test_box_world_scale_crease_and_upright_courses():
    mesh = trimesh.creation.box(extents=(8, 16, 24))
    mesh.apply_translation([104, -16, -128])
    p, n, uv, t = _check(mesh.vertices, mesh.faces, tile_studs=8)
    np.testing.assert_allclose(n, mesh.face_normals.repeat(3, axis=0))
    walls = n[:, 1] == 0
    np.testing.assert_array_equal(uv[walls, 1], p[walls, 1] / 8)
    up = np.cross(n, t[:, :3]) * t[:, 3:]
    np.testing.assert_allclose(up[walls, 1], 1)
    for positions, coords in zip(
        p.reshape(-1, 3, 3), uv.reshape(-1, 3, 2), strict=True
    ):
        world = np.linalg.norm(positions[1:] - positions[:1], axis=1)
        texels = np.linalg.norm(coords[1:] - coords[:1], axis=1)
        np.testing.assert_allclose(world, texels * 8)


def test_crease_threshold_area_weight_and_unrelated_vertex_fan():
    angle = np.deg2rad(30)
    v = np.array(
        [
            [0, 0, 0],
            [1, 0, 0],
            [0, 1, 0],
            [0, -3 * np.cos(angle), 3 * np.sin(angle)],
            [-1, 0, 0],
            [0, -1, 0],
        ]
    )
    f = np.array([[0, 1, 2], [1, 0, 3], [0, 4, 5]], dtype=np.uint32)
    _, n, _, _ = _check(v, f)
    expected = np.array([0, 3 * np.sin(angle), 1 + 3 * np.cos(angle)])
    expected /= np.linalg.norm(expected)
    for i in (0, 1, 3, 4):
        np.testing.assert_allclose(n[i], expected, atol=1e-6)
    np.testing.assert_array_equal(n[6], [0, 0, 1])
    _, hard, _, _ = _check(v, f, crease=25)
    np.testing.assert_array_equal(hard[0], [0, 0, 1])
    assert not np.allclose(hard[0], hard[4])


def test_column_has_a_smooth_shaft_and_flat_caps():
    mesh = trimesh.creation.cylinder(radius=4, height=12, sections=24)
    p, n, _, _ = _check(mesh.vertices, mesh.faces)
    cap = np.abs(mesh.face_normals[:, 2]).repeat(3) > 0.95
    np.testing.assert_allclose(np.abs(n[cap, 2]), 1)
    np.testing.assert_allclose(n[~cap, 2], 0, atol=1e-6)
    assert (np.sum(n[~cap, :2] * p[~cap, :2], axis=1) > 3.98).all()


@pytest.mark.parametrize("size", [1024, 2048])
def test_xatlas_face_order_and_non_overlapping_charts(size):
    mesh = trimesh.creation.box(extents=(2, 6, 3))
    faces = mesh.faces[::-1]
    _, normals, uv, _ = _check(mesh.vertices, faces, atlas=size)
    np.testing.assert_allclose(normals, mesh.face_normals[::-1].repeat(3, axis=0))
    assert np.min(uv) >= 4 / size and np.max(uv) <= 1 - 4 / size
    polys = [Polygon(points) for points in uv.reshape(-1, 3, 2)]
    assert union_all(polys).area == pytest.approx(
        sum(poly.area for poly in polys), abs=1e-8
    )


@pytest.mark.parametrize("atlas", [False, True])
def test_slivers_near_large_world_coordinates_have_valid_float32_frames(atlas):
    v = np.array([[1000, 0, 0], [1001, 1, 0], [1002, 2, 1e-12], [1000, 2, 1]])
    _check(v, np.array([[0, 1, 2], [0, 2, 3]]), atlas=atlas)


def test_invalid_geometry_and_parameters():
    v = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
    for face in ([0, 0, 2], [-1, 1, 2], [0, 1, 3], [0, 1, 2.2]):
        with pytest.raises(ValueError):
            prepare(v, [face])
    for options in ({"tile_studs": 0}, {"crease": 181}, {"crease": float("nan")}):
        with pytest.raises(ValueError):
            prepare(v, [[0, 1, 2]], **options)
