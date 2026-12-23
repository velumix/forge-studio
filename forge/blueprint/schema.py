"""Blueprint 2.0 authoring contract. Defaults never modify the author's patch paths."""

from __future__ import annotations

from graphlib import CycleError, TopologicalSorter
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    RootModel,
    StrictBool,
    StrictFloat,
    StrictInt,
    model_validator,
)

from ..arch.footprint import Footprint
from ..arch.interior import FURNITURE
from ..arch.walls import DOORS, SOLID, WINDOWS
from .styles import STYLES

Id = Annotated[
    str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_][A-Za-z0-9_ .-]*$")
]
Color = Annotated[str, Field(pattern=r"^#?[A-Fa-f0-9]{6}$")]
Length = Annotated[StrictFloat, Field(gt=0, le=2048)]
Coord = Annotated[StrictFloat, Field(ge=-10000, le=10000)]
Positive = Annotated[StrictFloat, Field(ge=0, le=2048)]
Unit = Annotated[StrictFloat, Field(ge=0, le=1)]
WindowRatio = Annotated[StrictFloat, Field(ge=0.1, le=1)]
Count = Annotated[StrictInt, Field(ge=0, le=32)]
Repeat = Annotated[StrictInt, Field(ge=1, le=64)]
Side = Literal["north", "south", "east", "west"]
Point = tuple[Coord, Coord]
Style = Literal[*STYLES]
Bay = Literal[*DOORS, *WINDOWS, *SOLID]
Door = Literal["door", "double_door", "sliding_door", "open_casing", "archway"]
Glass = Literal["real_glass", "hybrid_glass", "opaque_atlas"]
Mood = Literal[
    "los_santos_day", "vice_city_golden", "neon_rain_night", "overcast_coastal"
]
Slot = Literal[
    "primary",
    "secondary",
    "trim",
    "accent",
    "roof",
    "glass",
    "interior_wall",
    "interior_floor",
]


class Spec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


def _unique(items, label):
    ids = [item.id for item in items if item.id is not None]
    if len(set(ids)) != len(ids):
        raise ValueError(f"Duplicate {label} ID")
    return set(ids)


class FootprintSpec(Spec):
    """Use width/depth for rectangular wings, radius for a circle or octagon.
    L/U/H and courtyard shapes also need wing_depth. Polygons use XZ points.
    """

    shape: Literal[
        "rect",
        "rounded_rect",
        "chamfer_rect",
        "l_shape",
        "u_shape",
        "h_shape",
        "courtyard",
        "circle",
        "ellipse",
        "octagon",
        "polygon",
    ] = "rect"
    width: Length | None = None
    depth: Length | None = None
    corner_radius: Length | None = None
    corner_segments: Repeat | None = None
    chamfer: Length | None = None
    wing_depth: Length | None = None
    radius: Length | None = None
    segments: Annotated[StrictInt, Field(ge=3, le=256)] | None = None
    points: list[Point] | None = Field(None, min_length=3, max_length=512)
    holes: list[list[Point]] | None = Field(None, max_length=16)

    def build(self):
        fields = self.model_dump(exclude_none=True, exclude={"shape"})
        try:
            return getattr(Footprint, self.shape)(**fields)
        except TypeError as exc:
            raise ValueError(f"Check dimensions for {self.shape}: {exc}") from exc

    @model_validator(mode="after")
    def valid_outline(self):
        self.build()
        return self


class Attachment(Spec):
    to: Id
    edge: Literal["north", "south", "east", "west", "top"]
    align: Literal["center", "left", "right", "front", "back"] = "center"
    overlap: Positive = 1
    offset: Coord = 0


class Mullions(Spec):
    cols: StrictInt = Field(2, ge=1, le=12)
    rows: StrictInt = Field(1, ge=1, le=12)
    transom: StrictBool = True


class Balcony(Spec):
    every_n_bays: Repeat = 2
    depth: StrictFloat = Field(3.5, ge=1.2, le=32)
    railing: Literal["glass", "vertical_bars", "iron"] = "vertical_bars"


