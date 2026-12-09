"""Fixtures for the browser-level watch-player suite."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from e2e import media

CONFIG_ROOT = Path(tempfile.mkdtemp(prefix="aniworld-e2e-"))
ARTIFACTS = ROOT / "test-results" / "e2e"

os.environ["ANIWORLD_INSTALL_FOLDER"] = str(CONFIG_ROOT / "config")
os.environ["ANIWORLD_ENABLE_LIBRARY"] = "1"
os.environ["ANIWORLD_WEB_AUTH"] = "0"


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(CONFIG_ROOT, ignore_errors=True)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)


@pytest.fixture(scope="session")
def media_root(tmp_path_factory):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg is required for the browser player tests")
    root = tmp_path_factory.mktemp("library")
    media.build_library(root, ffmpeg)
    return root


@pytest.fixture
def live_server(media_root, tmp_path, monkeypatch):
    monkeypatch.setenv("ANIWORLD_DOWNLOAD_PATH", str(media_root))
    monkeypatch.setenv("ANIWORLD_ENABLE_LIBRARY", "1")
    monkeypatch.setenv("ANIWORLD_WEB_AUTH", "0")

    from aniworld.web import anilist, db, playback
    from aniworld.web import app as web_app

    monkeypatch.setattr(web_app, "_start_background_services", lambda: None)
    monkeypatch.setattr(anilist, "fetch_meta", lambda folder: None)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "aniworld.db")
    monkeypatch.setattr(db, "_initialized", False)
    db.init_db()
    db.set_library_meta(
        media.TITLE,
        {
            "title_en": "ASS Test",
            "title_romaji": "ASS Test",
            "year": 2026,
            "genres": ["Test"],
            "description": "Browser fixture",
        },
    )

    application = web_app.create_app()
    application.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    from werkzeug.serving import make_server

    server = make_server("127.0.0.1", 0, application, threaded=True)
    thread = threading.Thread(
        target=server.serve_forever,
        name="aniworld-e2e-server",
        daemon=True,
    )
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            urllib.request.urlopen(f"{base_url}/library", timeout=0.5)
        except (urllib.error.URLError, OSError):
            time.sleep(0.05)
        else:
            break
    else:
        server.shutdown()
        server.server_close()
        pytest.fail("the E2E web server did not start")

    try:
        yield base_url
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        playback.shutdown()


@pytest.fixture(scope="session")
def browser():
    from patchright.sync_api import sync_playwright

    runtime = sync_playwright().start()
    try:
        launched = runtime.chromium.launch(
            headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
    except Exception as exc:
        runtime.stop()
        pytest.skip(
            "Patchright Chromium is not available; run "
            f"`python -m patchright install chromium` ({exc})"
        )
    yield launched
    launched.close()
    runtime.stop()


@pytest.fixture
def page(browser, live_server, request):
    context = browser.new_context(
        viewport={"width": 1280, "height": 800},
        device_scale_factor=1,
    )

    def route_request(route):
        url = route.request.url
        if url.startswith((live_server, "data:", "blob:")):
            route.continue_()
        else:
            route.abort()

    context.route("**/*", route_request)
    page = context.new_page()
    page_errors = []
    page.on("pageerror", lambda error: page_errors.append(str(error)))

    failed = False
    try:
        yield page
    finally:
        report = getattr(request.node, "rep_call", None)
        failed = bool(report and report.failed)
        if failed:
            ARTIFACTS.mkdir(parents=True, exist_ok=True)
            try:
                page.screenshot(
                    path=str(ARTIFACTS / f"{request.node.name}.png"),
                    full_page=True,
                )
            except Exception:
                pass
        context.close()

    if page_errors and not failed:
        pytest.fail("unexpected page errors:\n" + "\n".join(page_errors))
