"""Structural CSG and independent primitive topology, including glTF precision."""

import numpy as np
import pytest
import trimesh

from forge.compiler.csg import combine
from forge.ir import Node, SolidVolume
from plugins.meridian_corner import plugin


def _volume(mesh):
    assert mesh.watertight
    assert mesh.vertices.dtype == np.float64
    assert len(mesh.sources) == len(mesh.faces)
    packed = (mesh.vertices * 0.28).astype(np.float32)
    geom = trimesh.Trimesh(packed, mesh.faces, process=False)
    assert geom.is_watertight and geom.is_winding_consistent
    assert geom.area_faces.min() > 0 and geom.volume > 0
    return geom.volume / 0.28**3


def test_cut_reveals_inherit_their_host_and_party_wall_disappears():
    node = Node("shell")
    host = node.box("Wall", 0, 6, 0, 20, 12, 1, "FFFFFF", material_id="limestone")
    # Penetration is deliberately just shy of the wall thickness.
    host.cut("DoorOpening", (-4, -2, 0), (4.5, 8, 0.98))
    host.cut("WindowOpening", (4, 1, 0), (5, 4, 0.98))
    neighbor = node.box("Return", 13, 6, 0, 6, 12, 1, "A97722", material_id="brick")
    mesh = combine([host, neighbor])
    assert _volume(mesh) == pytest.approx(26 * 12 - 4.5 * 8 - 5 * 4, rel=1e-6)
    x = mesh.vertices[mesh.faces, 0]
    assert not np.any(np.all(np.isclose(x, 10), axis=1))
    assert set(mesh.sources) == {0, 1}
    assert np.all(x[mesh.sources == 0] <= 10)
    assert np.all(x[mesh.sources == 1] >= 10)
    assert np.array_equal(mesh.sources, (x.mean(axis=1) > 10).astype(int))


def test_rotated_host_and_partially_overlapping_cutters():
    node = Node("rotunda")
    host = node.box("Bay", 7, 6, -3, 16, 12, 0.8, "777777", rotation=(0, 90, 0))
    host.cut("ArchOpening", (0, -2, 0), (6, 8, 0.8))
    host.cut("WindowOpening", (3, -2, 0), (4, 8, 0.8))
    for union in (False, True):
        mesh = combine([host], union=union)
        assert _volume(mesh) == pytest.approx((16 * 12 - 8 * 8) * 0.8, rel=1e-6)
        assert np.ptp(mesh.vertices, axis=0) == pytest.approx([0.8, 12, 16])
        assert np.all(mesh.sources == 0)


def test_profile_prism_and_slab_cut_share_material_indices():
    node = Node("roof")
    slab = node.extrude("Deck", [(-8, -5), (8, -5), (8, 5), (-8, 5)], 11, 1, "FFFFFF")
    slab.cut("StairwellCutout", (0, 0, 0), (5, 0.99, 8))
    node.sweep(
        "Coping",
        [(0, 0), (1, 0), (1, 1), (0, 1)],
        [(9, 12, 0), (9, 12, 6), (12, 12, 6)],
        "AB8844",
    )
    for union in (False, True):
        mesh = combine(node.elements, union=union)
        assert set(mesh.sources) == {0, 1}
        assert _volume(mesh) == pytest.approx(16 * 10 - 40 + 8, rel=1e-6)


def test_independent_geometry_keeps_shared_indices_per_solid():
    node = Node("kit")
    shapes = ("Block", "Wedge", "CornerWedge", "Ball", "Cylinder")
    for i, shape in enumerate(shapes):
        node.box(shape, 3 * i, 0, 0, 2, 2, 2, "FFFFFF", shape=shape)
    mesh = combine(node.elements, union=False)
    _volume(mesh)
    assert set(mesh.sources) == set(range(len(shapes)))
    assert np.bincount(mesh.sources).tolist()[:3] == [12, 8, 6]
    indices = [set(mesh.faces[mesh.sources == i].ravel()) for i in range(len(shapes))]
    assert [len(group) for group in indices[:3]] == [8, 6, 5]
    assert sum(map(len, indices)) == len(mesh.vertices)
    assert len(mesh.faces) <= 120


def test_overlapping_boxes_lose_hidden_faces_only_on_the_union_track():
    node = Node("masonry")
    for x in (0, 1):
        node.box("Block", x, 0, 0, 2, 2, 2, "FFFFFF")
    assert _volume(combine(node.elements, union=False)) == pytest.approx(16)
    assert _volume(combine(node.elements)) == pytest.approx(12)


def test_empty_void_and_float32_collapse_fail_closed_check():
    node = Node("thin")
    host = node.box("Sliver", 10000, 0, 0, 0.000001, 5, 5, "FFFFFF")
    assert not combine([host], union=False).watertight
    host.cut("DoorOpening", (0, 0, 0), (8, 8, 8))
    assert not combine([host]).watertight
    assert not combine([]).watertight


def test_meridian_closed_after_meter_quantization():
    graph = plugin.generate({}).graph
    volumes = [v for v in graph.walk() if isinstance(v, SolidVolume)]
    _volume(combine(volumes, union=False))
    structural = [
        v
        for v in volumes
        if v.role in ("exterior_shell", "floor_slab", "interior_wall", "roof")
    ]
    _volume(combine(structural))
