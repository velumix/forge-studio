"""PBR contracts shared by the viewport, GLB export and Studio."""

import moderngl
import numpy as np
import pytest

from forge.textures import cpu_baker, materials
from forge.textures.materials import CATALOG, bake


@pytest.mark.parametrize("name", CATALOG)
def test_periodic_pbr_catalog(name):
    maps = bake(name, 68, backend="cpu", cache=False)
    for image in maps.maps().values():
        assert image.size == (68, 68)
        p = np.asarray(image)
        np.testing.assert_array_equal(p[0], p[-1])
        np.testing.assert_array_equal(p[:, 0], p[:, -1])
    color = np.asarray(maps.color)[..., :3]
    assert 32 <= color.min() < color.max() <= 235
    normals = np.asarray(maps.normal) / 127.5 - 1
    assert normals[..., 2].min() > 0
    np.testing.assert_allclose(np.linalg.norm(normals, axis=2), 1, atol=0.008)
    assert materials.tile_studs(name) > 0


def test_opengl_gradient():
    # Rows increase downwards and columns increase to the right.
    ramp = np.tile(np.arange(6, dtype="f4")[:, None], (1, 6))
    assert (cpu_baker._normal(ramp, 0.1)[..., 1] > 0.5).all()
    assert (cpu_baker._normal(ramp.T, 0.1)[..., 0] < 0.5).all()


def test_channel_contracts():
    brass = bake("brushed_brass", 128, backend="cpu", cache=False)
    assert brass.metalness.getextrema() == (242, 242)
    glass = bake("stained_leaded_glass", 128, backend="cpu", cache=False)
    assert glass.color.getchannel("A").getextrema() == (166, 255)
    assert glass.emissive.getbbox()
    brick = bake("running_brick", 128, backend="cpu", cache=False, tint_mask=True)
    r, g, b, a = brick.color.split()
    assert r.tobytes() == g.tobytes() == b.tobytes()
    assert a.getextrema() == (0, 255)
    assert brick.orm.getchannel("R").getextrema() == (194, 255)


def test_weathering_and_wetness():
    def road(**kwargs):
        return bake("asphalt_road", 128, backend="cpu", cache=False, **kwargs)

    dry = road(weathering=0)
    worn = road(weathering=1)
    wet = road(weathering=1, wetness=1)
    assert dry.color.tobytes() != worn.color.tobytes()
    assert np.asarray(wet.color).mean() < np.asarray(worn.color).mean()
    assert np.asarray(wet.roughness).mean() < np.asarray(worn.roughness).mean()
    assert wet.roughness.getextrema()[0] < 20
    assert wet.normal.tobytes() != worn.normal.tobytes()


def test_cache_identity_and_recovery(tmp_path, monkeypatch):
    monkeypatch.setattr(materials, "CACHE_DIR", tmp_path)
    original = cpu_baker.render
    calls = []

    def count(*args):
        calls.append(args)
        return original(*args)

    monkeypatch.setattr(cpu_baker, "render", count)

    def sample(**kwargs):
        return bake("cast_concrete", 128, backend="cpu", **kwargs)

    first = sample()
    assert first is sample()
    materials._memory.clear()
    assert first.color.tobytes() == sample().color.tobytes()
    assert len(calls) == 1
    next(tmp_path.rglob("orm.png")).write_bytes(b"incomplete")
    materials._memory.clear()
    assert first.orm.tobytes() == sample().orm.tobytes()
    assert len(calls) == 2
    for change in [
        {"seed": 1},
        {"tint": "#ffeedd"},
        {"weathering": 0.9},
        {"wetness": 0.8},
        {"tint_mask": True},
    ]:
        assert sample(**change).color.tobytes() != first.color.tobytes()
    assert len(calls) == 7


def test_fallback_without_gl(monkeypatch):
    def unavailable(**kwargs):
        raise RuntimeError("No GL context")

    monkeypatch.setattr(moderngl, "create_context", unavailable)
    a = bake("cast_concrete", 32, cache=False)
    b = bake("cast_concrete", 32, backend="cpu", cache=False)
    assert a.color.tobytes() == b.color.tobytes()
    with pytest.raises(RuntimeError, match="No GL context"):
        bake("cast_concrete", 32, backend="gpu", cache=False)


def test_gl_cpu_agreement_and_viewport_state():
    try:
        ctx = moderngl.create_context(standalone=True, require=330)
    except (RuntimeError, moderngl.Error, OSError) as exc:
        pytest.skip(f"OpenGL unavailable: {exc}")
    try:
        fbo = ctx.simple_framebuffer((82, 96))
        fbo.use()
        ctx.viewport = (3, 5, 14, 31)
        for name in CATALOG:
            gl = bake(name, 68, backend="gpu", ctx=ctx, cache=False, wetness=0.42)
            cpu = bake(name, 68, backend="cpu", cache=False, wetness=0.42)
            assert ctx.fbo is fbo and ctx.viewport == (3, 5, 14, 31)
            assert ctx.error == "GL_NO_ERROR"
            for key, img in gl.maps().items():
                a = np.asarray(img, dtype=float)
                b = np.asarray(cpu.maps()[key], dtype=float)
                # Hardware normalized integer conversion can round a half-byte
                # sample in the opposite direction to NumPy's round-to-even.
                assert np.abs(a - b).mean() <= 1, (name, key)
                np.testing.assert_array_equal(a[0], a[-1])
                np.testing.assert_array_equal(a[:, 0], a[:, -1])
    finally:
        ctx.release()
