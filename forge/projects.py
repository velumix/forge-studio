"""Saved generator projects and transactional edits shared with the desktop."""

import json
from collections import Counter
from contextlib import closing
from dataclasses import dataclass, replace
from time import time

from . import core
from .view import is_light


def telemetry(scene: core.Scene, generator: str) -> dict:
    """Count Luau export costs and identify possible reuse, without predicting FPS."""
    groups = Counter()
    translucent = glass = lights = 0
    for part in scene.parts:
        # Luau creates non-shadowing PointLights even on hidden fixtures.
        lights += is_light(part)
        if part.transparency == 1:
            continue
        if part.transparency > 0:
            translucent += 1
            glass += part.material == "Glass"
        else:
            # Match the exporter's size precision. Instances may differ in pose.
            size = tuple(round(value, 4) for value in part.size)
            groups[part.shape, size, part.material, part.color] += 1
    reusable = [count for count in groups.values() if count >= 3]
    candidates = sum(reusable)
    unbatched = sum(groups.values()) - candidates + translucent
    # The performance spec has separate building and city block targets.
    if scene.lights is not None:
        lights = len(scene.lights)
    glass_target, light_target = (24, 40) if generator in ("city", "drive") else (8, 16)
    warnings = []
    if len(scene.parts) >= core.MAX_PARTS:
        warnings.append("Part cap reached. Simplify the model before adding detail.")
    if translucent > glass_target:
        warnings.append(
            f"{translucent} semi-transparent parts exceed the {glass_target} target"
            + (" and the 40-part warning threshold" if translucent > 40 else "")
            + ". Use opaque glazing where possible to reduce overdraw."
        )
    if lights > light_target:
        warnings.append(
            f"{lights} fill lights exceed the {light_target} target. Reduce nearby fixtures."
        )
    if reusable:
        warnings.append(
            f"{candidates} matching opaque parts in {len(reusable)} groups could share meshes for instancing."
        )
    if unbatched > 200:
        warnings.append(
            "Over 200 visible parts lack a matching batch. Check draw calls in Studio."
        )
    return {
        "part_count": len(scene.parts),
        "part_cap": core.MAX_PARTS,
        "parts_remaining": core.MAX_PARTS - len(scene.parts),
        "semi_transparent_parts": translucent,
        "semi_transparent_glass": glass,
        "light_count": lights,
        "shadow_casting_lights": sum(l.shadows for l in (scene.lights or [])),
        "instancing_groups": len(reusable),
        "instancing_candidates": candidates,
        "unbatched_parts": unbatched,
        "warnings": warnings,
    }


@dataclass(frozen=True)
class Project:
    name: str
    generator: str
    settings: dict
    modified: float

    def update(self, settings: dict, scene: core.Scene) -> "Project":
        """Commit a validated edit unless the project changed during generation."""
        modified = self.modified if self.settings == settings else time()
        data = json.dumps([self.generator, settings], allow_nan=False)
        with closing(core.connect()) as db, db:
            cursor = db.execute(
                "UPDATE projects SET data=?, modified=? WHERE name=? AND modified=?",
                (data, modified, self.name, self.modified),
            )
            if not cursor.rowcount:
                raise ValueError(
                    "Project changed during generation. Refresh and retry."
                )
            if self.generator == "blueprint" and settings != self.settings:
                core.remember_blueprint(db, self.name, self.settings)
            core.cache_preview(db, self.name, self.generator, settings, scene)
        return replace(self, settings=settings, modified=modified)


def get(name: str) -> Project:
    with closing(core.connect()) as db:
        row = db.execute(
            "SELECT name,data,modified FROM projects WHERE name=?", (name.strip(),)
        ).fetchone()
    if row is None:
        raise ValueError(
            f"Unknown project {name!r}. Call list_projects to see saved names."
        )
    return Project(row[0], *json.loads(row[1]), row[2])


def list_saved() -> list[Project]:
    with closing(core.connect()) as db:
        return [
            Project(name, *json.loads(data), modified)
            for name, data, modified in db.execute(
                "SELECT name,data,modified FROM projects ORDER BY modified DESC, rowid DESC"
            )
        ]


def delete(name: str) -> str | None:
    """Return the canonical name if the project existed."""
    with closing(core.connect()) as db, db:
        row = db.execute(
            "DELETE FROM projects WHERE name=? RETURNING name", (name.strip(),)
        ).fetchone()
        if row:
            db.execute("DELETE FROM blueprint_history WHERE name=?", (row[0],))
            core.invalidate_preview(db, row[0])
            return row[0]
    return None
