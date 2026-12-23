"""Four 512-square print pages. The exporter binds all four as one PBR set."""

from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import TextureSet, print_atlas

# A page boundary must never cross a tile. Page zero retains the base atlas.
REGIONS = {
    37: (512, 256, 264, 150),
    38: (512, 406, 304, 106),
    44: (512, 0, 256, 256),
    45: (768, 0, 256, 256),
    **{18 + i: (256 * (i % 4), 512 + 256 * (i // 4), 256, 192) for i in range(5)},
    **{31 + i: (256 * (i % 4), 704 + 256 * (i // 4), 256, 64) for i in range(5)},
    **{39 + i: (256, 768 + i * 51, 176, 51) for i in range(5)},
    **{46 + i: (512 + i * 102, 768, 102, 204) for i in range(5)},
}


@lru_cache(maxsize=3)
def _sheet(name):
    with Image.open(Path(__file__).with_name("arcade") / (name + ".png")) as source:
        return source.convert("RGB")


def _sample(name, size, index, cols, rows):
    sheet = _sheet(name)
    dx, dy = sheet.width / cols, sheet.height / rows
    x, y = index % cols * dx, index // cols * dy
    return sheet.resize(
        size, Image.Resampling.LANCZOS, box=(x + 2, y + 2, x + dx - 2, y + dy - 2)
    )


def _coin_panel(i, size):
    """Paint the small pinstriped service panel in each manufacturer's livery."""
    color = ("#ff5441", "#31c8d0", "#ffbd41", "#649fff", "#ff528a")[i]
    im = Image.new("RGB", size, "#121526")
    d = ImageDraw.Draw(im)
    w, h = size
    for offset in (5, 8):
        d.rounded_rectangle(
            (offset, offset, w - offset - 1, h - offset - 1), 4, outline=color
        )
    for s in (-1, 1):
        for j in range(3):
            x = w // 2 + s * (49 + j * 6)
            d.polygon([(x, 16), (x + 4, 16), (x - 3, 32), (x - 7, 32)], color)
    print_atlas._text(d, w // 2, h // 2, "1 PLAY   $0.25", 12, "#f7e9bc", 81)
    return im


def _arcade(cell, size):
    if cell < 23:
        # The glass is bowed and rounded. Keep scores clear of the gasket.
        art = Image.new("RGB", size, (9, 13, 20))
        inner = size[0] - 24, size[1] - 18
        art.paste(_sample("screens", inner, cell - 18, 2, 3), (12, 10))
        # Curved phosphor tube, with a falloff near the gasket and faint scanlines.
        v, u = np.indices((size[1], size[0]), dtype="f4")
        edge = (u * 2 / size[0] - 1) ** 6 + (v * 2 / size[1] - 1) ** 6
        gain = (1 - 0.19 * edge) * (1 - (v % 2) * 0.14)
        art = Image.fromarray(np.rint(np.asarray(art) * gain[..., None]).astype("u1"))
    elif cell < 36:
        art = _sample("marquees", size, cell - 31, 1, 5)
    elif cell < 44:
        art = _coin_panel(cell - 39, size)
    else:
        art = _sample("sides", size, cell - 46, 5, 1)
    lit = cell < 36
    return TextureSet(
        art,
        Image.new("RGB", size, (128, 128, 255)),
        Image.new("RGB", size, (255, 43 if lit else 122, 0)),
        art.point(lambda v: int(v * (0.92 if cell < 23 else 0.72)))
        if lit
        else Image.new("RGB", size),
    )


def _maps(texture):
    return texture.color, texture.normal, texture.orm, texture.emissive


@lru_cache(maxsize=5)
def bake_detail(resolution=1024, cells=None):
    """Omit unused illustrations so hotel-only files carry no arcade artwork."""
    from .linen import textile

    fields = [
        Image.new("RGB", (1024, 1024), v)
        for v in ((22, 21, 25), (128, 128, 255), (255, 165, 0), (0, 0, 0))
    ]
    # Books share page edges, menus share a back cover, and the ceramic tile
    # is also used by porcelain which has no print_cell until batching.
    for i, (x, y, w, h) in enumerate(print_atlas.RECTS):
        if 18 <= i < 23:
            continue
        cell = print_atlas.WATERFRONT if i == 31 else i
        if (
            cells is not None
            and cell not in cells
            and i not in (print_atlas.CHINA, print_atlas.LEATHER, print_atlas.PAGES)
        ):
            continue
        for field, base in zip(fields, _maps(print_atlas.bake()), strict=True):
            field.paste(base.crop((x, y, x + w, y + h)), (x, y))
    # Neutral matte patch for vertex-tinted static fittings batched with prints.
    fields[0].paste((255, 255, 255), (864, 304, 992, 432))
    for cell, (x, y, w, h) in REGIONS.items():
        if cells is not None and cell not in cells:
            continue
        create = textile if cell in (37, 38, 44, 45) else _arcade
        maps = create(cell, (w, h))
        for field, component in zip(fields, _maps(maps), strict=True):
            field.paste(component, (x, y))
    if resolution != 1024:
        fields = [
            f.resize((resolution, resolution), Image.Resampling.LANCZOS) for f in fields
        ]
    return TextureSet(*fields)
