"""Desktop window shell.

None of these open a real window or touch a socket: the GUI path needs a
display, and the suite blocks network access everywhere, so what is covered
here is the argument wiring, the lifecycle helpers and the server handshake
the window is built on top of.
"""

import socket
import sys
import threading
import time
import urllib.error
from unittest.mock import Mock

import pytest

from aniworld import arguments, desktop, entry


class _AliveThread:
    @staticmethod
    def is_alive():
        return True


class _DeadThread:
    @staticmethod
    def is_alive():
        return False


def test_desktop_flag_parses(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["aniworld", "--desktop"])

    args = arguments.parse_args()

    assert args.desktop is True
    # entry.py branches on either flag, so desktop must not also flip web_ui.
    assert args.web_ui is False


def test_desktop_flag_short_form(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["aniworld", "-wD"])

    assert arguments.parse_args().desktop is True


def test_desktop_and_web_flags_coexist(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["aniworld", "--desktop", "--web-port", "9001"])

    args = arguments.parse_args()

    assert args.desktop is True
    assert args.web_port == 9001


def test_bundled_icon_is_a_real_ico():
    icon = desktop._icon()

    assert icon is not None
    assert icon.suffix == ".ico"
    assert icon.is_file()
    # Windows rejects a renamed image, so check the magic bytes too.
    assert icon.read_bytes()[:4] == b"\x00\x00\x01\x00"


@pytest.mark.parametrize("rc,expected", [(0, True), (1, False)])
def test_port_in_use_maps_the_connect_result(monkeypatch, rc, expected):
    """_port_in_use is connect_ex's status, so stub the probe itself.

    Opening a socket is banned suite-wide; this pins the address it passes and
    the bool it returns.
    """
    seen = {}

    def fake_connect_ex(self, address):
        seen["address"] = address
        return rc

    monkeypatch.setattr(socket.socket, "connect_ex", fake_connect_ex)

    assert desktop._port_in_use("127.0.0.1", 8123) is expected
    assert seen["address"] == ("127.0.0.1", 8123)


def test_second_launch_exits_cleanly_when_the_window_can_be_found(monkeypatch):
    monkeypatch.setattr(desktop, "_port_in_use", lambda *_: True)
    monkeypatch.setattr(desktop, "_focus_existing_window", lambda: True)

    assert desktop.run(port=12345) == 0


def test_busy_port_without_a_window_reports_it(monkeypatch):
    reported = []
    monkeypatch.setattr(desktop, "_port_in_use", lambda *_: True)
    monkeypatch.setattr(desktop, "_focus_existing_window", lambda: False)
    monkeypatch.setattr(desktop, "_fatal", reported.append)

    assert desktop.run(port=12345) == 1
    assert reported and "already in use" in reported[0]
    # The advice has to name the flag, or there is nothing to do about it.
    assert "--web-port" in reported[0]


def test_server_failure_reaches_the_dialog(monkeypatch):
    from aniworld.web import app as webapp

    reported = []
    dead = threading.Thread(target=lambda: None)
    dead.start()
    dead.join()

    monkeypatch.setattr(desktop, "_port_in_use", lambda *_: False)
    monkeypatch.setattr(desktop, "_fatal", reported.append)
    monkeypatch.setattr(
        webapp,
        "start_web_ui_threaded",
        lambda **_: ("http://127.0.0.1:1", dead, [RuntimeError("bind refused")]),
    )

    assert desktop.run(port=1) == 1
    assert reported and "bind refused" in reported[0]


def test_missing_pywebview_points_at_the_extra(monkeypatch):
    """A CLI-only install must say which extra opens the window."""
    reported = []
    monkeypatch.setitem(sys.modules, "webview", None)
    monkeypatch.setattr(desktop, "_fatal", reported.append)

    assert desktop._open_window("http://localhost:1") == 1
    assert "[desktop]" in reported[0]


def test_missing_webview2_gives_the_download_link(monkeypatch):
    pytest.importorskip("webview")
    reported = []
    opened = []
    monkeypatch.setattr(desktop, "_webview2_installed", lambda: False)
    monkeypatch.setattr(desktop, "_fatal", reported.append)
    monkeypatch.setattr("webbrowser.open", opened.append)

    assert desktop._open_window("http://localhost:1") == 1
    assert "WebView2" in reported[0]
    assert opened and "webview2" in opened[0].lower()


def test_native_fullscreen_bridge_tracks_the_window_state():
    window = Mock()
    bridge = desktop._NativeFullscreen(window)

    assert bridge.native_fullscreen() is False
    assert bridge.toggle_native_fullscreen() is True
    window.toggle_fullscreen.assert_called_once_with()
    assert bridge.native_fullscreen() is True

    assert bridge.toggle_native_fullscreen() is False
    assert window.toggle_fullscreen.call_count == 2


def test_native_fullscreen_bridge_is_exposed_to_the_page():
    window = Mock()
    bridge = desktop._NativeFullscreen(window)

    bridge.install()

    exposed = {func.__name__ for func in window.expose.call_args.args}
    assert exposed == {"toggle_native_fullscreen", "native_fullscreen"}


