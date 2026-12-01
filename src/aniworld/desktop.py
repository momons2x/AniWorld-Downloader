"""Native window shell around the web UI.

The web app stays exactly as it is; this only owns the process lifecycle --
start the server on a thread, open a WebView2 window on the main thread, and
turn failures into dialogs because a packaged build has no console to print to.
"""

from __future__ import annotations

import ctypes
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .config import ANIWORLD_CONFIG_DIR
from .logger import get_logger
from .proc import install_no_window

_log = get_logger(__name__)

APP_TITLE = "AniWorld Downloader"
# Matches the browser experience closely enough that the layout never reflows
# differently from a normal tab.
WINDOW_SIZE = (1280, 800)
WINDOW_MIN_SIZE = (960, 600)
# --bg in style.css. Without this the window paints white before the first load.
BACKGROUND = "#0a0a0f"
SERVER_TIMEOUT = 30.0
WEBVIEW2_DOWNLOAD = (
    "https://developer.microsoft.com/microsoft-edge/webview2/"
)

_IS_WINDOWS = sys.platform == "win32"


def _icon() -> Path | None:
    """The packaged .ico, generated from nuitka/icon.webp."""
    candidate = Path(__file__).resolve().parent / "nuitka" / "icon.ico"
    return candidate if candidate.is_file() else None


def _port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((host, port)) == 0


def _focus_existing_window() -> bool:
    """A second launch should raise the first window, not fight over the port."""
    if not _IS_WINDOWS:
        return False
    try:
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        # ctypes defaults to a 32-bit restype, which truncates a 64-bit HWND.
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL
        user32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL

        matches: list[tuple[str, int]] = []
        enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        @enum_proc
        def _collect(hwnd, _lparam):
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            title = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, title, length + 1)
            if title.value == APP_TITLE:
                cls = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cls, 256)
                matches.append((cls.value, hwnd))
            return True

        user32.EnumWindows(_collect, 0)
        if not matches:
            return False

        # pywebview hosts the page in a WinForms form. A browser tab pointed at
        # the app can carry the same title, so take ours when both are present.
        target = next(
            (hwnd for cls, hwnd in matches if cls.startswith("WindowsForms")),
            matches[0][1],
        )
        user32.SetForegroundWindow(target)
        return True
    except Exception as exc:
        _log.debug("could not focus the running window: %s", exc)
        return False


def _fatal(message: str) -> None:
    """Surface an error that would otherwise vanish with the missing console."""
    _log.error("%s", message)
    if _IS_WINDOWS:
        try:
            ctypes.windll.user32.MessageBoxW(0, message, APP_TITLE, 0x10)  # MB_ICONERROR
            return
        except Exception as exc:
            _log.debug("message box failed: %s", exc)
    if sys.stderr is not None:
        print(message, file=sys.stderr)


def _webview2_installed() -> bool:
    if not _IS_WINDOWS:
        return True
    roots = [
        os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
        os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        os.environ.get("LOCALAPPDATA", ""),
    ]
    for root in roots:
        if root and (Path(root) / "Microsoft" / "EdgeWebView" / "Application").is_dir():
            return True
    return False


