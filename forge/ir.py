"""Y-up architecture in studs. Semantic elements stay separate from render buffers."""

from dataclasses import dataclass, field, replace
from math import atan2, degrees, hypot, isfinite
from typing import Literal

from . import core
from .bevel import Bevel
from .geometry import rotations

Shape = Literal[
    "Block",
    "BeveledBox",
    "Revolved",
    "Cylinder",
    "Ball",
    "Wedge",
    "CornerWedge",
    "ExtrudedPolygon",
    "SweptProfile",
]
Role = Literal[
    "exterior_shell",
    "interior_wall",
    "floor_slab",
    "roof",
    "trim",
    "glass_opaque",
    "glass_transparent",
    "kit_instance",
    "furniture",
    "foliage",
    "decal",
]
Vec = tuple[float, float, float]
ZERO = (0.0, 0.0, 0.0)


@dataclass(frozen=True)
class BooleanCutout:
    kind: Literal["DoorOpening", "WindowOpening", "ArchOpening", "StairwellCutout"]
    offset: Vec
    size: Vec
    rise: float = 0

    def boxes(self):
        """Retain simple collision intervals beneath an elliptical arch."""
        if not self.rise:
            yield self
            return
        x, y, z = self.offset
        w, h, d = self.size
        yield BooleanCutout(self.kind, (x, y - self.rise / 2, z), (w, h - self.rise, d))
        for i in range(12):
            t = (i + 0.5) / 12
            width = w * (1 - t * t) ** 0.5
            center = y + h / 2 - self.rise * (1 - t)
            yield BooleanCutout(self.kind, (x, center, z), (width, self.rise / 12, d))


@dataclass(frozen=True)
class InteractiveInstance:
    kind: Literal[
        "HingedDoor",
        "SlidingDoor",
        "PointLight",
        "SpotLight",
        "SurfaceLight",
        "SurfaceGui",
        "TrussPart",
        "Beam",
        "Seat",
        "SpawnLocation",
    ]
    name: str
    position: Vec
    size: Vec = (1, 1, 1)
    properties: dict = field(default_factory=dict)

    @property
    def pivot(self):
        return self.properties.get("pivot", self.position)

    @property
    def swing(self):
        return self.properties.get("swing", 0)


@dataclass(frozen=True)
class LightSpec:
    name: str
    position: Vec
    color: str = "FFDBA5"
    range: float = 12
    brightness: float = 1
    shadows: bool = False
    kind: str = "PointLight"

    def __post_init__(self):
        object.__setattr__(self, "range", max(0.1, min(32.0, self.range)))


@dataclass(frozen=True)
class CollisionPrimitive:
    name: str
    position: Vec
    size: Vec
    shape: str = "Block"
    rotation: Vec = ZERO
    can_collide: bool = True
    can_query: bool = True
    can_touch: bool = False
    cast_shadow: bool = False

    def preview(self):
        return core.Part(
            self.name,
            self.position,
            tuple(x + 0.08 for x in self.size),
            "009FEE" if self.shape == "Wedge" else "31FFAC",
            "Neon",
            self.shape,
            self.rotation,
            0.52,
        )


def _subtract(box, hole):
    """Disjoint 3D residuals after one local axis-aligned opening."""
    low, high = box
    start = [
        max(a, b - c / 2) for a, b, c in zip(low, hole.offset, hole.size, strict=True)
    ]
    stop = [
        min(a, b + c / 2) for a, b, c in zip(high, hole.offset, hole.size, strict=True)
    ]
    if any(a >= b for a, b in zip(start, stop, strict=True)):
        yield box
        return
    low, high = list(low), list(high)
    for axis in range(3):
        if start[axis] - low[axis] >= 0.04999:
            end = high.copy()
            end[axis] = start[axis]
            yield low.copy(), end
        if high[axis] - stop[axis] >= 0.04999:
            begin = low.copy()
            begin[axis] = stop[axis]
            yield begin, high.copy()
        low[axis], high[axis] = start[axis], stop[axis]


