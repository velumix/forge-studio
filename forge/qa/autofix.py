"""Deterministic QA Auto-Healer for Blueprint 2.0 documents.

Because burning 5 LLM turns nudging one chair 2 studs away from a lobby door is a crime against GPU cycles.
"""

from __future__ import annotations

from copy import deepcopy

from ..blueprint import parse
from ..blueprint.compiler import compile_blueprint
from . import audit_scene


def _walk_zones(node):
    if isinstance(node, dict):
        if node.get("id"):
            yield node
        for child in node.get("zones", ()):
            yield from _walk_zones(child)


def _room_ids_in_story(story: dict) -> list[str]:
    interior = story.get("interior") or {}
    layout = interior.get("layout")
    if not layout:
        return []
    return [z["id"] for z in _walk_zones(layout) if z.get("id")]


def _fix_door_blockers(doc: dict, errors: list[dict], fixes: list[str]) -> bool:
    changed = False
    blocked_tokens = {
        str(e.get("node", "")).split("/")[-1]
        for e in errors
        if e.get("code") == "QA_DOOR_CLEARANCE" and e.get("blocker")
    }
    blockers = {
        str(e.get("blocker", "")).lower()
        for e in errors
        if e.get("code") == "QA_DOOR_CLEARANCE" and e.get("blocker")
    }
    if not blocked_tokens and not blockers:
        return False
    for b in doc.get("buildings", ()):
        for w in b.get("wings", ()):
            for story in w.get("stories", ()):
                interior = story.get("interior")
                if not isinstance(interior, dict):
                    continue
                for zone in _walk_zones(interior.get("layout")):
                    if zone.get("id") not in blocked_tokens and blocked_tokens:
                        continue
                    if zone.get("furniture"):
                        before = len(zone["furniture"])
                        zone["furniture"] = [
                            f
                            for f in zone["furniture"]
                            if str(f.get("preset", "")).lower() not in blockers
                        ]
                        if len(zone["furniture"]) < before:
                            changed = True
                            fixes.append(
                                f"Removed door-blocking furniture in room '{zone['id']}'."
                            )
                    if zone.get("furnish"):
                        zone["furnish"] = False
                        changed = True
                        fixes.append(
                            f"Disabled cramped auto-furnish in room '{zone['id']}' to clear doorway swing."
                        )
    return changed


def _fix_stairs(doc: dict, issues: list[dict], fixes: list[str]) -> bool:
    if not any("STAIR" in str(i.get("code", "")) for i in issues):
        return False
    changed = False
    for b in doc.get("buildings", ()):
        for w in b.get("wings", ()):
            for story in w.get("stories", ()):
                interior = story.get("interior")
                if not isinstance(interior, dict):
                    continue
                for core in interior.get("vertical_cores", ()):
                    if core.get("type") == "elevator_shaft":
                        continue
                    if float(core.get("width", 4.0)) < 4.5:
                        core["width"] = 4.5
                        changed = True
                        fixes.append("Widened stair core to 4.5 studs for R15 clearance.")
                    if float(core.get("run", 1.1)) < 1.25:
                        core["run"] = 1.25
                        changed = True
                        fixes.append("Increased stair tread run to 1.25 studs.")
    return changed


def _fix_connectivity(doc: dict, errors: list[dict], fixes: list[str]) -> bool:
    unreachable = {
        str(e.get("node", "")).split("/")[-1]
        for e in errors
        if "REACH" in str(e.get("code", "")) or "CONNECT" in str(e.get("code", ""))
    }
    if not unreachable:
        return False
    changed = False
    for b in doc.get("buildings", ()):
        for w in b.get("wings", ()):
            for story in w.get("stories", ()):
                ids = _room_ids_in_story(story)
                if len(ids) < 2:
                    continue
                interior = story.setdefault("interior", {})
                conns = interior.setdefault("connections", [])
                existing = {
                    frozenset((c.get("from_room"), c.get("to_room"))) for c in conns
                }
                hub = next(
                    (
                        rid
                        for rid in ids
                        if any(k in rid.lower() for k in ("lobby", "hall", "corridor", "stair"))
                    ),
                    ids[0],
                )
                for rid in ids:
                    if rid == hub or (unreachable and rid not in unreachable):
                        continue
                    pair = frozenset((hub, rid))
                    if pair not in existing:
                        conns.append(
                            {"from_room": hub, "to_room": rid, "door_type": "door"}
                        )
                        existing.add(pair)
                        changed = True
                        fixes.append(f"Connected isolated room '{rid}' to '{hub}'.")
    return changed


def _fix_budgets(doc: dict, issues: list[dict], fixes: list[str]) -> bool:
    codes = {str(i.get("code", "")) for i in issues}
    changed = False
    if any(k in code for code in codes for k in ("DRAW", "VRAM", "GLASS", "OVERDRAW")):
        if len(doc.get("buildings", ())) == 1 and doc.get("batch_mode") != "static":
            doc["batch_mode"] = "static"
            changed = True
            fixes.append("Switched single landmark to static batching to cut draw calls.")
        for b in doc.get("buildings", ()):
            for w in b.get("wings", ()):
                for story in w.get("stories", ()):
                    if story.get("enterable") is False:
                        fac = story.setdefault("facade", {})
                        if fac.get("glass_mode") != "opaque_atlas":
                            fac["glass_mode"] = "opaque_atlas"
                            changed = True
                            fixes.append(
                                f"Set shell-only story '{story.get('id', '?')}' to opaque window atlas."
                            )
    if any("LIGHT" in code for code in codes):
        for b in doc.get("buildings", ()):
            for w in b.get("wings", ()):
                for idx, story in enumerate(w.get("stories", ())):
                    interior = story.get("interior")
                    if idx > 0 and isinstance(interior, dict) and interior.get("ceiling_lights") == "auto_grid":
                        interior["ceiling_lights"] = "none"
                        changed = True
                        fixes.append(
                            f"Trimmed upper-story ceiling grid lights on '{story.get('id', idx)}' to stay within Roblox light budget."
                        )
    return changed


def auto_fix_blueprint(document: dict, *, max_passes: int = 3) -> dict:
    """Iteratively heal architectural QA errors & budget warnings on a Blueprint 2.0 dict."""
    doc = deepcopy(parse(document))
    before_audit = audit_scene(compile_blueprint(doc))
    before_score = before_audit["score"]
    fixes: list[str] = []
    current_audit = before_audit

    for _ in range(max(1, min(max_passes, 5))):
        errors = current_audit["errors"]
        warnings = current_audit["warnings"]
        all_issues = errors + warnings
        if not all_issues:
            break
        candidate = deepcopy(doc)
        step_fixes: list[str] = []
        changed = False
        changed |= _fix_door_blockers(candidate, errors, step_fixes)
        changed |= _fix_stairs(candidate, all_issues, step_fixes)
        changed |= _fix_connectivity(candidate, errors, step_fixes)
        changed |= _fix_budgets(candidate, all_issues, step_fixes)
        if not changed:
            break
        # Validate before accepting — never trade one QA warning for an invalid schema.
        validated = parse(candidate)
        next_audit = audit_scene(compile_blueprint(validated))
        doc = validated
        fixes.extend(step_fixes)
        current_audit = next_audit

    return {
        "document": doc,
        "before_score": before_score,
        "after_score": current_audit["score"],
        "fixes_applied": fixes,
        "audit": current_audit,
    }
