"""Child-process helpers.

The windowed build runs without a console. Any console child it starts --
ffmpeg, ffprobe, the Node resolver, winget, ffmpeg-python's ``.run()`` -- gets
its own console window, which flashes on screen for every probe and remux. The
desktop entry calls :func:`install_no_window` once so every child, including
ones spawned inside libraries, stays hidden.
"""

from __future__ import annotations

import subprocess
import sys

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def no_window_kwargs():
    """Subprocess kwargs that hide a child's console on Windows (empty elsewhere)."""
    if sys.platform != "win32":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return {"creationflags": _CREATE_NO_WINDOW, "startupinfo": startupinfo}


def install_no_window():
    """Make every ``subprocess`` child inherit a hidden console (Windows only).

    Safe to call more than once. No-op away from Windows.
    """
    if sys.platform != "win32":
        return
    if getattr(subprocess.Popen, "_aniworld_no_window", False):
        return

    original = subprocess.Popen

    class _NoWindowPopen(original):
        _aniworld_no_window = True

        def __init__(self, *args, **kwargs):
            kwargs["creationflags"] = (
                kwargs.get("creationflags") or 0
            ) | _CREATE_NO_WINDOW
            startupinfo = kwargs.get("startupinfo")
            if startupinfo is None:
                startupinfo = subprocess.STARTUPINFO()
                kwargs["startupinfo"] = startupinfo
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE
            super().__init__(*args, **kwargs)

    subprocess.Popen = _NoWindowPopen