def _wait_for_server(url: str, thread, errors, timeout: float = SERVER_TIMEOUT):
    """Poll until the server answers. Returns an error message, or None."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if errors:
            return f"The web server failed to start:\n\n{errors[0]!r}"
        try:
            urllib.request.urlopen(f"{url}/", timeout=1)
            return None
        except urllib.error.HTTPError:
            # A 4xx/5xx still proves the server is bound and answering.
            return None
        except Exception:
            if not thread.is_alive() and not errors:
                return "The web server stopped before it started listening."
        time.sleep(0.15)
    return f"The web server did not answer within {int(timeout)} seconds."


class _NativeFullscreen:
    """Bridge the player's fullscreen button to the real desktop window.

    HTML fullscreen only expands the element inside the WebView, which still
    leaves the app's title bar and borders on screen. The page calls this
    bridge when it runs inside the desktop shell, so the window itself goes
    borderless and fills the monitor like VLC or YouTube.
    """

    def __init__(self, window):
        self._window = window
        self._lock = threading.Lock()
        self._active = False

    def native_fullscreen(self) -> bool:
        """Current state, used to restore the button icon after a reload."""
        with self._lock:
            return self._active

    def toggle_native_fullscreen(self) -> bool:
        """Toggle the native window and return the new state."""
        with self._lock:
            self._window.toggle_fullscreen()
            self._active = not self._active
            return self._active

    def install(self) -> None:
        self._window.expose(
            self.toggle_native_fullscreen,
            self.native_fullscreen,
        )


def _open_window(url: str, on_ready=None) -> int:
    try:
        import webview
    except ImportError:
        _fatal(
            "The desktop window needs the optional pywebview dependency.\n\n"
            'Install it with:  pip install "aniworld[desktop]"'
        )
        return 1

    if _IS_WINDOWS and not _webview2_installed():
        message = (
            "Windows is missing the WebView2 runtime, which the app window needs.\n\n"
            f"Install it from:\n{WEBVIEW2_DOWNLOAD}\n\n"
            "Then start AniWorld again."
        )
        _log.warning("%s", message)
        try:
            import webbrowser

            webbrowser.open(WEBVIEW2_DOWNLOAD)
        except Exception as exc:
            _log.debug("could not open the download page: %s", exc)
        _fatal(message)
        return 1

    # WebView2 is Chromium, so the page renders the same as it does in Chrome.
    # Passing it explicitly stops a silent fallback to mshtml (IE11), where the
    # CSS would not hold up.
    webview.settings["ALLOW_DOWNLOADS"] = True  # settings -> Export .env
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True  # target=_blank

    window = webview.create_window(
        APP_TITLE,
        url,
        width=WINDOW_SIZE[0],
        height=WINDOW_SIZE[1],
        min_size=WINDOW_MIN_SIZE,
        background_color=BACKGROUND,
    )
    if window is not None:
        _NativeFullscreen(window).install()

    icon = _icon()

    def _after_start():
        if on_ready is None:
            return
        # The GUI thread has to keep pumping, so the callback runs alongside it.
        def _call():
            try:
                on_ready(webview.windows[0])
            except Exception as exc:
                _log.error("desktop ready callback failed: %s", exc)

        threading.Thread(target=_call, name="desktop-ready", daemon=True).start()

    try:
        webview.start(
            func=_after_start,
            # The default is private mode, which wipes localStorage on every
            # launch -- that holds the version cache and playback preferences.
            private_mode=False,
            storage_path=str(Path(ANIWORLD_CONFIG_DIR) / "webview"),
            icon=str(icon) if icon else None,
            gui="edgechromium" if _IS_WINDOWS else None,
        )
    except Exception as exc:
        _fatal(f"The desktop window could not start:\n\n{exc!r}")
        return 1
    return 0


def run(
    host="127.0.0.1",
    port=8080,
    auth_enabled=False,
    sso_enabled=False,
    force_sso=False,
    on_ready=None,
) -> int:
    """Entry point for --desktop. Returns a process exit code."""
    # No console of our own, so keep every ffmpeg/ffprobe/node child from
    # flashing its own console window over the app.
    install_no_window()

    if _port_in_use(host, port):
        if _focus_existing_window():
            _log.info("AniWorld is already running; focused its window.")
            return 0
        _fatal(
            f"Port {port} is already in use and no AniWorld window was found.\n"
            f"Close whatever is holding it, or pass --web-port <other>."
        )
        return 1

    from .web.app import start_web_ui_threaded

    url, thread, errors = start_web_ui_threaded(
        host=host,
        port=port,
        auth_enabled=auth_enabled,
        sso_enabled=sso_enabled,
        force_sso=force_sso,
    )
    _log.info("web UI ready at %s", url)

    problem = _wait_for_server(url, thread, errors)
    if problem:
        _fatal(problem)
        return 1

    return _open_window(url, on_ready=on_ready)
