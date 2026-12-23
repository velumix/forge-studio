"""Bake the three reusable sewn-panel meshes with Blender 5.2 Cloth.

Run blender --background --factory-startup --python tools/bake_pillows.py
in a fresh Blender process. No simulation or Blender import runs inside Forge.
"""

from math import cos, sin
from pathlib import Path

import bpy
import numpy as np

out = Path(__file__).resolve().parents[1] / "forge" / "arch"
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.gravity = (0, 0, 0)


def panel(name, n, m, ofs, pres):
    vs = []
    fs = []
    index = {}
    for s in (1, -1):

        def v(x, y, s=s):
            k = (x, y, (0 if x in (0, n) or y in (0, m) else s))
            if k not in index:
                a = x / n * 2 - 1
                b = y / m * 2 - 1
                index[k] = len(vs)
                l = (1 - a * a) * (1 - b * b)
                vs.append(
                    (
                        (x - n * 0.5) * 0.025 * (1 - 0.02 * b * b) + ofs,
                        (y - m * 0.5) * 0.025 * (1 - 0.02 * a * a),
                        0.003 * sin(x / 3 + y / 2)
                        + 0.002 * cos(y / 4 - x / 3)
                        + l**0.45 * s * 0.045,
                    )
                )
            return index[k]

        for x in range(n):
            for y in range(m):
                fs.append((v(x, y), v(x + 1, y), v(x + 1, y + 1), v(x, y + 1))[::s])
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    me.update()
    ob = bpy.data.objects.new(name, me)
    sc.collection.objects.link(ob)
    md = ob.modifiers.new("Sewn", "CLOTH")
    md.collision_settings.use_collision = False
    st = md.settings
    st.quality = 6
    st.mass = 0.025
    st.air_damping = 6
    st.tension_stiffness = 33
    st.compression_stiffness = 10
    st.shear_stiffness = 8
    st.bending_stiffness = 0.17
    st.use_pressure = True
    st.uniform_pressure_force = pres * 1.6
    st.pressure_factor = 1
    ids = np.array(
        [
            [
                [
                    index[(x, y, 0 if x in (0, n) or y in (0, m) else s)]
                    for x in range(n + 1)
                ]
                for y in range(m + 1)
            ]
            for s in (1, -1)
        ]
    )
    return ob, ids, ofs


solves = [
    panel("square", 40, 40, 0, 7),
    panel("sham", 56, 36, 3, 6),
    panel("lumbar", 64, 24, 6, 8),
]

for frame in range(1, 41):
    sc.frame_set(frame)


def sample(co, n, m):
    # Increase sampling near the welt to resolve the rapid narrowing of the fill.
    def coord(count, steps):
        t = np.linspace(0, 1, count + 1)
        return np.rint(steps * (t - 0.073 * np.sin(2 * np.pi * t))).astype(int)

    low = co[:, coord(m, co.shape[1] - 1)][:, :, coord(n, co.shape[2] - 1)]
    low -= low.min(axis=(0, 1, 2))
    low /= low.max(axis=(0, 1, 2))
    return np.rint((low - 0.5) * 32000).astype("<i2")


dg = bpy.context.evaluated_depsgraph_get()
grids = {}
for (ob, ids, ofs), (nx, ny) in zip(solves, [(9, 8), (10, 8), (11, 6)], strict=True):
    me = ob.evaluated_get(dg).data
    co = np.array([tuple(v.co) for v in me.vertices])[ids] - (ofs, 0, 0)
    grids[ob.name] = sample(co, nx, ny)
np.savez_compressed(out / "cloth.npz", **grids)
