"""An original coastal travel print for the lobby, in two layers of colored ink."""

from math import cos, pi, sin

import numpy as np
from PIL import Image, ImageDraw


def _palm(draw, foot, crown, size):
    ink = "#103744"
    x, y = crown
    u, v = foot
    curve = [(x + (u - x) * t**1.45, y + (v - y) * t) for t in np.linspace(0, 1, 20)]
    draw.line(curve, ink, int(6 * size))
    for i, (dx, dy) in enumerate(
        (
            (-65, 36),
            (-63, -4),
            (-43, -28),
            (-9, -31),
            (34, -33),
            (71, -18),
            (79, 19),
            (62, 48),
            (31, 57),
            (-26, 60),
        )
    ):
        # Arch the rachis, then let the pinnae fall away in tapered groups.
        def spine(t, dx=dx, dy=dy, arch=19 + 4 * (i % 3)):
            return (
                x + dx * size * t,
                y + (dy * t - arch * sin(t * pi)) * size,
            )

        draw.line([spine(t) for t in np.linspace(0, 1, 24)], ink, 2)
        for t in np.linspace(0.07, 0.95, 15):
            a, b = spine(t)
            length = size * (6 + 13 * sin(t * pi)) * (1.2 - t / 2)
            draw.polygon(
                [(a, b), spine(t + 0.09), (a + dx * 0.11 * size, b + length)], ink
            )


def lithograph(size):
    """Draw at twice atlas scale so the distant windows and rigging filter cleanly."""
    paper, scarlet, sea, ink = "#fff1bc", "#d55b43", "#297483", "#173f51"
    image = Image.new("RGB", (368, 232))
    d = ImageDraw.Draw(image)
    rng = np.random.default_rng(1934)
    for y, color in (
        (0, "#489297"),
        (19, "#72acad"),
        (35, "#a4c7b7"),
        (51, "#f6cd91"),
        (86, "#ffaf77"),
        (112, "#f08059"),
    ):
        d.rectangle((0, y, 367, 231), color)
    d.ellipse((104, 46, 194, 136), paper)
    for x, y, w in ((57, 81, 80), (139, 91, 68), (198, 60, 70), (288, 42, 75)):
        d.polygon([(x, y), (x + w * 0.7, y - 3), (x + w, y)], "#fff0bc")
    for x, y in ((196, 41), (214, 36), (211, 51)):
        d.line([(x - 6, y - 2), (x, y + 1), (x + 5, y - 3)], ink, 2)
    for x in range(0, 368, 13):
        d.rectangle((x, int(rng.integers(103, 126)), x + 13, 143), "#b66555")
    # A stepped hotel tower with deep corner shadows and continuous balcony bands.
    for x, y, w in (
        (157, 106, 22),
        (182, 92, 28),
        (231, 70, 33),
        (254, 38, 34),
        (283, 62, 32),
        (312, 84, 36),
        (347, 63, 24),
    ):
        d.rectangle((x, y, x + w, 140), "#f5c184")
        d.rectangle((x + 5, y - 6, x + w - 6, y), scarlet)
        d.rectangle((x + w - 9, y, x + w, 140), ink)
        d.line((x, y, x + w, y), paper, 3)
        for j in range(y + 6, 136, 9):
            d.rectangle((x + 4, j, x + w - 10, j + 3), sea)
            d.line((x - 1, j + 5, x + w - 7, j + 5), paper, 2)
    d.line((271, 11, 271, 35), ink, 2)
    d.polygon([(271, 10), (291, 14), (271, 18)], scarlet)
    d.rectangle((0, 137, 367, 231), sea)
    for y, color in ((144, "#61abb2"), (155, "#65b6b0"), (178, "#338e9a"), (200, sea)):
        d.rectangle((0, y, 367, 231), color)
    for x, y in rng.integers((0, 139), (368, 227), size=(95, 2)).tolist():
        d.line((x, y, x + int(rng.integers(5, 35)), y), paper if x < 175 else sea, 2)
    d.polygon([(169, 178), (251, 178), (239, 187), (181, 187)], ink)
    d.line((209, 74, 209, 179), ink, 2)
    d.polygon([(205, 84), (205, 173), (161, 173)], paper)
    d.polygon([(213, 96), (246, 171), (213, 171)], "#fff9da")
    d.polygon([(180, 136), (205, 145), (205, 154), (176, 144)], scarlet)
    d.line((188, 192, 239, 192), paper, 2)
    _palm(d, (38, 228), (81, 52), 1.04)
    _palm(d, (10, 220), (28, 91), 0.75)
    d.polygon([(0, 163), (122, 217), (304, 232), (0, 232)], "#103744")
    for x, y in ((25, 180), (69, 199), (106, 212), (352, 227)):
        for i in range(-4, 5):
            length = int(rng.integers(20, 44))
            a = i * 0.33
            d.polygon(
                [
                    (x - 5, y + 6),
                    (x + sin(a) * length, y - cos(a) * length),
                    (x + 7, y + 8),
                ],
                "#103744",
            )
    return image.resize(size, Image.Resampling.LANCZOS)
