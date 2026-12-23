"""Stud-calibrated architectural surfaces and a bounded content-addressed cache."""

import hashlib
import json
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from PIL import Image

from ..core import ROOT
from . import TextureSet


@dataclass(frozen=True)
class Material:
    tile: int
    color: str
    roughness: float
    metalness: float
    pattern: str
    grid: tuple[int, int]
    relief: float  # maximum nominal geometric relief, in studs
    alpha: float = 1
    sheltered: bool = False  # omit exterior rain streaks and splashback


CATALOG = {
    "running_brick": Material(8, "AE5B41", 0.63, 0, "bond", (6, 14), 0.025),
    "flemish_brick": Material(8, "9E5340", 0.69, 0, "flemish", (4, 12), 0.026),
    "ashlar_limestone": Material(12, "D1BD9D", 0.70, 0, "ashlar", (4, 8), 0.012),
    "travertine": Material(10, "D4BE97", 0.57, 0, "stone", (10, 105), 0.005),
    "cast_concrete": Material(12, "A8A69E", 0.8, 0, "formed", (3, 4), 0.012),
    "cmu_block": Material(8, "A6A29A", 0.88, 0, "bond", (4, 8), 0.029),
    "smooth_stucco": Material(8, "E0D5C3", 0.82, 0, "stucco", (34, 20), 0.004),
    "fluted_stucco": Material(6, "DCCDB7", 0.76, 0, "flute", (14, 1), 0.047),
    "terracotta_ribbed": Material(6, "B65A40", 0.44, 0, "flute", (20, 1), 0.024),
    "clapboard_siding": Material(8, "BBB4A1", 0.66, 0, "siding", (1, 10), 0.045),
    "standing_seam_metal": Material(8, "6C7D82", 0.39, 0.88, "seam", (6, 1), 0.045),
    "patina_copper": Material(8, "B16B44", 0.28, 0.92, "copper", (5, 1), 0.034),
    "clay_barrel_tile": Material(6, "B5583C", 0.67, 0, "barrel", (8, 6), 0.1),
    "asphalt_road": Material(16, "565355", 0.85, 0, "road", (2, 1), 0.011),
    "limestone_paver": Material(10, "BAAE98", 0.74, 0, "tile", (5, 5), 0.025),
    "terrazzo_cream": Material(
        8, "D6C3A3", 0.19, 0, "chips", (2, 2), 0.004, sheltered=True
    ),
    "walnut_veneer": Material(
        6, "875438", 0.36, 0, "veneer", (1, 1), 0.003, sheltered=True
    ),
    "hardwood_oak": Material(
        8, "AE7949", 0.42, 0, "wood", (3, 16), 0.009, sheltered=True
    ),
    "herringbone_wood": Material(
        6, "9D643E", 0.39, 0, "chevron", (4, 16), 0.009, sheltered=True
    ),
    "subway_tile": Material(
        4, "CBD8D0", 0.18, 0, "bond", (4, 8), 0.012, sheltered=True
    ),
    "smooth_plaster": Material(
        8, "E0DAD1", 0.82, 0, "stucco", (14, 16), 0.002, sheltered=True
    ),
    "brushed_brass": Material(4, "D1A055", 0.30, 0.95, "brush", (7, 360), 0.0016),
    "anodized_bronze": Material(4, "89674E", 0.34, 0.9, "brush", (4, 240), 0.0013),
    "blackened_steel": Material(4, "504E50", 0.44, 0.88, "brush", (18, 180), 0.0026),
    "champagne_aluminum": Material(4, "D5BFA1", 0.26, 0.96, "brush", (5, 460), 0.0011),
    "veined_marble": Material(
        10, "DCD9D3", 0.16, 0, "marble", (3, 2), 0.004, sheltered=True
    ),
    "glazed_ceramic_tile": Material(
        4, "307A72", 0.12, 0, "tile", (5, 5), 0.009, sheltered=True
    ),
    "shou_sugi_ban": Material(6, "474342", 0.66, 0, "char", (8, 1), 0.017),
    "woven_carpet": Material(
        4, "A45749", 0.91, 0, "weave", (64, 64), 0.0034, sheltered=True
    ),
    "architectural_glass": Material(
        8, "87B2BE", 0.07, 0.05, "glass", (3, 2), 0.002, 0.34
    ),
    "fluted_frosted_glass": Material(
        4, "B6D4D6", 0.3, 0.04, "flute", (24, 1), 0.018, 0.69
    ),
    "stained_leaded_glass": Material(
        8, "CF956F", 0.1, 0, "leaded", (4, 4), 0.021, 0.65
    ),
    "dichroic_glass": Material(8, "72B6CF", 0.1, 0.35, "dichroic", (2, 1), 0.003, 0.54),
    "pool_water_caustic": Material(
        8, "3397AA", 0.06, 0.02, "water", (6, 6), 0.026, 0.71
    ),
}
PATTERNS = tuple(dict.fromkeys(m.pattern for m in CATALOG.values()))
# Only exposed paving and flat roof finishes collect standing water.
PAVING = frozenset(
    ("asphalt_road", "limestone_paver", "cast_concrete", "standing_seam_metal")
)
CACHE_DIR = ROOT / "data" / "texture_cache"
_VERSION = 6
_memory = OrderedDict()
_lock = Lock()
_MAPS = ("color", "normal", "orm", "emissive")


