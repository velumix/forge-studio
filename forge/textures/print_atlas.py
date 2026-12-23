"""Small, individually addressed interior surfaces, authored at two samples per texel."""

from functools import lru_cache
from math import cos, pi, sin

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import TextureSet

# Logical pixels, origin at top left. Leave a border on every tile for filtering.
RECTS = (
    *((i * 32, 0, 32, 136) for i in range(16)),  # bindings
    (0, 136, 96, 128),
    (96, 136, 96, 128),  # menus
    (128, 264, 128, 128),
    (256, 264, 128, 128),
    (384, 264, 128, 128),
    (0, 392, 128, 120),
    (128, 392, 128, 120),  # CRT glass + header
    (192, 136, 192, 128),  # rug
    (384, 136, 128, 128),
    (0, 264, 128, 128),  # cushions
    # The stripe pattern is constant along its long axis. Store just a swatch.
    (494, 392, 18, 66),  # throw
    (494, 458, 18, 16),
    (494, 474, 18, 22),  # china + page edges
    (440, 392, 54, 112),  # circulation sign, clockwise
    (494, 496, 18, 16),  # menu reverse
    (256, 392, 184, 116),  # waterfront lithograph
)
CHINA, PAGES, CIRCULATION, LEATHER = 27, 28, 29, 30
# The five cabinet marquees share the tops of the CRT tiles (logical IDs 31–35).
WATERFRONT = 36
TITLES = (
    "THE KEYS",
    "DESIGN",
    "AVES",
    "HARBOR",
    "MANGROVES",
    "VOYAGES",
    "TIDES",
    "ATLAS",
    "LATITUDES",
    "THE SUN",
    "FORM",
    "LAGOON",
    "COAST",
    "ORCHIDS",
    "CINEMA",
    "CORAL",
)
GAMES = ("SUN RUN", "DEEP BLUE", "NOVA 7", "SKY RUSH", "TIDAL")
PALETTE = (
    "#863e32",
    "#205452",
    "#d7b88b",
    "#24374e",
    "#53482d",
    "#82312f",
    "#456967",
    "#302735",
    "#394536",
    "#cea063",
    "#862d24",
    "#246373",
    "#394455",
    "#674535",
    "#30535d",
    "#b15a42",
)
FOIL = "#ffdf99"


def extended(parts):
    return any(p.print_cell is not None and p.print_cell > WATERFRONT for p in parts)


def for_scene(parts, resolution):
    cells = frozenset(p.print_cell for p in parts if p.print_cell is not None)
    if max(cells, default=0) <= WATERFRONT:
        return bake(resolution)
    from .details import bake_detail

    return bake_detail(resolution, cells)


def rectangles(*, extended=False):
    """UV offset and scale including two pixels of bleed at the 512 grid."""
    r = np.asarray(RECTS, dtype="f4")
    r = (r + [2, 2, -4, -4]).astype("f4") / 512
    headers = r[18:23].copy()
    headers[:, 3] *= 0.2
    base = np.concatenate((r[:31], headers, r[31:]))
    if not extended:
        return base
    from .details import REGIONS

    result = np.zeros((max(REGIONS) + 1, 4), dtype="f4")
    result[:len(base)] = base / 2
    for cell, region in REGIONS.items():
        result[cell] = (np.array(region) + (2, 2, -4, -4)) / 1024
    return result


@lru_cache(maxsize=32)
def _font(size):
    return ImageFont.load_default(size=size)


def _text(draw, x, y, text, size, color, width):
    while size > 6 and draw.textlength(text, font=_font(size)) > width:
        size -= 1
    draw.text((x, y), text, anchor="mm", fill=color, font=_font(size))


def _binding(tile, i):
    d = ImageDraw.Draw(tile)
    d.rectangle((0, 0, 63, 271), PALETTE[i])
    ink = "#462d22" if i in (2, 9) else FOIL
    # Burnished headbands, alternating publisher's cartouches and library numbers.
    for x in (6, 57):
        d.line((x, 0, x, 271), "#321f1d", 2)
    if i % 3 != 1:
        for y in (15, 23, 177, 248, 256):
            d.line((6, y, 57, y), ink, 2)
    if i % 3 == 0 and i != 9:
        d.rectangle((7, 35, 56, 166), "#302626", outline=ink, width=2)
    label = Image.new("L", (128, 40))
    _text(ImageDraw.Draw(label), 64, 20, TITLES[i], 24, 255, 116)
    tile.paste(ink, (12, 36, 52, 164), label.transpose(Image.Transpose.ROTATE_270))
    d.polygon([(32, 187), (41, 198), (32, 209), (23, 198)], outline=ink, width=2)
    if i % 4 != 2:
        d.rectangle((6, 217, 57, 241), "#ede2c9")
        _text(d, 32, 229, str(303 + i * 37), 16, "#242827", 44)


