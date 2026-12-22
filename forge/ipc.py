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
    # Open synchronously for the no-listener case, then queue the write.
    pipe = win.CreateFile(
        rf"\\.\pipe\{name}",
        win.GENERIC_WRITE | win.GENERIC_READ,
        0,
        0,
        win.OPEN_EXISTING,
        win.FILE_FLAG_OVERLAPPED,
        0,
    )

    def finish():
        # Windows cancels pending I/O when the submitting thread exits.
        # Keep submission and completion together even for ephemeral MCP workers.
        try:
            op, status = win.WriteFile(pipe, data, True)
            if (
                status == win.ERROR_IO_PENDING
                and win.WaitForSingleObject(op.event, 1000) == win.WAIT_TIMEOUT
            ):
                op.cancel()
            if op.GetOverlappedResult(True)[1]:
                return
            ack, status = win.ReadFile(pipe, 1, True)
            if (
                status == win.ERROR_IO_PENDING
                and win.WaitForSingleObject(ack.event, 500) == win.WAIT_TIMEOUT
            ):
                ack.cancel()
            ack.GetOverlappedResult(True)
        except OSError:
            pass  # The editor may have closed while the write was in flight.
        finally:
            win.CloseHandle(pipe)

    try:
        Thread(target=finish, daemon=False).start()
    except RuntimeError:
        win.CloseHandle(pipe)
        return False
    return True


def notify_desktop(payload: dict, *, database=None) -> bool:
    """Return whether a local update was submitted. The caller never waits for delivery."""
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
