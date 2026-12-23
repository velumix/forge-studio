"""The small, UI-independent API shared by plugins, Studio and the MCP server."""

import json
import os
import re
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from functools import cache
from importlib import import_module
from math import atan2, degrees, hypot, isfinite
from pathlib import Path
from time import time

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.environ.get("FORGE_DB", ROOT / "data" / "projects.db"))
MAX_PARTS = 10_000
PALETTES = {
    "South Beach": ("FFF2DB", "FF9580", "156B74", "488396", "FFCE8F"),
    "Sandstone": ("F5EADA", "B87542", "394556", "598399", "FFD591"),
    "Glacier": ("E1EAFF", "81AFCB", "2A3750", "447299", "B9F5FF"),
    "Terracotta": ("DB7956", "F5C49A", "483634", "416177", "FFDA96"),
    "Forest": ("8FAF96", "DAA976", "223C3D", "64A2A2", "FFEFBA"),
    "Graphite": ("495368", "D19157", "242736", "436886", "FFBC6A"),
}


@dataclass(frozen=True)
class Part:
    name: str
    position: tuple
    size: tuple
    color: str
    material: str
    shape: str = "Block"
    rotation: tuple = (0, 0, 0)
    transparency: float = 0
    triangles: tuple = ()
    material_id: str = ""
    preview_only: bool = False
    spray_cell: int | None = None
    print_cell: int | None = None


def is_light(part):
    """Compatibility for generators predating semantic light descriptors."""
    return part.material == "Neon" and part.name in ("Diffuser", "Lamp", "Canopy light")


@dataclass
class Scene:
    parts: list[Part] = field(default_factory=list)
    floor_elevations: tuple[float, ...] = ()
    graph: object = field(default=None, compare=False, repr=False)
    collisions: list = field(default_factory=list)
    lights: list | None = None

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
        material="SmoothPlastic",
        *,
        shape="Block",
        rotation=(0, 0, 0),
        transparency=0,
    ) -> None:
        """Add a part by center and full dimensions. Euler angles are XYZ degrees."""
        if not isinstance(name, str) or not name or not name.isprintable():
            raise ValueError("Expected a printable part name")
        if not all(
            type(v) in (int, float) and abs(v) <= 10000 for v in (x, y, z, w, h, d)
        ) or not all(0.05 <= v <= 2048 for v in (w, h, d)):
            raise ValueError(f"Invalid dimensions or position for {name}")
        if (
            not isinstance(color, str)
            or not isinstance(material, str)
            or not re.fullmatch("[0-9a-fA-F]{6}", color)
            or not re.fullmatch("[a-zA-Z]+", material)
        ):
            raise ValueError("Expected a hex color and a material name")
        if len(self.parts) >= MAX_PARTS:
            raise ValueError(f"Scene exceeds {MAX_PARTS:,} parts")
        if shape not in ("Block", "Cylinder", "Ball", "Wedge", "CornerWedge"):
            raise ValueError(f"Invalid shape for {name}")
        if (shape == "Cylinder" and h != d) or (shape == "Ball" and not w == h == d):
            raise ValueError(f"Unequal diameters for {name}")
        if (
            type(transparency) not in (float, int)
            or not 0 <= transparency <= 1
            or not isinstance(rotation, (tuple, list))
            or len(rotation) != 3
            or any(type(v) not in (int, float) or not abs(v) <= 36000 for v in rotation)
        ):
            raise ValueError(f"Invalid rotation or transparency for {name}")
        self.parts.append(
            Part(
                name,
                (x, y, z),
                (w, h, d),
                color,
                material,
                shape,
                tuple(rotation),
                transparency,
            )
        )

    def rod(
        self, name, start, end, diameter, color, material="Metal", *, transparency=0
    ):
        """Place a cylinder between two endpoints in world space."""
        dx, dy, dz = (b - a for a, b in zip(start, end, strict=True))
        center = tuple((a + b) / 2 for a, b in zip(start, end, strict=True))
        angle = (0, degrees(atan2(-dz, dx)), degrees(atan2(dy, hypot(dx, dz))))
        self.box(
            name,
            *center,
            hypot(dx, dy, dz),
            diameter,
            diameter,
            color,
            material,
            shape="Cylinder",
            rotation=angle,
            transparency=transparency,
        )


