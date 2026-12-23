"""A raised lip, connected stems and the same curved surfaces in both engines."""

from dataclasses import replace
from random import Random

import moderngl
import numpy as np
import pytest
from manifold3d import Manifold, Mesh64

from forge import renderer, sprays
from forge.arch import Site
from forge.arch.site import _Kit, _planter
from forge.compiler.chunker import build_chunks
from forge.compiler.csg import combine
from forge.geometry import rotations
from forge.ir import SceneGraph


def _trough(yaw=0, width=5):
    graph = SceneGraph()
    _planter(_Kit(graph.site, 25, 1, -9, yaw), Random(137), width)
    return graph


@pytest.mark.parametrize("yaw,width", [(0, 5), (90, 9), (-42, 5)])
def test_stems_and_stamens_meet_the_recessed_throat(yaw, width):
    graph = _trough(yaw, width)
    flowers = [p for p in graph.volumes() if p.name == "Hibiscus"]
    stems = [p for p in graph.volumes() if p.name == "Flower stem"]
    tips = [p for p in graph.volumes() if p.name == "Stamen"]
    assert len(flowers) == 2 * int(width / 1.35)
    assert len({v.rotation for v in flowers}) == len(flowers)
    for bloom, stem, tip in zip(flowers, stems, tips, strict=True):
        assert bloom.spray_cell == sprays.BLOOM
        axes = rotations([bloom.rotation, stem.rotation, tip.rotation])
        end = stem.position + axes[1, :, 0] * stem.size[0] / 2
        start = tip.position - axes[2, :, 0] * tip.size[0] / 2
        for p in (end, start):
            u, v, z = ((p - bloom.position) @ axes[0]) / bloom.size
            assert abs(u) + abs(v) < 1e-5 and -0.5 < z < -0.3
        assert axes[2, :, 0] @ axes[0, :, 2] > 0.9999


@pytest.mark.parametrize("tree", [None, "oak", "palm", "cypress", "hedge"])
def test_soil_is_recessed_inside_a_closed_rim(tree):
    if tree:
        graph = SceneGraph()
        Site(graph, 120, 120).add_tree(27, -19, tree)
        names = ("Tree well", "Mulch")
    else:
        graph = _trough(15)
        names = ("Planter coping", "Bark mulch")
    items = {v.name: v for v in graph.volumes()}
    rim, soil = (items[name] for name in names)
    mesh = combine([rim], union=False)
    shape = Manifold(Mesh64(mesh.vertices.copy(), mesh.faces.astype("u8")))
    assert mesh.watertight and shape.genus() == 1 and shape.volume() > 0
    np.testing.assert_allclose(rim.position[::2], soil.position[::2])
    top = soil.position[1] + 0.5 * soil.size[1]
    assert mesh.vertices[:, 1].min() < top < mesh.vertices[:, 1].max()
    if not tree:
        trails = [v for v in graph.volumes() if v.name == "Trailing myrtle"]
        assert len(trails) >= 2 and min(v.position[1] for v in trails) < top
    elif tree != "hedge":
        assert "Bromeliad leaf" in items


def test_compiler_keeps_mixed_curved_and_legacy_sprays_in_one_batch():
    graph = SceneGraph()
    source = _trough()
    for cell in (sprays.MYRTLE, sprays.BLOOM):
        item = next(v for v in source.volumes() if v.spray_cell == cell)
        graph.site.add(item)
        graph.site.add(
            replace(item, triangles=sprays.TRIANGLES, position=(cell * 3, 0, 0))
        )
    (chunk,) = build_chunks(graph)
    assert chunk.material == "spray_atlas"
    for item, xyz in zip(
        graph.volumes(), chunk.vertices[chunk.faces].reshape(-1, 24, 3), strict=True
    ):
        expected = np.asarray(item.triangles) * item.size
        local = (xyz - item.position) @ rotations([item.rotation])[0]
        np.testing.assert_allclose(local, expected, atol=1e-6)


@pytest.mark.parametrize("cell", [sprays.BLOOM, sprays.MYRTLE])
def test_leaf_depth_follows_exported_profile(cell):
    # Orthographic identity projection lets us compare the actual depth
    # buffer against the exported surface at every covered pixel center.
    ctx = moderngl.create_context(standalone=True, require=330)
    try:
        engine = renderer.Renderer(ctx)
        engine.materials.use(("spray_atlas",), 42, 0, 0, {})
        source = next(p for p in _trough().volumes() if p.spray_cell == cell)
        part = replace(source, position=(0, 0, 0), size=(2, 2, 0.6), rotation=(0, 0, 0))
        depth = ctx.depth_texture((128, 128))
        target = ctx.framebuffer(depth_attachment=depth)
        target.use()
        ctx.enable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        engine.shadow["camera"].write(renderer.upload(np.eye(4)))
        pixels = (np.arange(128) + 0.5) / 64 - 1
        radius = np.maximum(abs(pixels), abs(pixels[:, None]))
        for profile in (sprays.PROFILES[cell], sprays.VERTICES):
            part.triangles = tuple(map(tuple, profile[sprays.FACES.ravel()].tolist()))
            packed = renderer.pack([part.preview()], {"spray_atlas": 1})
            engine.prepare(packed, 10)
            target.clear(depth=1)
            engine.meshes["Branch", False].shadow.render(instances=1)
            z = np.frombuffer(depth.read(), dtype="f4").reshape(128, 128)
            mask = z < 0.9
            assert mask.mean() > 0.2
            expected = 0.5 + 0.3 * (
                profile[4, 2] * (1 - radius) + profile[0, 2] * radius
            )
            np.testing.assert_allclose(z[mask], expected[mask], atol=1e-5)
    finally:
        ctx.release()