def _menu(tile, i):
    d = ImageDraw.Draw(tile)
    bg = ("#852f24", "#174b4e")[i - 16]
    d.rectangle((0, 0, 191, 255), bg)
    for a in (13, 19):
        d.rectangle((a, a, 191 - a, 255 - a), outline=FOIL, width=2)
    d.line((25, 18, 25, 237), "#391d1c", 3)
    d.arc((56, 52, 144, 140), 180, 360, FOIL, 3)
    for n in range(13):
        t = pi * n / 12
        d.line(
            (100 + 13 * cos(t), 96 - 13 * sin(t), 100 + 36 * cos(t), 96 - 36 * sin(t)),
            FOIL,
            2,
        )
    for y in (96, 102, 108):
        d.line((54, y, 146, y), FOIL, 2)
    _text(d, 100, 140, "MENU", 39, FOIL, 138)
    _text(d, 100, 176, "CAFE  /  BAR", 16, FOIL, 126)
    d.polygon([(100, 194), (107, 201), (100, 208), (93, 201)], fill=FOIL)


def _game(tile, i):
    # Original low-resolution attract screens. The top stripe doubles as the marquee.
    d = ImageDraw.Draw(tile)
    ink = ("#ff9078", "#6fffee", "#ffd56a", "#8ab9ff", "#ff91c6")[i]
    d.rectangle((0, 0, 255, 255), "#091b32")
    for y in range(56, 240, 4):
        d.line((0, y, 255, y), "#192d4c", 2)
    _text(d, 128, 29, GAMES[i], 38, ink, 220)
    d.line((12, 54, 244, 54), ink, 3)
    rng = np.random.default_rng(107 + i)
    for x, y in rng.integers((10, 65), (242, 180), size=(29, 2)).tolist():
        d.rectangle((x, y, x + 2, y + 2), ink)
    if i in (0, 3):
        d.ellipse((91, 87, 165, 161), fill=ink)
        for x in range(0, 256, 16):
            y = int(rng.integers(109, 149))
            d.rectangle((x, y, x + 16, 160), "#235074")
            d.line((x + 5, y + 3, x + 5, y + 25), "#f1d788", 2)
        d.polygon(
            [(115, 147), (141, 147), (234, 232), (22, 232)],
            fill="#131b2d",
            outline=ink,
            width=4,
        )
        d.polygon(
            [(105, 181), (115, 168), (141, 168), (151, 181), (155, 201), (101, 201)],
            fill=ink,
        )
        d.rectangle((111, 179, 145, 185), "#141839")
    elif i == 2:
        for row in range(3):
            for x in range(26, 240, 36):
                y = 77 + row * 28
                d.rectangle((x - 9, y, x + 9, y + 13), ink)
                for s in (-1, 1):
                    d.rectangle((x + 5 * s - 2, y + 3, x + 5 * s + 2, y + 7), "#0e1533")
                    d.line((x + 6 * s, y + 10, x + 12 * s, y + 17), ink, 4)
        d.line((117, 143, 117, 177), "#ff573b", 4)
        d.polygon([(117, 179), (140, 209), (117, 201), (94, 209)], fill="#77feef")
    else:
        for y in range(156, 231, 18):
            points = [(x, y + int(9 * sin(x / 22 + y))) for x in range(256)]
            d.line(points, fill="#338bae", width=5)
        if i == 1:
            d.polygon(
                [
                    (58, 143),
                    (58, 100),
                    (89, 121),
                    (154, 91),
                    (204, 126),
                    (158, 153),
                    (90, 129),
                ],
                fill=ink,
            )
            d.ellipse((164, 114, 173, 123), fill="#152833")
        else:
            d.polygon([(54, 152), (191, 152), (164, 173), (82, 173)], fill=ink)
            d.polygon([(123, 72), (123, 146), (68, 146)], fill="#ffda80")
            d.polygon([(134, 88), (134, 146), (174, 146)], fill=ink)
    _text(d, 128, tile.height - 24, "INSERT COIN", 16, "#fff0b5", 140)


