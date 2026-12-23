"""High-level architectural Blueprint 2.0 scaffolder so LLMs skip 300 lines of boilerplate.

Hand Forge an archetype + rough dimensions + style and get back a schema-valid, R15-walkable,
pre-connected multi-story Blueprint ready for immediate rendering or surgical patching.
"""

from __future__ import annotations

from typing import Literal

from . import parse

Archetype = Literal[
    "hotel",
    "cafe",
    "library",
    "shop_row",
    "tower",
    "warehouse",
    "villa",
]

ARCHETYPES: dict[str, dict] = {
    "hotel": {
        "style": "art_deco",
        "site_context": "waterfront",
        "width": 64,
        "depth": 46,
        "stories": 4,
        "ground_height": 16,
        "upper_height": 12,
        "roof": {"type": "stepped_crown", "tiers": 3, "height": 10},
        "stairs": "u_turn",
        "elevator": True,
        "marquee": True,
        "materials": {
            "primary": "fluted_stucco",
            "secondary": "travertine",
            "trim": "brushed_brass",
            "glass": "architectural_glass",
            "interior_floor": "terrazzo_tile",
            "roof": "cast_concrete",
        },
        "palette": {
            "primary": "F5EADA",
            "secondary": "D8C3A5",
            "trim": "C9A66B",
            "accent": "2B5B64",
            "roof": "8F867B",
            "interior_floor": "DFD2BE",
        },
        "ground_rooms": ("lounge", "stairwell", "concierge"),
        "upper_rooms": ("suite_west", "stairwell", "suite_east"),
    },
    "cafe": {
        "style": "brownstone",
        "site_context": "urban",
        "width": 52,
        "depth": 42,
        "stories": 2,
        "ground_height": 15,
        "upper_height": 12,
        "roof": {"type": "flat_parapet", "height": 3.0},
        "stairs": "l_turn",
        "elevator": False,
        "marquee": True,
        "materials": {
            "primary": "weathered_brick",
            "secondary": "ashlar_limestone",
            "trim": "anodized_bronze",
            "glass": "architectural_glass",
            "interior_floor": "herringbone_wood",
            "roof": "cast_concrete",
        },
        "palette": {
            "primary": "A95D48",
            "secondary": "E6DAC7",
            "trim": "4B3B31",
            "accent": "2D5A52",
            "roof": "6A6560",
            "interior_floor": "9E714B",
        },
        "ground_rooms": ("coffee_bar", "stairwell", "kitchen"),
        "upper_rooms": ("mezzanine_west", "stairwell", "roastery_lounge"),
    },
    "library": {
        "style": "civic_classical",
        "site_context": "campus",
        "width": 72,
        "depth": 52,
        "stories": 2,
        "ground_height": 18,
        "upper_height": 15,
        "roof": {"type": "dome", "height": 16.0, "lantern": True},
        "stairs": "grand_split",
        "elevator": False,
        "marquee": False,
        "materials": {
            "primary": "ashlar_limestone",
            "secondary": "travertine",
            "trim": "anodized_bronze",
            "glass": "architectural_glass",
            "interior_floor": "herringbone_wood",
            "roof": "patina_copper",
        },
        "palette": {
            "primary": "E5D6BD",
            "secondary": "C7A174",
            "trim": "9A7248",
            "accent": "385456",
            "roof": "50837C",
            "interior_floor": "A5734C",
        },
        "ground_rooms": ("periodicals", "grand_stair", "archives"),
        "upper_rooms": ("reading_west", "grand_stair", "reading_east"),
    },
    "shop_row": {
        "style": "japanese_commercial",
        "site_context": "urban",
        "width": 66,
        "depth": 38,
        "stories": 3,
        "ground_height": 15,
        "upper_height": 12,
        "roof": {"type": "flat_parapet", "height": 2.8, "hvac_units": 2},
        "stairs": "u_turn",
        "elevator": False,
        "marquee": False,
        "materials": {
            "primary": "cast_concrete",
            "secondary": "fluted_stucco",
            "trim": "brushed_steel",
            "glass": "architectural_glass",
            "interior_floor": "polished_concrete",
            "roof": "standing_seam_metal",
        },
        "palette": {
            "primary": "D9D5CD",
            "secondary": "56606C",
            "trim": "3B434E",
            "accent": "E06B47",
            "roof": "58616B",
            "interior_floor": "B8B2A8",
        },
        "ground_rooms": ("boutique_west", "stairwell", "bistro_east"),
        "upper_rooms": ("studio_west", "stairwell", "studio_east"),
    },
    "tower": {
        "style": "modern_glass",
        "site_context": "urban",
        "width": 62,
        "depth": 50,
        "stories": 8,
        "ground_height": 18,
        "upper_height": 12,
        "roof": {"type": "stepped_crown", "tiers": 2, "spire": True, "height": 14},
        "stairs": "u_turn",
        "elevator": True,
        "marquee": True,
        "materials": {
            "primary": "cast_concrete",
            "secondary": "brushed_steel",
            "trim": "anodized_bronze",
            "glass": "architectural_glass",
            "interior_floor": "terrazzo_tile",
            "roof": "standing_seam_metal",
        },
        "palette": {
            "primary": "CDD6DF",
            "secondary": "465567",
            "trim": "2D3846",
            "accent": "4B89B8",
            "roof": "3E4956",
            "interior_floor": "D3D7DC",
        },
        "ground_rooms": ("gallery", "stairwell", "security_desk"),
        "upper_rooms": ("office_west", "stairwell", "office_east"),
    },
    "warehouse": {
        "style": "industrial_loft",
        "site_context": "urban",
        "width": 70,
        "depth": 46,
        "stories": 2,
        "ground_height": 16,
        "upper_height": 13,
        "roof": {"type": "sawtooth_industrial", "height": 8.0, "bays": 4},
        "stairs": "l_turn",
        "elevator": False,
        "marquee": False,
        "materials": {
            "primary": "weathered_brick",
            "secondary": "cast_concrete",
            "trim": "brushed_steel",
            "glass": "architectural_glass",
            "interior_floor": "polished_concrete",
            "roof": "standing_seam_metal",
        },
        "palette": {
            "primary": "9E5442",
            "secondary": "787D82",
            "trim": "373C42",
            "accent": "D48B45",
            "roof": "4B5158",
            "interior_floor": "8E8D89",
        },
        "ground_rooms": ("loading_bay", "stairwell", "workshop"),
        "upper_rooms": ("loft_west", "stairwell", "design_office"),
    },
    "villa": {
        "style": "beaux_arts",
        "site_context": "waterfront",
        "width": 58,
        "depth": 44,
        "stories": 2,
        "ground_height": 15,
        "upper_height": 13,
        "roof": {"type": "hip", "height": 8.0, "overhang": 2.0},
        "stairs": "l_turn",
        "elevator": False,
        "marquee": False,
        "materials": {
            "primary": "fluted_stucco",
            "secondary": "ashlar_limestone",
            "trim": "travertine",
            "glass": "architectural_glass",
            "interior_floor": "herringbone_wood",
            "roof": "patina_copper",
        },
        "palette": {
            "primary": "F7EFE2",
            "secondary": "E2CFAF",
            "trim": "C7A57A",
            "accent": "377B7E",
            "roof": "B0684E",
            "interior_floor": "AD7B52",
        },
        "ground_rooms": ("living_salon", "stairwell", "dining_room"),
        "upper_rooms": ("master_suite", "stairwell", "terrace_lounge"),
    },
}


