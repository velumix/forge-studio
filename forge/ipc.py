"""Qt-free transport for best-effort updates from the MCP worker."""

import json
import os
import socket
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import gettempdir
from threading import Thread

from . import core

MAX_LINE = 4096  # UTF-8 bytes including the newline.


def session_name(database) -> str:
    key = os.path.normcase(f"{Path.home()}|{Path(database).resolve()}")
    return "forge-studio-" + sha256(os.fsencode(key)).hexdigest()[:24]


def _write_pipe(name, data):
    import _winapi as win

    # Qt's Windows pipe can have zero buffer space until the GUI pumps events.
    # Submit the write now, then reap or cancel it off the caller's thread.
    pipe = win.CreateFile(
        rf"\\.\pipe\{name}",
        win.GENERIC_WRITE,
        0,
        0,
        win.OPEN_EXISTING,
        win.FILE_FLAG_OVERLAPPED,
        0,
    )

    def finish():
        try:
            if win.WaitForSingleObject(op.event, 50) == win.WAIT_TIMEOUT:
                op.cancel()
            op.GetOverlappedResult(True)
        except OSError:
            pass  # The editor may have closed while the write was in flight.
        finally:
            win.CloseHandle(pipe)

    try:
        op, status = win.WriteFile(pipe, data, True)
    except OSError:
        win.CloseHandle(pipe)
        raise
    if status != win.ERROR_IO_PENDING:
        win.CloseHandle(pipe)
        return status == 0
    try:
        Thread(target=finish, daemon=False).start()
    except RuntimeError:
        # During interpreter shutdown, even a failed submission must be reaped.
        op.cancel()
        finish()
        return False
    return True


def notify_desktop(payload: dict, *, database=None) -> bool:
    """Return whether a local update was submitted. No acknowledgement is needed."""
    try:
        data = (
            json.dumps(payload, allow_nan=False, ensure_ascii=False) + "\n"
        ).encode()
        if len(data) > MAX_LINE or not isinstance(payload, dict):
            return False
        name = session_name(core.DB if database is None else database)
        if sys.platform == "win32":
            return _write_pipe(name, data)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.setblocking(False)
            client.connect(str(Path(gettempdir()) / name))
            client.sendall(data)
        return True
    except (OSError, TypeError, ValueError, RuntimeError):
        return False  # SQLite polling is the fallback, including when Forge is closed.