def _weave(tile, i):
    w, h = tile.size
    d = ImageDraw.Draw(tile)
    bg = ("#bd9668", "#c16141", "#e6cc9f", "#174c52")[i - 23]
    line = ("#63452e", "#f5c989", "#956b43", "#d1af76")[i - 23]
    d.rectangle((0, 0, w, h), bg)
    if i == 23:
        for a in (8, 15, 29, 34):
            d.rectangle((a, a, w - 1 - a, h - 1 - a), outline=line, width=3)
        for x in range(37, w - 36, 24):
            for y in (22, h - 23):
                d.polygon(
                    [(x - 6, y), (x, y - 5), (x + 6, y), (x, y + 5)], fill="#296365"
                )
    if i == 26:
        for y in (17, 22, 29, h - 30, h - 23, h - 18):
            d.line((0, y, w, y), line, 3)
    elif i == 25:
        for x in range(0, w, 46):
            for y in range(0, h, 46):
                d.polygon(
                    [(x - 20, y), (x, y - 20), (x + 20, y), (x, y + 20)],
                    outline=line,
                    width=2,
                )
                d.rectangle((x - 3, y - 3, x + 3, y + 3), line)
    else:
        # Scalloped fan weave, quiet in the rug field and bold on the rust cushion.
        a = 38 if i == 23 else 0
        motif = tile.crop((a, a, w - a, h - a))
        m = ImageDraw.Draw(motif)
        for row, y in enumerate(range(0, h + 40, 32)):
            for x in range((row % 2) * 32, w + 32, 64):
                for r in (17, 25, 32):
                    m.arc(
                        (x - r, y - r, x + r, y + r),
                        180,
                        360,
                        "#a87c56" if i == 23 else line,
                        3,
                    )
        tile.paste(motif, (a, a))


@lru_cache(maxsize=3)
def bake(resolution=512):
    art = Image.new("RGB", (1024, 1024), "#242330")
    orm = Image.new("RGB", art.size, (255, 170, 0))
    normal = Image.new("RGB", art.size, (128, 128, 255))
    glow = Image.new("RGB", art.size)
    for i, (x, y, w, h) in enumerate(RECTS):
        tile = Image.new("RGB", (w * 2, h * 2))
        if i < 16:
            _binding(tile, i)
        elif i < 18:
            _menu(tile, i)
        elif i < 23:
            _game(tile, i - 18)
        elif i <= 26:
            _weave(tile, i)
        elif i == CIRCULATION:
            tile = Image.new("RGB", (h * 2, w * 2))
            d = ImageDraw.Draw(tile)
            d.rectangle((0, 0, 223, 107), "#123942")
            d.rectangle((9, 9, 214, 98), outline=FOIL, width=2)
            _text(d, 112, 34, "LIBRARY", 19, "#f2e7d6", 185)
            _text(d, 112, 68, "CIRCULATION", 28, FOIL, 186)
            tile = tile.transpose(Image.Transpose.ROTATE_270)
        elif i == 31:
            from .waterfront import lithograph

            tile = lithograph(tile.size)
        else:
            tile.paste(
                ("#f8f2e6", "#e6d7b9", "#102032", "#5b2e21")[i - 27], (0, 0, *tile.size)
            )
            if i == PAGES:
                for col in range(7, tile.width, 5):
                    ImageDraw.Draw(tile).line((col, 0, col, tile.height), "#c6b89c", 1)
        offset = (2 * x, 2 * y)
        paint = np.array(tile)
        shading = np.empty_like(paint)
        shading[:] = (255, 172, 0)
        if i < 18:
            gold = (
                (paint[:, :, 0] > 201) & (paint[:, :, 1] > 153) & (paint[:, :, 2] < 176)
            )
            shading[gold] = (255, 85, 172)
            height = gold.astype("f4") * 0.24
        elif i < 23:
            glow.paste(tile.point(lambda v: int(v * 0.76) if v > 65 else 0), offset)
            shading[:] = (255, 54, 0)
            height = None
        elif i <= 26:
            v, u = np.indices(paint.shape[:2])
            weave = (((0 if i == 26 else u // 3) + v // 3) % 2) * 2 - 1
            paint = np.clip(paint + weave[:, :, None] * 8, 0, 255).astype("u1")
            shading[:] = (249, 224, 0)
            height = weave * 0.12
        else:
            if i == CHINA:
                shading[:] = (255, 47, 0)
            height = None
        if height is not None:
            dy, dx = np.gradient(height)
            n = np.dstack((-dx, dy, np.ones_like(dx)))
            n /= np.linalg.norm(n, axis=2, keepdims=True)
            normal.paste(Image.fromarray(np.rint((n + 1) * 127.5).astype("u1")), offset)
        art.paste(Image.fromarray(paint), offset)
        orm.paste(Image.fromarray(shading), offset)
    return TextureSet(
        *(
            im.resize((resolution, resolution), Image.Resampling.LANCZOS)
            for im in (art, normal, orm, glow)
        )
    )
