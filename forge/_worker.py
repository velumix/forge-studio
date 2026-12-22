"""One-shot subprocess entry point for restricted generator scripts."""

import builtins
import inspect
import json
import os
import sys
from importlib import import_module
from types import SimpleNamespace

from . import core
from .sandbox import (
    BUILTINS,
    EXPORTS,
    MAX_TRIANGLES,
    PACKET_LIMIT,
    triangle_cost,
    validate_source,
)


def _limit_memory():
    if os.name == "nt":
        import ctypes as c
        from ctypes import wintypes as w

        class Limits(c.Structure):
            # JOBOBJECT_EXTENDED_LIMIT_INFORMATION includes six 64-bit IO counters.
            _fields_ = [
                ("cpu", c.c_longlong * 2),
                ("flags", w.DWORD),
                ("working_set", c.c_size_t * 2),
                ("processes", w.DWORD),
                ("affinity", c.c_size_t),
                ("priority", w.DWORD),
                ("scheduling", w.DWORD),
                ("io", c.c_ulonglong * 6),
                ("memory", c.c_size_t),
                ("job_memory", c.c_size_t * 3),
            ]

        kernel = c.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = w.HANDLE
        job = w.HANDLE(kernel.CreateJobObjectW(None, None))
        limits = Limits(flags=0x100, memory=512 * 1024**2)
        if not (
            job
            and kernel.SetInformationJobObject(
                job, 9, c.byref(limits), c.sizeof(limits)
            )
            and kernel.AssignProcessToJobObject(job, w.HANDLE(-1))
        ):
            raise OSError("Could not limit worker memory")
    else:
        import resource

        ceiling = 1024**3
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        if hard != resource.RLIM_INFINITY:
            ceiling = min(ceiling, hard)
        resource.setrlimit(resource.RLIMIT_AS, (ceiling, ceiling))


def _namespace():
    # Expose explicitly chosen symbols, never a module's imported helpers.
    modules = {"forge": SimpleNamespace()}
    for path, allowed in EXPORTS.items():
        mod = import_module(path)
        public = SimpleNamespace(
            **{key: getattr(mod, key) for key in allowed if hasattr(mod, key)}
        )
        modules[path] = public
        parent, _, name = path.rpartition(".")
        if parent:
            setattr(modules[parent], name, public)
    for mod in ("forge.solids", "plugins._landscape", "plugins._lettering"):
        import_module(mod)

    def restricted_import(name, globals=None, locals=None, fromlist=(), level=0):
        if level or (name not in EXPORTS and name != "forge"):
            raise ImportError("Blocked import")
        return modules[name if fromlist else name.split(".")[0]]

    safe = {name: getattr(builtins, name) for name in BUILTINS}
    safe.update(__import__=restricted_import, __build_class__=builtins.__build_class__)
    return {"__builtins__": safe, "__name__": "__main__"}


def _audit(event, args):
    if event in (
        "open",
        "import",
        "compileall",
        "subprocess.Popen",
        "sys.settrace",
        "sys.setprofile",
    ) or event.startswith(("os.", "socket.", "ctypes.", "winreg.", "shutil.")):
        raise PermissionError(f"Worker blocked {event}")


def _generate(source, settings):
    from .ir import InteractiveInstance, SceneGraph

    tree = validate_source(source)
    namespace = _namespace()
    code = compile(tree, "<isolated-plugin>", "exec", dont_inherit=True)
    sys.addaudithook(_audit)
    exec(code, namespace)  # noqa: S102 - validated AST, restricted namespace and one-shot worker only.
    plugin = namespace.get("plugin")
    if type(plugin) is core.Plugin:
        scene = plugin.generate(settings or {})
        controls = {
            k: (v.label, v.default, v.low, v.high) for k, v in plugin.controls.items()
        }
        meta = (plugin.title, plugin.icon, controls, plugin.palette)
    elif callable(namespace.get("build_custom")):
        build = namespace["build_custom"]
        graph = (
            build(seed=(settings or {}).get("seed", 42))
            if "seed" in inspect.signature(build).parameters
            else build()
        )
        if type(graph) is not SceneGraph:
            raise ValueError("build_custom must return a SceneGraph")
        scene = graph.to_scene()
        meta = (graph.name, "buildings", {}, "Sandstone")
    else:
        raise ValueError(
            "Define plugin = Plugin(...) or build_custom(seed) returning a SceneGraph"
        )
    graph = scene.graph or SceneGraph.from_legacy_scene(scene)
    parts = []
    cost = 0
    for p in graph.volumes():
        if len(parts) >= core.MAX_PARTS:
            raise ValueError("Plugin part limit exceeded")
        cost += triangle_cost(p.shape, p.material, p.triangles)
        if cost > MAX_TRIANGLES:
            raise ValueError("Plugin triangle limit exceeded")
        parts.append(
            [
                p.name,
                p.position,
                p.size,
                p.color,
                p.material,
                p.shape,
                p.rotation,
                p.transparency,
                p.triangles,
                p.role,
                p.material_id,
                p.merge_group,
                p.instance_key,
            ]
        )
    return {
        "plugin": meta,
        "scene": {
            "graph": scene.graph is not None,
            "name": graph.name,
            "parts": parts,
            "levels": scene.floor_elevations,
            "collision": [
                (p.name, p.position, p.size, p.shape, p.rotation)
                for p in scene.collisions
            ],
            "interactive": [
                (p.kind, p.name, p.position, p.size, p.properties)
                for p in graph.walk()
                if isinstance(p, InteractiveInstance)
            ],
            "lights": [
                (p.name, p.position, p.color, p.range, p.brightness, p.shadows, p.kind)
                for p in scene.lights or ()
            ],
        },
    }


def main():
    try:
        _limit_memory()
        request = json.loads(sys.stdin.buffer.read(PACKET_LIMIT))
        data = json.dumps(
            _generate(*request), allow_nan=False, separators=(",", ":")
        ).encode()
        if len(data) > PACKET_LIMIT:
            raise ValueError("Plugin output exceeds JSON limit")
    except Exception as exc:  # noqa: BLE001 - only inert, bounded text crosses back to the host.
        data = json.dumps({"error": f"{type(exc).__name__}: {str(exc)[:512]}"}).encode()
    sys.stdout.buffer.write(data)
