"""Select shared material sets and bind them to glTF using identical pixel grids."""

import re
from io import BytesIO

import numpy as np
from PIL import Image

from ..arch import Building
from ..ir import InteractiveInstance
from ..textures import resolve


def _key(c):
    if c.layer == "Glazing":
        return "windows"
    if c.layer == "Trim" and c.material == "Metal":
        return "trim_sheet"
    if c.material == "decals" or re.fullmatch(r"signage_[0-9]{1,4}", c.material):
        return c.material
    return resolve(c.material)


def _png(image):
    stream = BytesIO()
    image.save(stream, "PNG", compress_level=2)
    return stream.getvalue()


ATLASES = ("windows", "trim_sheet", "decals")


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
        sources[key] = min(
            resolution, 1024 if block or atlas else resolution if key == hero else 512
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
                k.startswith("signage_"),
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
        from ..textures import decals, materials, signage, trim_sheet, windows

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
            elif key in ATLASES:
                maps = {"windows": windows, "trim_sheet": trim_sheet, "decals": decals}[
                    key
                ].bake(target)
            else:
                maps = materials.bake(
                    key,
                    target,
                    weathering=realism.get("weathering", 0.35),
                    wetness=realism.get("wetness", 0),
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
                with Image.open(self.directory / f"{key}_{channel}.png") as image:
                    if image.width != size:
                        image = Image.merge(
                            image.mode,
                            [
                                channel.resize((size, size), Image.Resampling.LANCZOS)
                                for channel in image.split()
                            ],
                        )
                    images[channel] = _png(image)
            self.cache[key, size] = images
        return self.cache[key, size]

    def compact(self, excess):
        """Budget the encoded maps before rebuilding geometry. Keep signage legible."""

        def priority(key):
            # Halve cheaper levels first. Protect small text and the main facade.
            weight = (
                4
                if key == self.hero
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
            emissiveTexture=indices["Emissive"],
            emissiveFactor=[1, 1, 1],
            extras={
                "forgeTexture": key,
                "tintMask": (key in self.tiles or key == "trim_sheet")
                and c.layer != "Glass",
            },
        )

    def coordinates(self, c, uv, tan, norm, rgba):
        key = _key(c)
        if not key:
            return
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
                    n = i % (rows * 4)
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
