"""A single transient desktop frame, cached in the same transaction as an MCP edit.

Keep original coordinates at full precision for the inspector and Luau. Upload
the already grouped float32 instances directly, without rebuilding the generator.
No pickle or executable objects cross the process boundary.
"""

import json
from dataclasses import dataclass
from functools import cached_property
from io import BytesIO
from struct import Struct
from types import SimpleNamespace

import numpy as np

from . import core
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

    @property
    def count(self):
        return self.records.nbytes // _ROW.size

    @cached_property
    def scene(self):
        parts = []
        for row in _ROW.iter_unpack(self.records):
            name, color, material, shape = self.styles[row[0]]
            parts.append(
                core.Part(
                    name, row[1:4], row[4:7], color, material, shape, row[7:10], row[10]
                )
            )
        return core.Scene(parts, self.floors)


def encode(scene, kind):
    view = SimpleNamespace()
    prepare(view, scene, kind)
    styles = {}
    records = bytearray(len(scene.parts) * _ROW.size)
    for i, part in enumerate(scene.parts):
        style = (part.name, part.color, part.material, part.shape)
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
            ]
        ),
        center=view.center,
        extent=view.extent,
        guide=view.guide,
        lights=view.lights,
        **{f"group{i}": data for i, data in enumerate(view.data.values())},
    )
    return buffer.getvalue()


def decode(blob):
    with np.load(BytesIO(blob), allow_pickle=False) as frame:
        styles, groups, site, count, floors = json.loads(str(frame["metadata"]))
        data = {tuple(group): frame[f"group{i}"] for i, group in enumerate(groups)}
        view = {
            "data": data,
            "site": site,
            "light_count": count,
            "lights": frame["lights"],
            "center": frame["center"],
            "extent": frame["extent"],
            "guide": frame["guide"],
        }
        records = frame["records"]
    return Snapshot(view, styles, records, tuple(floors))