@dataclass
class SolidVolume:
    name: str
    position: Vec
    size: Vec
    color: str
    material: str = "Concrete"
    shape: Shape = "Block"
    rotation: Vec = ZERO
    transparency: float = 0
    role: Role = "exterior_shell"
    material_id: str = ""
    merge_group: str = ""
    instance_key: str | None = None
    collide: bool = False
    cutouts: list[BooleanCutout] = field(default_factory=list)
    triangles: tuple = ()
    polygon: tuple = ()
    can_touch: bool = False
    can_query: bool = False
    can_collide: bool = False
    preview_only: bool = False
    spray_cell: int | None = None
    print_cell: int | None = None

    def __post_init__(self):
        if any(not isfinite(x) or x <= 0 or x > 2048 for x in self.size):
            raise ValueError(f"Invalid dimensions for {self.name}: {self.size}")
        if not self.material_id:
            self.material_id = self.material
        if not self.merge_group:
            self.merge_group = (
                "Interior"
                if self.role in ("furniture", "interior_wall", "floor_slab")
                else "Exterior"
            )

    @property
    def cast_shadow(self):
        return self.role in ("exterior_shell", "floor_slab", "interior_wall", "roof")

    def cut(self, kind, offset, size, *, rise=0):
        if self.shape in ("BeveledBox", "Revolved"):
            raise ValueError("Cut the structural host and bevel its trim separately")
        if not all(isfinite(d) and d > 0 for d in size):
            raise ValueError("Cut sizes must be positive")
        if rise and (kind != "ArchOpening" or not 0 < rise < size[1]):
            raise ValueError("An arch must rise above a positive clear opening")
        hole = BooleanCutout(kind, tuple(offset), tuple(size), rise)
        self.cutouts.append(hole)
        return hole

    def collision_cuts(self):
        for hole in self.cutouts:
            yield from hole.boxes()

    def pieces(self, *, visual=False):
        if not self.cutouts:
            yield self
            return
        if visual and any(h.rise for h in self.cutouts):
            from .compiler.csg import arched_wall

            yield replace(self, triangles=arched_wall(self), cutouts=[])
            return
        if self.triangles:
            from .solids import cut_prism

            yield from cut_prism(self)
            return
        boxes = [(tuple(-d / 2 for d in self.size), tuple(d / 2 for d in self.size))]
        for hole in self.collision_cuts():
            boxes = [remain for box in boxes for remain in _subtract(box, hole)]
        rotation = rotations([self.rotation])[0] if any(self.rotation) else None
        for low, high in boxes:
            offset = tuple((a + b) / 2 for a, b in zip(low, high, strict=True))
            if rotation is not None:
                offset = rotation @ offset
            center = tuple(
                float(a + b) for a, b in zip(self.position, offset, strict=True)
            )
            size = tuple(b - a for a, b in zip(low, high, strict=True))
            yield replace(self, position=center, size=size, cutouts=[])

    def preview(self):
        return core.Part(
            self.name,
            self.position,
            self.size,
            self.color,
            self.material,
            "Mesh" if self.triangles else self.shape,
            self.rotation,
            self.transparency,
            self.triangles,
            self.material_id if self.material_id != self.material else "",
            self.preview_only,
            self.spray_cell,
            self.print_cell,
        )


