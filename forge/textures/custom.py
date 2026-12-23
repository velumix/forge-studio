"""Custom image-to-PBR material studio: turn any photo into a persistent Forge & Roblox PBR material.

Drop an image, get aligned Albedo + OpenGL Normal + ORM + Emissive maps registered straight
into Forge's live material catalog. Zero Substance subscription required.
"""

from __future__ import annotations

import json
import re
from contextlib import suppress
from pathlib import Path

from PIL import Image

from ..core import ROOT
from . import TextureSet
from .from_image import bake as bake_from_image

CUSTOM_DIR = ROOT / "data" / "materials"
_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,47}$")


def _slug(name: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "_", str(name or "").strip().lower()).strip("_")
    if not clean or not clean[0].isalpha():
        clean = "mat_" + clean
    clean = clean[:48]
    if not _ID_RE.fullmatch(clean):
        raise ValueError(f"Invalid material ID {name!r}.")
    return clean


def register_custom_material(
    name: str,
    image_path: str | Path,
    *,
    tile_studs: int = 8,
    roughness: float = 0.58,
    metalness: float = 0.0,
    strength: float = 3.5,
    resolution: int = 1024,
) -> dict:
    """Bake an image into a persistent 4-map PBR set and register it live in materials.CATALOG."""
    from . import materials

    mat_id = _slug(name)
    src = Path(image_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Source image not found: {src}")
    res = max(128, min(2048, int(resolution)))
    tile = max(1, min(64, int(tile_studs)))

    with Image.open(src) as img:
        square = img.convert("RGBA").resize((res, res), Image.Resampling.LANCZOS)
        # Compute average hex tint so legacy/viewport tint fallbacks stay color-faithful.
        tiny = square.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
        avg_hex = f"{tiny[0]:02X}{tiny[1]:02X}{tiny[2]:02X}"
        tex = bake_from_image(
            square,
            metalness=float(metalness),
            roughness=float(roughness),
            strength=float(strength),
        )

    dest = CUSTOM_DIR / mat_id
    dest.mkdir(parents=True, exist_ok=True)
    tex.color.convert("RGBA").save(dest / "color.png", compress_level=2)
    tex.normal.convert("RGB").save(dest / "normal.png", compress_level=2)
    tex.orm.convert("RGB").save(dest / "orm.png", compress_level=2)
    tex.emissive.convert("RGB").save(dest / "emissive.png", compress_level=2)

    meta = {
        "id": mat_id,
        "tile": tile,
        "color": avg_hex,
        "roughness": float(roughness),
        "metalness": float(metalness),
        "strength": float(strength),
        "resolution": res,
        "source": src.name,
    }
    (dest / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    # Register straight into CATALOG so Blueprints, Models, Viewport, and GLB exporter see it immediately.
    materials.CATALOG[mat_id] = materials.Material(
        tile, avg_hex, float(roughness), float(metalness), "custom", (1, 1), 0.02
    )
    return meta | {"dir": str(dest)}


def load_all_custom_materials() -> list[str]:
    """Hydrate persisted custom PBR materials into materials.CATALOG at startup."""
    from . import materials

    if not CUSTOM_DIR.is_dir():
        return []
    loaded = []
    for meta_path in sorted(CUSTOM_DIR.glob("*/meta.json")):
        with suppress(OSError, ValueError, KeyError, TypeError):
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            mat_id = meta["id"]
            if (meta_path.parent / "color.png").is_file():
                materials.CATALOG[mat_id] = materials.Material(
                    int(meta.get("tile", 8)),
                    str(meta.get("color", "CCCCCC")),
                    float(meta.get("roughness", 0.58)),
                    float(meta.get("metalness", 0.0)),
                    "custom",
                    (1, 1),
                    0.02,
                )
                loaded.append(mat_id)
    return loaded


def load_custom_textures(material_id: str, resolution: int) -> TextureSet | None:
    """Load a persisted custom PBR TextureSet resized cleanly to the requested resolution."""
    folder = CUSTOM_DIR / material_id
    if not (folder / "color.png").is_file():
        return None
    maps = []
    for name, mode in (
        ("color", "RGBA"),
        ("normal", "RGB"),
        ("orm", "RGB"),
        ("emissive", "RGB"),
    ):
        with Image.open(folder / f"{name}.png") as im:
            converted = im.convert(mode)
            if converted.size != (resolution, resolution):
                converted = converted.resize(
                    (resolution, resolution), Image.Resampling.LANCZOS
                )
            maps.append(converted.copy())
    return TextureSet(*maps)
