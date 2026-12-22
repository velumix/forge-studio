"""Exercise the author-facing contract independently of UI and storage."""

import json

import pytest
from pydantic import ValidationError

from forge.arch.roofs import from_dict
from forge.arch.walls import WallSpec
from forge.blueprint.schema import Blueprint, Patch, get_schema
from forge.blueprint.styles import STYLES


def wing(id="core", **changes):
    return {
        "id": id,
        "footprint": {
            "shape": "rounded_rect",
            "width": 64,
            "depth": 36,
            "corner_radius": 6,
        },
        "stories": [
            {
                "id": "lobby",
                "height": 16,
                "interior": {
                    "layout": {
                        "split": "x",
                        "ratios": [1, 2],
                        "zones": [{"id": "shop", "furnish": True}, "hall"],
                    },
                    "connections": [
                        {"from": "shop", "to": "hall", "type": "archway", "width": 8}
                    ],
                },
            },
            {
                "id": "suites",
                "repeat": 2,
                "facade": {"south": {"balcony": {"depth": 4}}},
            },
        ],
        **changes,
    }


def document(*wings):
    return {
        "schema_version": "2.0",
        "name": "Hotel",
        "buildings": [{"id": "hotel", "wings": list(wings)}],
    }


def test_round_trip_preserves_author_keys_and_default_paths():
    src = document(wing("annex", attach={"to": "core", "edge": "east"}), wing())
    bp = Blueprint.model_validate(src)
    assert bp.buildings[0].wings[0].stories[1].height == 12
    assert bp.model_dump(by_alias=True, mode="json", exclude_unset=True) == src
    assert (
        bp.buildings[0].wings[0].stories[0].interior.connections[0].from_room == "shop"
    )


@pytest.mark.parametrize(
    "bad",
    [
        document(wing(), wing()),
        document(wing(attach={"to": "missing", "edge": "south"})),
        document(
            wing(attach={"to": "other", "edge": "north"}),
            wing("other", attach={"to": "core", "edge": "south"}),
        ),
        document(wing(footprint={"shape": "circle", "width": 5})),
        document(wing(stories=[{"setback": 200}])),
        document(wing()) | {"schema_version": "1.0"},
        document(wing()) | {"palette": {"accent": "#QQ0000"}},
        document(wing()) | {"realism": {"weathering": 1.01}},
        document(wing()) | {"site": {"roads": ["east", {"side": "east"}]}},
        document(wing()) | {"style": "unlisted"},
        document(wing()) | {"signage": [{"text": "WAY", "wing": "missing"}]},
        document(wing()) | {"seed": True},
    ],
)
def test_invalid_blueprints(bad):
    with pytest.raises(ValidationError):
        Blueprint.model_validate(bad)


@pytest.mark.parametrize(
    "story",
    [
        {"height": 9},
        {"height": float("nan")},
        {"height": "17"},
        {"repeat": 0},
        {"repeat": True},
        {"facade": {"north": {"bay_type": "mystery"}}},
        {"facade": {"south": {"reveal_depth": 0.1}}},
        {"interior": {"layout": {"split": "z", "zones": ["a", "b"], "ratios": [1]}}},
        {"interior": {"layout": {"split": "x", "zones": ["a", "a"]}}},
        {
            "interior": {
                "layout": {"id": "one"},
                "connections": [{"from": "one", "to": "two"}],
            }
        },
        {
            "interior": {
                "vertical_cores": [{"type": "u_turn_stair", "connects_stories": [0, 1]}]
            }
        },
        {"interior": {"vertical_cores": [{"type": "straight_stair", "run": 1}]}},
    ],
)
def test_architectural_constraints(story):
    with pytest.raises(ValidationError):
        Blueprint.model_validate(document(wing(stories=[story])))


def test_all_styles_make_valid_distinct_wall_and_roof_specs():
    assert len(STYLES) == 10
    signatures = set()
    for style, grammar in STYLES.items():
        Blueprint.model_validate(
            document(wing()) | {"style": style, "palette": grammar["palette"]}
        )
        upper = WallSpec(**grammar["facade"])
        lobby = WallSpec(**(grammar["facade"] | grammar["ground"]))
        assert lobby.entry == "south"
        signatures.add(
            (upper.bay_type, upper.bay_width, type(from_dict(grammar["roof"])))
        )
    assert len(signatures) == 10


def test_sectional_schemas_and_patch_operations():
    for section in ("root", "wing", "facade", "roof", "interior", "site", "patch"):
        schema = get_schema(section)
        assert schema["type"] == ("array" if section == "patch" else "object")
        assert json.loads(json.dumps(schema)) == schema
    assert "BuildingSpec" not in get_schema("facade").get("$defs", {})
    assert "from" in get_schema("interior")["$defs"]["ConnectionSpec"]["properties"]
    with pytest.raises(ValueError):
        get_schema("unknown")
    target = {"building_id": "hotel", "wing_id": "core", "story_id": "lobby"}
    operations = [
        {"op": "copy", "from": "/materials/roof", "path": "/materials/trim"},
        {"op": "replace", "path": "/buildings/0/wings/0/stories/0/height", "value": 18},
        {"op": "set_story_count", **target, "repeat": 3},
        {"op": "add_connection", **target, "from_room": "shop", "to_room": "hall"},
        {"op": "add_room", **target, "room": {"id": "bar"}},
        {"op": "update_facade", **target, "facade_patch": {"bay_width": 9}},
        {"op": "set_realism", "updates": {"wetness": 0.2}},
    ]
    assert (
        Patch.model_validate(operations).model_dump(
            mode="json", by_alias=True, exclude_unset=True
        )
        == operations
    )
    for op in (
        {"op": "remove", "path": "bad"},
        {"op": "move", "path": "/end"},
        {"op": "set_story_count", **target, "repeat": 0},
    ):
        with pytest.raises(ValidationError):
            Patch.model_validate([op])
