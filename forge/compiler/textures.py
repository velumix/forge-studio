"""Select shared material sets and bind them to glTF using identical pixel grids."""

import re
import zlib
from io import BytesIO

import numpy as np
from PIL import Image
from PIL.PngImagePlugin import putchunk

from ..arch import Building
from ..ir import InteractiveInstance
from ..textures import resolve

# Linear-light equivalents of the extended atlas's 0.92 and 0.72 sRGB
# backlight gains. Both lit materials can reference the original color PNG.
BACKLIGHT = {"print_atlas_crt": 0.825, "print_atlas_marquee": 0.477}


def _key(c):
    if c.material in BACKLIGHT:
        return "print_atlas"
    if c.layer == "Glazing":
        return "windows"
    if c.layer == "Trim" and c.material == "Metal":
        return "trim_sheet"
    if c.material == "decals" or re.fullmatch(r"signage_[0-9]{1,4}", c.material):
        return c.material
    return resolve(c.material)


def _png(image, channel):
    """Try lossless PNG predictors without changing the RGB(A) pixel format."""

    def encode(**options):
        stream = BytesIO()
        image.save(stream, "PNG", **options)
        return stream.getvalue()

    best = encode(compress_level=7)
    # Bound the extra work to nontrivial embedded maps, never the large
    # source textures. Keep the original stream whenever it compresses better.
    if len(best) < 4096 or max(image.size) > 512 or image.info:
        return best
    if channel == "Color":
        best = min(
            best, encode(optimize=True, compress_type=zlib.Z_DEFAULT_STRATEGY), key=len
        )
    elif channel in ("Normal", "ORM"):
        # Small residuals in fine surface grain suit short Huffman codes.
        for strategy in (zlib.Z_HUFFMAN_ONLY, zlib.Z_RLE):
            best = min(best, encode(compress_type=strategy), key=len)
    if image.mode == "RGB" and (
        channel != "ORM" or len(best) < image.width * image.height // 4
    ):
        # Flat printed areas and repeating vectors can compress better with
        # PNG filter 0. Pillow writes adaptive filters, so supply raw rows
        # with one zero filter byte per scanline and reuse its RGB header.
        rows = np.zeros((image.height, 1 + 3 * image.width), dtype=np.uint8)
        rows[:, 1:] = np.asarray(image).reshape(image.height, -1)
        stream = BytesIO()
        stream.write(best[:33])  # PNG signature and IHDR, no ancillary data.
        putchunk(stream, b"IDAT", zlib.compress(rows))
        putchunk(stream, b"IEND")
        best = min(best, stream.getvalue(), key=len)
    return best


ATLASES = ("windows", "trim_sheet", "decals", "spray_atlas", "print_atlas")
MASONRY = frozenset(
    {
        "cast_concrete",
        "ashlar_limestone",
        "smooth_stucco",
        "fluted_stucco",
        "running_brick",
        "travertine",
        "smooth_plaster",
    }
)


def _patina(points, normals, rgba, amount):
    """Anchor damp stone and vertical streaks to the site, across chunk seams."""
    x, y, z = points.T
    wall = np.clip(1 - np.abs(normals[:, 1]), 0, 1)
    rain = 0.5 + 0.3 * np.cos(2.6 * x + 2.1 * z) + 0.2 * np.sin(5.3 * x - 7.7 * z)
    splash = np.exp(-np.maximum(0, y - 1) / 1.35)
    wear = amount * wall * (0.44 * splash * (0.5 + rain) + 0.15 * rain**3)
    rgba[:, :3] *= 1 - wear[:, None] * np.array([0.85, 0.93, 1])


def estimate_vram(sizes):
    """MiB for four 8 bpp maps with mip chains."""
    return round(sum(size**2 for size in sizes.values()) * 4 * 4 / 3 / 2**20, 3)


def _plan(graph, keys, resolution):
    block = sum(isinstance(b, Building) for b in graph.site.children) > 1
    hero = next(
        (k for k in graph.metadata.get("materials", {}).values() if k in keys),
        "cast_concrete" if "cast_concrete" in keys else min(keys, default=None),
    )
    sources, sizes = {}, {}
    for key in sorted(keys):
        atlas = key in ATLASES or key.startswith("signage_")
        cap = 1024 if block or atlas else resolution if key == hero else 512
        if key == "print_atlas":
            from ..textures import print_atlas

            cap = 1024 if print_atlas.extended(graph.volumes()) else 512
        sources[key] = min(
            resolution,
            512 if key in ("leaf_canopy", "spray_atlas", "tree_bark") else cap,
        )
        sizes[key] = min(sources[key], 2048 if len(keys) == 1 else 1024)
    # Prefer detail on the facade and on lettering, especially at street level.
    while estimate_vram(sizes) > (63 if block else 25):
        reducible = (k for k, n in sizes.items() if n > 256)
        key = min(
            reducible,
            default=None,
            key=lambda k: (
                k == hero,
                k.startswith("signage_") or k in ("spray_atlas", "print_atlas"),
                k in ATLASES,
                -sizes[k],
                k,
            ),
        )
        if key is None:
            break  # Report an over-budget scene even at minimum texture size.
        sizes[key] //= 2
    return sources, sizes, hero