def _floor_layout(
    room_names: tuple[str, str, str],
    *,
    width: float,
    depth: float,
    is_ground: bool,
    furnish: bool,
):
    """Guaranteed R15-connected front-lobby + 3-bay back layout sized dynamically for the stair core."""
    left, core, right = room_names
    inner_w = max(32.0, width - 4.0)
    inner_d = max(26.0, depth - 4.0)
    # Guarantee the center stairwell bay always clears U-turn / L-turn / grand-split stair footprints.
    core_w = min(inner_w * 0.44, max(20.0, inner_w * 0.30))
    side_w = max(10.0, (inner_w - core_w) * 0.5)
    back_d = max(20.0, inner_d * 0.58)
    front_d = max(12.0, inner_d - back_d)
    return {
        "split": "z",
        "ratios": [round(back_d, 2), round(front_d, 2)],
        "zones": [
            {
                "split": "x",
                "ratios": [round(side_w, 2), round(core_w, 2), round(side_w, 2)],
                "zones": [
                    {
                        "id": left,
                        "program": "lounge" if is_ground else "office",
                        "furnish": furnish,
                    },
                    {"id": core, "program": "stairwell"},
                    {
                        "id": right,
                        "program": "office" if is_ground else "bedroom",
                        "furnish": furnish,
                    },
                ],
            },
            {
                "id": "lobby" if is_ground else "hallway",
                "program": "lobby" if is_ground else "corridor",
                "furnish": is_ground and furnish,
            },
        ],
    }


