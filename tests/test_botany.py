"""Meshes for architectural vegetation must survive both preview and GLB export."""

from collections import Counter

import numpy as np
import pytest

from forge.arch import Site
from forge.arch.site import _Kit, _planter
from forge.compiler.chunker import build_chunks
from forge.compiler.collision import build_collisions
from forge.compiler.csg import combine
from forge.compiler.export import GLB
from forge.ir import SceneGraph


@pytest.mark.parametrize(
    "kind,detail,limit",
    [
        ("oak", False, 2050),
        ("hedge", False, 260),
        ("cypress", False, 460),
        ("palm", False, 1400),
        ("palm", True, 5600),
        ("planter", False, 470),
    ],
)
def test_botanical_meshes_are_closed_and_collision_free(kind, detail, limit):
    graph = SceneGraph()
    site = Site(graph, 120, 120, seed=13)
    colliders = build_collisions(graph)
    if kind == "planter":
        _planter(_Kit(graph.site, 9, 1, 15, 90), site.rng, 5)
    else:
        site.add_tree(9, 15, kind, detail=detail, size=1.34)
    assert build_collisions(graph) == colliders
    plants = [v for v in graph.volumes() if v.role == "foliage"]
    assert plants and all(not p.cast_shadow and not p.collide for p in plants)
    leaves = [p for p in plants if p.material == "LeafyGrass"]
    assert all(p.material_id == "leaf_canopy" for p in leaves)
    if kind != "palm":
        assert leaves
    for plant in plants:
        if plant.name == "Coconut":
            continue
        assert plant.preview().shape == "Mesh" and plant.instance_key
        p, q, r = np.array(plant.triangles).reshape(-1, 3, 3).transpose(1, 0, 2)
        # The preview consumes raw normals, so no reliance on CSG winding fixes.
        assert np.einsum("ij,ij", np.cross(p, q), r) > 0
    mesh = combine(plants, union=False)
    assert mesh.watertight and len(mesh.faces) <= limit
    glb = GLB(kind)
    for chunk in build_chunks(graph):
        glb.add(chunk)
    assert glb.binary().startswith(b"glTF")


def test_tree_appearance_is_repeatable_without_consuming_other_plant_seeds():
    def garden(detail):
        graph = SceneGraph()
        site = Site(graph, 120, 120, seed=19)
        site.add_tree(-24, 0, "palm", detail=detail)
        site.add_tree(5, 0, "cypress")
        site.add_tree(18, 0, "cypress")
        return [p for p in graph.volumes() if p.name.startswith(("Cypress", "cypress"))]

    plants = garden(False)
    assert plants == garden(True)
    cores = [p for p in plants if p.name == "cypress"]
    assert len(cores) == 2 and cores[0].triangles != cores[1].triangles
    counts = Counter(p.name for p in plants)
    assert counts["Cypress trunk"] == 2 and counts["Cypress sprays"] >= 6
