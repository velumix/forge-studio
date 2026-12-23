"""Shared shape transforms and reusable meshes. Position, normal, and leaf tint."""

from math import cos, pi, radians, sin, tau

import numpy as np


def basis(yaw, pitch):
    a, b = radians(yaw), radians(pitch)
    right = np.array([cos(a), 0, -sin(a)])
    back = np.array([sin(a) * cos(b), sin(b), cos(a) * cos(b)])
    return np.array([right, np.cross(back, right), -back])


def rotations(angles):
    x, y, z = np.asarray(angles, dtype="f4").T * np.float32(pi / 180)
    sx, sy, sz = np.sin([x, y, z])
    cx, cy, cz = np.cos([x, y, z])
    return np.array(
        [
            [cy * cz, -cy * sz, sy],
            [cx * sz + sx * sy * cz, cx * cz - sx * sy * sz, -sx * cy],
            [sx * sz - cx * sy * cz, sx * cz + cx * sy * sz, cx * cy],
        ]
    ).transpose(2, 0, 1)


def part_bounds(parts):
    position = np.array([p.position for p in parts])
    size = np.array([p.size for p in parts])
    rot = rotations([p.rotation for p in parts])
    half = (np.abs(rot) * size[:, None, :]).sum(axis=2) / 2
    cylinder = np.array([p.shape == "Cylinder" for p in parts])
    axis = np.clip(np.abs(rot[cylinder, :, 0]), 0, 1)
    half[cylinder] = 0.5 * (
        axis * size[cylinder, 0:1] + np.sqrt(1 - axis * axis) * size[cylinder, 1:2]
    )
    ball = np.array([p.shape == "Ball" for p in parts])
    half[ball] = size[ball] / 2
    low, high = position - half, position + half
    for i, p in enumerate(parts):
        if p.shape in ("Wedge", "CornerWedge", "Mesh"):
            points = (mesh_for(p.shape, p.triangles)[:, :3] * size[i]) @ rot[
                i
            ].T + position[i]
            low[i], high[i] = points.min(axis=0), points.max(axis=0)
    return low, high


def bounds(parts):
    lo, hi = part_bounds(parts)
    return lo.min(axis=0), hi.max(axis=0)


def frame_guide(lo, hi, center, default):
    # Find the supporting corner along each direction without expanding every box.
    axes = basis(*default)
    points = []
    for slope in (0.04, 0.16, 0.28, 0.34, 0.5, 0.8, 1.6):
        for direction in (axes[0], -axes[0], axes[1], -axes[1]):
            d = direction - slope * axes[2]
            x, y, z = (hi[:, i] if d[i] >= 0 else lo[:, i] for i in range(3))
            j = (x * d[0] + y * d[1] + z * d[2]).argmax()
            points.append([x[j], y[j], z[j]])
    return (np.array(points) - center) @ axes.T


def triangle_mesh(triangles):
    points = np.asarray(triangles, dtype="f4").reshape(-1, 3, 3)
    normals = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    normals /= np.maximum(1e-15, np.linalg.norm(normals, axis=1, keepdims=True))
    return np.column_stack(
        (points.reshape(-1, 3), np.repeat(normals, 3, axis=0), np.ones(len(points) * 3))
    ).astype("f4")


def smooth_meshes(meshes):
    """Shade new custom meshes together, using the GLB crease angle in studs."""
    if not meshes:
        return []
    from .compiler.uv import DEFAULT_CREASE, _crease_groups

    triangles, sizes = zip(*meshes, strict=True)
    lengths = np.array([len(t) for t in triangles])
    points = np.concatenate([np.asarray(t, dtype="f8") for t in triangles])
    solid = np.repeat(np.arange(len(meshes)), lengths)
    scales = np.asarray(sizes, dtype="f8")[solid]
    # Weld identical positions within each solid only. Canonicalize signed
    # zeros before comparing four float64 values as a single binary key.
    keys = np.column_stack((solid, points))
    keys[keys == 0] = 0
    _, indices = np.unique(keys.view("V32").ravel(), return_inverse=True)
    xyz = (points * scales).reshape(-1, 3, 3)
    weighted = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
    _, normals = _crease_groups(indices.reshape(-1, 3), weighted, DEFAULT_CREASE)
    # object.vert applies inverse scale to normals in the shared unit-box VBO.
    normals *= scales
    normals /= np.maximum(1e-15, np.linalg.norm(normals, axis=1, keepdims=True))
    data = np.column_stack((points, normals, np.ones(len(points)))).astype("f4")
    return np.split(data, np.cumsum(lengths)[:-1])


