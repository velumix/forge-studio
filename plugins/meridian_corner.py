"""An original South Beach hotel with an open lobby and a continuous stair core."""

from forge.arch import Building, FloorPlan, Footprint, Roof, Site, Staircase, WallSpec
from forge.core import Control, Plugin
from forge.ir import SceneGraph
from plugins._lettering import text


def plan(story):
    ground = story.index == 0
    front = ["cafe", "lobby", "lounge"] if ground else ["suite", "parlor", "twin"]
    layout = {
        "split": "z",
        "ratios": [22, 7.5, 20.5],
        "zones": [
            {"split": "x", "ratios": [28, 14, 28], "zones": ["west", "stairs", "east"]},
            "gallery",
            {"split": "x", "ratios": [24, 22, 24], "zones": front},
        ],
    }
    p = FloorPlan(story, layout, inset=1)
    for room in ("west", "east", *front):
        if ground and room in front:
            p.connect("gallery", room, kind="open_casing", width=9)
        else:
            p.connect("gallery", room, kind="door", width=5.5, height=8.5)
    p.connect("gallery", "stairs", kind="open_casing", width=10)
    if ground:
        p.connect("cafe", "lobby", kind="archway", width=8, offset=3)
        p.furnish("lobby", "reception_desk", wall="east", offset=-5)
        p.furnish("cafe", "bar", wall="west")
        for dx in (-6, 6):
            p.furnish("cafe", "cafe_table", wall="south", offset=dx)
        p.furnish("lounge", "sofa", wall="east")
        p.furnish("lounge", "sofa", wall="south")
        p.furnish("west", "desk")
        p.furnish("east", "desk")
    else:
        for room in ("west", "east", "suite", "twin"):
            p.furnish(room, "bed", wall="east")
            p.furnish(room, "desk", wall="west")
            if room in ("west", "east"):
                p.furnish(room, "sofa", wall="north")
        p.furnish("parlor", "sofa", wall="west")
        p.furnish("parlor", "bar", wall="east")
    story.light("Gallery sconce", (0, story.y + 7, 0.5), range=17)
    return p.rooms["stairs"].bounds


def build(scene, palette, *, seed, balconies):
    plaster, coral, teal, glass, warm = palette
    finish = {"primary": plaster, "secondary": coral, "accent": teal, "glass": glass}
    g = SceneGraph("Meridian Corner", seed=seed)
    site = Site(g, width=100, depth=84).add_road("south")
    hotel = Building(g, "meridian")
    wing = hotel.add_wing("hotel", Footprint.rect(72, 52))
    stair = Staircase("u_turn", width=5.5, run=1.15)
    for i in range(4):
        story = wing.add_story(12 if i else 16)
        story.facade(
            {
                "default": WallSpec.art_deco(crown=i == 3, **finish),
                "south": {"balconies": balconies},
            }
            if i
            else WallSpec.storefront(entry="south", **finish)
        )
        if not i:
            story.cut_opening("north", width=5, height=8, offset=-21)
        bounds = plan(story)
        if i:
            stair.build(wing.stories[i - 1], story, bounds=bounds)
    wing.set_roof(
        Roof.stepped_crown(
            tiers=3,
            spire=True,
            access=(0, -14),
            hvac_units=3,
            skylights=2,
            pergola=True,
        )
    )
    site.dress(wing, detail=True).rear_alley(wing, door_x=-21)
    for w, h, z, c in (
        (5.7, 40, 27, teal),
        (5.3, 39, 28, coral),
        (4.7, 38.4, 28.3, teal),
    ):
        wing.box("Blade", 34, 37, z, w, h, 1.45, c, "Metal", role="trim")
    text(wing, "MERIDIAN", 34, 37, 29.2, 3.35, warm, vertical=True, depth=0.21)
    text(wing, "HOTEL", 0, 12.6, 31.5, 1.55, warm, depth=0.16)
    g.populate(scene)


plugin = Plugin(
    "Meridian Corner",
    "buildings",
    {"balconies": Control("Balconies", True)},
    build,
    palette="South Beach",
)