class Cornice(Spec):
    projection: Length = 1.5
    height: Length = 1


class Marquee(Spec):
    width: Length = 16
    depth: Length = 5.2
    profile: Literal["straight", "streamline"] = "straight"
    text: str | None = Field(None, max_length=80)
    neon: StrictBool = True


class BaySpec(Spec):
    bay_type: Bay | None = None
    bay_width: StrictFloat | None = Field(None, ge=2, le=256)
    bays: Repeat | None = None
    pattern: list[Bay] | None = Field(None, min_length=1, max_length=64)
    window_ratio: tuple[WindowRatio, WindowRatio] | None = None
    reveal_depth: StrictFloat | None = Field(None, ge=0.6, le=1.2)
    thickness: StrictFloat | None = Field(None, ge=0.8, le=4)
    base_plinth: Positive | None = None
    eyebrow_ledge: Positive | None = None
    mullions: Mullions | str | None = None
    balcony: Balcony | None = None
    balconies: StrictBool | None = None
    cornice: Cornice | None = None
    marquee: Marquee | StrictBool | None = None
    crown: StrictBool | None = None
    stringcourse: StrictBool | None = None
    entry: Side | None = None
    primary: Color | None = None
    secondary: Color | None = None
    trim: Color | None = None
    accent: Color | None = None
    glass: Color | None = None
    glass_mode: Glass | None = None


class FacadeSpec(BaySpec):
    default: BaySpec | None = None
    north: BaySpec | None = None
    south: BaySpec | None = None
    east: BaySpec | None = None
    west: BaySpec | None = None


class FurnitureSpec(Spec):
    preset: Literal[*FURNITURE]
    wall: Side = "north"
    offset: Coord = 0
    facing: Side | None = None


class ZoneNode(Spec):
    """A room ID or an X/Z split with one positive weight for each child."""

    id: Id | None = None
    split: Literal["x", "z"] | None = None
    ratios: list[Length] | None = None
    zones: list[ZoneNode | Id] | None = Field(None, min_length=2, max_length=64)
    program: Id = "room"
    floor: Id | None = None
    furnish: StrictBool = False
    furniture: list[FurnitureSpec] = Field(default_factory=list, max_length=32)
    double_height: StrictBool = False

    @model_validator(mode="after")
    def split_or_room(self):
        if self.split:
            if not self.zones or self.id or self.furnish or self.furniture:
                raise ValueError(
                    "A split needs child zones. Put IDs and furniture on the rooms."
                )
            if self.ratios is not None and len(self.ratios) != len(self.zones):
                raise ValueError("Supply one ratio per child zone")
        elif not self.id or self.zones or self.ratios is not None:
            raise ValueError("A room needs an id. Use split for child zones.")
        return self

    def rooms(self):
        if self.id:
            yield self.id
        for child in self.zones or ():
            if isinstance(child, str):
                yield child
            else:
                yield from child.rooms()


class ConnectionSpec(Spec):
    from_room: Id = Field(alias="from")
    to_room: Id = Field(alias="to")
    type: Door = "door"
    width: StrictFloat | None = Field(None, ge=4.5, le=256)
    height: StrictFloat = Field(8.5, ge=7.5, le=128)
    offset: Coord = 0
    interactive: StrictBool = True


class VerticalCoreSpec(Spec):
    type: Literal[
        "straight_stair",
        "u_turn_stair",
        "l_turn_stair",
        "grand_split",
        "spiral_stair",
        "straight",
        "u_turn",
        "l_turn",
        "spiral",
        "elevator_shaft",
        "atrium_void",
    ]
    room: Id | None = None
    center: Point | None = None
    connects_stories: tuple[StrictInt, StrictInt] | None = None
    width: StrictFloat | None = Field(None, ge=4.5, le=256)
    depth: Length | None = None
    radius: Length | None = None
    run: StrictFloat | None = Field(None, ge=1.1, le=8)
    railing: StrictBool = True
    auto_cut_slabs: StrictBool = True

    @model_validator(mode="after")
    def vertical_range(self):
        if (
            self.connects_stories
            and not 0 <= self.connects_stories[0] < self.connects_stories[1]
        ):
            raise ValueError(
                "connects_stories must be [first, last] in ascending zero-based order"
            )
        return self


