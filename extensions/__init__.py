"""Trusted Python actions for Forge. Add a module with title, icon and run(context)."""

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget

from forge.core import Part


@dataclass(frozen=True)
class Context:
    parent: QWidget
    name: str
    generator: str
    settings: dict
    parts: tuple[Part, ...]
    preview: Callable[[], QImage]


def discover(errors):
    tools = {}
    for path in sorted(Path(__file__).parent.glob("[!_]*.py")):
        try:
            module = import_module("extensions." + path.stem)
            if not callable(module.run) or not all(
                isinstance(x, str) and x for x in (module.title, module.icon)
            ):
                raise ValueError("Define title, icon and run(context)")
            tools[path.stem] = module
        except Exception as exc:  # noqa: BLE001 - One broken add-on must not disable the others.
            errors[path.stem] = str(exc)
    return tools
