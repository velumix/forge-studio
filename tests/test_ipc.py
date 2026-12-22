"""Local editor IPC without creating a window or touching the real database."""

import os
import subprocess
import sys
from time import monotonic

import pytest
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from forge import core
from forge.desktop import Session, notify_desktop
from forge.ipc import MAX_LINE


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication(["tests", "-platform", "offscreen"])


@pytest.fixture
def editor(app, monkeypatch, tmp_path):
    monkeypatch.setattr(core, "DB", tmp_path / "local.db")
    session = Session(core.DB)
    events = []
    session.command.connect(events.append)
    session.opened.connect(lambda: events.append("opened"))
    assert session.start()
    try:
        yield session, events
    finally:
        session.stop()
        session.deleteLater()
        app.processEvents()


def wait_until(ready, seconds=2):
    deadline = monotonic() + seconds
    while not ready():
        assert monotonic() < deadline, "Timed out waiting for local IPC"
        QTest.qWait(2)


def connect(session):
    client = QLocalSocket()
    client.connectToServer(session.name)
    assert client.waitForConnected(300)
    return client


def test_legacy_wake_and_ping(editor):
    session, events = editor
    assert session.server.socketOptions() == QLocalServer.UserAccessOption
    assert not Session(core.DB).start()
    wait_until(lambda: events)
    assert events == ["opened"]
    assert notify_desktop({"cmd": "ping"})
    wait_until(lambda: len(events) == 2)
    assert events == ["opened", "opened"]


def test_fragmented_utf8_and_multiple_commands(editor):
    session, events = editor
    client = connect(session)
    client.write(b'{"cmd":"reload_project","name":"Caf\xc3')
    client.flush()
    QTest.qWait(10)
    assert not events
    client.write(
        b'\xa9","focus":true}\n'
        b'{"cmd":"set_view","cut_y":14.5,"evening":true,"show_collisions":false}\n'
        b'{"cmd":"set_view","cut_y":null}\n'
        b'{"cmd":"plugins_reloaded","plugin":"custom_museum"}\r\n'
        b'{"cmd":"project_deleted","name":"Museum"}\n'
    )
    client.disconnectFromServer()
    wait_until(lambda: len(events) >= 6)
    assert events == [
        {"cmd": "project_updated", "name": "Café", "focus": True},
        "opened",
        {"cmd": "set_view", "cut_y": 14.5, "evening": True},
        {"cmd": "set_view", "cut_y": 0},
        {"cmd": "plugins_reloaded", "plugin": "custom_museum"},
        {"cmd": "project_deleted", "name": "Museum"},
    ]


@pytest.mark.parametrize(
    "fields",
    [
        {"mood": "los_santos_day"},
        {"mood": "vice_city_golden", "cut_y": 12},
        {"mood": "neon_rain_night", "cut_y": 14.5, "evening": True},
    ],
)
def test_view_moods(editor, fields):
    _, events = editor
    payload = {"cmd": "set_view", **fields}
    assert notify_desktop(payload)
    wait_until(lambda: events)
    assert events == [payload]


def test_invalid_and_oversize_input_cannot_wake_or_dispatch(editor):
    session, events = editor
    client = connect(session)
    client.write(
        b'\n\xff\nnot json\nnull\n[]\n{"cmd":"run","focus":true}\n'
        b'{"cmd":"project_updated","name":"bad\\nname"}\n'
        b'{"cmd":"project_deleted","name":" "}\n'
        b'{"cmd":"project_updated","name":"Good","focus":1}\n'
        b'{"cmd":"set_view","cut_y":true}\n{"cmd":"set_view","cut_y":1e999}\n'
        b'{"cmd":"set_view","cut_y":12,"mood":"unknown","focus":true}\n'
        b'{"cmd":"set_view","mood":["neon_rain_night"]}\n'
        b'{"cmd":"set_view","evening":"no"}\n'
        b'{"cmd":"plugins_reloaded","plugin":"../elsewhere"}\n'
        b'{"cmd":"set_view","evening":false}\n{"cmd":"ping"}'
    )
    client.disconnectFromServer()
    wait_until(lambda: events)
    long_client = connect(session)
    long_client.write(b" " * MAX_LINE + b'{"cmd":"ping"}\n')
    long_client.flush()
    wait_until(lambda: long_client.state() == QLocalSocket.UnconnectedState)
    assert events == [{"cmd": "set_view", "evening": False}]
    assert notify_desktop({"cmd": "project_updated", "name": "Still running"})
    wait_until(lambda: len(events) == 2)
    assert events[-1] == {"cmd": "project_updated", "name": "Still running"}


def test_headless_server_worker(editor):
    _, events = editor
    code = """
import sys
from concurrent.futures import ThreadPoolExecutor
from forge.ipc import notify_desktop

with ThreadPoolExecutor(1) as worker:
    assert worker.submit(notify_desktop, {"cmd": "project_updated", "name": "Park"}).result()
assert 'PySide6' not in sys.modules
"""
    with subprocess.Popen(
        [sys.executable, "-c", code], env=os.environ | {"FORGE_DB": str(core.DB)}
    ) as child:
        wait_until(lambda: child.poll() is not None, seconds=8)
        assert child.returncode == 0
    wait_until(lambda: events)
    assert events == [{"cmd": "project_updated", "name": "Park"}]


def test_session_shutdown_discards_open_connections(editor):
    session, events = editor
    client = connect(session)
    wait_until(lambda: session.server.findChildren(QLocalSocket))
    session.stop()
    wait_until(lambda: client.state() == QLocalSocket.UnconnectedState)
    assert not events
    assert session.start()
    assert notify_desktop({"cmd": "ping"})
    wait_until(lambda: events)
    assert events == ["opened"]


def test_closed_desktop_is_silent_and_database_scoped(tmp_path):
    db = tmp_path / "missing" / "closed.db"
    assert not notify_desktop({"cmd": "ping"}, database=db)
    assert not notify_desktop({"cmd": "set_view", "cut_y": float("nan")}, database=db)
    assert not db.parent.exists()