@dataclass(frozen=True)
class Control:
    label: str
    default: int | bool
    low: int = 0
    high: int = 1

    def __post_init__(self):
        if (
            not isinstance(self.label, str)
            or not self.label.strip()
            or type(self.default) not in (bool, int)
            or type(self.low) is not int
            or type(self.high) is not int
            or not self.low <= self.default <= self.high
        ):
            raise ValueError(f"Invalid control definition: {self.label!r}")


SEED = Control("Seed", 42, 0, 999999)


@dataclass(frozen=True)
class Plugin:
    title: str
    icon: str
    controls: dict[str, Control]
    build: Callable
    palette: str = "Sandstone"

    def __post_init__(self):
        if not callable(self.build) or not all(
            isinstance(v, str) and v.strip() for v in (self.title, self.icon)
        ):
            raise ValueError("Expected a generator title, icon and build function")
        for key, control in self.controls.items():
            if (
                key in ("palette", "seed")
                or not key.isidentifier()
                or not isinstance(control, Control)
            ):
                raise ValueError(f"Invalid or reserved control: {key}")

    def defaults(self) -> dict:
        return {k: c.default for k, c in self.controls.items()} | {
            "palette": self.palette,
            "seed": SEED.default,
        }

    def validated(self, settings: dict) -> dict:
        """Fill in new defaults and validate a live or saved editor state."""
        if not isinstance(settings, dict):
            raise TypeError("Generator settings must be an object")
        values = self.defaults() | settings
        name = values.pop("palette")
        if not isinstance(name, str) or name not in PALETTES:
            raise ValueError(f"Unknown palette: {name!r}")
        controls = self.controls | {"seed": SEED}
        for key, value in values.items():
            c = controls.get(key)
            if (
                c is None
                or type(value) is not type(c.default)
                or not c.low <= value <= c.high
            ):
                raise ValueError(f"Invalid setting: {key}")
        return values | {"palette": name}

    def generate(self, settings: dict) -> Scene:
        values = self.validated(settings)
        name = values.pop("palette")
        scene = Scene()
        self.build(scene, PALETTES[name], **values)
        if not scene.parts:
            raise ValueError("Empty scene")
        return scene


