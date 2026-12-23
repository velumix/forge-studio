"""Geometry, layout and export cost of the two coconut palm levels."""

from random import Random
from unittest.mock import Mock

import numpy as np
import pytest

from forge.arch.palms import plant_palm
from forge.arch.site import _Kit
from forge.compiler.chunker import build_chunks
from forge.compiler.csg import combine
from forge.compiler.export import GLB
from forge.ir import SceneGraph
from plugins import _landscape


@pytest.mark.parametrize("detail", [True, False])
def test_fine_and_compact_palms_share_the_legacy_layout(detail):
    rng, reference = Random(19), Random(19)
    _landscape.palm(Mock(), reference, 0, 0, 0, 1.1, detail=detail)
    graph = SceneGraph()
    root = _Kit(graph.site, -56, 1.24, 39, 21, role="foliage")
    plant_palm(root, rng, 1.1, detail)
    assert rng.getstate() == reference.getstate()
    parts = list(graph.volumes())
    (trunk,) = [p for p in parts if p.name == "Coconut trunk"]
    assert trunk.position[1] - trunk.size[1] / 2 == pytest.approx(root.y)
    assert all(not p.collide and p.role == "foliage" for p in parts)
    blades = [p for p in parts if p.name == "Palm leaflet"]
    assert len({p.color for p in blades}) >= 5
    mesh = combine(blades, union=False)
    assert mesh.watertight
    # Each individual closed pinna has Euler characteristic 2. This catches
    # regressions to a serrated sheet even if the preview part counts match.
    n = (len(mesh.vertices) - len(mesh.faces) // 2) // 2
    assert n >= (800 if detail else 150)
    floor = trunk.position[1] + trunk.size[1] / 2
    heights = mesh.vertices[:, 1] - floor
    assert heights.min() < -5 and heights.max() > 3
    assert np.isfinite(heights).all()
    glb = GLB("Palm")
    for chunk in build_chunks(graph):
        glb.add(chunk)
    assert len(glb.binary()) < (530_000 if detail else 107_000)


@pytest.mark.parametrize("detail", [True, False])
def test_crown_spans_emerging_and_drooping_fronds_with_closed_blades(detail):
    graph = SceneGraph()
    root = _Kit(graph.site, 0, 0, 0, role="foliage")
    plant_palm(root, Random(29), 1, detail)
    (trunk,) = (p for p in graph.volumes() if p.name == "Coconut trunk")
    crown = trunk.position[1] + trunk.size[1] / 2
    ribs = [p for p in graph.volumes() if p.name == "Palm rib"]
    assert len(ribs) >= (17 if detail else 9)
    high = [p.position[1] + p.size[1] / 2 - crown for p in ribs]
    low = [p.position[1] - p.size[1] / 2 - crown for p in ribs]
    assert max(high) > 5 and min(low) < -5
    assert any(1 < y < 4 for y in high)
    assert len({p.color for p in ribs}) >= 4

    # Check each narrow ribbon separately. A folded or inverted blade can
    # disappear on export even when its neighbours give the batch volume.
    for part in graph.volumes():
        if part.name == "Palm leaflet":
            faces = np.asarray(part.triangles).reshape(-1, 4, 3, 3)
            a, b, c = faces.transpose(2, 0, 1, 3)
            volume = np.einsum("nfi,nfi->n", np.cross(a, b), c)
            assert np.all(volume > 0)
