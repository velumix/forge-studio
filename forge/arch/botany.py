"""Closed plant profiles and folded leaf blades for the architectural mesh path."""

from itertools import pairwise
from math import asin, atan2, cos, degrees, sin, tau
from random import Random

import numpy as np

from .. import sprays
from ..ir import SolidVolume
from ..solids import _volume


def _loft(bottom, rings, top):
    """Join equal-length rings in increasing Y with a closed fan at each end."""
    for i in range(len(rings[0])):
        j = (i + 1) % len(rings[0])
        yield bottom, rings[0][i], rings[0][j]
        yield top, rings[-1][j], rings[-1][i]
        for a, b in pairwise(rings):
            yield a[i], b[i], b[j]
            yield a[i], b[j], a[j]


def _emit(k, name, triangles, color, material="LeafyGrass"):
    # Normalize before translation so distant repeats remain instanceable.
    v = _volume(
        name,
        list(triangles),
        color,
        material,
        "SweptProfile",
        material_id={"LeafyGrass": "leaf_canopy", "Wood": "tree_bark"}.get(
            material, material
        ),
        role="foliage",
        instance_key=name,
        rotation=(0, k.yaw, 0),
    )
    v.position = k.point(*v.position)
    return k.node.add(v)


def _radial(angle, radius, y):
    return radius * cos(angle), y, radius * sin(angle)


def _branch(k, name, cell, length, width, lean, roll, color):
    """Anchor the illustrated stem to k, lean it out and fan sideways.

    Convert yaw * pitch * roll to the Rx Ry Rz convention of the scene.
    Both the shader and glTF use the same six vertices in local space.
    """
    cy, sy = k.c, k.s
    cp, sp = cos(lean), sin(lean)
    cr, sr = cos(roll), sin(roll)
    axis = sy * sp * cr - cy * sr, cp * cr, cy * sp * cr + sy * sr
    rotation = (
        degrees(atan2(sp, cy * cp)),
        degrees(asin(sy * cp)),
        degrees(atan2(-axis[0], cy * cr + sy * sp * sr)),
    )
    curved = cell == sprays.MYRTLE
    depth = (0.125 if curved else 0.038) * length
    # The painted stem starts 4% above the bottom edge. Offset along the
    # face normal so bending the card keeps that stem fixed to its branch.
    offset = 0.42 * depth if curved else 0
    front = sy * cp, -sp, cy * cp
    center = tuple(
        p + 0.46 * length * v + offset * w
        for p, v, w in zip((k.x, k.y, k.z), axis, front, strict=True)
    )
    k.node.add(
        SolidVolume(
            name,
            center,
            (width, length, depth),
            color,
            "Grass",
            "SweptProfile",
            rotation=rotation,
            role="foliage",
            material_id="spray_atlas",
            triangles=sprays.MESHES[cell],
            instance_key=name,
            spray_cell=cell,
        )
    )


def _bromeliad(k, rng, r):
    """Closed, folded leaves spiral outwards from a warm new-growth cup."""
    colors = (
        "D07C39",
        "B8A13D",
        "90A43F",
        "748D37",
        "5D802F",
        "4B7536",
        "436D38",
        "396037",
    )
    for i, tint in enumerate(colors):
        age = i / (len(colors) - 1)
        reach = r * (0.13 + 0.58 * age) * rng.uniform(0.82, 1.13)
        h = r * (0.96 - 0.54 * age) * rng.uniform(0.83, 1.09)
        w = r * rng.uniform(0.105, 0.15)
        tip = (rng.uniform(-0.14, 0.14) * r, h, reach)
        mid = 0.46 * reach
        ring = [(-w, h * 0.64, mid), (0, h * 0.60, mid - w * 0.48), (w, h * 0.64, mid)]
        _emit(
            k.at(0, 0, 0, i * 137.51),
            "Bromeliad leaf",
            _loft((0, 0, 0), [ring], tip),
            tint,
            "Grass",
        )


def _underplant(k, rng, size, kind):
    """Low ground cover around the trunk, with space to see the root flare."""
    r = min(size, 1.28)
    phase = rng.uniform(-38, 38)
    for i in range(8):
        head = k.at(0, 0, 0, phase + 45 * i + rng.uniform(-9, 9)).at(
            0, 0, rng.uniform(0.58, 0.87) * r, rng.uniform(-27, 27)
        )
        _branch(
            head,
            "Ground cover",
            sprays.MYRTLE,
            r * rng.uniform(0.85, 1.18),
            r * rng.uniform(1.18, 1.53),
            rng.uniform(0.45, 1.13),
            rng.uniform(-0.3, 0.3),
            rng.choice(("BBDDAD", "E2DEB4", "F5EACD")),
        )
    for i in range(1 if kind == "cypress" else 2):
        head = k.at(0, 0, 0, phase + 22.5 + i * 138).at(
            0, 0, 1.14 * r, rng.uniform(0, 360)
        )
        _bromeliad(head, rng, rng.uniform(0.92, 1.26) * r)


