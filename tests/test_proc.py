"""Hidden child consoles (Windows windowed builds)."""

import subprocess
import sys

from aniworld import proc


def test_no_window_kwargs_match_the_platform():
    kwargs = proc.no_window_kwargs()
    if sys.platform == "win32":
        assert kwargs["creationflags"] & subprocess.CREATE_NO_WINDOW
        info = kwargs["startupinfo"]
        assert info.dwFlags & subprocess.STARTF_USESHOWWINDOW
        assert info.wShowWindow == subprocess.SW_HIDE
    else:
        assert kwargs == {}


def test_install_no_window_is_idempotent():
    before = subprocess.Popen
    try:
        proc.install_no_window()
        first = subprocess.Popen
        proc.install_no_window()

        assert subprocess.Popen is first
        if sys.platform == "win32":
            assert getattr(first, "_aniworld_no_window", False)
    finally:
        subprocess.Popen = before