class Node:
    def __init__(self, id, **metadata):
        self.id = id
        self.metadata = metadata
        self.elements = []
        self.children = []

    def add(self, value):
        if isinstance(value, Node):
            self.children.append(value)
        else:
            self.elements.append(value)
        return value

    def nodes(self):
        yield self
        for child in self.children:
            yield from child.nodes()

    def walk(self):
        for node in self.nodes():
            yield from node.elements

    def box(
        self,
        name,
        x,
        y,
        z,
        w,
        h,
        d,
        color,
        material="Concrete",
        *,
        role="exterior_shell",
        shape="Block",
        rotation=ZERO,
        transparency=0,
        instance_key=None,
        collide=False,
        material_id=None,
        merge_group=None,
        bevel: Bevel | None = None,
    ):
        corners = ()
        if bevel is not None:
            if shape != "Block":
                raise ValueError("Only a box can use an edge bevel")
            corners = bevel.triangles((w, h, d))
            shape = "BeveledBox"
        return self.add(
            SolidVolume(
                name,
                (x, y, z),
                (w, h, d),
                color.lstrip("#"),
                material,
                shape,
                tuple(rotation),
                transparency,
                role,
                material_id,
                merge_group,
                instance_key,
                collide,
                triangles=corners,
            )
        )

    def rod(self, name, start, end, diameter, color, material="Metal", **kwargs):
        dx, dy, dz = (b - a for a, b in zip(start, end, strict=True))
        center = tuple((a + b) / 2 for a, b in zip(start, end, strict=True))
        rot = (0, degrees(atan2(-dz, dx)), degrees(atan2(dy, hypot(dx, dz))))
        return self.box(
            name,
            *center,
            hypot(dx, dy, dz),
            diameter,
            diameter,
            color,
            material,
            shape="Cylinder",
            rotation=rot,
            **kwargs,
        )

    def extrude(
        self, name, points, y, height, color, material="Concrete", *, holes=(), **kwargs
    ):
        from .solids import prism

        return self.add(
            prism(name, points, y, height, color, material, holes=holes, **kwargs)
        )

    def sweep(self, name, profile, path, color, material="Concrete", **kwargs):
        from .solids import sweep

        return self.add(sweep(name, profile, path, color, material, **kwargs))

    def revolve(
        self,
        name,
        origin,
        profile,
        color,
        material="Metal",
        *,
        segments=24,
        flutes=0,
        **kwargs,
    ):
        """Turn a radius/height profile around Y, optionally fluting interior rings."""
        from .solids import revolve

        if kwargs.get("collide"):
            raise ValueError("Use an explicit collider for a turned profile")
        return self.add(
            revolve(
                name,
                origin,
                profile,
                color,
                material,
                segments=segments,
                flutes=flutes,
                **kwargs,
            )
        )

    def collider(self, name, position, size, shape="Block", rotation=ZERO):
        return self.add(
            CollisionPrimitive(
                name, tuple(position), tuple(size), shape, tuple(rotation)
            )
        )

    def interactive(self, kind, name, position, size=(1, 1, 1), **properties):
        if kind in ("PointLight", "SpotLight", "SurfaceLight"):
            return self.light(name, position, kind=kind, **properties)
        return self.add(
            InteractiveInstance(kind, name, tuple(position), tuple(size), properties)
        )

    def light(
        self,
        name,
        position,
        color="FFDBA5",
        range=12,
        brightness=1,
        shadows=False,
        kind="PointLight",
    ):
        return self.add(
            LightSpec(name, tuple(position), color, range, brightness, shadows, kind)
        )


class Room(Node):
    def __init__(self, id, bounds, program="room"):
        super().__init__(id)
        self.bounds = tuple(bounds)
        self.program = program


class Story(Node):
    def __init__(self, id, footprint, y, height, index, enterable=True, seed=42):
        super().__init__(id)
        self.footprint = footprint
        self.bounds = footprint.bounds
        self.y, self.height, self.index, self.enterable, self.seed = (
            y,
            height,
            index,
            enterable,
            seed,
        )
        self.slab = self.deck(y)

    def deck(self, y, role="floor_slab"):
        x0, z0, x1, z1 = self.bounds
        fp = self.footprint
        if (
            len(fp.points) == 4
            and not fp.holes
            and set(fp.points) == {(x, z) for x in (x0, x1) for z in (z0, z1)}
        ):
            return self.box(
                "Slab",
                (x0 + x1) / 2,
                y - 0.4,
                (z0 + z1) / 2,
                x1 - x0,
                0.8,
                z1 - z0,
                "D7C3A7",
                role=role,
                collide=True,
            )
        return self.extrude(
            "Slab",
            fp.points,
            y - 0.8,
            0.8,
            "D7C3A7",
            holes=fp.holes,
            role=role,
            collide=True,
        )

    def room(self, id, bounds, program="room"):
        return self.add(Room(id, bounds, program))

    def facade(self, spec=None, **kwargs):
        from .arch.walls import facade

        facade(self, spec, **kwargs)
        return self

    def cut_opening(self, side, **kwargs):
        from .arch.walls import cut_opening

        return cut_opening(self, side, **kwargs)