def wedge(corner=False):
    # Both Roblox ramps have their highest point on +Z.
    pts = (
        np.array(
            [[-1, -1, -1], [1, -1, -1], [1, -1, 1], [-1, -1, 1], [1, 1, 1], [-1, 1, 1]]
        )
        * 0.5
    )
    faces = [(0, 1, 2), (2, 3, 0), (1, 4, 2), (0, 4, 1), (2, 4, 3)]
    faces += [(0, 3, 4)] if corner else [(0, 5, 4), (0, 3, 5), (3, 4, 5)]
    return triangle_mesh(pts[np.array(faces)])


def mesh_for(shape, triangles=()):
    if triangles:
        return triangle_mesh(triangles)
    if shape == "Wedge" or shape == "CornerWedge":
        return wedge(shape == "CornerWedge")
    return {"Block": cube, "Cylinder": cylinder, "Ball": sphere}[shape]()


def cube():
    vertices = []
    for i in range(3):
        for sign in (-1, 1):
            normal = np.eye(3)[i] * sign
            for a, b in ((-1, -1), (1, -1), (1, 1), (1, 1), (-1, 1), (-1, -1)):
                pos = normal.copy()
                pos[(i + 1) % 3], pos[(i + 2) % 3] = a * sign, b
                vertices.append([*(pos * 0.5), *normal, 1])
    return np.array(vertices, dtype="f4")


def cylinder(steps=32):
    vertices = []
    for i in range(steps):
        a, b = i * tau / steps, (i + 1) * tau / steps
        for sign in (-1, 1):
            c, d = (a, b) if sign == 1 else (b, a)
            vertices.extend(
                [
                    [sign * 0.5, y, z, sign, 0, 0, 1]
                    for y, z in [
                        (0, 0),
                        (0.5 * cos(c), 0.5 * sin(c)),
                        (0.5 * cos(d), 0.5 * sin(d)),
                    ]
                ]
            )
        for x, u in ((-0.5, a), (-0.5, b), (0.5, b), (0.5, b), (0.5, a), (-0.5, a)):
            vertices.append([x, 0.5 * cos(u), 0.5 * sin(u), 0, cos(u), sin(u), 1])
    return np.array(vertices, dtype="f4")


def sphere(steps=16):
    vertices = []
    for i in range(steps):
        a, b = i * tau / steps, (i + 1) * tau / steps
        for j in range(steps // 2):
            c, d = j * tau / steps - pi / 2, (j + 1) * tau / steps - pi / 2
            for u, v in ((a, c), (a, d), (b, d), (b, d), (b, c), (a, c)):
                p = np.array([cos(u) * cos(v), sin(v), sin(u) * cos(v)])
                vertices.append([*(p * 0.5), *p, 1])
    return np.array(vertices, dtype="f4")


def spray(leaves=340):
    """A cluster of small tilted leaf blades. Reused on each foliage volume."""
    rng = np.random.default_rng(114)
    n = rng.standard_normal((leaves, 3))
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    center = n * rng.uniform(0.24, 0.646, (leaves, 1))
    u = np.cross(n, rng.standard_normal((leaves, 3)))
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    v = np.cross(n, u)
    shade = rng.uniform(0.44, 1.4, (leaves, 1)) * (1 + 0.28 * n[:, 1:2])
    normal = n + 0.34 * u
    v = v * 0.76 + n * 0.4
    l = rng.uniform(0.05, 0.15, (leaves, 1))
    blades = []
    for x, y in ((-1, 0), (0.3, -0.52), (1, 0), (1, 0), (0.3, 0.52), (-1, 0)):
        blades.append(
            np.hstack([center + (x * u + y * v) * l, normal, shade * (1 + x * 0.15)])
        )
    return np.stack(blades, axis=1).reshape(-1, 7).astype("f4")
