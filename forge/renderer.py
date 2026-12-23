"""Instanced architectural preview with a persistent shadow map and depth-based contact shading."""

from pathlib import Path
from random import Random

import moderngl as gl
import numpy as np

from . import sprays
from .geometry import basis, cube, cylinder, smooth_meshes, sphere, spray, wedge

GLSL = Path(__file__).parent / "glsl"
MATERIAL = {
    "Glass": 1,
    "Neon": 2,
    "Concrete": 3,
    "Wood": 4,
    "WoodPlanks": 5,
    "Brick": 6,
    "Asphalt": 7,
    "Grass": 8,
    "LeafyGrass": 9,
    "Pavement": 10,
    "Metal": 11,
    "CorrodedMetal": 11,
    "Slate": 3,
    "Limestone": 3,
    "Sandstone": 3,
}


def material_key(p):
    if p.material_id == "porcelain":
        return "print_atlas"
    if p.name == "Recessed glazing" and p.material == "Glass" and not p.transparency:
        return "windows"
    return p.material_id or p.material


def pack(parts, layers=None):
    colors = {}
    groups = {}
    cells = {"windows": 0, "decals": 0}
    for p in parts:
        if p.transparency == 1:
            continue
        key = material_key(p) if layers else ""
        layer = layers.get(key, 0) if layers else 0
        if p.preview_only and layer and key.startswith("signage_"):
            continue
        cell = 0
        if key in cells:
            cell = cells[key]
            cells[key] = (cell + 1) % (16 if key == "windows" else 4)
        if p.color not in colors:
            colors[p.color] = tuple(v / 255 for v in bytes.fromhex(p.color))
        mat = MATERIAL.get(p.material, 14)
        if key == "print_atlas" and layer:
            from .textures.details import REGIONS
            from .textures.print_atlas import CHINA

            cell = CHINA if p.material_id == "porcelain" else p.print_cell
            if cell not in range(max(REGIONS) + 1):
                raise ValueError("Missing or invalid interior print cell")
        if p.spray_cell is not None and layer:
            mat, cell = 18, p.spray_cell
            # Legacy flat cards retain their old positions and UVs. Bit 2
            # of this surface's atlas index bypasses the curved profile.
            if (
                cell in (sprays.MYRTLE, sprays.BLOOM)
                and p.triangles == sprays.TRIANGLES
            ):
                cell |= 4
        if p.name == "Room" and int(p.color[:2], 16) > 155:
            mat = 15
        if mat == 1 and any(
            s in p.name.lower()
            for s in ("water", "jet", "spray", "cascade", "pool", "stream", "ripple")
        ):
            mat = 12
        row = (
            *p.position,
            *p.size,
            *colors[p.color],
            1 - p.transparency,
            *p.rotation,
            # Five surface, seven layer and up to twelve atlas-cell bits preserve
            # the 56-byte instance format. Layer zero uses legacy shading.
            mat + 32 * layer + 4096 * cell,
        )
        # Custom crown meshes already carry their own silhouette. The
        # synthetic leaf spray belongs to the original primitive generators.
        if mat == 9 and not p.triangles:
            groups.setdefault(("Spray", False), []).append(row)
            if p.shape == "Ball":
                row = (*row[:3], *(v * 0.66 for v in p.size), *row[6:])
        shape = "Branch" if mat == 18 else p.triangles or p.shape
        groups.setdefault((shape, p.transparency > 0 or key == "decals"), []).append(
            row
        )
    result = {}
    for k, v in groups.items():
        data = np.array(v, dtype="f4")
        data[:, 10:13] *= np.float32(np.pi / 180)
        if k[0] == "Spray":
            data[:, 11] += data[:, 0] * 7.73 + data[:, 2] * 6.13
        result[k] = data
    return result


def _mesh_batches(parts):
    """Split custom meshes by physical size only at upload, including old snapshots."""
    for key, rows in parts.items():
        if not isinstance(key[0], tuple):
            yield key, rows
            continue
        sizes = rows[:, 3:6]
        if len(rows) == 1 or np.all(sizes == sizes[0]):
            yield (*key, tuple(sizes[0])), rows
            continue
        # A nonuniform stretch can turn a beveled rim into a hard edge.
        groups = {}
        for i, size in enumerate(sizes):
            groups.setdefault(tuple(size), []).append(i)
        for size, indices in groups.items():
            yield (*key, size), rows[indices]