def _conifer(k, rng, size):
    """Slender cypress. The narrow opaque core supports tiers of airy shoots."""
    bark = [_radial(i * tau / 6, 0.21 * size, 0) for i in range(6)]
    _emit(
        k, "Cypress trunk", _loft((0, 0, 0), [bark], (0, 5 * size, 0)), "654935", "Wood"
    )
    crown = []
    for h, radius in ((1.08, 0.59), (3.66, 0.94), (6.8, 0.54)):
        crown.append(
            [
                _radial(
                    i * tau / 5 + h * 0.13,
                    size * radius * rng.uniform(0.9, 1.1),
                    size * h,
                )
                for i in range(5)
            ]
        )
    _emit(k, "cypress", _loft((0, 0.66 * size, 0), crown, (0, 8.7 * size, 0)), "244635")
    phase = rng.uniform(0, 360)
    for i in range(38):
        t = i / 37
        root_y = 0.46 + 7.55 * t
        height = min(9.95 - root_y, rng.uniform(2.15, 3.48))
        radius = (1 - 0.83 * t * t) * rng.uniform(0.44, 0.65)
        a = phase + 137.51 * i
        root = k.at(0, 0, 0, a).at(
            0, root_y * size, radius * size, rng.uniform(-22, 22)
        )
        width = height * rng.uniform(0.60, 0.81) * (1 - 0.52 * t**3)
        _branch(
            root,
            "Cypress sprays",
            sprays.CYPRESS,
            height * size,
            width * size,
            rng.uniform(0.13, 0.38) * (1 - t * 0.54),
            rng.uniform(-0.23, 0.23),
            rng.choice(("D3E3CF", "F9F3D1", "BDDBC4", "E3F3E5")),
        )


def _tuft(k, name, d, rng):
    """Build an open hedge rosette around a shaded heart at the junction."""
    base = k.at(0, -d * 0.29, 0)
    heart = [_radial(i * tau / 5, 0.26 * d, 0.29 * d) for i in range(5)]
    _emit(base, name, _loft((0, 0, 0), [heart], (0, d * 0.55, 0)), "244724")
    phase = rng.uniform(0, 360)
    for i in range(5):
        head = base.at(0, 0, 0, phase + 137.51 * i)
        _branch(
            head,
            name + " shoots",
            sprays.MYRTLE,
            d * rng.uniform(0.74, 1.08),
            d * rng.uniform(0.68, 1.02),
            rng.uniform(0.08, 0.42) if i < 2 else rng.uniform(0.48, 1.12),
            rng.uniform(-0.35, 0.35),
            rng.choice(("DDE4CB", "E2EDD9", "C1DBCA", "F5F2D4")),
        )


def _oak_limb(root, name, start, end, diameter, bark, rng):
    """Sweep a continuous tapered limb, keeping rings normal to the chord.

    A thick collar, crooked middle and upturned end carry the lower crown.
    Thin forks taper to a point, leaving more faces for the big boughs.
    """
    axis = end - start
    length = np.linalg.norm(axis)
    side = np.array([axis[2], 0, -axis[0]])
    side /= np.linalg.norm(side)
    down = np.cross(side, axis) / length
    swing = rng.choice((-1, 1)) * rng.uniform(0.04, 0.11)
    if name == "Bough":
        sides = 5
        profile = (
            (0, 0.80, 0, 0),
            (0.27, 0.63, swing, 0.01),
            (0.68, 0.50, 0.5 * swing, rng.uniform(0.04, 0.125)),
            (1, 0.39, 0, 0),
        )
    elif name == "Branch":
        sides = 3
        profile = ((0, 0.89, 0, 0), (0.60, 0.58, swing, 0.093))
    else:
        sides = 3
        profile = ((0, 0.55, 0, 0),)
    angles = np.arange(sides) * (tau / sides) + rng.uniform(0, tau)
    section = np.outer(np.cos(angles), side) + np.outer(np.sin(angles), down)
    rings = []
    for t, radius, sway, sag in profile:
        center = start + t * axis + length * (side * sway + down * sag)
        rings.append(center + section * (radius * diameter))
    _emit(root, name, _loft(start, rings, end), bark, "Wood")
    return center


