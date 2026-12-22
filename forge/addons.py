"""Reload the local add-ons together so generators see updated helper modules."""

import sys
from contextlib import contextmanager
from importlib import import_module, invalidate_caches

from . import core


def _unload():
    names = [
        name
        for name in tuple(sys.modules)
        if name.partition(".")[0] in ("plugins", "extensions")
    ]
    return {name: sys.modules.pop(name) for name in names}


@contextmanager
def reload_addons():
    # importlib.reload changes the globals of functions that the editor still
    # needs if a module is broken. Import fresh copies and validate before use.
    invalidate_caches()
    previous = _unload()
    try:
        errors = {}
        plugins = core.discover(errors)
        extensions = import_module("extensions")
        tools = extensions.discover(errors)
        if errors:
            raise ValueError("\n".join(f"{k}: {v}" for k, v in errors.items()))
        yield plugins, extensions, tools
    except BaseException:
        _unload()
        sys.modules.update(previous)
        raise
