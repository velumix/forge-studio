"""Deterministic, read-only architectural and Roblox budget diagnostics."""

from ..arch import Building
from ..compiler.chunker import _record
from ..ir import SceneGraph
from . import geometry, navigation, performance


class _Report:
    def __init__(self):
        self.errors = []
        self.warnings = []
        self.metrics = {}

    def error(self, code, node, message, patch, **details):
        self.errors.append(
            dict(
                code="QA_" + code,
                node=node,
                message=message,
                suggested_patch=patch,
                **details,
            )
        )

    def warn(self, code, node, message, patch, **details):
        self.warnings.append(
            dict(
                code="QA_" + code,
                node=node,
                message=message,
                suggested_patch=patch,
                **details,
            )
        )


def audit_scene(graph: SceneGraph, manifest: dict | None = None) -> dict:
    """Use exact export metrics when available. Never mutate or export the scene."""
    report = _Report()
    report.metrics["buildings"] = sum(isinstance(n, Building) for n in graph.nodes())
    volumes = [v for v, _ in _record(graph)]
    report.metrics["volumes"] = len(volumes)
    geo = geometry.Geometry(graph, volumes)
    geo.support(graph, report)
    geo.coplanar(graph, report)
    navigation.inspect(graph, geo, report)
    performance.inspect(graph, volumes, manifest, report)
    cost = 10 * len({e["code"] for e in report.errors}) + 2 * len(
        {w["code"] for w in report.warnings}
    )
    return {
        "passed": not report.errors,
        "score": max(0, 100 - cost),
        "errors": report.errors,
        "warnings": report.warnings,
        "metrics": report.metrics,
    }