def plan_sizes(graph, keys, resolution=2048):
    """Predict embedded dimensions without baking or writing files."""
    return _plan(graph, keys, resolution)[1]


class Textures:
    def __init__(self, graph, chunks, directory, resolution):
        from ..textures import canopy, decals, materials, signage, trim_sheet, windows

        if resolution not in (256, 512, 1024, 2048, 4096):
            raise ValueError("Choose a texture resolution from 256 through 4096")
        self.signs = {
            i.properties["texture"]: i
            for i in graph.walk()
            if isinstance(i, InteractiveInstance)
            and i.kind == "SurfaceGui"
            and "texture" in i.properties
        }
        realism = graph.metadata.get("realism", {})
        self.weathering = realism.get("weathering", 0.35)
        chunks = tuple(chunks)
        self.shared_backlight = any(c.material in BACKLIGHT for c in chunks)
        keys = list(dict.fromkeys(k for c in chunks if (k := _key(c))))
        if any(k.startswith("signage_") and k not in self.signs for k in keys):
            raise ValueError("A signed panel must provide its signage descriptor")
        self.sources, self.sizes, self.hero = _plan(graph, keys, resolution)
        directory.mkdir(parents=True, exist_ok=True)
        self.tiles = {}
        self.cache = {}
        self.directory = directory
        for key, target in self.sources.items():
            if key in self.signs:
                item = self.signs[key]
                maps = signage.bake(
                    item.properties["text"],
                    target,
                    aspect=item.size[0] / item.size[1],
                    neon=item.properties.get("neon", True),
                )
            elif key == "leaf_canopy":
                maps = canopy.bake(target, graph.seed)
                self.tiles[key] = canopy.TILE_STUDS
            elif key == "tree_bark":
                maps = canopy.bark(target, graph.seed)
                self.tiles[key] = canopy.BARK_STUDS
            elif key == "print_atlas":
                from ..textures import print_atlas

                maps = print_atlas.for_scene(graph.volumes(), target)
            elif key == "spray_atlas":
                from ..textures import sprays

                maps = sprays.bake(target, graph.seed)
            elif key in ATLASES:
                maps = {"windows": windows, "trim_sheet": trim_sheet, "decals": decals}[
                    key
                ].bake(target)
            else:
                maps = materials.bake(
                    key,
                    target,
                    weathering=self.weathering,
                    wetness=realism.get("wetness", 0) if key in materials.PAVING else 0,
                    seed=graph.seed,
                    tint_mask="glass" not in key,
                )
                self.tiles[key] = materials.tile_studs(key)
            # Preserve full-resolution sources for Studio, including constant channel maps.
            for suffix, image in maps.maps().items():
                path = directory / f"{key}_{suffix}.png"
                image.save(path, compress_level=2)

    def images(self, key):
        size = self.sizes[key]
        if (key, size) not in self.cache:
            images = {}
            for channel in ("Color", "Normal", "ORM", "Emissive"):
                if (
                    channel == "Emissive"
                    and key == "print_atlas"
                    and self.shared_backlight
                ):
                    continue
                with Image.open(self.directory / f"{key}_{channel}.png") as image:
                    if key == "architectural_glass" and channel == "Color":
                        # Opacity is already encoded per pane in COLOR_0. Keep
                        # the standalone source map intact for material users.
                        image = image.convert("RGB")
                    if image.width != size:
                        image = Image.merge(
                            image.mode,
                            [
                                channel.resize((size, size), Image.Resampling.LANCZOS)
                                for channel in image.split()
                            ],
                        )
                    images[channel] = _png(image, channel)
            self.cache[key, size] = images
        return self.cache[key, size]

    def compact(self, excess):
        """Budget the encoded maps before rebuilding geometry. Keep signage legible."""

        def priority(key):
            # Halve cheaper levels first. Protect small text and the main facade.
            weight = (
                12
                if key == "print_atlas"
                else 4
                if key in (self.hero, "spray_atlas")
                else 3
                if key in self.signs or key == "windows"
                else 1
            )
            return self.sizes[key] / weight

        changed = False
        while excess > 0:
            key = max(
                (k for k, n in self.sizes.items() if n > 256),
                key=priority,
                default=None,
            )
            if key is None:
                break
            before = sum(map(len, self.images(key).values()))
            self.sizes[key] //= 2
            excess -= before - sum(map(len, self.images(key).values()))
            changed = True
        return changed

    def estimates(self):
        # Four 8 bpp compressed maps, including a full mip chain.
        return {
            "pbr_material_sets": len(self.sizes),
            "texture_source_sizes": self.sources,
            "embedded_sizes": self.sizes,
            "texture_directory": str(self.directory),
            "estimated_vram_mb": estimate_vram(self.sizes),
            "vram_basis": "MiB at 8 bits per texel per map, four maps with mipmaps",
        }

    def bind(self, glb, mat, c):
        key = _key(c)
        if not key:
            return
        indices = {}
        for slot, data in self.images(key).items():
            if data not in glb.embedded:
                images = glb.doc.setdefault("images", [])
                textures = glb.doc.setdefault("textures", [])
                images.append(
                    {
                        "name": f"{key}_{slot}",
                        "bufferView": glb.buffer_view(data),
                        "mimeType": "image/png",
                    }
                )
                textures.append({"source": len(images) - 1})
                glb.embedded[data] = len(textures) - 1
            indices[slot] = {"index": glb.embedded[data]}
        mat["pbrMetallicRoughness"].update(
            baseColorTexture=indices["Color"],
            metallicRoughnessTexture=indices["ORM"],
            metallicFactor=1,
            roughnessFactor=1,
        )
        mat.update(
            normalTexture=indices["Normal"],
            occlusionTexture=indices["ORM"],
            extras={
                "forgeTexture": key,
                "tintMask": (key in self.tiles or key == "trim_sheet")
                and c.layer != "Glass",
            },
        )
        if c.material in BACKLIGHT:
            mat.update(
                emissiveTexture=indices["Color"],
                emissiveFactor=[BACKLIGHT[c.material]] * 3,
            )
        elif "Emissive" in indices:
            mat.update(emissiveTexture=indices["Emissive"], emissiveFactor=[1, 1, 1])

    def coordinates(self, c, uv, tan, norm, rgba):
        key = _key(c)
        if not key:
            return
        if (
            key in MASONRY
            and c.group == "Exterior"
            and not c.instances
            and self.weathering
        ):
            _patina(c.vertices[c.faces].reshape(-1, 3), norm, rgba, self.weathering)
        if key in self.signs:
            item = self.signs[key]
            from ..geometry import rotations

            axes = rotations([(0, item.properties["yaw"], 0)])[0]
            front = (norm @ axes[:, 2]) > 0.99
            local = (c.vertices[c.faces].reshape(-1, 3) - item.position) @ axes
            uv[front] = local[front, :2] / (item.size[0], -item.size[1]) + 0.5
            tan[front, :3] = axes[:, 0]
            tan[front, 3] = -1
            rgba[front, :3] = 1
        elif key in ("windows", "decals", "trim_sheet"):
            # Contiguous vertex ranges between disconnected mesh components
            # allow one band per profile, also on round and angled fittings.
            from ..textures.trim_sheet import BANDS

            high = np.maximum.accumulate(c.faces.max(axis=1))
            low = np.minimum.accumulate(c.faces.min(axis=1)[::-1])[::-1]
            splits = (np.where(high[:-1] < low[1:])[0] + 1) * 3
            for i, part in enumerate(np.split(np.arange(len(uv)), splits)):
                section = uv[part]
                lo = section.min(axis=0)
                span = np.maximum(np.ptp(section, axis=0), 1e-6)
                if key == "trim_sheet":
                    a, b = list(BANDS.values())[i % 6]
                    section[:, 1] = (
                        a + 0.003 + (b - a - 0.006) * (section[:, 1] - lo[1]) / span[1]
                    )
                else:
                    rows = 4 if key == "windows" else 2
                    n = i % (4 if key == "decals" else rows * 4)
                    directions = norm[part].round(3)
                    for axis in np.unique(directions, axis=0):
                        mask = np.all(directions == axis, axis=1)
                        if np.count_nonzero(mask) < 3:
                            continue
                        face = section[mask]
                        scale = np.maximum(np.ptp(face, axis=0), 1e-6)
                        cell = (face - face.min(axis=0)) / scale
                        if key == "windows":
                            cell[:, 1] = 1 - cell[:, 1]
                            tan[part[mask], 3] *= -1
                        section[mask] = (cell * 0.95 + 0.025 + (n % 4, n // 4)) / (
                            4,
                            rows,
                        )
                # Tiny trim features can lose precision in a narrow band.
                tri = section.reshape(-1, 3, 2)
                a, b = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
                lost = a[:, 0] * b[:, 1] == a[:, 1] * b[:, 0]
                tri[lost] = ((0, 0), (0.001, 0), (0, 0.001))
                uv[part] = section
