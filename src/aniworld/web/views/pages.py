"""HTML pages."""

import platform
from pathlib import Path

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    render_template,
    send_from_directory,
)

from ...config import ANIWORLD_CONFIG_DIR, LANG_LABELS
from .. import settings_store, theming
from ..media import SITE_LABELS, WORKING_PROVIDERS

bp = Blueprint("pages", __name__)


@bp.route("/favicon.ico")
def favicon():
    return send_from_directory(
        Path(current_app.root_path) / "static", "favicon.png", mimetype="image/png"
    )


@bp.route("/custom.css")
def custom_css():
    """The instance wide theme, served as its own stylesheet.

    Not linked from the login or setup pages, so a theme can never restyle the
    form people type their password into.
    """
    css = theming.read()
    response = Response(css, mimetype="text/css")
    # The link carries a content hash, so a cached copy is always the right one
    # and a save shows up immediately under a new URL.
    response.headers["Cache-Control"] = (
        "public, max-age=31536000, immutable" if css else "no-store"
    )
    return response


@bp.route("/custom.frag")
def custom_shader():
    """The theme's fragment shader. GLSL only, never executed on the server."""
    source = theming.read_shader()
    response = Response(source, mimetype="text/plain")
    response.headers["Cache-Control"] = (
        "public, max-age=31536000, immutable" if source else "no-store"
    )
    return response


@bp.route("/")
def index():
    return render_template(
        "index.html",
        lang_labels=LANG_LABELS,
        supported_providers=WORKING_PROVIDERS,
        default_language=settings_store.default_language(),
        show_all_languages=settings_store.show_all_languages(),
        english_sub_disabled=settings_store.english_sub_disabled(),
        enabled_sites=[
            site for site, on in settings_store.enabled_sites().items() if on
        ],
        site_labels=SITE_LABELS,
    )


@bp.route("/queue")
def queue():
    return render_template("queue.html")


@bp.route("/library")
def library():
    if not settings_store.library_enabled():
        abort(404)
    return render_template("library.html")


@bp.route("/library/watch")
def library_watch():
    if not settings_store.library_enabled():
        abort(404)
    return render_template("library_watch.html")


@bp.route("/settings")
def settings():
    return render_template("settings.html", env_path=_display_env_path())


def _display_env_path():
    """Show the .env location, shortened to ~/ where that makes sense."""
    env_path = ANIWORLD_CONFIG_DIR / ".env"
    if platform.system() == "Windows":
        return str(env_path)
    try:
        return f"~/{env_path.relative_to(Path.home())}"
    except ValueError:
        return str(env_path)
