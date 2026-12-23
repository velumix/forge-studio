"""Closed architectural solids in world studs, with a source index per triangle."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from manifold3d import Error, Manifold, Mesh64, OpType

from ..geometry import wedge
from ..ir import SolidVolume


@dataclass(frozen=True)
class Mesh:
    vertices: np.ndarray
    faces: np.ndarray
    sources: np.ndarray
    watertight: bool


def _mesh(vertices, faces, sources):
    """Verify closed directed edges and geometric area at glTF precision."""
    # A closed oriented sheet has each index pair once in either direction.
    # Keep seams between independent solids distinct even when positions touch.
    a = faces.astype(np.int64)
    b = np.roll(a, -1, axis=1)
    edges = np.sort((a * len(vertices) + b).ravel())
    closed = (
        len(edges) > 0
        and np.all(np.diff(edges) > 0)
        and np.array_equal(edges, np.sort((b * len(vertices) + a).ravel()))
    )
    if closed:
        packed = (vertices * 0.28).astype("f4")
        p, q, r = packed[faces].transpose(1, 0, 2)
        normal = np.cross(q - p, r - p)
        closed = np.isfinite(normal).all() and np.any(normal != 0, axis=1).all()
    return Mesh(vertices, faces, sources, bool(closed))


def _check(solid):
    status = solid.status()
    if status != Error.NoError:
        raise ValueError(f"Invalid solid topology: {status}")
    return solid


def _triangles(points):
    # The preview stores triangle soup in unit-box coordinates. Only weld
    # within one object, never across independent members of a kit.
    verts, inverse = np.unique(
        np.asarray(points, dtype="f8").reshape(-1, 3), axis=0, return_inverse=True
    )
    faces = inverse.reshape(-1, 3).astype("uint64")
    solid = _check(Manifold(Mesh64(verts, faces)))
    if solid.volume() < 0:
        solid = _check(Manifold(Mesh64(verts, faces[:, ::-1].copy())))
    return solid


@lru_cache(maxsize=12)
def _unit(shape):
    """Cache both the CSG operand and its compact indexed topology."""
    if shape == "Block":
        solid = Manifold.cube((1, 1, 1), True)
    elif shape == "Cylinder":
        # A Roblox cylinder's length is its local X axis.
        solid = Manifold.cylinder(1, 0.5, -1, 12, True).rotate((0, 90, 0))
    elif shape == "Ball":
        solid = Manifold.sphere(0.5, 8)
    elif shape in ("Wedge", "CornerWedge"):
        solid = _triangles(wedge(shape == "CornerWedge")[:, :3])
    else:
        raise ValueError(f"Missing triangulation for {shape}")
    output = _check(solid).to_mesh64()
    return solid, output.vert_properties, output.tri_verts.astype("i4")


def _rotations(volumes):
    """Match CFrame.Angles (Rx Ry Rz) with exact zeros at cardinal angles."""
    angles = np.radians([v.rotation for v in volumes])
    sine, cosine = np.sin(angles), np.cos(angles)
    for values in (sine, cosine):
        values[np.abs(values) < 1e-14] = 0
    sx, sy, sz = sine.T
    cx, cy, cz = cosine.T
    return np.array(
        [
            [cy * cz, -cy * sz, sy],
            [cx * sz + sx * sy * cz, cx * cz - sx * sy * sz, -sx * cy],
            [sx * sz - cx * sy * cz, sx * cz + cx * sy * sz, cx * cy],
        ]
    ).transpose(2, 0, 1)


def _solid(v, rotation):
    source = _triangles(v.triangles) if v.triangles else _unit(v.shape)[0]
    host = source.scale(v.size)
    if v.cutouts:
        cuts = []
        for hole in v.cutouts:
            # Work in host space so reveals stay aligned on rotated facades.
            # Extra penetration at both faces never widens the void itself.
            axis = (
                1
                if hole.kind == "StairwellCutout"
                else (0 if v.size[0] < v.size[2] else 2)
            )
            size = list(hole.size)
            size[axis] += 0.04
            if hole.rise:
                from ..solids import arch_solid

                operand = arch_solid(*size, hole.rise)
            else:
                operand = Manifold.cube(size, True)
            cuts.append(operand.translate(hole.offset))
        host = Manifold.batch_boolean([host, *cuts], OpType.Subtract)
    return host.transform(np.column_stack((rotation, v.position)))


def arched_wall(v):
    """Preview the actual cut surface without the cost of fusing a whole floor."""
    from dataclasses import replace

    raw = _check(_solid(replace(v, position=(0, 0, 0)), np.eye(3))).to_mesh64()
    local = raw.vert_properties[:, :3] / v.size
    return tuple(map(tuple, local[raw.tri_verts.ravel()].tolist()))


def _independent(volumes, rotations):
    vertices, faces, sources = [], [], []
    offset = 0
    for index, (v, rot) in enumerate(zip(volumes, rotations, strict=True)):
        if v.cutouts or v.triangles:
            mesh = _check(_solid(v, rot)).to_mesh64()
            points = mesh.vert_properties
            indices = mesh.tri_verts.astype("i4")
        else:
            _, unit, indices = _unit(v.shape)
            points = unit @ (rot * v.size).T + v.position
        vertices.append(points)
        faces.append(indices + offset)
        sources.append(np.full(len(indices), index, dtype="i4"))
        offset += len(points)
    return _mesh(
        np.concatenate(vertices), np.concatenate(faces), np.concatenate(sources)
    )


def combine(volumes: list[SolidVolume], union=True) -> Mesh:
    """Fuse host-cut solids, or keep closed independent solids in one index buffer.

    Each face in the resulting mesh references an index in the input list.
    Opening reveals inherit the enclosing host's material.
    """
    volumes = list(volumes)
    if not volumes:
        return _mesh(np.empty((0, 3)), np.empty((0, 3), "i4"), np.empty(0, "i4"))
    rotations = _rotations(volumes)
    if not union:
        return _independent(volumes, rotations)
    first = Manifold.reserve_ids(len(volumes))
    # Tag after subtraction so new faces belong to the host, not to a cutter.
    operands = [
        _solid(v, rotation).as_original(first + i)
        for i, (v, rotation) in enumerate(zip(volumes, rotations, strict=True))
    ]
    fused = Manifold.batch_boolean(operands, OpType.Add).remove_degenerates()
    mesh = _extract(fused, first, len(volumes))
    if not mesh.watertight and len(mesh.faces):
        # Mixed Mesh64 and factory operands can preserve microscopic slivers
        # which collapse in float32. Collapse edges in the closed solid, never
        # delete individual triangles and expose a hole.
        tolerance = max(1.0, np.abs(mesh.vertices).max()) * 4 * np.finfo("f4").eps
        mesh = _extract(fused.simplify(tolerance), first, len(volumes))
    return mesh


def _extract(fused, first, count):
    out = _check(fused).to_mesh64()
    # Manifold indexes runs by flattened corner count, not by triangle.
    counts = np.diff(np.asarray(out.run_index, dtype=np.int64)) // 3
    sources = np.repeat(np.asarray(out.run_original_id, dtype=np.int64) - first, counts)
    if len(sources) != len(out.tri_verts) or np.any((sources < 0) | (sources >= count)):
        raise ValueError("Lost host material provenance in the boolean union")
    return _mesh(
        out.vert_properties.copy(),
        out.tri_verts.astype("i4"),
        sources.astype("i4"),
    )
