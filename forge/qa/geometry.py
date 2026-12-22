"""World-space support, obstruction and coplanar overlap checks."""

from collections import defaultdict
from math import floor

import numpy as np
from shapely import box, union_all

from ..arch import Wing
from ..geometry import part_bounds
from ..ir import Room


def _column(v):
    name = v.name.lower()
    return (
        ("column" in name or "pier" in name or "colonnade" in name)
        and "capital" not in name
        and "arris" not in name
    )


def _exempt(name):
    return any(tag in name.lower() for tag in ("balcony", "hanging", "cantilever"))


class Geometry:
    def __init__(self, graph, volumes):
        self.volumes = volumes
        self.lo, self.hi = (
            part_bounds(volumes) if volumes else (np.empty((0, 3)), np.empty((0, 3)))
        )
        self.index = {id(v): i for i, v in enumerate(volumes)}
        self.rectangles = np.column_stack(
            (self.lo[:, (0, 2)], self.hi[:, (0, 2)])
        ).tolist()
        self.obstacles = []
        self.ground = []
        self.fragments = {}
        exterior = {id(v) for v in graph.site.elements}
        inside = {id(v) for n in graph.nodes() if isinstance(n, Room) for v in n.walk()}
        for i, v in enumerate(volumes):
            column = _column(v)
            street = v.name.lower() in {
                "stone planter",
                "bench leg",
                "bench",
                "chair front leg",
                "chair back leg",
                "café stand",
                "bollard foot",
                "fluted base",
                "bench seat",
            }
            if (
                column
                or street
                or (
                    v.role == "furniture"
                    and v.name not in {"Cove strip", "Roller blind"}
                )
                or v.name.lower() in {"chair", "table", "sofa", "desk"}
            ):
                self.obstacles.append(i)
                if id(v) not in inside and (
                    column or id(v) in exterior or v.role == "furniture"
                ):
                    self.ground.append(i)

    def rect(self, i):
        return self.rectangles[i]

    def blocks(self, x, z, y, width, height, axis):
        w, d = (3.5, width / 2) if axis == 0 else (width / 2, 3.5)
        for i in self.obstacles:
            a, b, c, d0 = self.rect(i)
            if (
                a < x + w - 1e-4
                and c > x - w + 1e-4
                and b < z + d - 1e-4
                and d0 > z - d + 1e-4
                and self.lo[i, 1] < y + height - 1e-4
                and self.hi[i, 1] > y + 1e-4
            ):
                return self.volumes[i]

    def support(self, graph, report):
        # Only objects beneath the base can support it. The terrain plane is
        # Y=0, except for the SDK's implicit site pad on standalone buildings.
        base = 0 if any(v.name == "Terrain pad" for v in self.volumes) else None
        for wing in graph.nodes():
            if not isinstance(wing, Wing) or not wing.stories:
                continue
            if _exempt(wing.id) or any(
                wing.metadata.get(tag) for tag in ("balcony", "cantilever", "hanging")
            ):
                continue
            slab = wing.stories[0].slab
            if id(slab) not in self.index:
                report.error(
                    "GROUNDING",
                    wing.id,
                    "The wing has no foundation.",
                    "Restore the ground-floor slab.",
                )
                continue
            self._ground(
                self.index[id(slab)], wing.id, report, 0.2 if base is None else 0
            )
        for i in self.ground:
            v = self.volumes[i]
            if not _exempt(v.name):
                self._ground(i, v.name, report, 0)

    def _ground(self, i, label, report, datum):
        a, b, c, d = self.rect(i)
        y = self.lo[i, 1]
        if y <= datum + 0.05001:
            return
        lo, hi = self.lo, self.hi
        span = (
            (hi[:, 0] > a + 1e-4)
            & (lo[:, 0] < c - 1e-4)
            & (hi[:, 2] > b + 1e-4)
            & (lo[:, 2] < d - 1e-4)
            & (lo[:, 1] < y - 1e-5)
        )
        support = max(datum, hi[span, 1].max(initial=0))
        if y > support + 0.05001:
            gap = round(float(y - support), 4)
            report.error(
                "GROUNDING",
                label,
                f"Base floats {gap:g} studs above support.",
                f"Drop {label!r} by {gap:g} studs or extend a pier.",
                delta_y=-gap,
            )

    def _boxes(self, i):
        v = self.volumes[i]
        if not v.cutouts:
            return [(self.lo[i].tolist(), self.hi[i].tolist())]
        if i not in self.fragments:
            pieces = list(v.pieces())
            self.fragments[i] = []
            if pieces:
                low, high = part_bounds(pieces)
                self.fragments[i] = list(zip(low.tolist(), high.tolist(), strict=True))
        return self.fragments[i]

    def _hidden(self, axis, side, plane, u, t, x0, x1, y0, y1):
        """A shared seam inside a larger opaque solid cannot flicker."""
        lo, hi = self.lo, self.hi
        probe = plane + (0.0002 if side else -0.0002)
        cover = (
            (lo[:, axis] < probe)
            & (hi[:, axis] > probe)
            & (lo[:, u] < x1)
            & (hi[:, u] > x0)
            & (lo[:, t] < y1)
            & (hi[:, t] > y0)
        )
        covered = []
        for i in np.flatnonzero(cover):
            v = self.volumes[i]
            if (
                v.shape == "Block"
                and not v.transparency
                and all(abs(a % 90) < 1e-5 for a in v.rotation)
            ):
                for a, b in self._boxes(i):
                    if not a[axis] < probe < b[axis]:
                        continue
                    x, z, X, Z = a[u], a[t], b[u], b[t]
                    if (
                        x <= x0 + 1e-4
                        and z <= y0 + 1e-4
                        and X >= x1 - 1e-4
                        and Z >= y1 - 1e-4
                    ):
                        return True
                    if x < x1 and z < y1 and X > x0 and Z > y0:
                        covered.append(box(x - 1e-4, z - 1e-4, X + 1e-4, Z + 1e-4))
        if len(covered) > 1:
            return union_all(covered).covers(box(x0, y0, x1, y1))
        return False

    def coplanar(self, graph, report):
        # Hash like-facing planes. Opposing, touching faces are ordinary
        # construction joints. Cut walls need their actual residual faces.
        faces = defaultdict(list)
        for i, v in enumerate(self.volumes):
            if v.shape != "Block" or any(abs(a % 90) > 1e-5 for a in v.rotation):
                continue
            for low, high in self._boxes(i):
                for axis, u, t in ((0, 1, 2), (1, 0, 2), (2, 0, 1)):
                    for side, plane in enumerate((low[axis], high[axis])):
                        layer = floor(plane / 0.015)
                        for j in (layer, layer - 1, layer + 1):
                            for p, x0, x1, y0, y1, other in faces.get(
                                (axis, side, j), ()
                            ):
                                if (
                                    other.material_id == v.material_id
                                    or abs(plane - p) >= 0.015 - 1e-6
                                ):
                                    continue
                                if (
                                    x1 <= low[u] + 1e-4
                                    or high[u] <= x0 + 1e-4
                                    or y1 <= low[t] + 1e-4
                                    or high[t] <= y0 + 1e-4
                                ):
                                    continue
                                outside = max(plane, p) if side else min(plane, p)
                                if self._hidden(
                                    axis,
                                    side,
                                    outside,
                                    u,
                                    t,
                                    max(x0, low[u]),
                                    min(x1, high[u]),
                                    max(y0, low[t]),
                                    min(y1, high[t]),
                                ):
                                    continue
                                direction = "XYZ"[axis]
                                report.warn(
                                    "Z_FIGHTING",
                                    graph.id,
                                    f"{other.name} and {v.name} overlap on {direction}={plane:.3f}.",
                                    f"Offset {v.name} by 0.02 studs along {direction}.",
                                    pair=[other.name, v.name],
                                    axis=direction,
                                )
                                return
                        faces[axis, side, layer].append(
                            (plane, low[u], high[u], low[t], high[t], v)
                        )
