"""Exercise material selection, live snapshots and the actual GL 3.3 shader."""

from types import SimpleNamespace

import moderngl as gl
import numpy as np

from forge import core, preview_cache
from forge.arch.site import Site
from forge.ir import SceneGraph
from forge.renderer import Renderer
from forge.view import prepare


def test_snapshot_keeps_sign_descriptors_and_instance_layers():
    graph = SceneGraph(seed=123)
    graph.metadata["realism"] = {"weathering": 0.55, "wetness": 0.7}
    Site(graph, 48, 60).add_sign("OASIS", 0, 8, 0, width=14, height=3)
    graph.box("Recessed glazing", 0, 4, 0, 9, 5, 0.1, "467681", "Glass")
    graph.box(
        "Road detail", 0, 0.53, 6, 3, 0.05, 3, "FFFFFF", "Asphalt", material_id="decals"
    )
    graph.box("Wall", 0, 4, -1, 14, 8, 1, "C95040", material_id="running_brick")
    scene = graph.to_scene()
    snapshot = preview_cache.decode(preview_cache.encode(scene, "blueprint"))
    assert snapshot.scene == scene
    cached = snapshot.view
    assert cached["signs"]["signage_0"] == ("OASIS", 14 / 3, True)
    assert cached["material_seed"] == 123
    assert cached["realism"] == graph.metadata["realism"]
    ids = cached["material_ids"]
    assert {"signage_0", "windows", "decals", "running_brick"} <= set(ids)
    # Only the cabinet uses the sign. The fallback lettering stays in the
    # editable scene but contributes no overlaid tubes to the GPU preview.
    values = np.concatenate(list(cached["data"].values()))[:, 13].astype(int)
    layers = (values >> 5) & 127
    assert np.count_nonzero(layers == ids.index("signage_0") + 1) == 1
    assert any(p.preview_only for p in snapshot.scene.parts)
    assert ("Block", True) in cached["data"]


def test_texture_arrays_reuse_tints_and_release_on_legacy_scene():
    g = SceneGraph()
    g.box("Road", 0, 0.25, 0, 24, 0.5, 16, "505355", "Asphalt")
    g.box("Pier", -6, 4, 0, 6, 8, 1, "B76147", "Brick")
    g.box("Pier", 0, 4, 0, 6, 8, 1, "F9D6A0", material_id="running_brick")
    g.box("Flutes", 6, 4, 0, 6, 8, 1, "E7D9C1", material_id="fluted_stucco")
    scene = g.to_scene()
    view = SimpleNamespace(
        grid=False,
        pan=np.zeros(2),
        yaw=12,
        pitch=18,
        zoom=1.1,
        evening=False,
        surroundings=False,
        wetness=0.0,
    )
    prepare(view, scene, "custom")
    assert view.material_ids == ("asphalt_road", "fluted_stucco", "running_brick")
    ctx = gl.create_context(standalone=True, require=330)
    try:
        renderer = Renderer(ctx)
        target = ctx.simple_framebuffer((384, 256))

        def draw():
            renderer.draw(view, target, *target.size, False)
            pixels = np.frombuffer(target.read(components=3), dtype=np.uint8)
            assert ctx.error == "GL_NO_ERROR"
            return pixels.astype(float)

        dry = draw()
        arrays = tuple(renderer.materials.arrays)
        assert len(arrays) == 4
        for texture in arrays:
            assert texture.size == (512, 512, 3)
            assert texture.filter == (gl.LINEAR_MIPMAP_LINEAR, gl.LINEAR)
            if ctx.max_anisotropy > 1:
                assert texture.anisotropy == min(ctx.max_anisotropy, 8)
        view.cut_y = 4
        assert np.mean(abs(draw() - dry)) > 1
        assert tuple(renderer.materials.arrays) == arrays
        view.cut_y = 0
        view.wetness = 0.8
        assert np.mean(abs(draw() - dry)) > 1
        view.wetness = 0.0
        view.weathering = 1.0
        assert np.mean(abs(draw() - dry)) > 0.1
        legacy = core.Scene()
        legacy.box("Backdrop", 0, 3, 0, 10, 6, 1, "ABCDEF", "Brick")
        prepare(view, legacy, "custom")
        assert draw().std() > 8
        assert not renderer.materials.arrays
    finally:
        ctx.release()
