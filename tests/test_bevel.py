"""Physical edge profiles, closed solids and their independent walkable proxies."""

from itertools import pairwise
from math import sin, tau

import numpy as np
import pytest
import trimesh

from forge.arch import Bevel
from forge.compiler.chunker import build_chunks
from forge.compiler.collision import build_collisions
from forge.compiler.csg import combine
from forge.compiler.uv import prepare
from forge.ir import SceneGraph


def _geometry(volume):
    raw = combine([volume], union=False)
    assert raw.watertight
    geom = trimesh.Trimesh(raw.vertices, raw.faces, process=False)
    assert geom.is_volume and geom.area_faces.min() > 0
    return geom


@pytest.mark.parametrize("yaw", [0, 27, 90])
def test_marble_rim_uses_one_continuous_strip_around_all_four_corners(yaw):
    slab = SceneGraph().site.box(
        "Countertop",
        7,
        3,
        -5,
        9,
        0.26,
        3,
        "E7D8C3",
        "Marble",
        bevel=Bevel(0.81, "y", rim=0.065, segments=7),
        rotation=(0, yaw, 0),
    )
    geom = _geometry(slab)
    p, n, uv, t = prepare(geom.vertices, geom.faces, tile_studs=10, wrap_rims=True)
    side = np.abs(n[:, 1]) < 0.01
    assert side.sum() == 32 * 6
    np.testing.assert_allclose(np.ptp(uv[side, 0]), 2)
    # Each shared point samples one texel even across the closing edge.
    for point in np.unique(p[side], axis=0):
        mask = side & (p == point).all(axis=1)
        delta = uv[mask] - uv[mask][0]
        np.testing.assert_allclose(delta, np.rint(delta), atol=1e-6)
    np.testing.assert_allclose((n * t[:, :3]).sum(axis=1), 0, atol=1e-6)


@pytest.mark.parametrize("axis", [None, "x", "y", "z"])
def test_roundover_preserves_extents_and_removes_material(axis):
    size = (4, 1, 3)
    profile = Bevel(0.17, axis, rim=0.05 if axis else 0)
    box = SceneGraph().site.box("Top", 7, 3, -4, *size, "AA8866", bevel=profile)
    assert box.shape == "BeveledBox" and box.preview().shape == "Mesh"
    geom = _geometry(box)
    np.testing.assert_allclose(geom.bounds.mean(axis=0), box.position)
    np.testing.assert_allclose(geom.extents, size)
    assert 0.95 * np.prod(size) < geom.volume < np.prod(size)
    if axis:
        # A narrow eased lip follows the same plan radius at both ends.
        along = "xyz".index(axis)
        across = (along + 1) % 3
        local = geom.vertices - box.position
        for sign in (-1, 1):
            cap = np.isclose(local[:, along], sign * size[along] / 2)
            assert np.ptp(local[cap, across]) == pytest.approx(
                size[across] - 2 * profile.rim
            )


def test_thin_top_can_have_wide_corners_and_a_simple_rotated_collider():
    graph = SceneGraph()
    top = graph.site.box(
        "Bistro",
        5,
        3,
        -2,
        3,
        0.22,
        2,
        "ABCDEF",
        "Marble",
        rotation=(0, 27, 0),
        bevel=Bevel(0.62, "y", rim=0.06, segments=5),
        role="furniture",
        collide=True,
    )
    assert _geometry(top).volume > 0
    (proxy,) = build_collisions(graph)
    assert graph.collisions == [proxy] == graph.to_scene().collisions
    assert proxy.shape == "Block"
    assert (proxy.position, proxy.rotation, proxy.size) == (
        top.position,
        top.rotation,
        top.size,
    )
    with pytest.raises(ValueError):
        top.cut("WindowOpening", (0, 0, 0), (1, 1, 1))
    assert not top.cutouts


def test_identical_profiles_instance_across_rotations_but_radii_stay_distinct():
    graph = SceneGraph()
    for radius in (0.04, 0.18):
        for i in range(3):
            graph.site.box(
                "Desk",
                10 * i,
                3,
                20 * radius,
                5,
                0.4,
                2,
                "AB8765",
                "Wood",
                role="furniture",
                bevel=Bevel(radius),
                instance_key="Desk",
                rotation=(0, 90 * i, 0),
            )
    groups = list(build_chunks(graph))
    assert len(groups) == 2
    for chunk in groups:
        assert len(chunk.instances) == 3
        assert len({v.triangles for v in chunk.instances}) == 1
    assert groups[0].instances[0].triangles != groups[1].instances[0].triangles


@pytest.mark.parametrize(
    "kwargs",
    [
        {"radius": 0},
        {"radius": float("nan")},
        {"radius": float("inf")},
        {"axis": "w"},
        {"rim": 0.01},
        {"axis": "x", "rim": -0.01},
        {"axis": "y", "rim": 0.2},
        {"segments": 0},
        {"segments": 9},
        {"segments": True},
    ],
)
def test_invalid_bevel_configuration(kwargs):
    with pytest.raises(ValueError):
        Bevel(**({"radius": 0.2} | kwargs))


