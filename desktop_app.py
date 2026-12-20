# ========================
# Nuitka project configuration
# ========================
# Standalone desktop app: the same web UI in a native WebView2 window, shipped
# as its own executable. The command-line downloader is built separately from
# src/aniworld/__main__.py, so this build owns the window-only concerns.

# Basic flags
# nuitka-project: --static-libpython=no
# nuitka-project: --assume-yes-for-downloads
# nuitka-project: --mode=app
# The window is the whole interface, so the executable must not open a console.
# nuitka-project: --windows-console-mode=disable
# nuitka-project: --output-filename=AniWorldDesktop

# Include hidden imports (dynamically loaded modules that Nuitka can't detect)
# nuitka-project: --include-package=urllib3.contrib
# nuitka-project: --include-package=aniworld.extractors

# Include Patchright's Node-based browser installer driver.
# nuitka-project-set: patchright_driver = str(__import__("pathlib").Path(__import__("inspect").getfile(__import__("patchright"))).parent / "driver")
# nuitka-project: --include-raw-dir={patchright_driver}=patchright/driver

# Include data files/directories
# nuitka-project: --include-data-dir=src/aniworld/web/templates=aniworld/web/templates
# nuitka-project: --include-data-dir=src/aniworld/web/static=aniworld/web/static
# nuitka-project: --include-data-file=src/aniworld/.env.example=aniworld/.env.example
# nuitka-project: --include-data-file=src/aniworld/ascii/ASCII.txt=aniworld/ascii/ASCII.txt
# nuitka-project: --include-data-file=src/aniworld/aniskip/scripts/aniskip.lua=aniworld/aniskip/scripts/aniskip.lua
# nuitka-project: --include-data-file=src/aniworld/aniskip/scripts/autoexit.lua=aniworld/aniskip/scripts/autoexit.lua
# nuitka-project: --include-data-file=src/aniworld/aniskip/scripts/autostart.lua=aniworld/aniskip/scripts/autostart.lua
# nuitka-project: --include-data-file=src/aniworld/browsers.jsonl=aniworld/browsers.jsonl
# Re:Anime downloads run this Node sidecar to decrypt flixcloud streams.
# nuitka-project: --include-data-file=src/aniworld/models/reanime/flixcloud_resolve.js=aniworld/models/reanime/flixcloud_resolve.js
# Read by aniworld.desktop._icon() for the window title-bar icon.
# nuitka-project: --include-data-file=src/aniworld/nuitka/icon.ico=aniworld/nuitka/icon.ico

# pywebview (the optional [desktop] extra, so install it before building).
# Nuitka's pywebview plugin still excludes webview.platforms.webview2core, which
# kills the window on startup, and the fix only lands in Nuitka 4.4 -- so on
# Windows the plugin is switched off and pywebview's own js/ and lib/ trees are
# carried in as package data instead. Verified against a minimal app: the
# window opens and the injected JS bridge fires.
# nuitka-project-if: {OS} == "Windows":
#    nuitka-project: --disable-plugin=pywebview
#    nuitka-project: --include-package-data=webview
#    nuitka-project: --nofollow-import-to=PyQt5,PyQt6,PySide2,PySide6,qtpy,gi,cefpython3

# Platform-specific flags
# nuitka-project-if: {OS} == "Darwin":
#    nuitka-project: --macos-app-name=AniWorld Desktop
#    nuitka-project: --macos-app-icon=src/aniworld/nuitka/icon.webp

# nuitka-project-if: {OS} in ("Windows", "Linux", "FreeBSD"):
#    nuitka-project: --windows-icon-from-ico=src/aniworld/nuitka/icon.ico

# ========================
# Python entrypoint
# ========================

import sys

from aniworld.entry import aniworld_desktop


def main():
    return aniworld_desktop()


if __name__ == "__main__":
    sys.exit(main())
