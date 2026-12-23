"""Bound volumes on a shelf. Local +Z faces the reader and Y runs up a spine."""

from math import cos, radians, sin


def _binding():
    # Two facets catch the light along the curved spine. The page block,
    # board edges, bands and lettering share a single printed atlas cell.
    ring = ((-0.5, -0.5), (-0.5, 0.475), (0, 0.5), (0.5, 0.475), (0.5, -0.5))
    base = [(x, -0.5, z) for x, z in ring]
    top = [(x, 0.5, z) for x, z in ring]
    faces = []
    for i in range(len(ring)):
        j = (i + 1) % len(ring)
        faces.extend((base[i], base[j], top[j], base[i], top[j], top[i]))
    for i in range(1, len(ring) - 1):
        faces.extend((base[0], base[i + 1], base[i], top[0], top[i], top[i + 1]))
    return tuple(faces)


_BOUND = _binding()
_PAPER_TINTS = ("FFFAEF", "FAEAD8", "E9EBE5", "E6D4BF", "FFFEF9", "F6F0DF")


def shelve(k, rng, colors, *, stack, lean):
    """Fill a 4.56 stud opening from either end, leaving space for a stack or lean."""
    detailed = k.node.metadata.get("interior_fitout")
    direction = rng.choice((-1, 1))
    cells = rng.sample(range(16), 16)

    def place(x, y, front, thickness, height, depth, angle=0):
        piece = k.box(
            "Book spine",
            direction * x,
            y,
            front - depth / 2,
            thickness,
            height,
            depth,
            rng.choice(_PAPER_TINTS if detailed else colors),
            "Plastic",
            rotation=(0, 0, direction * angle),
        )
        if detailed:
            piece.triangles = _BOUND
            piece.material_id = "print_atlas"
            piece.print_cell = cells.pop()

    # Allocate by run length so narrow folios can sit between thicker volumes
    # without generating hundreds of almost invisible filler books.
    n = rng.randint(11, 13) - (3 if stack else 1 if lean else 0)
    widths = [rng.uniform(0.58, 1.22) for _ in range(n)]
    gap = 0.014
    end = 2.25 - (1.42 if stack else 0.60 if lean else rng.uniform(0.03, 0.30))
    x = -2.25
    scale = (end - x - gap * (n - 1)) / sum(widths)
    for i, width in enumerate(widths):
        w = width * scale
        # Neighbouring volumes often share the same edition size.
        if not i or rng.random() < 0.61:
            height = rng.uniform(0.84, 1.30)
            front = rng.uniform(0.43, 0.62)
        h = height + rng.uniform(-0.02, 0.02)
        place(x + w / 2, h / 2, front, w, h, min(0.94, 0.77 * h))
        x += w + gap

    if lean:
        # The lower outside corner rests on the shelf. The upper one makes
        # contact with the previous book, just below its top edge.
        angle = rng.uniform(9, 14)
        c, s = cos(radians(angle)), sin(radians(angle))
        w, h = 0.22, h - 0.06
        place(end + (w * c + h * s) / 2, (h * c + w * s) / 2, front, w, h, 0.76, angle)
    elif stack:
        # A few horizontal returns meet cover to cover, largest at the base.
        y = 0
        for i in range(3):
            w, h = rng.uniform(0.18, 0.29), 1.23 - i * 0.095
            place(
                1.54 + rng.uniform(-0.04, 0.04),
                y + w / 2,
                0.61 - i * 0.034,
                w,
                h,
                0.92 - i * 0.05,
                -90,
            )
            y += w