def tile_studs(material_id):
    return CATALOG[material_id].tile if material_id in CATALOG else 8


def _remember(path, result):
    if result.color.width > 2048:
        return
    with _lock:
        _memory[path] = result
        _memory.move_to_end(path)
        # Pillow stores four bytes per pixel even for RGB images.
        while sum(x.color.width**2 * 16 for x in _memory.values()) > 64 * 1024**2:
            _memory.popitem(last=False)


def _cached(path, size):
    with _lock:
        if path in _memory:
            _memory.move_to_end(path)
            return _memory[path]
    if not path.is_dir():
        return None
    images = []
    try:
        for name in _MAPS:
            with Image.open(path / (name + ".png")) as im:
                if im.size != (size, size) or im.mode != (
                    "RGBA" if name == "color" else "RGB"
                ):
                    return None
                images.append(im.copy())
    except (OSError, ValueError):
        return None
    result = TextureSet(*images)
    _remember(path, result)
    return result


def _store(path, result):
    _remember(path, result)
    path.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path) as pending:
        for name in _MAPS:
            file = Path(pending) / (name + ".png")
            getattr(result, name).save(file, compress_level=1)
            file.replace(path / file.name)


def bake(
    material_id,
    resolution=2048,
    *,
    tint=None,
    seed=42,
    weathering=0.35,
    wetness=0,
    tint_mask=False,
    backend="auto",
    cache=True,
    ctx=None,
) -> TextureSet:
    """Return a seamless, aligned PBR set. Treat shared cache hits as read-only."""
    if material_id not in CATALOG:
        from .custom import load_all_custom_materials

        load_all_custom_materials()
    if material_id not in CATALOG:
        raise ValueError(f"Unknown architectural material {material_id!r}")
    if type(resolution) is not int or not 8 <= resolution <= 4096:
        raise ValueError("Use a square texture size between 8 and 4096 pixels")
    if not 0 <= weathering <= 1 or not 0 <= wetness <= 1:
        raise ValueError("Weathering and wetness must be within 0–1")
    if backend not in ("auto", "cpu", "gpu") or type(seed) is not int:
        raise ValueError("Choose auto, cpu or gpu and provide an integer seed")
    mat = CATALOG[material_id]
    if mat.pattern == "custom":
        from .custom import load_custom_textures

        custom_set = load_custom_textures(material_id, resolution)
        if custom_set is not None:
            return custom_set
    rgb = bytes.fromhex(
        (mat.color if tint is None or tint_mask else tint).removeprefix("#")
    )
    if len(rgb) != 3:
        raise ValueError("Tint must be a six-digit hexadecimal color")
    key = (
        _VERSION,
        material_id,
        resolution,
        rgb.hex(),
        seed,
        float(weathering),
        float(wetness),
        tint_mask,
        backend,
    )
    path = CACHE_DIR / hashlib.sha256(json.dumps(key).encode()).hexdigest()[:24]
    if cache and (hit := _cached(path, resolution)) is not None:
        return hit
    args = (
        mat,
        resolution,
        tuple(c / 255 for c in rgb),
        seed & 0x7FFFFFFF,
        weathering,
        wetness,
        tint_mask,
    )
    result = None
    if backend != "cpu":
        from . import gpu_baker

        result = gpu_baker.render(*args, ctx=ctx, required=backend == "gpu")
    if result is None:
        from . import cpu_baker

        result = cpu_baker.render(*args)
    if cache:
        _store(path, result)
    return result
