"""Reviewable, restricted generator scripts. Never import submitted Python in the editor.

This is defense in depth for local authoring, not a security boundary for hostile
Python. Use FORGE_ALLOW_PLUGIN_AUTHORING=0 to disable authoring.
"""

import ast
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import get_args

from . import core
from .ipc import notify_desktop

MARKER = "# forge:isolated-v1"
_HEADER = (
    MARKER + "\nfrom forge.sandbox import load_plugin\nplugin = load_plugin(__file__)\n"
)
TIMEOUT = 5
SOURCE_LIMIT = 64 * 1024
PACKET_LIMIT = 12 * 1024 * 1024
MAX_TRIANGLES = 600_000
_LOCK = threading.Lock()

EXPORTS = {
    "math": {s for s in dir(math) if not s.startswith("_")},
    "colorsys": [
        "rgb_to_hls",
        "hls_to_rgb",
        "rgb_to_hsv",
        "hsv_to_rgb",
        "rgb_to_yiq",
        "yiq_to_rgb",
    ],
    "random": [
        "Random",
        "choice",
        "choices",
        "randint",
        "randrange",
        "uniform",
        "sample",
        "shuffle",
        "random",
        "seed",
        "getrandbits",
        "triangular",
        "gauss",
    ],
    "itertools": [
        "chain",
        "combinations",
        "combinations_with_replacement",
        "permutations",
        "product",
        "repeat",
        "pairwise",
        "islice",
        "accumulate",
        "zip_longest",
    ],
    "dataclasses": ["dataclass", "field", "replace"],
    "typing": [
        "List",
        "Dict",
        "Tuple",
        "Optional",
        "Literal",
        "Iterable",
        "Sequence",
        "Mapping",
        "Union",
        "Any",
    ],
    "forge.core": ["Scene", "Plugin", "Control", "PALETTES"],
    "forge.ir": ["SceneGraph", "Story", "Node", "Room"],
    "forge.arch": [
        "Site",
        "Building",
        "Wing",
        "Footprint",
        "Roof",
        "WallSpec",
        "Staircase",
        "ElevatorShaft",
        "FloorPlan",
        "furniture",
    ],
    "forge.arch.footprint": [
        "Footprint",
        "Rect",
        "RoundedRect",
        "ChamferRect",
        "LShape",
        "UShape",
        "HShape",
        "Courtyard",
        "Circle",
        "Octagon",
        "Polygon",
        "edges",
    ],
    "forge.arch.roofs": [
        "Roof",
        "FlatParapet",
        "TerraceParapet",
        "Gable",
        "Hip",
        "Mansard",
        "SteppedCrown",
        "Dome",
        "BarrelVault",
        "Shed",
        "Sawtooth",
    ],
    "forge.arch.interior": ["FloorPlan", "Staircase", "furniture", "ElevatorShaft"],
    "forge.arch.walls": ["WallSpec"],
    "forge.arch.site": ["Site", "Parcel"],
}
BUILTINS = frozenset(
    [
        "abs",
        "all",
        "any",
        "bool",
        "dict",
        "enumerate",
        "float",
        "int",
        "len",
        "list",
        "map",
        "max",
        "min",
        "next",
        "pow",
        "range",
        "reversed",
        "round",
        "set",
        "sorted",
        "str",
        "sum",
        "tuple",
        "zip",
        "filter",
        "iter",
        "slice",
        "divmod",
        "hex",
        "bytes",
        "Exception",
        "ValueError",
        "TypeError",
        "AssertionError",
        "isinstance",
    ]
)
_ATTRIBUTES = set().union(*EXPORTS.values(), *(s.split(".") for s in EXPORTS)) | {
    "append",
    "extend",
    "insert",
    "pop",
    "clear",
    "count",
    "index",
    "keys",
    "items",
    "values",
    "get",
    "copy",
    "update",
    "add",
    "discard",
    "sort",
    "reverse",
    "lower",
    "upper",
    "join",
    "strip",
    "split",
    "startswith",
    "endswith",
    "hex",
    "fromhex",
    "bit_length",
    "box",
    "rod",
    "collider",
    "interactive",
    "extrude",
    "sweep",
    "light",
    "populate",
    "to_scene",
    "to_preview_parts",
    "rect",
    "rounded_rect",
    "chamfer_rect",
    "l_shape",
    "u_shape",
    "h_shape",
    "courtyard",
    "ellipse",
    "circle",
    "octagon",
    "polygon",
    "translated",
    "inset",
    "setback",
    "attach",
    "contains",
    "width",
    "height",
    "depth",
    "center",
    "area",
    "points",
    "holes",
    "add_road",
    "add_tree",
    "add_plaza",
    "rear_alley",
    "dress",
    "add_sign",
    "add_parcel",
    "grid",
    "place",
    "parcels",
    "add_wing",
    "add_staircase",
    "add_story",
    "add_stories",
    "set_roof",
    "facade",
    "cut_opening",
    "flat_parapet",
    "terrace_parapet",
    "gable",
    "hip",
    "mansard",
    "stepped_crown",
    "dome",
    "barrel_vault",
    "shed",
    "sawtooth_industrial",
    "sawtooth_skylight",
    "storefront",
    "curtain_wall",
    "art_deco",
    "spiral",
    "build",
    "connect",
    "furnish",
    "room",
    "rooms",
    "layout",
    "bounds",
    "position",
    "size",
    "name",
    "id",
    "color",
    "parts",
    "site",
    "stories",
    "wings",
    "top",
    "base",
    "footprint",
    "seed",
    "material",
    "x",
    "y",
    "z",
}