class InteriorSpec(Spec):
    partition_thickness: StrictFloat = Field(0.6, ge=0.5, le=2)
    ceiling_lights: Literal["auto_grid", "none"] = "none"
    bedside_lights: StrictBool = False
    template: Literal["hotel_corridor_floor", "open_plan", "lobby"] | None = None
    layout: ZoneNode | None = None
    connections: list[ConnectionSpec] = Field(default_factory=list, max_length=128)
    vertical_cores: list[VerticalCoreSpec] = Field(default_factory=list, max_length=16)

    @model_validator(mode="after")
    def room_links(self):
        if self.layout:
            if self.template:
                raise ValueError("Choose either layout or template")
            rooms = list(self.layout.rooms())
            if len(set(rooms)) != len(rooms):
                raise ValueError("Duplicate room ID in layout")
            for c in self.connections:
                if c.from_room == c.to_room or not {c.from_room, c.to_room} <= set(
                    rooms
                ):
                    raise ValueError(
                        f"Check connection {c.from_room} to {c.to_room}: expected two distinct rooms"
                    )
            for core in self.vertical_cores:
                if core.room and core.room not in rooms:
                    raise ValueError(f"Unknown core room {core.room}")
        return self


class RoofSpec(Spec):
    type: Literal[
        "flat_parapet",
        "terrace_parapet",
        "gable",
        "hip",
        "mansard",
        "shed",
        "stepped_crown",
        "dome",
        "barrel_vault",
        "sawtooth_industrial",
        "sawtooth_skylight",
    ] = "flat_parapet"
    color: Color | None = None
    material: Id | None = None
    height: Length | None = None
    overhang: Positive | None = None
    access: Point | None = None
    hvac_units: Count | None = None
    vents: Count | None = None
    skylights: Count | None = None
    water_tower: StrictBool | None = None
    solar_array: StrictBool | None = None
    railing: StrictBool | None = None
    pergola: StrictBool | None = None
    tiers: StrictInt | None = Field(None, ge=1, le=12)
    spire: StrictBool | None = None
    lantern: StrictBool | None = None
    bays: StrictInt | None = Field(None, ge=1, le=32)


class StorySpec(Spec):
    id: Id | None = None
    height: StrictFloat = Field(12, gt=0.8, le=256)
    enterable: StrictBool = True
    repeat: Repeat = 1
    setback: Positive | dict[Side, Positive] = 0
    facade: FacadeSpec | None = None
    interior: InteriorSpec | None = None

    @model_validator(mode="after")
    def clearance(self):
        if self.enterable and self.height < 10.5:
            raise ValueError("Enterable stories need at least 10.5 studs of height")
        if self.interior and not self.enterable:
            raise ValueError("Set enterable=true when supplying an interior")
        return self


class WingSpec(Spec):
    id: Id
    footprint: FootprintSpec
    origin: Point = (0, 0)
    attach: Attachment | None = None
    stories: list[StorySpec] = Field(min_length=1, max_length=64)
    roof: RoofSpec | None = None

    @model_validator(mode="after")
    def story_links(self):
        _unique(self.stories, "story")
        levels = sum(story.repeat for story in self.stories)
        if levels > 64:
            raise ValueError("Use at most 64 levels in one wing")
        levels_by_index = [story for story in self.stories for _ in range(story.repeat)]
        footprint = self.footprint.build()
        for story in self.stories:
            if story.setback:
                footprint = footprint.inset(story.setback)
            if story.interior:
                if any(
                    link.height > story.height - 1.1
                    for link in story.interior.connections
                ):
                    raise ValueError("A doorway must clear the floor slab and lintel")
                for core in story.interior.vertical_cores:
                    if core.connects_stories and core.connects_stories[1] >= levels:
                        raise ValueError(
                            f"Core ends beyond level {levels - 1} of wing {self.id}"
                        )
                    if core.connects_stories:
                        start, end = core.connects_stories
                        if not all(
                            level.enterable
                            for level in levels_by_index[start : end + 1]
                        ):
                            raise ValueError("Vertical cores require enterable levels")
        return self


