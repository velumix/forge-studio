"""Shared topology and atlas addresses for closed, two-sided branch sprays."""

import numpy as np

# Two very shallow pyramids sharing their rim. Both sides map to the same
# texels, including on a grazing view. There are no edge strips to stretch.
VERTICES = np.array(
    [
        (-0.5, -0.5, 0),
        (0.5, -0.5, 0),
        (0.5, 0.5, 0),
        (-0.5, 0.5, 0),
        (0, 0, 0.5),
        (0, 0, -0.5),
    ]
)
FACES = np.array(
    [
        (0, 1, 4),
        (1, 2, 4),
        (2, 3, 4),
        (3, 0, 4),
        (1, 0, 5),
        (2, 1, 5),
        (3, 2, 5),
        (0, 3, 5),
    ],
    dtype="i4",
)
TRIANGLES = tuple(map(tuple, VERTICES[FACES.ravel()].tolist()))
MYRTLE, BLOOM, CYPRESS, OAK = range(4)

# The hibiscus has a flared lip and a recessed throat. Both faces close
# along the same rim as a leaf, so all four cells share indices and UVs.
CUP = VERTICES.copy()
CUP[:, 2] = (0.5, 0.5, 0.5, 0.5, -0.30, -0.50)
# Bow each broadleaf shoot toward the light. Swap the center vertices on
# reflection to retain the original winding and a closed back surface.
FAN = CUP.copy()
FAN[:, 2] = -CUP[[0, 1, 2, 3, 5, 4], 2]
PROFILES = (FAN, CUP, VERTICES, VERTICES)
MESHES = tuple(tuple(map(tuple, p[FACES.ravel()].tolist())) for p in PROFILES)


def uv(cell):
    """Coordinates in glTF image space, with V increasing downwards."""
    if cell not in range(4):
        raise ValueError("Expected a branch atlas cell from 0 to 3")
    return ((cell % 2 + 0.5, cell // 2 + 0.5) + VERTICES[:, :2] * (0.98, -0.98)) / 2
