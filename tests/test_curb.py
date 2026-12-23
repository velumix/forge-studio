"""A curb prop needs both physical space and a clear approach."""

from itertools import combinations

from forge.arch import Building, Footprint, Site
from forge.compiler.csg import combine
from forge.ir import SceneGraph

from .test_district import showcase


def test_block_reserves_shared_curb_space_across_storefronts():
    graph = showcase("vice_downtown_block")
    # One footprint per fixture, taking the most projecting member.
    sizes = {
        "Promenade bench": (3.8, 1.3),
        "Streetlight": (0.75, 0.75),
        "Bollard foot": (0.55, 0.55),
        "Hydrant": (1, 1),
        "Tactile panel": (3.5, 1.75),
    }
    spans = {}
    for part in graph.site.elements:
        if part.name not in sizes:
            continue
        x, _, z = part.position
        if z < 31 or x > 111:
            continue
        if part.name == "Promenade bench":
            assert part.properties["yaw"] == 0  # Faces -Z toward the storefront.
        w, d = sizes[part.name]
        approach = 2.8 if part.name == "Promenade bench" else 0
        spans[part.name, x, z] = (x - w, z - d - approach, x + w, z + d)
    assert sum(name == "Promenade bench" for name, *_ in spans) == 4
    assert sum(name == "Hydrant" for name, *_ in spans) == 4
    assert sum(name == "Streetlight" for name, *_ in spans) == 6
    assert sum(name == "Bollard foot" for name, *_ in spans) == 16
    for a, b in combinations(spans, 2):
        x0, z0, x1, z1 = spans[a]
        u0, v0, u1, v1 = spans[b]
        assert x1 <= u0 or u1 <= x0 or z1 <= v0 or v1 <= z0, (a, b)
    boards = [v for v in graph.volumes() if v.name in {"Slatted seat", "Slatted back"}]
    assert len(boards) == 4 * 7
    mesh = combine(boards, union=False)
    assert mesh.watertight and len(mesh.faces) == len(boards) * 20


def test_narrow_apron_omits_benches_without_knee_room():
    graph = SceneGraph()
    site = Site(graph, 82, 44).add_road()
    wing = Building(graph, "shop").add_wing("front", Footprint.rect(52, 36))
    wing.add_story(12)
    # The fixture itself fits on the four-stud strip, but occupied legs
    # would reach the building. The caller supplies its front boundary.
    site.dress(wing, clear=lambda x, z, w, d: z - d / 2 >= 18)
    assert not any(p.name == "Promenade bench" for p in graph.site.elements)
    assert any(p.name == "Bollard foot" for p in graph.site.elements)
