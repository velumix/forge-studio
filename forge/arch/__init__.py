"""Parametric SDK for buildings in studs, with +Y up and +Z south."""

from ..bevel import Bevel
from ..ir import Node, Story
from .footprint import Footprint
from .interior import ElevatorShaft, FloorPlan, Staircase, furniture
from .roofs import Roof
from .site import Site
from .walls import WallSpec

__all__ = [
    "Bevel",
    "Building",
    "ElevatorShaft",
    "FloorPlan",
    "Footprint",
    "Roof",
    "Site",
    "Staircase",
    "WallSpec",
    "Wing",
    "furniture",
]


class Wing(Node):
    def __init__(self, id, footprint, y=1, seed=42):
        super().__init__(id)
        self.footprint = self.base = footprint
        self.top = y
        self.seed = seed
        self.stories = []
        self.roof = None

    @property
    def bounds(self):
        return self.footprint.bounds

    def add_story(
        self, height=12, enterable=True, *, id=None, setback=0, footprint=None
    ):
        if height <= 0.8 or self.roof:
            raise ValueError(
                "Add stories taller than their slabs before setting the roof"
            )
        if footprint:
            self.footprint = footprint
        if setback:
            self.footprint = self.footprint.inset(setback)
        i = len(self.stories)
        story = self.add(
            Story(
                id or f"floor_{i}",
                self.footprint,
                self.top,
                height,
                i,
                enterable,
                self.seed + i,
            )
        )
        self.stories.append(story)
        self.top += height
        return story

    def add_stories(self, count, height=12, enterable=True, setback=0):
        return [
            self.add_story(height, enterable, setback=setback if i else 0)
            for i in range(count)
        ]

    def set_roof(self, spec):
        from .roofs import build_roof, from_dict

        if not self.stories or self.roof:
            raise ValueError("Set one roof on a completed wing")
        self.roof = from_dict(spec) if isinstance(spec, dict) else spec
        self.roof_slab = self.stories[-1].deck(self.top, role="roof")
        build_roof(self, self.roof)
        return self


class Building(Node):
    def __init__(self, graph, id, style="art_deco", seed=None):
        super().__init__(id)
        self.style = style
        self.seed = graph.seed if seed is None else seed
        self.wings = {}
        graph.site.add(self)

    def add_wing(self, id, footprint, origin=(0, 0), attach=None, y=1):
        if id in self.wings:
            raise ValueError(f"Duplicate wing: {id}")
        fp = footprint.translated(*origin)
        if attach:
            parent, edge, *args = attach
            target = self.wings[parent]
            if edge == "top":
                y = target.top
            fp = fp.attach(
                target.footprint if edge == "top" else target.base, edge, *args
            )
        self.wings[id] = self.add(Wing(id, fp, y, self.seed))
        return self.wings[id]

    def add_staircase(self, stair, wing=None):
        levels = (self.wings[wing] if wing else next(iter(self.wings.values()))).stories
        end = stair.to_story if stair.to_story is not None else len(levels) - 1
        if not 0 <= stair.from_story < end < len(levels):
            raise ValueError("Stair endpoints must be existing levels in the wing")
        return [
            stair.build(levels[i], levels[i + 1], center=stair.center)
            for i in range(stair.from_story, end)
        ]