def test_open_window_exposes_the_native_fullscreen_bridge(monkeypatch):
    class FakeWebview:
        def __init__(self):
            self.settings = {}
            self.window = Mock()
            self.windows = [self.window]

        def create_window(self, *_args, **_kwargs):
            return self.window

        def start(self, **_kwargs):
            pass

    fake = FakeWebview()
    monkeypatch.setitem(sys.modules, "webview", fake)
    monkeypatch.setattr(desktop, "_webview2_installed", lambda: True)

    assert desktop._open_window("http://localhost:1") == 0
    exposed = {func.__name__ for func in fake.window.expose.call_args.args}
    assert exposed == {"toggle_native_fullscreen", "native_fullscreen"}


def test_wait_for_server_prefers_a_reported_error():
    message = desktop._wait_for_server(
        "http://127.0.0.1:1", _AliveThread(), [RuntimeError("nope")], timeout=1
    )

    assert "failed to start" in message
    assert "nope" in message


def test_wait_for_server_gives_up_on_a_silent_port(monkeypatch):
    def refused(*_args, **_kwargs):
        raise ConnectionRefusedError

    monkeypatch.setattr("urllib.request.urlopen", refused)

    started = time.monotonic()
    message = desktop._wait_for_server(
        "http://127.0.0.1:1", _AliveThread(), [], timeout=0.5
    )

    assert "did not answer" in message
    assert time.monotonic() - started < 5


def test_wait_for_server_stops_when_the_thread_dies(monkeypatch):
    def refused(*_args, **_kwargs):
        raise ConnectionRefusedError

    monkeypatch.setattr("urllib.request.urlopen", refused)

    message = desktop._wait_for_server(
        "http://127.0.0.1:1", _DeadThread(), [], timeout=5
    )

    assert "stopped before it started" in message


def test_wait_for_server_accepts_any_http_answer(monkeypatch):
    """A 4xx still proves the server is bound and answering."""
    def busy(*_args, **_kwargs):
        raise urllib.error.HTTPError(
            "http://127.0.0.1:1/", 503, "unavailable", {}, None
        )

    monkeypatch.setattr("urllib.request.urlopen", busy)

    message = desktop._wait_for_server("http://127.0.0.1:1", _AliveThread(), [], 2)

    assert message is None


def test_threaded_server_hands_the_app_to_a_worker(monkeypatch):
    """start_web_ui_threaded must reach _serve with the port it was given."""
    from aniworld.web import app as webapp

    seen = {}

    def fake_serve(app, host, port):
        seen["host"] = host
        seen["port"] = port

    monkeypatch.setattr(webapp, "_serve", fake_serve)

    url, thread, errors = webapp.start_web_ui_threaded(port=8123)
    thread.join(timeout=10)

    assert not thread.is_alive()
    assert errors == []
    assert url == "http://localhost:8123"
    assert seen == {"host": "127.0.0.1", "port": 8123}


def test_threaded_server_records_a_worker_failure(monkeypatch):
    from aniworld.web import app as webapp

    def broken_serve(app, host, port):
        raise ValueError("Invalid host/port specified.")

    monkeypatch.setattr(webapp, "_serve", broken_serve)

    url, thread, errors = webapp.start_web_ui_threaded(port=8123)
    thread.join(timeout=10)

    assert not thread.is_alive()
    assert len(errors) == 1
    # The caller formats this into the dialog, so it must survive.
    assert "Invalid host/port" in str(errors[0])
    assert url == "http://localhost:8123"


def test_desktop_entry_always_opens_the_window(monkeypatch):
    """The standalone app has no CLI, so even a bare launch shows the window."""
    monkeypatch.setattr(sys, "argv", ["AniWorld Desktop"])
    run = Mock(return_value=0)
    monkeypatch.setattr(desktop, "run", run)

    assert entry.aniworld_desktop() == 0

    run.assert_called_once()


def test_plain_aniworld_keeps_the_search_menu(monkeypatch):
    """The command-line build still prompts when given no arguments."""
    monkeypatch.setattr(sys, "argv", ["aniworld"])
    search = Mock(return_value=None)
    monkeypatch.setattr("aniworld.search.search", search)
    run = Mock()
    monkeypatch.setattr(desktop, "run", run)

    assert entry.aniworld() == 130

    search.assert_called_once()
    run.assert_not_called()


def test_force_desktop_overrides_other_modes(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["aniworld", "--web-ui"])
    run = Mock(return_value=0)
    monkeypatch.setattr(desktop, "run", run)
    start = Mock()
    monkeypatch.setattr("aniworld.web.start_web_ui", start)

    assert entry.aniworld(force_desktop=True) == 0

    run.assert_called_once()
    start.assert_not_called()


def test_terminal_title_survives_a_windowed_build(monkeypatch):
    """A console-disabled build has sys.stdout = None; startup must not crash."""
    monkeypatch.setattr(sys, "stdout", None)

    entry.set_terminal_title()  # must not raise
