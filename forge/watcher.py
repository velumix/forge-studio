"""Background Luau script watcher & Auto-Hot-Sync daemon for Roblox Studio.

Save any .luau file in VS Code / Cursor / Antigravity and Forge silently hot-pushes it into
Roblox Studio with Ctrl+Z Undo — replacing standalone Rojo daemons with zero extra setup.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from . import studio

_EXTS = (".luau", ".lua")


class _SyncWorker(QThread):
    done = Signal(dict)
    failed = Signal(str)

    def __init__(self, folder: Path, target_path: str):
        super().__init__()
        self.folder = folder
        self.target_path = target_path

    def run(self):
        try:
            res = asyncio.run(
                studio.sync_folder(
                    self.folder, self.target_path, direction="push", confirmed=True
                )
            )
            self.done.emit(res)
        except Exception as exc:  # noqa: BLE001 - Surface clean Studio error across thread boundary.
            self.failed.emit(studio.error_text(exc))


class ScriptSyncDaemon(QObject):
    """Lightweight mtime watcher that auto-pushes local Luau edits into open Roblox Studio."""

    synced = Signal(dict)
    error = Signal(str)
    state_changed = Signal(bool)

    def __init__(self, parent=None, *, interval_ms: int = 1200):
        super().__init__(parent)
        self.folder: Path | None = None
        self.target_path: str = "ServerScriptService/ForgeScripts"
        self._snapshot: dict[str, int] = {}
        self._worker: _SyncWorker | None = None
        self._pending = False
        self._timer = QTimer(self, interval=interval_ms)
        self._timer.timeout.connect(self._poll)

    @property
    def active(self) -> bool:
        return self._timer.isActive() and self.folder is not None

    def _scan(self) -> dict[str, int]:
        if not self.folder or not self.folder.is_dir():
            return {}
        state = {}
        for p in self.folder.rglob("*"):
            if p.is_file() and p.suffix.lower() in _EXTS:
                try:
                    state[str(p)] = p.stat().st_mtime_ns
                except OSError:
                    continue
        return state

    def start(self, folder: str | Path, target_path: str, *, push_now: bool = True):
        path = Path(folder).expanduser().resolve()
        if not path.is_dir():
            raise FileNotFoundError(f"Watch folder does not exist: {path}")
        self.folder = path
        self.target_path = target_path.strip() or "ServerScriptService/ForgeScripts"
        self._snapshot = self._scan()
        self._timer.start()
        self.state_changed.emit(True)
        if push_now and self._snapshot:
            self._trigger_push()

    def stop(self):
        self._timer.stop()
        self._pending = False
        self.state_changed.emit(False)

    def _poll(self):
        current = self._scan()
        if current != self._snapshot:
            self._snapshot = current
            self._trigger_push()

    def _trigger_push(self):
        if not self.folder:
            return
        if self._worker is not None:
            self._pending = True
            return
        self._pending = False
        worker = _SyncWorker(self.folder, self.target_path)
        worker.done.connect(self._on_done)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(self._on_finished)
        self._worker = worker
        worker.start()

    def _on_done(self, res: dict):
        self.synced.emit(res)

    def _on_failed(self, msg: str):
        self.error.emit(msg)

    def _on_finished(self):
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        if self._pending and self.active:
            self._trigger_push()