def validate_source(source: str):
    """Parse a small script; imports are further restricted by the worker at runtime."""
    if (
        type(source) is not str
        or not source.strip()
        or len(source.encode()) > SOURCE_LIMIT
    ):
        raise ValueError("Expected 1–65536 bytes of Python source")
    try:
        tree = ast.parse(source)
    except (SyntaxError, RecursionError) as exc:
        raise ValueError(f"Invalid plugin source: {exc}") from exc
    nodes = list(ast.walk(tree))
    if len(nodes) > 12_000:
        raise ValueError("Plugin AST is too large")
    names = set(BUILTINS)
    for node in nodes:
        if isinstance(node, ast.alias) and (node.asname or "").startswith("__"):
            raise ValueError("Special names are reserved")
        if isinstance(node, ast.Import):
            for item in node.names:
                if item.name not in EXPORTS:
                    raise ValueError(f"Blocked import: {item.name}")
                names.add(item.asname or item.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level or (node.module not in EXPORTS and node.module != "forge"):
                raise ValueError(f"Blocked import: {node.module}")
            allowed = EXPORTS.get(node.module, ("core", "arch", "ir"))
            for item in node.names:
                if item.name not in allowed:
                    raise ValueError(f"Blocked import: {item.name}")
                names.add(item.asname or item.name)
        elif isinstance(node, ast.ClassDef):
            if node.bases or node.keywords or len(node.decorator_list) != 1:
                raise ValueError("Only simple dataclasses are permitted")
            deco = node.decorator_list[0]
            if isinstance(deco, ast.Call):
                deco = deco.func
            if not isinstance(deco, ast.Name) or deco.id != "dataclass":
                raise ValueError("Only @dataclass classes are permitted")
            names.add(node.name)
        elif isinstance(node, ast.FunctionDef):
            if node.decorator_list or node.name.startswith("__"):
                raise ValueError("Function decorators and special methods are blocked")
            names.add(node.name)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(
            node,
            (
                ast.Global,
                ast.Nonlocal,
                ast.AsyncFunctionDef,
                ast.With,
                ast.Delete,
                ast.Try,
                ast.TryStar,
                ast.Match,
            ),
        ):
            raise ValueError(f"Blocked syntax: {type(node).__name__}")  # noqa: TRY004 - rejected source is invalid input
    for node in nodes:
        if isinstance(node, ast.Name) and (
            node.id.startswith("__") or node.id not in names
        ):
            raise ValueError(f"Blocked name: {node.id}")
        if isinstance(node, ast.Attribute) and (
            not isinstance(node.ctx, ast.Load)
            or node.attr.startswith("_")
            or node.attr not in _ATTRIBUTES
        ):
            raise ValueError(f"Blocked attribute: {node.attr}")
    return tree


def _text(value, limit=128):
    if type(value) is not str or not 0 < len(value) <= limit or not value.isprintable():
        raise ValueError("Invalid text in generator result")
    return value


def _vector(value, *, size=False, limit=10000):
    if len(value) != 3 or any(
        type(n) not in (int, float)
        or not abs(n) <= limit
        or (size and not 0 < n <= 2048)
        for n in value
    ):
        raise ValueError("Invalid generator coordinates")
    return tuple(value)


def triangle_cost(shape, material, points):
    """Account for procedural leafy sprays as well as each visible base mesh."""
    triangles = (
        len(points) // 3 if points else {"Cylinder": 128, "Ball": 256}.get(shape, 12)
    )
    return triangles + (680 if material == "LeafyGrass" else 0)


def _scene(data):
    """Decode only inert JSON values. No class names, callables or pickle on the wire."""
    from .ir import InteractiveInstance, Role, SceneGraph, Shape, SolidVolume

    parts = data["parts"]
    if not 0 < len(parts) <= core.MAX_PARTS:
        raise ValueError("Empty scene or part limit exceeded")
    graph = SceneGraph(_text(data["name"]))
    cost = 0
    for row in parts:
        (
            name,
            pos,
            size,
            color,
            material,
            shape,
            rotation,
            alpha,
            tris,
            role,
            material_id,
            group,
            key,
        ) = row
        if (
            shape not in get_args(Shape)
            or role not in get_args(Role)
            or not re.fullmatch("[A-Fa-f0-9]{6}", color)
            or not re.fullmatch("[a-zA-Z]{1,50}", material)
            or type(alpha) not in (int, float)
            or not 0 <= alpha <= 1
        ):
            raise ValueError("Invalid shape, role or material")
        if (
            bool(tris) != (shape in ("SweptProfile", "ExtrudedPolygon"))
            or len(tris) % 3
        ):
            raise ValueError("Invalid triangle mesh")
        cost += triangle_cost(shape, material, tris)
        if cost > MAX_TRIANGLES:
            raise ValueError("Plugin triangle limit exceeded")
        graph.site.add(
            SolidVolume(
                _text(name),
                _vector(pos),
                _vector(size, size=True),
                color,
                material,
                shape,
                _vector(rotation, limit=36000),
                alpha,
                role,
                _text(material_id),
                _text(group),
                _text(key) if key else None,
                triangles=tuple(_vector(p, limit=0.501) for p in tris),
            )
        )
    if (
        len(data["collision"]) + len(data["lights"]) + len(data["interactive"])
        > core.MAX_PARTS
    ):
        raise ValueError("Too many auxiliary instances")
    for name, p, size, shape, rotation in data["collision"]:
        if shape not in ("Block", "Wedge", "Cylinder", "CornerWedge", "Ball"):
            raise ValueError("Invalid collider")
        graph.site.collider(
            _text(name),
            _vector(p),
            _vector(size, size=True),
            shape,
            _vector(rotation, limit=36000),
        )
    for name, p, color, r, b, shadows, kind in data["lights"]:
        if (
            kind not in ("PointLight", "SpotLight", "SurfaceLight")
            or not re.fullmatch("[a-fA-F0-9]{6}", color)
            or not (0 < r <= 32 and 0 <= b <= 100)
        ):
            raise ValueError("Invalid light")
        graph.site.light(_text(name), _vector(p), color, r, b, bool(shadows), kind)
    for kind, name, p, size, props in data["interactive"]:
        if kind not in get_args(
            InteractiveInstance.__annotations__["kind"]
        ) or not isinstance(props, dict):
            raise ValueError("Invalid interactive instance")
        graph.site.add(
            InteractiveInstance(
                kind, _text(name), _vector(p), _vector(size, size=True), props
            )
        )
    levels = data["levels"]
    if len(levels) > 1024 or any(
        type(y) not in (int, float) or not abs(y) <= 10000 for y in levels
    ):
        raise ValueError("Invalid floor levels")
    graph.metadata["levels"] = tuple(levels)
    result = graph.to_scene()
    if not data["graph"]:
        result.graph = None
        result.lights = None
    return result


def _run(source, settings=None):
    # -I ignores the current directory and PYTHONPATH. Only the installed SDK
    # source tree is added, never the path of the submitted script.
    root = Path(__file__).resolve().parents[1]
    cmd = f"import sys; sys.path.insert(0,{str(root)!r}); from forge._worker import main; main()"
    env = {
        key: os.environ[key]
        for key in ("SystemRoot", "WINDIR", "TEMP", "TMP")
        if key in os.environ
    }
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    request = json.dumps([source, settings], allow_nan=False).encode()
    try:
        with tempfile.TemporaryFile() as output:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", "-c", cmd],
                input=request,
                cwd=root,
                env=env,
                stdout=output,
                stderr=subprocess.DEVNULL,
                timeout=TIMEOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                check=False,
            )
            output.seek(0)
            payload = output.read(PACKET_LIMIT + 1)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Plugin worker timed out") from exc
    if proc.returncode or not payload or len(payload) > PACKET_LIMIT:
        raise ValueError("Plugin worker failed or exceeded resource limits")
    response = json.loads(payload)
    if "error" in response:
        raise ValueError(response["error"])
    return response["plugin"], _scene(response["scene"])


