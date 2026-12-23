"""Check the same authored details through the viewport, closed meshes and GLB."""

from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from forge.arch.furnishings import dress
from forge.arch.walls import WallSpec
from forge.compiler.chunker import build_chunks
from forge.compiler.export import GLB
from forge.compiler.textures import Textures
from forge.compiler.uv import prepare
from forge.ir import Room, SceneGraph
from forge.textures import print_atlas
from forge.view import pack_preview
from tests.test_district import showcase
from tests.test_walls import _story


def test_art_has_distinct_physical_finishes_and_safe_gutters():
    maps = print_atlas.bake()
    assert {im.size for im in maps.maps().values()} == {(512, 512)}
    regions = np.zeros((512, 512), dtype=bool)
    for x, y, w, h in print_atlas.RECTS:
        assert not regions[y : y + h, x : x + w].any()
        regions[y : y + h, x : x + w] = True

    def channel(i, im):
        x, y, w, h = print_atlas.RECTS[i]
        return np.asarray(im)[y + 3 : y + h - 3, x + 3 : x + w - 3]

    assert channel(27, maps.roughness).mean() < channel(24, maps.roughness).mean() / 2
    assert channel(16, maps.metalness).max() > 100
    assert len({channel(i, maps.emissive).tobytes() for i in range(18, 23)}) == 5
    assert not channel(23, maps.emissive).any()


@pytest.mark.parametrize("yaw", [0, 37, 90, 180])
def test_local_uvs_survive_assembly_and_glb_indexing(yaw):
    graph = SceneGraph()
    room = graph.site.add(Room("Lounge", (-30, -30, 30, 30), "lobby"))
    room.metadata["interior_fitout"] = True
    for i, preset in enumerate(("bookcase", "cafe_table", "sofa", "arcade", "bed")):
        dress(room, preset, 10 * i - 20, 3, 4, yaw)
    preview, ids = pack_preview(graph.to_preview_parts(), True, {})
    layer = ids.index("print_atlas") + 1
    rows = np.concatenate(list(preview.values()))
    code = rows[:, -1].astype(int)
    cells = set(code[(code >> 5) & 127 == layer] >> 12)
    assert cells.issuperset({23, 24, 25, 26, 27})
    assert cells.intersection({16, 17}) and cells.intersection(range(31, 36))
    (printed,) = [c for c in build_chunks(graph) if c.material == "print_atlas"]
    uv = printed.corner_uv
    assert (uv > 0).all() and (uv < 1).all()
    assert (np.abs(np.linalg.det(uv[:, 1:] - uv[:, :1])) > 0).all()
    _p, n, coords, tan = prepare(printed.vertices, printed.faces, corner_uv=uv)
    assert np.array_equal(coords, uv.reshape(-1, 2))
    assert np.abs((n * tan[:, :3]).sum(1)).max() < 1e-5
    glb = GLB("Furnishings")
    glb.add(printed)
    assert glb.doc["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_0"] is not None


def test_clear_glass_gets_only_one_opacity_factor(tmp_path):
    graph = SceneGraph()
    graph.box("Pane", 0, 1, 0, 6, 2, 0.12, "FAFAFA", "Glass", transparency=0.58)
    chunks = list(build_chunks(graph))
    tex = Textures(graph, chunks, tmp_path, 256)
    with Image.open(BytesIO(tex.images("architectural_glass")["Color"])) as image:
        assert image.mode == "RGB"
    assert np.allclose(chunks[0].rgba[:, 3], 0.42)


def test_curved_reveal_matches_pane_and_keeps_primitive_collision():
    graph, story = _story()
    story.facade(WallSpec("arch_window", glass_mode="real_glass"))
    cut = next(h for v in story.elements for h in getattr(v, "cutouts", []) if h.rise)
    assert len(list(cut.boxes())) == 13
    parts = graph.to_preview_parts()
    pane = next(p for p in parts if p.name == "Recessed glazing")
    assert any(p.triangles and "exterior wall" in p.name for p in parts)
    xyz = np.asarray(pane.triangles) * pane.size
    upper = xyz[xyz[:, 1] > pane.size[1] / 2 - cut.rise + 1e-4]
    assert len(np.unique(upper[:, 1])) >= 12
    u = upper[:, 0] / (pane.size[0] / 2)
    v = (upper[:, 1] - pane.size[1] / 2 + cut.rise) / cut.rise
    assert np.allclose(u * u + v * v, 1)
    assert any(c.name == "Glazing" for c in graph.collisions)


def test_library_has_a_civic_counter_and_no_guest_mail():
    graph = showcase("civic_library")
    names = {v.name for v in graph.volumes()}
    assert {
        "Book return slot",
        "Hold volume",
        "Circulation sign",
        "Checkout terminal",
    } <= names
    assert not {"Key cabinet", "Guest mail", "Desk bell"} & names


def test_hotel_guest_floors_have_local_light_within_budget():
    graph = showcase("grand_meridian_hotel")
    lamps = [light for light in graph.lights if light.name == "Bedside lamp"]
    assert len(lamps) == 4
    assert len({light.position[1] for light in lamps}) == 2
    assert sum(light.shadows for light in graph.lights) <= 2
    assert sum(not light.shadows for light in graph.lights) <= 16


@pytest.mark.parametrize(
    "slug", ["grand_meridian_hotel", "civic_library", "vice_downtown_block"]
)
def test_road_art_falls_inside_the_actual_carriageway(slug):
    from forge.geometry import part_bounds

    graph = showcase(slug)
    roads = [p for p in graph.volumes() if p.name == "Road"]
    marks = [p for p in graph.volumes() if p.name == "Road detail"]
    low, high = part_bounds(roads)
    assert len(marks) == len(roads) * 4
    for a, b in zip(*part_bounds(marks), strict=True):
        assert np.any(((low[:, ::2] <= a[::2]) & (high[:, ::2] >= b[::2])).all(1))
