"""Face-corner shading data in source triangle order, before glTF indexing."""

from math import ceil, cos, radians

import numpy as np

DEFAULT_CREASE = 38


def _dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def _unit(v):
    return v / np.maximum(np.sqrt(_dot(v, v)), 1e-100)[..., None]


def _crease_groups(faces, weighted, crease):
    """Connect corners only through smooth, oppositely oriented shared edges."""
    first = faces.ravel()
    next_corner = np.arange(first.size).reshape(-1, 3)[:, [1, 2, 0]].ravel()
    last = first[next_corner]
    edge = np.minimum(first, last) * (first.max() + 1) + np.maximum(first, last)
    order = edge.argsort()
    keys = edge[order]
    same = keys[:-1] == keys[1:]
    # Ignore boundaries and edges shared by three or more faces.
    pairs = np.flatnonzero(same & ~np.r_[False, same[:-1]] & ~np.r_[same[1:], False])
    a, b = order[pairs], order[pairs + 1]
    unit = _unit(weighted)
    smooth = (first[a] == last[b]) & (
        _dot(unit[a // 3], unit[b // 3]) >= cos(radians(crease)) - 1e-12
    )
    a, b = a[smooth], b[smooth]
    left = np.r_[a, next_corner[a]]
    right = np.r_[next_corner[b], b]
    # Parallel union-find: each connected face fan gets its own area sum.
    group = np.arange(first.size)
    while True:
        i, j = group[left], group[right]
        if np.array_equal(i, j):
            break
        np.minimum.at(group, np.maximum(i, j), np.minimum(i, j))
        group = group[group]
    sums = np.zeros((first.size, 3))
    np.add.at(sums, group, weighted.repeat(3, axis=0))
    normals = _unit(sums[group])
    cancelled = _dot(normals, normals) < 0.5
    if cancelled.any():
        normals[cancelled] = unit[np.flatnonzero(cancelled) // 3]
    return group, normals


def _det(uv):
    u, v = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    return u[:, 0] * v[:, 1] - v[:, 0] * u[:, 1]


def _wrap_rims(tris, groups, weighted, tile, uv, charts):
    """Unroll smooth vertical bands by arc length, keeping the cap charts flat."""
    # Two triangles per vertical quad share a diagonal. Follow the bottom
    # half-edges in winding order. Crease groups stop a run at a hard corner.
    bands = {}
    diagonal = {}
    fans = groups.reshape(-1, 3)
    for face in np.flatnonzero(weighted[:, 1] == 0):
        p = tris[face]
        for i, j, k in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
            if p[i, 1] != p[j, 1]:
                continue
            if np.array_equal(p[i, ::2], p[k, ::2]):
                other = j
            elif np.array_equal(p[j, ::2], p[k, ::2]):
                other = i
            else:
                break
            pair = tuple(sorted((fans[face, other], fans[face, k])))
            if p[k, 1] > p[i, 1]:
                bands[fans[face, i]] = (fans[face, j], face, pair, i, j)
            else:
                diagonal[pair] = face
            break
    while bands:
        start = current = next(iter(bands))
        strip = []
        while current in bands:
            current, face, pair, i, j = bands.pop(current)
            if pair not in diagonal:
                strip.clear()
                break
            strip.append((face, diagonal[pair], i, j))
        if current != start or len(strip) < 8:
            continue
        lower, upper, i, j = np.asarray(strip).T
        a, b = tris[lower, i], tris[lower, j]
        lengths = np.linalg.norm(b - a, axis=1)
        perimeter = lengths.sum()
        if perimeter < tile * 0.75:
            continue
        # Close on an integral repeat so the join is invisible to the sampler.
        u = np.r_[0, np.cumsum(lengths)] * round(perimeter / tile) / perimeter
        for faces in (lower, upper):
            left = (tris[faces, :, ::2] == a[:, None, ::2]).all(axis=-1)
            uv[faces, :, 0] = np.where(left, u[:-1, None], u[1:, None])
            charts[faces] = 6


def _box(tris, weighted, tile, rim_groups=None):
    axis = np.argmax(np.abs(weighted), axis=1)
    direction = np.sign(weighted[np.arange(len(axis)), axis])
    # Y stays vertical even on reverse-facing walls. Only U changes sign.
    x, y, z = tris.transpose(2, 0, 1)
    u = np.where((axis == 0)[:, None], -z, x) * direction[:, None]
    v = np.where((axis == 1)[:, None], -z, y)
    uv = np.stack([u, v], axis=-1) / tile
    charts = 2 * axis + (direction < 0)
    if rim_groups is not None:
        _wrap_rims(tris, rim_groups, weighted, tile, uv, charts)
    # Translation by whole tiles preserves the material while recovering
    # precision for small bevels far from the world origin.
    small = np.abs(_det(uv.astype("f4"))) <= 1e-10
    if small.any():
        uv[small] -= np.floor(uv[small, :1])
        collapsed = np.abs(_det(uv.astype("f4"))) <= 1e-10
        uv[collapsed] = ((0, 0), (0.001, 0), (0, 0.001))
    return uv.astype("f4"), charts.repeat(3)


def _atlas(vertices, faces, weighted, resolution):
    import xatlas

    uv = np.zeros((len(faces), 3, 2), dtype="f4")
    chart = np.zeros_like(faces)
    # xatlas silently drops sub-pixel slivers. Pack those separately below.
    good = np.sqrt(_dot(weighted, weighted)) > 1e-9
    if good.any():
        atlas = xatlas.Atlas()
        source = faces[good]
        atlas.add_mesh(np.ascontiguousarray(vertices, dtype="f4"), source.astype("u4"))
        packing = xatlas.PackOptions()
        packing.resolution = resolution
        packing.padding = 4
        atlas.generate(pack_options=packing)
        remap, indices, coords = atlas[0]
        # xatlas maps seam duplicates back to original vertices. Reverse a
        # possible backend face permutation without changing material order.
        original = remap[indices]
        if not np.array_equal(original, source):
            lookup = {tuple(face): i for i, face in enumerate(source)}
            indices = indices[np.argsort([lookup[tuple(face)] for face in original])]
        chart[good] = indices
        if atlas.atlas_count:
            scale = np.array([atlas.width, atlas.height])
            uv[good] = coords[indices] * (scale / scale.max())
    small = np.abs(_det(uv)) <= 1e-10
    # Reserve a guttered strip outside the normal charts for tiny CSG faces.
    count = int(small.sum())
    columns = resolution // 12
    strip = ceil(count / columns) * 12
    if strip >= resolution - 8:
        raise ValueError("Too many sliver charts for this atlas resolution")
    uv *= 1 - (strip + 8) / resolution
    uv += 4 / resolution
    if count:
        rows, cols = np.divmod(np.arange(count), columns)
        starts = np.stack([cols * 12 + 4, resolution - strip + rows * 12 + 4], axis=1)
        uv[small] = (starts[:, None] + np.array([[0, 0], [4, 0], [0, 4]])) / resolution
        chart[small] = faces.size + np.arange(3 * count).reshape(-1, 3)
    return uv, chart.ravel()


def _tangents(edges, uv, normals, groups, charts):
    coords = uv.astype("f8")
    delta = coords[:, 1:] - coords[:, :1]
    det = _det(coords)
    if np.any(np.abs(_det(uv)) <= 1e-12):
        raise ValueError("UV parameterization collapsed in float32")
    # Lengyel derivatives, accumulated within one smooth fan and UV chart.
    e, f = edges[:, 0], edges[:, 1]
    tangent = (e * delta[:, 1, 1:] - f * delta[:, 0, 1:]) / det[:, None]
    bitangent = (f * delta[:, 0, :1] - e * delta[:, 1, :1]) / det[:, None]
    key = groups + len(groups) * (2 * charts + (det < 0).repeat(3))
    _, idx = np.unique(key, return_inverse=True)
    sums = np.zeros((len(groups), 3))
    np.add.at(sums, idx, tangent.repeat(3, axis=0))
    t = sums[idx]
    t -= normals * _dot(normals, t)[:, None]
    bad = _dot(t, t) < 1e-20
    if bad.any():
        n = normals[bad]
        axis = np.eye(3)[np.argmin(np.abs(n), axis=1)]
        t[bad] = np.cross(axis, n)
    t = _unit(t)
    flipped = _dot(np.cross(normals, t), bitangent.repeat(3, axis=0)) < 0
    return np.column_stack((t, np.where(flipped, -1, 1)))


def prepare(
    vertices,
    faces,
    *,
    tile_studs=8,
    atlas=False,
    crease=DEFAULT_CREASE,
    wrap_rims=False,
    vertex_uv=None,
    corner_uv=None,
):
    """Return contiguous float32 POSITION, NORMAL, TEXCOORD_0, TANGENT arrays.

    Inputs are indexed triangles in studs. Use atlas=True for a 1024-pixel
    atlas, or atlas=2048 for a larger hero asset. No position welding occurs.
    """
    vertices = np.asarray(vertices, dtype="f8")
    faces = np.asarray(faces)
    if (
        vertices.ndim != 2
        or vertices.shape[1] != 3
        or not np.isfinite(vertices).all()
        or faces.ndim != 2
        or faces.shape[1] != 3
        or not len(faces)
        or faces.dtype.kind not in "iu"
        or faces.min() < 0
        or faces.max() >= len(vertices)
    ):
        raise ValueError("Expected finite 3D vertices and valid indexed triangles")
    if not 0 <= crease <= 180 or not np.isfinite(tile_studs) or tile_studs <= 0:
        raise ValueError(
            "Use a positive tile size and a crease between 0 and 180 degrees"
        )
    faces = faces.astype(np.int64, copy=False)
    tris = vertices[faces]
    edges = tris[:, 1:] - tris[:, :1]
    weighted = np.cross(edges[:, 0], edges[:, 1])
    if not np.all(np.any(weighted, axis=1)):
        raise ValueError("Cannot shade a zero-area triangle")
    groups, normals = _crease_groups(faces, weighted, crease)
    if corner_uv is not None:
        uv = np.asarray(corner_uv, dtype="f4")
        if uv.shape != (len(faces), 3, 2) or not np.isfinite(uv).all():
            raise ValueError("Expected a UV pair per face corner")
        # A printed cover and its page block share positions, but have distinct charts.
        _, charts = np.unique(uv.reshape(-1, 2), axis=0, return_inverse=True)
        charts = charts.ravel()
    elif vertex_uv is not None:
        # Project both sides of a closed foliage card onto the same texels.
        # Generate the tangent frame against the final atlas, including V sign.
        coords = np.asarray(vertex_uv, dtype="f4")
        if coords.shape != (len(vertices), 2) or not np.isfinite(coords).all():
            raise ValueError("Expected a UV pair per vertex")
        uv, charts = coords[faces], faces.ravel()
    elif atlas:
        uv, charts = _atlas(vertices, faces, weighted, 2048 if atlas == 2048 else 1024)
    else:
        uv, charts = _box(tris, weighted, tile_studs, groups if wrap_rims else None)
    tangents = _tangents(edges, uv, normals, groups, charts)
    output = tuple(
        np.ascontiguousarray(a, dtype="f4")
        for a in (tris.reshape(-1, 3), normals, uv.reshape(-1, 2), tangents)
    )
    if not all(np.isfinite(a).all() for a in output):
        raise ValueError("Invalid positions, UVs or shading frame")
    return output
