import logging
import os
import sys
from pathlib import Path

from .arguments import parse_args
from .config import ACTION_METHODS, ANIWORLD_CONFIG_DIR, VERSION
from .env import merge_env
from .logger import get_logger
from .models.common import run_each
from .providers import normalize_url, resolve_provider

merge_env(
    Path(__file__).resolve().parent / ".env.example",
    ANIWORLD_CONFIG_DIR / ".env",
)

logger = get_logger(__name__)


def _enable_debug_logging_if_requested():
    if "--debug" not in sys.argv and "-d" not in sys.argv:
        return

    os.environ["ANIWORLD_DEBUG_MODE"] = "1"
    logger.setLevel(logging.DEBUG)
    logging.getLogger().setLevel(logging.DEBUG)
    for name in logging.Logger.manager.loggerDict:
        logging.getLogger(name).setLevel(logging.DEBUG)
    logger.debug("Early debug mode enabled")


def set_terminal_title():
    """Set the terminal title if running in a TTY.

    A windowed (console-disabled) build has ``sys.stdout = None``, so the
    TTY check has to be guarded or startup dies before the window can open.
    """
    stream = sys.stdout
    if stream is not None and stream.isatty():
        title = f"AniWorld-Downloader v.{VERSION}"
        print(f"\033]0;{title}\007", end="", flush=True)


def validate_action(action: str):
    if action not in ACTION_METHODS.values():
        raise ValueError(f"Invalid action: {action}")


def run_action(obj, action: str):
    validate_action(action)
    getattr(obj, action)()
    if (
        action not in {"watch", "syncplay"}
        or os.getenv("ANIWORLD_KEEP_WATCHING") != "1"
    ):
        return
    season = getattr(obj, "season", None)
    if season is None:
        return
    episodes = list(season.episodes)
    for index, episode in enumerate(episodes):
        if episode.url != obj.url:
            continue
        following = episodes[index + 1 :]
        for next_episode in following:
            for setting in ("selected_path", "selected_language", "selected_provider"):
                setattr(next_episode, setting, getattr(obj, setting))
        failures = run_each(following, action)
        if failures:
            raise RuntimeError(f"{len(failures)} following episode(s) failed")
        break


def model_for_url(url):
    url = normalize_url(url)
    provider = resolve_provider(url)
    # A video URL is one episode even when a site's franchise pattern overlaps.
    for pattern, model in (
        (provider.episode_pattern, provider.episode_cls),
        (provider.season_pattern, provider.season_cls),
        (provider.series_pattern, provider.series_cls),
    ):
        if pattern and pattern.fullmatch(url):
            return model(url=url)
    raise ValueError(f"Invalid URL for provider: {url}")


def aniworld_desktop():
    """Entry point for the standalone desktop app."""
    return aniworld(force_desktop=True)


def aniworld(force_desktop=False):
    """Main entry point.

    ``force_desktop`` is set by the standalone desktop app, which owns its own
    windowed executable and must always open the window, arguments or not.
    """
    try:
        _enable_debug_logging_if_requested()
        logger.debug("Starting AniWorld-Downloader...")
        set_terminal_title()
        args = parse_args()

        if force_desktop:
            args.desktop = True

        if args.web_ui or args.desktop:
            from .web import start_web_ui

            host = "0.0.0.0" if args.web_expose else "127.0.0.1"
            port = args.web_port
            open_browser = not args.no_browser and not args.desktop
            force_sso = args.web_force_sso
            sso_enabled = args.web_sso or force_sso
            auth_enabled = args.web_auth or force_sso

            if sso_enabled:
                oidc_vars = [
                    "ANIWORLD_OIDC_ISSUER_URL",
                    "ANIWORLD_OIDC_CLIENT_ID",
                    "ANIWORLD_OIDC_CLIENT_SECRET",
                ]
                missing = [v for v in oidc_vars if not os.environ.get(v, "").strip()]
                if missing:
                    if force_sso:
                        print(
                            f"Error: --web-force-sso requires OIDC env vars: {', '.join(missing)}",
                            file=sys.stderr,
                        )
                        return 1
                    print(
                        f"Warning: --web-sso enabled but OIDC env vars not set: {', '.join(missing)}\n"
                        "SSO login will not be available. Set the variables in your .env file.",
                        file=sys.stderr,
                    )
                    sso_enabled = False

            if args.desktop:
                from .desktop import run as run_desktop

                return run_desktop(
                    host=host,
                    port=port,
                    auth_enabled=auth_enabled,
                    sso_enabled=sso_enabled,
                    force_sso=force_sso,
                )

            start_web_ui(
                host=host,
                port=port,
                open_browser=open_browser,
                auth_enabled=auth_enabled,
                sso_enabled=sso_enabled,
                force_sso=force_sso,
            )
            return 0

        action = (args.action or "download").lower()

        # ===== no-menu path =====
        if os.getenv("ANIWORLD_NO_MENU") == "1":
            urls = args.url
            logger.debug(urls)

            if not urls:
                raise ValueError("No URLs provided while using --no-menu")

            for url in urls:
                obj = model_for_url(url)
                run_action(obj, action)

            return 0

        # ===== menu path =====
        # If multiple URLs are provided (e.g., via --episode-file), process them directly
        if args.episode_file and args.url:
            for url in args.url:
                obj = model_for_url(url)
                run_action(obj, action)
            return 0

        from .search import search

        url = args.url[0] if args.url else search()
        if not url:
            # The search prompt was answered with nothing, or cancelled
            return 130

        obj = model_for_url(url)
        run_action(obj, action)
        return 0

    except KeyboardInterrupt:
        print("\nQuitting.", file=sys.stderr)
        return 130

    except Exception as err:
        logger.exception("Unexpected error occurred")
        print(f"\nAn unexpected error occurred: {err}", file=sys.stderr)
        print("Please check the logs for more details.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(aniworld())