class BuildingSpec(Spec):
    id: Id
    style: Style | None = None
    origin: Point = (0, 0)
    parcel: Id | None = None
    wings: list[WingSpec] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def attachments(self):
        ids = _unique(self.wings, "wing")
        parents = TopologicalSorter()
        for wing in self.wings:
            if wing.attach:
                if wing.attach.to not in ids:
                    raise ValueError(
                        f"Wing {wing.id} references unknown parent {wing.attach.to}"
                    )
                parents.add(wing.id, wing.attach.to)
        try:
            parents.prepare()
        except CycleError as exc:
            raise ValueError(
                f"Cyclic wing attachment: {' -> '.join(exc.args[1])}"
            ) from exc
        return self


class RoadSpec(Spec):
    side: Side
    width: StrictFloat = Field(24, ge=8, le=2048)
    sidewalk: Length = 8
    lamps: StrictBool = True
    crosswalks: StrictBool = True


class ParcelSpec(Spec):
    id: Id
    x: Coord
    z: Coord
    width: Length
    depth: Length


class PlazaSpec(Spec):
    x: Coord = 0
    z: Coord = 0
    width: Length | None = None
    depth: Length | None = None
    steps: Count = 2
    benches: StrictBool = True


class TreeSpec(Spec):
    x: Coord
    z: Coord
    kind: Literal["oak", "palm", "cypress", "hedge"] = "palm"
    size: Length = 1
    detail: StrictBool = False


class SiteSpec(Spec):
    width: Length = 120
    depth: Length = 100
    roads: list[Side | RoadSpec] = Field(default_factory=list, max_length=4)
    parcels: list[ParcelSpec] = Field(default_factory=list, max_length=32)
    plazas: list[PlazaSpec] = Field(default_factory=list, max_length=16)
    trees: list[TreeSpec] = Field(default_factory=list, max_length=128)
    dress: StrictBool | None = None


class SignageSpec(Spec):
    type: Literal[
        "marquee", "vertical_blade", "fascia_sign", "monument_sign", "billboard"
    ] = "fascia_sign"
    text: str = Field(min_length=1, max_length=80)
    position: tuple[Coord, Coord, Coord] | None = None
    width: Length = 12
    height: Length = 3
    yaw: Coord = 0
    building: Id | None = None
    wing: Id | None = None
    side: Side = "south"
    neon: StrictBool = True


class RealismSpec(Spec):
    mood: Mood = "vice_city_golden"
    interior_fitout: StrictBool = False
    hero_props: StrictBool = True
    exterior_bevels: StrictBool = False
    weathering: Unit = 0.35
    wetness: Unit = 0.45
    rooftop_greebles: Literal["none", "minimal", "standard", "rich"] = "standard"
    street_dressing: Literal["none", "minimal", "standard", "lively"] = "none"
    decals: StrictBool = False
    back_alley_detail: StrictBool = False


class LightingSpec(Spec):
    default_time: Literal["day", "sunset", "night"] = "day"
    interior_warmth: StrictFloat = Field(2900, ge=1000, le=12000)