def test_invalid_edge_dimensions_leave_no_partial_geometry():
    node = SceneGraph().site
    for options in (
        {"bevel": Bevel(0.1)},
        {"bevel": Bevel(0.5, "y")},
        {"bevel": Bevel(0.3, "y", rim=0.1)},
        {"bevel": Bevel(0.04), "shape": "Cylinder"},
    ):
        with pytest.raises(ValueError):
            node.box("Invalid", 0, 0, 0, 1, 0.2, 2, "AABBCC", **options)
    assert not node.elements


@pytest.mark.parametrize("segments", [8, 24, 128])
def test_turned_profile_has_closed_caps_and_expected_frustum_volume(segments):
    graph = SceneGraph()
    profile = ((0.25, -0.5), (0.8, 0.5), (0.4, 2))
    solid = graph.site.revolve(
        "Baluster", (4, 2, -5), profile, "CEA15E", segments=segments
    )
    geom = _geometry(solid)
    assert solid.shape == "Revolved"
    np.testing.assert_allclose(geom.extents, (1.6, 2.5, 1.6))
    np.testing.assert_allclose(geom.bounds.mean(axis=0), (4, 2.75, -5))
    # Each pair of rings bounds a regular polygonal frustum.
    unit_area = 0.5 * segments * sin(tau / segments)
    expected = sum(
        unit_area * (r * r + r * s + s * s) * (top - bottom) / 3
        for (r, bottom), (s, top) in pairwise(profile)
    )
    assert geom.volume == pytest.approx(expected)
    assert not build_collisions(graph)
    proxy = graph.site.collider("Shaft", solid.position, (0.5, 2.5, 0.5))
    assert graph.collisions == build_collisions(graph) == [proxy]


@pytest.mark.parametrize(
    "profile,segments",
    [
        ([], 24),
        ([(0.5, 0)], 24),
        ([(0.5, 0), (0, 1)], 24),
        ([(0.5, 0), (0.4, 0)], 24),
        ([(0.5, 0), (0.4, -1)], 24),
        ([(0.5, 0), (0.4, float("nan"))], 24),
        *[([(1, 0), (1, 1)], n) for n in (4, 10, 132, 24.0)],
    ],
)
def test_invalid_rotational_profile(profile, segments):
    node = SceneGraph().site
    with pytest.raises(ValueError):
        node.revolve("Invalid", (0, 0, 0), profile, "AABBCC", segments=segments)
    assert not node.elements


def test_flutes_leave_the_bearing_faces_round_and_carve_the_intermediate_rings():
    site = SceneGraph().site
    profile = [(1, 0), (1.03, 0.3), (0.95, 9.7), (0.94, 10)]
    shaft = site.revolve("Shaft", (0, 0, 0), profile, "ECDFB8", segments=96, flutes=16)
    points = _geometry(shaft).vertices
    for radius, height in profile:
        ring = points[np.isclose(points[:, 1], height)]
        radii = np.linalg.norm(ring[:, ::2], axis=1)
        # The cap fan may also contain a vertex on the axis.
        radii = radii[radii > 1e-8]
        assert len(radii) == 96
        assert radii.max() == pytest.approx(radius)
        if height == 0 or height == 10:
            np.testing.assert_allclose(radii, radius)
        else:
            assert np.count_nonzero(radii < radius * 0.95) == 32
    with pytest.raises(ValueError, match="Flutes"):
        site.revolve("Shaft", (0, 0, 0), profile, "ECDFB8", segments=24, flutes=16)
    with pytest.raises(ValueError, match="collider"):
        site.revolve("Shaft", (0, 0, 0), profile, "ECDFB8", collide=True)
    with pytest.raises(ValueError):
        shaft.cut("DoorOpening", (0, 0, 0), (1, 1, 1))


def test_turned_profiles_share_one_local_mesh_across_distant_origins():
    graph = SceneGraph()
    profile = ((0.25, -1), (0.8, 0.5), (0.4, 1))
    origins = [(0, 3, 4), (2, 3, 4), (4, 3, 4), (3072.25, 21, -5678.25)]
    for origin in origins:
        graph.site.revolve(
            "Lamp", origin, profile, "AABBCC", role="trim", instance_key="Lamp"
        )
    (chunk,) = build_chunks(graph)
    assert [part.position for part in chunk.instances] == origins
    assert len({part.triangles for part in chunk.instances}) == 1
    np.testing.assert_allclose(chunk.vertices.min(axis=0), (-0.8, -1, -0.8))
    np.testing.assert_allclose(chunk.vertices.max(axis=0), (0.8, 1, 0.8))


@pytest.mark.parametrize("origin", [(1, 2), (0, float("inf"), 0)])
def test_turned_profile_rejects_invalid_origins(origin):
    node = SceneGraph().site
    with pytest.raises(ValueError):
        node.revolve("Lamp", origin, [(1, 0), (1, 2)], "AABBCC")
    assert not node.elements
