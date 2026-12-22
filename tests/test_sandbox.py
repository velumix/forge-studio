"""Authored code stays in isolated subprocesses, including after reload."""

import pytest

from forge import core, sandbox

PLUGIN = """from forge.core import Control, Plugin
from dataclasses import dataclass
from math import ceil
from random import Random

@dataclass
class Facade:
    height: int = 10

def build(scene, palette, *, seed, width):
    rng = Random(seed)
    scene.box("Wall", rng.randint(-5,5), 5, 0, ceil(width), Facade().height, 1, palette[0])

plugin = Plugin("Test wall", "cube", {"width": Control("Width", 8, 3, 25)}, build)
"""

SDK = """from forge.arch import Building, Footprint, Roof, Site
from forge.ir import SceneGraph
def build_custom(seed=42):
    g = SceneGraph("Custom studio", seed=seed)
    site = Site(g,100,80).add_road()
    wing = Building(g, "office").add_wing("wing", Footprint.rect(40,28))
    wing.add_story(12)
    wing.set_roof(Roof.gable())
    return g
"""


@pytest.fixture(autouse=True)
def isolated_root(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "ROOT", tmp_path)
    monkeypatch.delenv("FORGE_ALLOW_PLUGIN_AUTHORING", raising=False)
    messages = []
    monkeypatch.setattr(sandbox, "notify_desktop", messages.append)
    return messages


@pytest.mark.parametrize(
    "source",
    [
        "import os",
        "from socket import socket",
        "import sys as s",
        "import pathlib",
        "import subprocess",
        "import ctypes",
        "from importlib import import_module",
        "from forge.core import save",
        "import forge.arch.fake",
        "from math import *",
        "from . import plugin",
        "open('file')",
        "eval('42')",
        "exec('pass')",
        "__import__('os')",
        "getattr(1,'name')",
        "x=(1).__class__",
        "import math as a\na.math = 3",
        "import forge.core\nforge.core.connect()",
        "def build(: pass",
    ],
)
def test_rejected_before_save(source, tmp_path):
    with pytest.raises(ValueError):
        sandbox.author_plugin("studio", source)
    assert not (tmp_path / "plugins").exists()


@pytest.mark.parametrize(
    "key", ["../studio", "a.py", "_hidden", "blueprint", "con", "a/b", "a:b"]
)
def test_keys(key):
    with pytest.raises(ValueError):
        sandbox.author_plugin(key, PLUGIN)


def test_kill_switch(monkeypatch):
    monkeypatch.setenv("FORGE_ALLOW_PLUGIN_AUTHORING", "0")
    with pytest.raises(ValueError, match="disabled"):
        sandbox.author_plugin("studio", PLUGIN)


def test_local_plugins_protected(tmp_path):
    folder = tmp_path / "plugins"
    folder.mkdir()
    file = folder / "studio.py"
    file.write_text("# User plugin", encoding="utf8")
    with pytest.raises(ValueError, match="overwrite"):
        sandbox.author_plugin("studio", PLUGIN)
    assert file.read_text(encoding="utf8") == "# User plugin"


def test_update_atomic_noop_and_reload(tmp_path, isolated_root):
    pl = sandbox.author_plugin("studio", PLUGIN)
    assert pl.defaults()["width"] == 8
    file = tmp_path / "plugins" / "studio.py"
    assert file.read_text().startswith(sandbox.MARKER)
    before = file.stat().st_mtime_ns
    sandbox.author_plugin("studio", PLUGIN)
    assert file.stat().st_mtime_ns == before
    assert isolated_root == [{"cmd": "plugins_reloaded", "plugin": "studio"}]
    with pytest.raises(ValueError, match="Empty"):
        sandbox.author_plugin("studio", PLUGIN.replace("scene.box(", "return ("))
    assert file.stat().st_mtime_ns == before
    sandbox.author_plugin("studio", PLUGIN.replace("Test wall", "Updated wall"))
    found = core.discover()["studio"]
    assert found.title == "Updated wall"
    assert found.generate({"width": 16}).parts[0].size == (16, 10, 1)
    assert len(isolated_root) == 2


def test_graph_round_trip():
    plugin = sandbox.author_plugin("custom", SDK)
    scene = plugin.generate({"seed": 7})
    assert scene.graph and scene.collisions and scene.lights
    assert any(p.role == "roof" and p.shape == "Wedge" for p in scene.graph.volumes())
    assert scene.floor_elevations == (1,)


def test_bounded_execution_after_reload(monkeypatch):
    source = PLUGIN.replace("    rng =", "    while width == 10: pass\n    rng =")
    sandbox.author_plugin("studio", source)
    isolated = core.discover()["studio"]
    assert sandbox.TIMEOUT == 5
    monkeypatch.setattr(sandbox, "TIMEOUT", 1.5)
    with pytest.raises(ValueError, match="timed out"):
        isolated.generate({"width": 10})
    with pytest.raises(ValueError, match="timed out"):
        sandbox.author_plugin("hang", "while True: pass")


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("for i in range(10001): scene.box('Box',0,1,0,1,1,1,'AA2233')", "10,000"),
        (
            "for i in range(2500): scene.box('Globe',0,1,0,1,1,1,'AA2233',shape='Ball')",
            "triangle",
        ),
    ],
)
def test_budget_caps(body, message, tmp_path):
    source = PLUGIN.replace("    rng =", f"    {body}\n    rng =")
    with pytest.raises(ValueError, match=message):
        sandbox.author_plugin("large", source)
    assert not (tmp_path / "plugins" / "large.py").exists()