def _oak_shoots(root, bud, diameter, count, rng, *, droop=False):
    """Fan fresh growth upward and let the smaller outer shoots trail down."""
    heading = degrees(atan2(bud[0], bud[2]))
    phase = rng.uniform(0, 360)
    for i in range(count):
        if droop:
            yaw = heading + 100 * i + rng.uniform(-65, 12)
            lean = rng.uniform(1.03, 1.42) if i else rng.uniform(1.84, 2.26)
            tint = rng.choice(("ACC596", "C4CE92", "AED0AD"))
        else:
            yaw = phase + 137.51 * i
            lean = rng.uniform(0.21, 0.54) if i == 0 else rng.uniform(0.46, 1.37)
            tint = rng.choice(("DEE5AB", "EFF1BC", "C0DFB2", "FCF9C2"))
        _branch(
            root.at(*bud, yaw),
            "Canopy shoots",
            sprays.OAK,
            diameter * rng.uniform(0.72, 1.02),
            diameter * rng.uniform(0.66, 0.98),
            lean,
            rng.uniform(-0.47, 0.47),
            tint,
        )


class _Tree:
    """Retain the shared oak generator's branching and seed sequence."""

    def __init__(self, root, rng):
        self.root = root
        self.rng = rng
        self.rings = []
        self.internodes = {}
        self.fork = self.tip = None
        self.spread = rng.uniform(1.15, 1.34)
        self.skew = rng.uniform(-0.21, 0.21)

    def _grow(self, p):
        x, y, z = p
        return np.array([x * self.spread + z * self.skew, y * 0.94, z * self.spread])

    def rod(self, name, start, end, diameter, color, material):
        start, end = self._grow(start), self._grow(end)
        if name == "Trunk":
            self.internodes[tuple(start)] = end - start

            # One continuous trunk joins the four leader segments. The lower
            # ring spreads out into fluted buttresses at the soil line.
            def ring(p, radius, flare=False):
                x, y, z = p
                points = []
                for i in range(9):
                    r = radius * (1.45 if flare and i % 2 else 1)
                    dx, _, dz = _radial(i * tau / 9, r, y)
                    points.append((x + dx, y, z + dz))
                return points

            if not self.rings:
                self.rings.append(ring(start, diameter * 0.77, True))
                self.rings.append(
                    ring((start[0], start[1] + diameter, start[2]), diameter * 0.55)
                )
            self.rings.append(ring(end, diameter * 0.48))
            if len(self.rings) == 6:
                self.leader = end
                self.bark = color
                _emit(
                    self.root, name, _loft((0, 0, 0), self.rings, end), color, material
                )
            return
        if name == "Bough":
            # Stagger branches on each trunk segment without moving the tips.
            step = self.internodes[tuple(start)]
            self.internodes[tuple(start)] = step * 0.45
            start += 0.34 * step
            _oak_limb(self.root, name, start, end, diameter, color, self.rng)
            self.fork = end
        else:
            self.tip = end
            self.bud = _oak_limb(self.root, name, start, end, diameter, color, self.rng)

    def box(self, name, x, y, z, w, h, d, color, material, **kwargs):
        # The shared tree emits two tip clusters, then the parent cluster per
        # fork. Anchor every spray on actual wood, including the five leaders.
        if self.tip is not None:
            _oak_shoots(self.root, self.tip, w, 5, self.rng)
            _oak_shoots(self.root, self.bud, w * 0.88, 2, self.rng, droop=True)
            self.tip = None
        elif self.fork is not None:
            _oak_shoots(self.root, self.fork, w, 5, self.rng)
            self.fork = None
        else:
            bud = self._grow((x, y, z))
            _oak_limb(
                self.root, "Twig", self.leader, bud, w * 0.031, self.bark, self.rng
            )
            head = self.root.at(*bud)
            core = [_radial(i * tau / 4, 0.22 * w, 0.23 * w) for i in range(4)]
            _emit(head, name, _loft((0, 0, 0), [core], (0, w * 0.50, 0)), "294726")
            _oak_shoots(self.root, bud, w * 0.93, 5, self.rng)


def plant(root, rng, kind, size, detail):
    from plugins import _landscape

    # Micro-variation is independent of the layout's random sequence.
    leaves = Random()
    leaves.setstate(rng.getstate())
    if kind == "palm":
        from .palms import plant_palm

        plant_palm(root, rng, size, detail)
    elif kind == "oak":
        _landscape.tree(_Tree(root, leaves), rng, 0, 0, 0, size)
    elif kind in ("cypress", "hedge"):
        colors = [rng.choice(("3B6032", "3A6B4E", "204331")) for _ in range(5)]
        if kind == "cypress":
            _conifer(root, leaves, size)
        else:
            for i in range(len(colors)):
                k = root.at((i - 2) * size, 0.70 * size, 0)
                _tuft(k, kind, 2.38 * size, leaves)
    else:
        raise ValueError("Unknown tree species")
    if kind in ("oak", "cypress", "palm"):
        _underplant(root, leaves, size, kind)
