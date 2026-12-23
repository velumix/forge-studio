"""Detect genuinely interchangeable opaque geometry, including material and tint."""

from collections import defaultdict


def candidates(volumes):
    groups = defaultdict(list)
    for v in volumes:
        if (
            v.instance_key
            # Tiny leaf cards share site-wide batches.
            # A per-instance UV cell is not part of a glTF mesh transform.
            and v.spray_cell is None
            and v.print_cell is None
            and not v.transparency
            and not v.cutouts
            and max(v.size) <= 1024
        ):
            groups[
                (
                    v.instance_key,
                    v.material_id,
                    v.shape,
                    v.size,
                    v.triangles,
                    v.color,
                    v.merge_group,
                )
            ].append(v)
    return [g for g in groups.values() if len(g) >= 3]


def partition(volumes, max_batches=8, *, max_instances=None):
    """Prefer sharing expensive geometry. Bake excess tiny trim families into the shell.

    A distinct mesh per window screw would cost more draw calls than batching
    them with other trim. Keep a per-asset draw budget across all buildings.
    """

    def savings(group):
        v = group[0]
        cost = len(v.triangles) // 3 or {"Ball": 80, "Cylinder": 48}.get(v.shape, 12)
        return cost * (len(group) - 1)

    # A shared mesh still creates one Studio node per occurrence. Keep whole
    # families together so identical fittings don't get two material bindings.
    shared = []
    for family in sorted(candidates(volumes), key=savings, reverse=True):
        if len(shared) >= max_batches:
            break
        if max_instances is not None:
            if len(family) > max_instances:
                continue
            max_instances -= len(family)
        shared.append(family)
    taken = {id(v) for group in shared for v in group}
    return [v for v in volumes if id(v) not in taken], shared