class Site(Node):
    pass


class SceneGraph(Node):
    def __init__(self, name="Building", site_context="urban", seed=42):
        super().__init__(name)
        self.name, self.site_context, self.seed = name, site_context, seed
        self.site = self.add(Site("site"))

    @classmethod
    def from_legacy_scene(cls, scene, name="Legacy"):
        graph = cls(name)
        graph.metadata["levels"] = scene.floor_elevations
        for p in scene.parts:
            graph.site.add(
                SolidVolume(
                    p.name,
                    p.position,
                    p.size,
                    p.color,
                    p.material,
                    p.shape,
                    p.rotation,
                    p.transparency,
                    triangles=p.triangles,
                    material_id=p.material_id,
                    print_cell=p.print_cell,
                    collide=not scene.collisions
                    and not p.triangles
                    and p.material not in ("LeafyGrass", "Neon")
                    and p.name not in ("Jet", "Spray", "Cascade"),
                )
            )
        graph.site.elements.extend(scene.collisions)
        if scene.lights is not None:
            graph.site.elements.extend(scene.lights)
        else:
            for part in scene.parts:
                if core.is_light(part):
                    graph.site.light(
                        part.name,
                        part.position,
                        part.color,
                        15 if part.name == "Diffuser" else 8,
                        1.25,
                    )
        return graph

    def volumes(self, *, visual=False):
        for element in self.walk():
            if isinstance(element, SolidVolume):
                yield from element.pieces(visual=visual)

    @property
    def collisions(self):
        result = [e for e in self.walk() if isinstance(e, CollisionPrimitive)]
        for v in self.volumes():
            if not v.collide:
                continue
            if v.shape == "BeveledBox":
                result.append(
                    CollisionPrimitive(v.name, v.position, v.size, "Block", v.rotation)
                )
            elif v.triangles:
                from .solids import prism_collisions

                result.extend(prism_collisions(v))
            else:
                result.append(
                    CollisionPrimitive(v.name, v.position, v.size, v.shape, v.rotation)
                )
        return result

    @property
    def lights(self):
        return [e for e in self.walk() if isinstance(e, LightSpec)]

    @property
    def floor_elevations(self):
        return tuple(
            sorted({s.y for s in self.nodes() if isinstance(s, Story)})
        ) or self.metadata.get("levels", ())

    def to_preview_parts(self, show_collisions=False):
        parts = [
            s.preview()
            for s in self.volumes(visual=True)
            if not show_collisions or s.name not in ("Nosing", "Tread")
        ]
        if show_collisions:
            parts.extend(c.preview() for c in self.collisions)
        return parts

    def to_scene(self):
        scene = core.Scene()
        self.populate(scene)
        return scene

    def populate(self, scene):
        scene.parts.extend(self.to_preview_parts())
        if len(scene.parts) > core.MAX_PARTS:
            raise ValueError(f"Scene exceeds {core.MAX_PARTS:,} preview parts")
        scene.floor_elevations = self.floor_elevations
        scene.collisions = self.collisions
        scene.lights = self.lights
        scene.graph = self
        return scene


class LegacySceneAdapter:
    from_legacy_scene = SceneGraph.from_legacy_scene
    to_preview_parts = staticmethod(SceneGraph.to_preview_parts)
