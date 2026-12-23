"""The architectural oak grows around the same seeded skeleton as the plugins."""

from random import Random
from unittest.mock import Mock

import numpy as np
import pytest

from forge import sprays
from forge.arch import Site
from forge.geometry import rotations
from forge.ir import SceneGraph
from plugins import _landscape


def test_oak_refinement_preserves_neighbor_placement():
    site = Site(SceneGraph(), 100, 100, seed=217)
    reference = Random(217)
    for x in (-30, 0, 30):
        site.add_tree(x, 0, "oak")
        _landscape.tree(Mock(), reference, x, 0)
        assert site.rng.getstate() == reference.getstate()


@pytest.mark.parametrize("seed,size", [(11, 0.65), (53, 1.0), (389, 1.6)])
def test_oak_shoots_grow_from_wood_at_multiple_angles(seed, size):
    graph = SceneGraph()
    Site(graph, 120, 120, seed=seed).add_tree(23, -17, "oak", size=size)
    wood = []
    stems = []
    for part in graph.volumes():
        if part.name in ("Bough", "Branch", "Twig"):
            wood.append(np.asarray(part.triangles) * part.size + part.position)
        if part.spray_cell == sprays.OAK:
            stems.append(part)
    axes = rotations([p.rotation for p in stems])[:, :, 1]
    assert np.count_nonzero(axes[:, 1] < 0) >= 10
    assert np.count_nonzero(axes[:, 1] > 0.8) >= 20
    roots = [
        p.position - 0.46 * p.size[1] * a for p, a in zip(stems, axes, strict=True)
    ]
    # The stem starts at a tip or in the center of a thin lateral fork.
    # Even the latter is within one branch radius of the bark vertices.
    buds = np.unique(np.round(roots, 4), axis=0)
    distances = np.linalg.norm(buds[:, None] - np.concatenate(wood), axis=2)
    assert len(buds) >= 40
    assert distances.min(axis=1).max() < 0.1 * size