def tiles(width=512):
    """Periodic multi-scale noise, generated once and filtered on the GPU."""
    rng = np.random.default_rng(62)
    result = np.zeros((width, width, 3), dtype="f4")
    result[:, :, 0] = rng.random((width, width), dtype="f4")
    for i in (4, 8, 16, 32, 64, 128, 256):
        u = np.arange(width, dtype="f4") * (i / width)
        a = u.astype(int)
        b = (a + 1) % i
        t = (u - a).astype("f4")
        t = t * t * (3 - 2 * t)
        lut = rng.random((i, i), dtype="f4") - 0.5
        row = lut[:, a] * (1 - t) + lut[:, b] * t
        x = row[a, :] * (1 - t[:, None]) + row[b, :] * t[:, None]
        result[:, :, 1] += x * (0.46 if i > 32 else 0.04)
        result[:, :, 2] += x * (0.36 if i <= 32 else 0.096)
    result[:, :, 1:] += 0.5
    return np.clip(result * 255, 0, 255).astype("u1")


def upload(matrix):
    return np.array(matrix.T, dtype="f4").tobytes()


def frame_first_person(eye, extent, yaw, pitch, aspect, fov_deg=70.0):
    """Build a Roblox-scale first-person perspective camera at eye position."""
    rot = basis(yaw, -pitch)
    rot[2] *= -1
    radius = max(20.0, float(np.linalg.norm(extent)) * 0.54)
    tan_half = float(np.tan(np.radians(fov_deg * 0.5)))
    slope = np.array([aspect * tan_half, tan_half], dtype="f8")
    eye = np.asarray(eye, dtype="f8")
    near = 0.25
    offset = np.zeros(2, dtype="f8")
    view = np.eye(4)
    view[:3, :3] = rot
    view[:3, 3] = -rot @ eye
    projection = np.array(
        [
            [1 / slope[0], 0, 0, 0],
            [0, 1 / slope[1], 0, 0],
            [0, 0, -1, -2 * near],
            [0, 0, -1, 0],
        ]
    )
    return projection @ view, rot, eye, near, slope, radius, offset


def frame(center, extent, yaw, pitch, aspect, zoom, pan, guide):
    rot = basis(yaw, pitch)
    rot[2] *= -1
    radius = float(np.linalg.norm(extent)) * 0.54
    slope = np.array([aspect, 1.0]) * 0.307
    distance = radius * 3.3
    for _ in range(4):
        projected = guide[:, :2] / (guide[:, 2:] + distance) / slope
        width = np.ptp(projected, axis=0)
        distance = max(radius * 1.45, distance * (0.28 + 0.72 * max(width) / 1.73))
    projected = guide[:, :2] / (guide[:, 2:] + distance) / slope
    offset = pan - zoom * 0.5 * (projected.max(axis=0) + projected.min(axis=0))
    slope /= zoom
    eye = center + distance * rot[2]
    near = 0.035 * radius
    view = np.eye(4)
    view[:3, :3] = rot
    view[:3, 3] = -rot @ eye
    projection = np.array(
        [
            [1 / slope[0], 0, -offset[0], 0],
            [0, 1 / slope[1], -offset[1], 0],
            [0, 0, -1, -2 * near],
            [0, 0, -1, 0],
        ]
    )
    return projection @ view, rot, eye, near, slope, radius, offset


def skyline(radius):
    """Distant context beyond the orbit path. Never included in model exports."""
    rng = Random(57)
    rows = []
    for ring, num in ((4.8, 42), (6.3, 61), (8.6, 77)):
        for i in range(num):
            u = (i + rng.uniform(-0.18, 0.18)) * 2 * np.pi / num
            r = radius * (ring + rng.uniform(-0.4, 0.4))
            x, z = r * np.sin(u), r * np.cos(u)
            height = radius * (
                rng.uniform(0.12, 0.62) if ring < 5 else 0.17 + rng.random() ** 2 * 1.56
            )
            w, d = radius * rng.uniform(0.28, 0.72), radius * rng.uniform(0.21, 0.65)
            color = rng.choice(
                [
                    (0.68, 0.63, 0.56),
                    (0.42, 0.49, 0.54),
                    (0.58, 0.54, 0.51),
                    (0.43, 0.41, 0.38),
                    (0.74, 0.73, 0.69),
                ]
            )
            for level, dx, dy, dz in (
                (0, w, height, d),
                (height, w * 0.48, radius * 0.047, d * 0.54),
            ):
                rows.append(
                    [x, level + dy / 2 - 0.12, z, dx, dy, dz, *color, 1, 0, 0, 0, 16]
                )
    return np.array(rows, dtype="f4")