def scaffold_blueprint(
    name: str,
    *,
    archetype: Archetype = "hotel",
    style: str | None = None,
    width: float | None = None,
    depth: float | None = None,
    stories: int | None = None,
    elevator: bool | None = None,
    stairs: Literal["straight", "l_turn", "u_turn", "grand_split"] | None = None,
    sign_text: str | None = None,
    mood: Literal["los_santos_day", "vice_city_golden", "neon_rain_night"] = "vice_city_golden",
    furnish: bool = True,
    interior_fitout: bool = True,
    exterior_bevels: bool = True,
    street_dressing: Literal["none", "minimal", "standard", "lively"] = "minimal",
    seed: int = 42,
) -> dict:
    """Build a complete, schema-validated, R15-walkable Blueprint 2.0 from a compact brief."""
    if archetype not in ARCHETYPES:
        raise ValueError(
            f"Unknown archetype {archetype!r}. Choose from {', '.join(ARCHETYPES)}."
        )
    preset = ARCHETYPES[archetype]
    w = max(36.0, float(width if width is not None else preset["width"]))
    d = max(30.0, float(depth if depth is not None else preset["depth"]))
    total_stories = max(1, min(24, int(stories if stories is not None else preset["stories"])))
    use_elevator = preset["elevator"] if elevator is None else bool(elevator)
    stair_kind = stairs or preset["stairs"]
    chosen_style = style or preset["style"]

    # Keep towers sane: first 3 stories enterable, upper tower floors shell-only so we don't nuke VRAM.
    enterable_upper = min(total_stories - 1, 3 if archetype != "tower" else 2)
    shell_upper = max(0, total_stories - 1 - enterable_upper)

    ground_cores = []
    if enterable_upper > 0:
        span = [0, enterable_upper]
        ground_cores.append(
            {
                "type": stair_kind,
                "room": preset["ground_rooms"][1],
                "connects_stories": span,
                "width": 5.5 if stair_kind == "grand_split" else 4.5,
                "run": 1.25,
            }
        )
        if use_elevator:
            ground_cores.append(
                {
                    "type": "elevator_shaft",
                    "room": "lobby",
                    "connects_stories": span,
                    "width": 9,
                    "depth": 9,
                }
            )

    ground_story = {
        "id": "ground",
        "height": float(preset["ground_height"]),
        "enterable": True,
        "facade": {
            "marquee": bool(preset["marquee"]),
            "window_ratio": [0.64, 0.72],
            "south": {"bay_type": "storefront" if archetype in ("cafe", "shop_row") else "window"},
        },
        "interior": {
            "layout": _floor_layout(
                preset["ground_rooms"], width=w, depth=d, is_ground=True, furnish=furnish
            ),
            "ceiling_lights": "auto_grid",
            **({"vertical_cores": ground_cores} if ground_cores else {}),
        },
    }

    story_list = [ground_story]
    if enterable_upper > 0:
        story_list.append(
            {
                "id": "upper",
                "repeat": enterable_upper,
                "height": float(preset["upper_height"]),
                "enterable": True,
                "facade": {
                    "window_ratio": [0.58, 0.68],
                    "balconies": archetype in ("hotel", "villa"),
                },
                "interior": {
                    "layout": _floor_layout(
                        preset["upper_rooms"],
                        width=w,
                        depth=d,
                        is_ground=False,
                        furnish=furnish,
                    ),
                    "ceiling_lights": "auto_grid",
                },
            }
        )
    if shell_upper > 0:
        story_list.append(
            {
                "id": "tower_shell",
                "repeat": shell_upper,
                "height": float(preset["upper_height"]),
                "enterable": False,
                "facade": {
                    "glass_mode": "opaque_atlas",
                    "window_ratio": [0.62, 0.72],
                },
            }
        )

    site_w = round(w + 34.0, 1)
    site_d = round(d + 36.0, 1)
    signage = []
    banner = (sign_text or name).strip()
    if banner:
        signage.append(
            {
                "type": "marquee" if preset["marquee"] else "fascia_sign",
                "text": banner.upper(),
                "building": "main_building",
                "wing": "main",
                "side": "south",
                "width": min(24.0, max(12.0, w * 0.36)),
                "height": 3.4,
                "neon": mood == "neon_rain_night" or chosen_style in ("art_deco", "japanese_commercial"),
            }
        )

    doc = {
        "schema_version": "2.0",
        "batch_mode": "static",
        "name": name.strip(),
        "seed": int(seed),
        "style": chosen_style,
        "site_context": preset["site_context"],
        "glass_mode": "real_glass",
        "palette": dict(preset["palette"]),
        "materials": dict(preset["materials"]),
        "site": {
            "width": site_w,
            "depth": site_d,
            "roads": ["south"],
            "dress": street_dressing != "none",
        },
        "buildings": [
            {
                "id": "main_building",
                "wings": [
                    {
                        "id": "main",
                        "footprint": {"shape": "rect", "width": w, "depth": d},
                        "origin": [0, -4],
                        "stories": story_list,
                        "roof": dict(preset["roof"]),
                    }
                ],
            }
        ],
        "signage": signage,
        "realism": {
            "mood": mood,
            "interior_fitout": bool(interior_fitout),
            "exterior_bevels": bool(exterior_bevels),
            "weathering": 0.32,
            "wetness": 0.6 if mood == "neon_rain_night" else 0.2,
            "rooftop_greebles": "standard",
            "street_dressing": street_dressing,
            "decals": True,
            "back_alley_detail": True,
        },
    }
    # Validate strictly through Pydantic before handing it back — zero malformed scaffolds ever leave this function.
    return parse(doc)
