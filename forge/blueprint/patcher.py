"""Atomic edits to the author document, without expanding repeated stories."""

import json
from copy import deepcopy

import jsonpatch

from . import MAX_DOCUMENT, parse
from .schema import Patch


def _lookup(items, key):
    for item in items:
        if item.get("id") == key:
            return item
    raise ValueError(f"Unknown blueprint id {key!r}")


def _semantic(doc, item):
    op = item["op"]
    if op in ("update_palette", "set_realism"):
        key = "palette" if op == "update_palette" else "realism"
        doc.setdefault(key, {}).update(item["updates"])
        return
    if op == "swap_material":
        doc.setdefault("materials", {})[item["slot"]] = item["material_id"]
        return
    building = _lookup(doc["buildings"], item["building_id"])
    if op == "add_wing":
        building["wings"].append(item["wing_spec"])
        return
    wing = _lookup(building["wings"], item["wing_id"])
    if op == "set_roof":
        wing["roof"] = item["roof_spec"]
        return
    story = _lookup(wing["stories"], item["story_id"])
    if op == "set_story_count":
        story["repeat"] = item["repeat"]
    elif op == "update_facade":
        facade = story.setdefault("facade", {})
        facade.setdefault(item.get("side", "default"), {}).update(item["facade_patch"])
    elif op == "add_connection":
        links = story.setdefault("interior", {}).setdefault("connections", [])
        links.append(
            {
                "from": item["from_room"],
                "to": item["to_room"],
                "type": item.get("door_type", "door"),
            }
        )
    elif op == "add_room":
        interior = story.setdefault("interior", {})
        room = item["room"]
        interior["layout"] = (
            {"split": item.get("axis", "x"), "zones": [interior["layout"], room]}
            if "layout" in interior
            else room
        )
    else:
        raise ValueError(f"Unsupported operation {op}")


def apply_patch(document, operations):
    if isinstance(operations, dict):
        operations = [operations]
    if not isinstance(operations, list) or not 1 <= len(operations) <= 128:
        raise ValueError("Provide 1 to 128 patch operations")
    items = deepcopy(operations)
    aliases = {"set_stories": "set_story_count", "adjust_palette": "update_palette"}
    for item in items:
        if not isinstance(item, dict):
            raise TypeError("Each operation must be an object")
        item["op"] = aliases.get(item.get("op"), item.get("op"))
    items = Patch.model_validate(items).model_dump(
        mode="json", by_alias=True, exclude_unset=True
    )
    doc = deepcopy(document)
    for item in items:
        if item["op"] in ("add", "replace", "remove", "copy", "move", "test"):
            doc = jsonpatch.apply_patch(doc, [item], in_place=True)
        else:
            _semantic(doc, item)
        if not isinstance(doc, dict) or len(json.dumps(doc)) > MAX_DOCUMENT:
            raise ValueError("Patch result must be a blueprint object under 2 MB")
    return parse(doc)