def _plugin(source, metadata):
    def build(scene, palette, **parameters):
        name = next(k for k, p in core.PALETTES.items() if palette == p)
        _, built = _run(source, parameters | {"palette": name})
        scene.parts, scene.graph = built.parts, built.graph
        scene.collisions, scene.lights = built.collisions, built.lights
        scene.floor_elevations = built.floor_elevations

    title, icon, controls, palette = metadata
    if (
        palette not in core.PALETTES
        or len(controls) > 64
        or not re.fullmatch("[a-zA-Z0-9-]{1,48}", icon)
    ):
        raise ValueError("Invalid plugin metadata")
    options = {
        _text(key, 48): core.Control(_text(label), default, lo, hi)
        for key, (label, default, lo, hi) in controls.items()
    }
    if any(abs(n) > 1_000_000 for c in options.values() for n in (c.low, c.high)):
        raise ValueError("Control out of range")
    return core.Plugin(_text(title), icon, options, build, palette)


def _read(path):
    if path.is_symlink() or path.stat().st_size > 4 * SOURCE_LIMIT:
        raise ValueError("Refusing to replace a linked or oversized file")
    text = path.read_text(encoding="utf-8")
    if not text.startswith(_HEADER + "# "):
        raise ValueError("Refusing to overwrite an existing local plugin")
    meta, _, code = text[len(_HEADER) + 2 :].partition("\n")
    lines = code.removesuffix("\n").split("\n")
    if any(not s.startswith("#| ") for s in lines):
        raise ValueError("Invalid isolated plugin file")
    return "\n".join(s[3:] for s in lines), json.loads(meta)