def discover(errors: dict[str, str] | None = None) -> dict[str, Plugin]:
    """Load trusted local modules. An import error only skips that generator."""
    found = {}
    for path in sorted((ROOT / "plugins").glob("[!_]*.py")):
        try:
            with path.open("rb") as source:
                isolated = source.readline(80).strip() == b"# forge:isolated-v1"
            if isolated:
                from .sandbox import load_plugin

                plugin = load_plugin(path)
            else:
                plugin = import_module("plugins." + path.stem).plugin
            if not isinstance(plugin, Plugin):
                raise TypeError("The module must define a Plugin named plugin")
        except Exception as exc:  # noqa: BLE001 - An optional plugin can fail at import for any reason.
            if errors is not None:
                errors[path.stem] = f"{type(exc).__name__}: {exc}"
            continue
        found[path.stem] = plugin
    return found


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True, parents=True)
    con = sqlite3.connect(DB)
    con.execute(
        "CREATE TABLE IF NOT EXISTS projects(name TEXT PRIMARY KEY COLLATE NOCASE, data TEXT, modified REAL)"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS live_preview (id INTEGER PRIMARY KEY CHECK(id=1), "
        "name TEXT COLLATE NOCASE, settings TEXT, frame BLOB)"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS blueprint_history (id INTEGER PRIMARY KEY, "
        "name TEXT COLLATE NOCASE NOT NULL, document TEXT NOT NULL)"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS project_checkpoints ("
        "project TEXT COLLATE NOCASE NOT NULL, "
        "label TEXT COLLATE NOCASE NOT NULL, "
        "generator TEXT NOT NULL, "
        "settings TEXT NOT NULL, "
        "created REAL NOT NULL, "
        "PRIMARY KEY(project, label))"
    )
    return con


def remember_blueprint(db, name, document):
    db.execute(
        "INSERT INTO blueprint_history(name,document) VALUES(?,?)",
        (name, json.dumps(document)),
    )
    db.execute(
        "DELETE FROM blueprint_history WHERE name=? AND id NOT IN "
        "(SELECT id FROM blueprint_history WHERE name=? ORDER BY id DESC LIMIT 100)",
        (name, name),
    )


def history(name):
    with closing(connect()) as db:
        return [
            ("blueprint", json.loads(row[0]))
            for row in db.execute(
                "SELECT document FROM blueprint_history WHERE name=? ORDER BY id",
                (name,),
            )
        ]


def cache_preview(db, name, kind, params, scene):
    """Publish just the latest MCP preview atomically with its settings."""
    from .preview_cache import encode

    db.execute(
        "INSERT OR REPLACE INTO live_preview VALUES(1, ?, ?, ?)",
        (name.strip(), json.dumps([kind, params]), encode(scene, kind)),
    )


def invalidate_preview(db, name):
    db.execute("DELETE FROM live_preview WHERE name=?", (name.strip(),))


def live_preview(name, kind, params):
    from .preview_cache import decode

    with closing(connect()) as db:
        row = db.execute(
            "SELECT settings, frame FROM live_preview WHERE name=?", (name,)
        ).fetchone()
    if row and json.loads(row[0]) == [kind, params]:
        return decode(row[1])
    return None


def save(
    name: str,
    kind: str,
    settings: dict,
    *,
    replace: bool = False,
    preview: Scene | None = None,
) -> None:
    if (
        not isinstance(name, str)
        or not 1 <= len(name.strip()) <= 48
        or not name.isprintable()
    ):
        raise ValueError("Enter a name with 1–48 printable characters.")
    if kind == "blueprint":
        from .blueprint import parse

        settings = parse(settings)
    cmd = "INSERT OR REPLACE" if replace else "INSERT"
    with closing(connect()) as db, db:
        if replace:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute(
                "SELECT data FROM projects WHERE name=?", (name.strip(),)
            ).fetchone()
            if old:
                oldkind, document = json.loads(old[0])
                if oldkind == kind == "blueprint" and document != settings:
                    remember_blueprint(db, name.strip(), document)
                elif oldkind != kind:
                    db.execute(
                        "DELETE FROM blueprint_history WHERE name=?", (name.strip(),)
                    )
        db.execute(
            cmd + " INTO projects(name,data,modified) VALUES (?,?,?)",
            (name.strip(), json.dumps([kind, settings], allow_nan=False), time()),
        )
        if preview is not None:
            cache_preview(db, name, kind, settings, preview)
        else:
            invalidate_preview(db, name)


def projects() -> dict:
    with closing(connect()) as db:
        return {
            name: json.loads(data)
            for name, data in db.execute(
                "SELECT name,data FROM projects ORDER BY modified DESC, rowid DESC"
            )
        }


def luau(scene: Scene, title: str, origin=(0, 0, 0)) -> str:
    """Export fixed geometry, leaving each part individually editable in Studio."""
    if not scene.parts or len(scene.parts) > MAX_PARTS:
        raise ValueError("Invalid part count")
    if len(origin) != 3 or not all(
        type(v) in (int, float) and isfinite(v) for v in origin
    ):
        raise ValueError("Expected three finite coordinates for the origin")

    # Every floor reuses many sizes, colors, materials and part names.
    # Keep these caches scoped to the current export.
    @cache
    def numbers(values):
        return ",".join(f"{float(v):.4f}".rstrip("0").rstrip(".") for v in values)

    @cache
    def quoted(value):
        if not isinstance(value, str) or not value.isprintable():
            raise ValueError("Unsupported character")
        return json.dumps(value, ensure_ascii=False)

    rows = []
    physical = [
        Part(
            c.name,
            c.position,
            c.size,
            "FFFFFF",
            "SmoothPlastic",
            c.shape,
            c.rotation,
            1,
        )
        for c in scene.collisions
    ]
    for p in [*scene.parts, *physical]:
        if p.shape == "Mesh":
            raise ValueError(
                "Custom triangles require mesh export. Use the production compiler."
            )
        rows.append(
            "    {"
            + ",".join(
                [
                    quoted(p.name),
                    numbers(p.position),
                    numbers(p.size),
                    quoted(p.color),
                    quoted(p.material),
                    *(
                        [
                            quoted(p.shape),
                            numbers(p.rotation),
                            numbers((p.transparency,)),
                        ]
                        if p.shape != "Block"
                        or p.rotation != (0, 0, 0)
                        or p.transparency
                        else []
                    ),
                ]
            )
            + "},"
        )
    return f"""-- Forge Studio | {len(rows)} anchored parts
local base = {quoted(title)}
local origin = Vector3.new({numbers(tuple(origin))})
local data = {{
{chr(10).join(rows)}
}}
local model = Instance.new("Model")
model.Name = base
local index = 1
while workspace:FindFirstChild(model.Name) do
    index += 1
    model.Name = base .. " (" .. index .. ")"
end
local ok, err = pcall(function()
    local batch
    for i, row in ipairs(data) do
        if (i - 1) % 500 == 0 then
            batch = Instance.new("Folder")
            batch.Name = "Parts " .. math.ceil(i / 500)
        end
        local wedge = row[10] == "Wedge" or row[10] == "CornerWedge"
        local part = if wedge then Instance.new(row[10] .. "Part") else Instance.new("Part")
        part.Name = row[1]
        part.Anchored = true
        if row[10] then
            if not wedge then part.Shape = Enum.PartType[row[10]] end
            part.Transparency = row[14]
        end
        part.Size = Vector3.new(row[5], row[6], row[7])
        local pos = origin + Vector3.new(row[2], row[3], row[4])
        if row[10] then
            part.CFrame = CFrame.new(pos) * CFrame.Angles(math.rad(row[11]), math.rad(row[12]), math.rad(row[13]))
        else
            part.CFrame = CFrame.new(pos)
        end
        part.Color = Color3.fromHex(row[8])
        part.Material = Enum.Material[row[9]]
        if row[9] == "Glass" then
            part.Reflectance = 0.11
            if row[1] == "Jet" or row[1] == "Spray" or row[1] == "Cascade" then
                part.CanCollide = false
                part.CastShadow = false
            end
        elseif row[9] == "LeafyGrass" then
            part.CanCollide = false
        elseif row[9] == "Neon" and (row[1] == "Diffuser" or row[1] == "Lamp" or row[1] == "Canopy light") then
            local glow = Instance.new("PointLight")
            glow.Color = part.Color
            glow.Range = if row[1] == "Diffuser" then 15 else 8
            glow.Brightness = 1.25
            glow.Shadows = false
            glow.Parent = part
        end
        if {str(scene.lights is not None or bool(scene.collisions)).lower()} then
            local physical = i > {len(scene.parts)}
            part.CanCollide = physical
            part.CanQuery = physical
            part.CanTouch = false
            part.CastShadow = not physical
        end
        part.Parent = batch
        if i % 500 == 0 or i == #data then
            if not model.Parent then model.Parent = workspace end
            batch.Parent = model
            if i < #data then task.wait() end
        end
    end
end)
if not ok then
    model:Destroy()
    error(err)
end
return "Forge created " .. model.Name .. " (" .. #data .. " parts)"
"""