class Blueprint(Spec):
    schema_version: Literal["2.0"] = "2.0"
    name: str = Field(min_length=1, max_length=48)
    seed: StrictInt = Field(42, ge=0, le=999999)
    style: Style = "art_deco"
    batch_mode: Literal["hybrid", "static"] = "hybrid"
    site_context: Literal["urban", "waterfront", "park", "campus", "studio"] = "urban"
    glass_mode: Glass = "real_glass"
    palette: dict[Slot, Color] = Field(default_factory=dict)
    materials: dict[Slot, Id] = Field(default_factory=dict)
    site: SiteSpec = Field(default_factory=SiteSpec)
    buildings: list[BuildingSpec] = Field(min_length=1, max_length=32)
    signage: list[SignageSpec] = Field(default_factory=list, max_length=32)
    realism: RealismSpec = Field(default_factory=RealismSpec)
    lighting: LightingSpec = Field(default_factory=LightingSpec)

    @model_validator(mode="after")
    def site_links(self):
        if not self.name.strip() or not self.name.isprintable():
            raise ValueError("Choose a printable, nonempty project name")
        buildings = _unique(self.buildings, "building")
        parcels = _unique(self.site.parcels, "parcel")
        streets = [
            road if isinstance(road, str) else road.side for road in self.site.roads
        ]
        if len(streets) != len(set(streets)):
            raise ValueError("Duplicate road on the same site edge")
        for building in self.buildings:
            if building.parcel and building.parcel not in parcels:
                raise ValueError(f"Unknown parcel {building.parcel}")
        for sign in self.signage:
            if sign.building and sign.building not in buildings:
                raise ValueError(f"Unknown sign building {sign.building}")
            if sign.wing:
                building = next(
                    b
                    for b in self.buildings
                    if not sign.building or b.id == sign.building
                )
                if not any(w.id == sign.wing for w in building.wings):
                    raise ValueError(f"Unknown sign wing {sign.wing}")
        return self


Pointer = Annotated[str, Field(pattern=r"^(?:/(?:[^~/]|~[01])*)*$", max_length=2048)]


class ValueEdit(Spec):
    op: Literal["add", "replace", "test"]
    path: Pointer
    value: JsonValue


class Remove(Spec):
    op: Literal["remove"]
    path: Pointer


class Transfer(Spec):
    op: Literal["copy", "move"]
    path: Pointer
    source: Pointer = Field(alias="from")


class StoryEdit(Spec):
    building_id: Id
    wing_id: Id
    story_id: Id


class SetStoryCount(StoryEdit):
    op: Literal["set_story_count"]
    repeat: Repeat


class AddWing(Spec):
    op: Literal["add_wing"]
    building_id: Id
    wing_spec: WingSpec


class UpdateFacade(StoryEdit):
    op: Literal["update_facade"]
    side: Literal["north", "east", "south", "west", "default"] = "default"
    facade_patch: BaySpec


class AddConnection(StoryEdit):
    op: Literal["add_connection"]
    from_room: Id
    to_room: Id
    door_type: Door = "door"


class AddRoom(StoryEdit):
    op: Literal["add_room"]
    room: ZoneNode
    axis: Literal["x", "z"] = "x"


class SwapMaterial(Spec):
    op: Literal["swap_material"]
    slot: Slot
    material_id: Id


class UpdatePalette(Spec):
    op: Literal["update_palette"]
    updates: dict[Slot, Color] = Field(min_length=1)


class SetRoof(Spec):
    op: Literal["set_roof"]
    building_id: Id
    wing_id: Id
    roof_spec: RoofSpec


class SetRealism(Spec):
    op: Literal["set_realism"]
    updates: RealismSpec


Operation = Annotated[
    ValueEdit
    | Remove
    | Transfer
    | SetStoryCount
    | AddWing
    | UpdateFacade
    | AddConnection
    | AddRoom
    | SwapMaterial
    | UpdatePalette
    | SetRoof
    | SetRealism,
    Field(discriminator="op"),
]


class Patch(RootModel):
    root: list[Operation] = Field(min_length=1, max_length=128)


SECTIONS = {
    "root": Blueprint,
    "wing": WingSpec,
    "facade": FacadeSpec,
    "interior": InteriorSpec,
    "roof": RoofSpec,
    "site": SiteSpec,
    "patch": Patch,
}


def get_schema(section="root"):
    """Export only the selected grammar and its transitive model definitions."""
    if section not in SECTIONS:
        raise ValueError(f"Unknown section. Choose from {', '.join(SECTIONS)}")
    return SECTIONS[section].model_json_schema(by_alias=True)