def load_plugin(path):
    source, metadata = _read(Path(path))
    validate_source(source)
    return _plugin(source, metadata)


def author_plugin(key, source):
    """Validate, dry-run defaults and publish a reviewable isolated plugin atomically."""
    if os.getenv("FORGE_ALLOW_PLUGIN_AUTHORING") == "0":
        raise ValueError("Plugin authoring is disabled by FORGE_ALLOW_PLUGIN_AUTHORING")
    if not re.fullmatch("[a-z][a-z0-9_]{0,47}", key) or re.fullmatch(
        "blueprint|con|prn|aux|nul|com[0-9]|lpt[0-9]", key
    ):
        raise ValueError("Invalid or reserved plugin key")
    if not isinstance(source, str):
        raise TypeError("Plugin source must be text")
    source = source.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    validate_source(source)
    directory = core.ROOT / "plugins"
    path = directory / f"{key}.py"
    with _LOCK:
        if (
            directory.is_symlink()
            or directory.resolve().parent != core.ROOT.resolve()
            or path.is_symlink()
        ):
            raise ValueError("Invalid plugin path")
        previous = _read(path) if path.exists() else None
        if previous and previous[0] == source:
            return _plugin(*previous)
        meta, _ = _run(source)
        plugin = _plugin(source, meta)
        content = (
            _HEADER
            + "# "
            + json.dumps(meta)
            + "\n"
            + "".join("#| " + line + "\n" for line in source.split("\n"))
        )
        if len(content.encode()) > 4 * SOURCE_LIMIT:
            raise ValueError("Isolated plugin file exceeds size limit")
        directory.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
            tmp.write(content.encode())
        try:
            if previous:
                if _read(path) != previous:
                    raise ValueError("Plugin changed during validation")
                os.replace(tmp.name, path)
            elif os.name == "nt":
                # Windows rename is atomic and refuses an existing destination.
                os.rename(tmp.name, path)
            else:
                os.link(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    notify_desktop({"cmd": "plugins_reloaded", "plugin": key})
    return plugin