class Mesh:
    def __init__(self, ctx, main, shadow, geometry):
        sewn = geometry.shape[1] == 9
        self.geo = ctx.buffer(geometry)
        self.vbo = ctx.buffer(reserve=56, dynamic=True)
        self.main = ctx.vertex_array(
            main,
            [
                (self.geo, "3f 3f 3f" if sewn else "3f 3f f", "point", "normal", "tone"),
                (self.vbo, "3f 3f 4f 4f /i", "center", "size", "tint", "orient"),
            ],
        )
        self.shadow = ctx.vertex_array(
            shadow,
            [
                (self.geo, "3f 24x" if sewn else "3f 16x", "point"),
                (self.vbo, "3f 3f 16x 4f /i", "center", "size", "orient"),
            ],
        )

    def update(self, rows):
        self.count = len(rows)
        if self.vbo.size < rows.nbytes:
            self.vbo.orphan(rows.nbytes)
        self.vbo.write(rows.tobytes())


class MaterialLayers:
    """Resident PBR maps owned by one context. Camera moves only rebind them."""

    names = ("albedo_array", "normal_array", "orm_array", "emissive_array")

    def __init__(self, ctx, program):
        self.ctx = ctx
        self.program = program
        self.key = None
        self.arrays = []
        for unit, name in enumerate(self.names, start=4):
            program[name].value = unit

    def use(self, ids, seed, weathering, wetness, signs):
        key = (ids, seed, weathering, wetness, signs)
        if self.key != key:
            self.key = None
            for tex in self.arrays:
                tex.release()
            self.arrays = []
            if ids:
                self._upload(ids, seed, weathering, wetness, signs)
            self.key = key
        for unit, tex in enumerate(self.arrays, start=4):
            tex.use(unit)

    def _upload(self, ids, seed, weathering, wetness, signs):
        from PIL import Image

        from .textures import canopy, decals, signage, sprays, windows
        from .textures.materials import CATALOG, PAVING, bake, tile_studs

        size = 512
        settings = np.zeros((64, 4), dtype="f4")
        if len(ids) > len(settings):
            raise ValueError("Too many unique viewport materials")
        layers = len(ids) + (3 if "print_atlas_hd" in ids else 0)
        for channels in (4, 3, 3, 3):
            self.arrays.append(self.ctx.texture_array((size, size, layers), channels))
        for i, name in enumerate(ids):
            paving = name in PAVING
            tinted = False
            if name in signs:
                text, aspect, neon = signs[name]
                maps = signage.bake(text, size, aspect=aspect, neon=neon)
                mode = 4
            elif name == "decals":
                maps = decals.bake(size)
                mode = 3
            elif name == "windows":
                maps = windows.bake(size)
                mode = 2
            elif name == "leaf_canopy":
                maps = canopy.bake(size, seed)
                tinted = True
                mode = 0
            elif name == "tree_bark":
                maps = canopy.bark(size, seed)
                tinted = True
                mode = 0
            elif name == "spray_atlas":
                maps = sprays.bake(size, seed)
                mode = 5
            elif name in ("print_atlas", "print_atlas_hd"):
                from .textures import details, print_atlas

                hd = name == "print_atlas_hd"
                rects = print_atlas.rectangles(extended=hd)
                self.program["print_rect"].write(rects.tobytes().ljust(51 * 16, b"\0"))
                maps = details.bake_detail() if hd else print_atlas.bake(size)
                mode = 7 if hd else 6
            else:
                mode = int(name == "dichroic_glass")
                tinted = "glass" not in name and not name.startswith("pool_water")
                maps = bake(
                    name,
                    resolution=size,
                    seed=seed,
                    weathering=weathering,
                    wetness=wetness if paving else 0,
                    tint_mask=tinted,
                    ctx=self.ctx,
                )
            sheltered = mode in (6, 7) or (name in CATALOG and CATALOG[name].sheltered)
            tile = {
                "tree_bark": canopy.BARK_STUDS,
                "leaf_canopy": canopy.TILE_STUDS,
            }.get(name, tile_studs(name))
            settings[i] = tile, tinted, -1 if sheltered else paving, mode
            color = (
                maps.color if maps.color.mode == "RGBA" else maps.color.convert("RGBA")
            )
            for tex, image in zip(
                self.arrays, (color, maps.normal, maps.orm, maps.emissive), strict=True
            ):
                # Images have top-left origin. The compiler maps +V to world +Y.
                # Each detailed print fits a single quadrant. Split this material
                # across four layers instead of upscaling the entire texture array.
                for page in range(4 if mode == 7 else 1):
                    x, y = (page % 2) * size, (page // 2) * size
                    pixels = (
                        image.crop((x, y, x + size, y + size)) if mode == 7 else image
                    )
                    layer = len(ids) + page - 1 if page else i
                    tex.write(
                        pixels.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes(),
                        (0, 0, layer, size, size, 1),
                    )
        self.program["material_info"].write(settings.tobytes())
        for tex in self.arrays:
            tex.build_mipmaps()
            tex.filter = (gl.LINEAR_MIPMAP_LINEAR, gl.LINEAR)
            if self.ctx.max_anisotropy > 1:
                tex.anisotropy = min(8, self.ctx.max_anisotropy)


class Renderer:
    def __init__(self, ctx):
        self.ctx = ctx
        vertex = (GLSL / "object.vert").read_text()
        self.main = ctx.program(
            vertex_shader=vertex, fragment_shader=(GLSL / "object.frag").read_text()
        )
        self.materials = MaterialLayers(ctx, self.main)
        self.shadow = ctx.program(
            vertex_shader=vertex,
            fragment_shader="""#version 330
            uniform float cut_y;
            uniform sampler2DArray albedo_array;
            in vec3 branch_uv;
            flat in int surface;
            in vec3 world;
            void main(){
                if(cut_y>0. && world.y>cut_y)discard;
                if(surface==18 && texture(albedo_array,branch_uv).a<.4)discard;
            }""",
        )
        self.shadow["albedo_array"].value = 4
        self.finish = ctx.program(
            vertex_shader="""#version 330
            out vec2 uv;
            void main(){
                uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
                gl_Position=vec4(uv*2.-1.,0.,1.);
            }""",
            fragment_shader=(GLSL / "finish.frag").read_text(),
        )
        self.quad = ctx.vertex_array(self.finish, [])
        self.depth = ctx.depth_texture((3072, 3072))
        self.depth.repeat_x = self.depth.repeat_y = False
        self.light_pass = ctx.framebuffer(depth_attachment=self.depth)
        self.quick_light = None
        self.grain = ctx.texture((512, 512), 3, tiles().tobytes())
        self.grain.build_mipmaps()
        self.grain.filter = (gl.LINEAR_MIPMAP_LINEAR, gl.LINEAR)
        self.main["grain"].value = 1
        self.main["mirror"].value = 2
        self.reflection = ctx.texture((768, 512), 4, dtype="f2")
        self.reflection.repeat_x = self.reflection.repeat_y = False
        self.reflected = ctx.framebuffer(
            [self.reflection], ctx.depth_renderbuffer((768, 512))
        )
        self.finish["grain"].value = 3
        self.finish["depths"].value = 1
        self.finish["normals"].value = 2
        self.meshes = {}
        self.geometry = {
            "Block": cube(),
            "Wedge": wedge(),
            "CornerWedge": wedge(True),
            "Cylinder": cylinder(),
            "Ball": sphere(),
            "Spray": spray(),
            # Every plant shares this one instanced shape, regardless of size.
            "Branch": smooth_meshes([(sprays.TRIANGLES, (1, 1, 0.035))])[0],
        }
        self.targets = {}
        self._source = None
        self.parts = {}
        self.last_light = None
        self.sky_radius = None

    def prepare(self, parts, rad):
        self._source = parts
        self.parts = dict(_mesh_batches(parts))
        for key in list(self.meshes):
            if (
                isinstance(key, tuple)
                and isinstance(key[0], tuple)
                and key not in self.parts
            ):
                old = self.meshes.pop(key)
                for item in (old.main, old.shadow, old.geo, old.vbo):
                    item.release()
        fresh = [
            k for k in self.parts if isinstance(k[0], tuple) and k not in self.meshes
        ]
        shaded = smooth_meshes([(k[0], k[2]) for k in fresh])
        custom = dict(zip(fresh, shaded, strict=True))
        from .arch.pillows import panel_uv

        for key in fresh:
            cell = int(self.parts[key][0, -1]) >> 12
            coords = panel_uv(cell, len(key[0]))
            if coords is not None:
                custom[key] = np.column_stack((custom[key], coords + 1)).astype("f4")
        for key, data in self.parts.items():
            if key not in self.meshes:
                self.meshes[key] = Mesh(
                    self.ctx,
                    self.main,
                    self.shadow,
                    custom[key] if isinstance(key[0], tuple) else self.geometry[key[0]],
                )
            self.meshes[key].update(data)
        if "ground" not in self.meshes:
            self.meshes["ground"] = Mesh(
                self.ctx, self.main, self.shadow, self.geometry["Block"]
            )
        self.meshes["ground"].update(
            np.array(
                [
                    [
                        0,
                        -0.526,
                        0,
                        rad * 132,
                        1,
                        rad * 132,
                        0.49,
                        0.497,
                        0.5,
                        1,
                        0,
                        0,
                        0,
                        0,
                    ]
                ],
                dtype="f4",
            )
        )
        if "city" not in self.meshes:
            self.meshes["city"] = Mesh(
                self.ctx, self.main, self.shadow, self.geometry["Block"]
            )
        if rad != self.sky_radius:
            self.meshes["city"].update(skyline(rad))
            self.sky_radius = rad
        self.last_light = None

    def light(self, center, radius, evening, night=False, cut_y=0.0, fast=False):
        key = (evening, night, cut_y, tuple(center), radius)
        if self.last_light == key and (fast or self.active_light is self.light_pass):
            return self.active_light.depth_attachment
        # A live edit invalidates the shadow map. Use a smaller one for the
        # first frame, then the normal map when the viewport refinement fires.
        if fast and self.quick_light is None:
            texture = self.ctx.depth_texture((1024, 1024))
            texture.repeat_x = texture.repeat_y = False
            self.quick_light = self.ctx.framebuffer(depth_attachment=texture)
        self.active_light = self.quick_light if fast else self.light_pass
        if night:
            axes = basis(-44, 47)
        else:
            axes = basis(-55, 18) if evening else basis(-37, 40)
        sun = np.eye(4)
        sun[:3, :3] = axes / radius
        sun[:3, 3] = -sun[:3, :3] @ center
        self.shadow["camera"].write(upload(sun))
        self.shadow["cut_y"].value = cut_y
        self.main["light"].write(upload(sun))
        self.main["sun"].value = tuple(-axes[2])
        self.main["radius"].value = radius
        self.active_light.use()
        self.active_light.clear(depth=1.0)
        for k in self.parts:
            if k[1] or k[0] == "Spray":
                continue
            mesh = self.meshes[k]
            mesh.shadow.render(instances=mesh.count)
        self.last_light = key
        return self.active_light.depth_attachment

    def buffers(self, w, h, fast):
        if fast in self.targets:
            old = self.targets[fast]
            if old.size == (w, h):
                return old
            for tex in old.color_attachments:
                tex.release()
            old.depth_attachment.release()
            old.release()
        color = self.ctx.texture((w, h), 4, dtype="f2")
        normals = self.ctx.texture((w, h), 4)
        depth = self.ctx.depth_texture((w, h))
        depth.compare_func = ""
        depth.filter = (gl.NEAREST, gl.NEAREST)
        for tex in (color, depth, normals):
            tex.repeat_x = tex.repeat_y = False
        self.targets[fast] = self.ctx.framebuffer((color, normals), depth)
        return self.targets[fast]

    def draw(self, view, target, width, height, fast):
        ctx = self.ctx
        # Lower sampling cost during continuous camera motion. Refine after a short pause.
        ratio = (
            min(1.65, (2900000 / (width * height)) ** 0.5)
            if not fast
            else min(1.0, (720000 / (width * height)) ** 0.5)
        )
        w, h = max(1, int(width * ratio)), max(1, int(height * ratio))
        buffer = self.buffers(w, h, fast)
        if getattr(view, "walk_mode", False):
            camera, rot, eye, near, slope, radius, offset = frame_first_person(
                view.walker.eye,
                view.extent,
                view.walker.yaw,
                view.walker.pitch,
                width / height,
            )
        else:
            camera, rot, eye, near, slope, radius, offset = frame(
                view.center,
                view.extent,
                view.yaw,
                view.pitch,
                width / height,
                view.zoom,
                view.pan,
                view.guide,
            )
        if view.dirty or self._source is not view.data:
            self.prepare(view.data, radius)
            self.main["fixtures"].write(view.lights.tobytes())
            self.main["lamp_colors"].write(view.lamp_colors.tobytes())
            self.main["lamp_count"].value = view.light_count
            view.dirty = False
        night = getattr(view, "night", False)
        evening = night or view.evening
        wetness = getattr(view, "wetness", None)
        weathering = getattr(view, "weathering", None)
        if wetness is None:
            wetness = view.realism.get("wetness", 0.65 if night else 0.0)
        if weathering is None:
            weathering = view.realism.get("weathering", 0.35)
        self.materials.use(
            view.material_ids, view.material_seed, weathering, wetness, view.signs
        )
        self.main["wetness"].value = wetness
        self.main["weathering"].value = weathering
        ctx.enable_only(gl.DEPTH_TEST | gl.CULL_FACE)
        cut_y = max(0.0, float(getattr(view, "cut_y", 0.0) or 0.0))
        shadows = self.light(view.center, radius, evening, night, cut_y, fast)
        self.main["eye"].value = tuple(eye)
        self.main["grid"].value = view.grid
        self.main["surroundings"].value = view.surroundings
        self.main["site"].value = tuple(view.site)
        self.main["evening"].value = evening
        self.main["night"].value = night
        self.main["cut_y"].value = cut_y
        shadows.use(0)
        self.grain.use(1)
        self.main["viewport"].value = (w, h)
        self.main["mirrorPass"].value = False
        coast = view.site[2] >= 4
        if wetness > 0 or (coast and evening):
            self.reflected.use()
            self.reflected.clear(0, 0, 0, depth=1)
            self.grain.use(2)
            ctx.front_face = "cw"
            flipped = np.eye(4)
            flipped[1, 1] = -1
            flipped[1, 3] = 1.0
            self.main["camera"].write(upload(camera @ flipped))
            self.main["mirrorPass"].value = True
            for k in self.parts:
                if not k[1] and k[0] != "Spray":
                    mesh = self.meshes[k]
                    mesh.main.render(instances=mesh.count)
            ctx.front_face = "ccw"
            self.main["mirrorPass"].value = False
            self.reflection.build_mipmaps(max_level=5)
        buffer.use()
        ctx.viewport = (0, 0, w, h)
        buffer.clear(0, 0, 0, depth=1)
        self.main["camera"].write(upload(camera))
        self.reflection.use(2)
        for k in self.parts:
            if k[1] or k[0] == "Spray":
                continue
            self.main["sectionBlock"].value = cut_y > 0 and k[0] == "Block"
            mesh = self.meshes[k]
            mesh.main.render(instances=mesh.count)
        self.main["sectionBlock"].value = False
        self.meshes["ground"].main.render(instances=1)
        if view.surroundings:
            self.meshes["city"].main.render(instances=self.meshes["city"].count)
        if ("Spray", False) in self.parts:
            ctx.disable(gl.CULL_FACE)
            spray = self.meshes["Spray", False]
            spray.main.render(vertices=6 * 88 if fast else -1, instances=spray.count)
            ctx.enable(gl.CULL_FACE)
        ctx.enable(gl.BLEND)
        ctx.blend_func = (gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA)
        buffer.depth_mask = False
        for k, data in self.parts.items():
            if not k[1]:
                continue
            mesh = self.meshes[k]
            order = np.argsort(data[:, :3] @ rot[2])
            mesh.update(data[order])
            mesh.main.render(instances=mesh.count)
        buffer.depth_mask = True
        ctx.enable_only(0)
        target.use()
        ctx.viewport = (0, 0, width, height)
        color = buffer.color_attachments[0]
        color.use(0)
        if coast or night:
            color.build_mipmaps(max_level=6)
        else:
            # Reused targets can still have the previous scene's bloom mipmaps.
            color.filter = (gl.LINEAR, gl.LINEAR)
        buffer.depth_attachment.use(1)
        buffer.color_attachments[1].use(2)
        self.grain.use(3)
        self.finish["basis"].write(upload(rot))
        self.finish["px"].value = (1 / w, 1 / h)
        self.finish["slope"].value = tuple(slope)
        self.finish["nearPlane"].value = near
        self.finish["radius"].value = radius
        self.finish["offset"].value = tuple(offset)
        self.finish["fast"].value = fast
        self.finish["evening"].value = evening
        self.finish["night"].value = night
        self.finish["coast"].value = coast
        self.quad.render(vertices=3)
