"""A single transient desktop frame, cached in the same transaction as an MCP edit.

Keep original coordinates at full precision for the inspector and Luau. Upload
the already grouped float32 instances directly, without rebuilding the generator.
No pickle or executable objects cross the process boundary.
"""

import json
from dataclasses import astuple, dataclass
from functools import cached_property
from io import BytesIO
from struct import Struct
from types import SimpleNamespace

import numpy as np

from . import core
from .ir import CollisionPrimitive, LightSpec
from .view import prepare

# Index into a shared name/color/material/shape table and 10 double coordinates.
_ROW = Struct("<I10d")


@dataclass
class Snapshot:
    """GPU data is ready immediately. Decode editable parts only on demand."""

    view: dict
    styles: list
    records: np.ndarray
    floors: tuple
    collisions: list
    lights: list | None

    @property
    def count(self):
        return self.records.nbytes // _ROW.size

    @cached_property
    def scene(self):
        parts = []
        for row in _ROW.iter_unpack(self.records):
            (
                name,
                color,
                material,
                shape,
                triangles,
                material_id,
                preview_only,
                *cells,
            ) = self.styles[row[0]]
            parts.append(
                core.Part(
                    name,
                    row[1:4],
                    row[4:7],
                    color,
                    material,
                    shape,
                    row[7:10],
                    row[10],
                    tuple(map(tuple, triangles)),
                    material_id,
                    preview_only,
                    *cells,
                )
            )
        return core.Scene(
            parts, self.floors, collisions=self.collisions, lights=self.lights
        )


def encode(scene, kind):
    view = SimpleNamespace()
    prepare(view, scene, kind)
    styles = {}
    records = bytearray(len(scene.parts) * _ROW.size)
    for i, part in enumerate(scene.parts):
        style = (
            part.name,
            part.color,
            part.material,
            part.shape,
            part.triangles,
            part.material_id,
            part.preview_only,
        )
        if part.spray_cell is not None or part.print_cell is not None:
            style += (part.spray_cell, part.print_cell)
        index = styles.setdefault(style, len(styles))
        _ROW.pack_into(
            records,
            i * _ROW.size,
            index,
            *part.position,
            *part.size,
            *part.rotation,
            part.transparency,
        )
    buffer = BytesIO()
    np.savez(
        buffer,
        records=np.frombuffer(records, dtype="u1"),
        metadata=json.dumps(
            [
                list(styles),
                list(view.data),
                view.site,
                view.light_count,
                scene.floor_elevations,
                list(map(astuple, scene.collisions)),
                None if scene.lights is None else list(map(astuple, scene.lights)),
                view.material_ids,
                view.material_seed,
                view.realism,
                view.signs,
            ]
        ),
        center=view.center,
        extent=view.extent,
        guide=view.guide,
        lights=view.lights,
        lamp_colors=view.lamp_colors,
        **{f"group{i}": data for i, data in enumerate(view.data.values())},
    )
    return buffer.getvalue()


def decode(blob):
    with np.load(BytesIO(blob), allow_pickle=False) as frame:
        meta = json.loads(str(frame["metadata"]))
        if len(meta) != 11:
            return None
        styles, groups, site, count, floors, hulls, lamps, ids, seed, realism, signs = (
            meta
        )
        # Pre-atlas snapshots lack the cell IDs needed to repack overlays.
        # Let the desktop regenerate those scenes, keeping ordinary caches valid.
        if any(
            len(style) == 7 and (style[5] or style[2]) in ("print_atlas", "spray_atlas")
            for style in styles
        ):
            return None
        for group in groups:
            if isinstance(group[0], list):
                group[0] = tuple(map(tuple, group[0]))
        collisions = [
            CollisionPrimitive(n, tuple(pos), tuple(size), kind, tuple(rot), *flags)
            for n, pos, size, kind, rot, *flags in hulls
        ]
        lights = (
            None
            if lamps is None
            else [LightSpec(n, tuple(pos), *rest) for n, pos, *rest in lamps]
        )
        data = {tuple(group): frame[f"group{i}"] for i, group in enumerate(groups)}
        view = {
            "data": data,
            "material_ids": tuple(ids),
            "material_seed": seed,
            "realism": realism,
            "signs": {name: tuple(sign) for name, sign in signs.items()},
            "site": site,
            "light_count": count,
            "lights": frame["lights"],
            "lamp_colors": frame["lamp_colors"],
            "center": frame["center"],
            "extent": frame["extent"],
            "guide": frame["guide"],
        }
        records = frame["records"]
    return Snapshot(view, styles, records, tuple(floors), collisions, lights)
