# AniWorld Downloader — Local Library & Player Fork

![AniWorld Downloader banner](https://github.com/momons2x/AniWorld-Downloader/blob/models/.github/assets/aniworld-banner.png?raw=true)

![GitHub Release](https://img.shields.io/github/v/release/momons2x/AniWorld-Downloader)
![GitHub License](https://img.shields.io/github/license/momons2x/AniWorld-Downloader)
![GitHub Issues or Pull Requests](https://img.shields.io/github/issues/momons2x/AniWorld-Downloader)
![GitHub Repo stars](https://img.shields.io/github/stars/momons2x/AniWorld-Downloader)
![GitHub forks](https://img.shields.io/github/forks/momons2x/AniWorld-Downloader)

This is an unofficial fork of AniWorld Downloader focused on the **local media library and built-in watch player**. It keeps the upstream downloader, provider support, terminal menu, CLI, Web UI, API, and integrations, then adds a self-contained way to browse and watch what you already downloaded.

Use the library page to browse titles and episodes, then watch them in the browser with resume support, fullscreen, picture-in-picture, AniSkip, audio/subtitle menus, and styled ASS/SSA subtitles. A native Windows desktop build wraps the same UI in a WebView2 window.

[Quick start](#quick-start) · [Local library](#local-library-and-watch-player) · [Subtitles](#subtitles) · [Desktop app](#desktop-app) · [Supported sites](#supported-sites) · [Docker](#docker) · [Development](#development)

![Interactive terminal menu](https://github.com/momons2x/AniWorld-Downloader/blob/models/.github/assets/demo.png?raw=true)

https://github.com/user-attachments/assets/d65c4a5c-827a-45d7-a904-78977fd9aef4

## What This Fork Adds

| Area | Fork behavior |
| --- | --- |
| Local library | Browse downloaded titles, seasons, and episodes without leaving the Web UI. Hide or delete entries from the library. |
| Watch player | Resume progress, seek, adjust volume and speed, use fullscreen or PiP, and auto-play the next episode. |
| AniSkip | Skip intro and outro segments when skip data is available. |
| Subtitles | Native WebVTT captions plus ASS/SSA rendering through JASSUB, with automatic WebVTT fallback. |
| Subtitle controls | Delay adjustment, text color, size, background, and position. ASS files keep their authored size, background, and position. |
| Desktop app | A Windows WebView2 build with native fullscreen support, built from `desktop_app.py` with Nuitka. |
| Library playback | Browser-compatible direct play, remux, or transcode, with progress reporting and cancellation while a video is being prepared. |

The downloader itself still uses external players such as mpv, IINA, and Syncplay where configured. The library watch page is separate and uses FFmpeg for browser playback.

## Quick Start

### Windows desktop build

If you have a prebuilt release from this fork, run `AniWorld Desktop.exe`. It opens the Web UI in a native WebView2 window without a console. Windows 10/11 with the WebView2 runtime is required.

To use the desktop window from a source checkout, install the desktop extra and pass `-wD` / `--desktop`:

```bat
.venv\Scripts\python -m pip install -e ".[desktop]"
.venv\Scripts\aniworld.exe -wD
```

### Run from a checkout (Windows)

Clone this fork, then use the two helper scripts:

| Script | What it does |
| --- | --- |
| `install.bat` | Creates `.venv` and installs the package with the Web UI and test extras. Run once. |
| `start.bat` | Starts the Web UI and opens your browser at [localhost:8080](http://localhost:8080). Close the window to stop it. |

Double-click `install.bat`, then double-click `start.bat`. Both keep their window open on failure so you can read the error. To enable the native desktop window, also run:

```bat
.venv\Scripts\python -m pip install -e ".[desktop]"
```

Without the scripts, the equivalent setup is:

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[all,test,desktop]"
.venv\Scripts\aniworld.exe --web-ui
```

`start.bat` forwards extra arguments, so `start.bat --web-port 8081` or `start.bat --no-browser` work as-is.

### Install from this fork

To install the current development version directly from the fork:

```bash
python -m pip install -U "git+https://github.com/momons2x/AniWorld-Downloader.git@models"
```

The `aniworld` package published on PyPI is the upstream project. It does **not** include the local library or watch-player changes in this fork.

Video downloads need **FFmpeg**. External-player playback needs **mpv**, or **IINA** on macOS. Synchronized playback requires **Syncplay and mpv**. The app can offer portable FFmpeg, mpv, and Syncplay installation on Windows, and player installation through supported package managers on macOS/Linux. Install FFmpeg yourself on macOS/Linux; unattended deployments should provide the required tools in advance.

## Local Library and Watch Player

The local library is enabled by default (`ANIWORLD_ENABLE_LIBRARY=1`). It reads the download folder or folders configured for the app. The setting is also available in **Settings → Library and Auto-Sync**.

Open **Library** in the Web UI and select a title to see its seasons and episodes. Selecting an episode opens the watch page. From there you can:

- Resume from the saved position or start from the beginning.
- Play all episodes and automatically continue to the next one.
- Skip intro/outro when AniSkip data is available.
- Switch audio tracks and subtitle tracks.
- Adjust subtitle delay, color, and native-caption size, background, and position.
- Use browser picture-in-picture.
- Use native desktop fullscreen when running inside the desktop app.

### Playback preparation

Local files are checked with FFprobe before playback. The player then chooses the least expensive path:

- **Direct** when the browser can play the file as-is.
- **Remux** when the video codec is browser-compatible but the container needs rewriting.
- **Transcode** to H.264/AAC when the source is not browser-compatible.

The stream is served as fragmented MP4 while FFmpeg writes it. The watch page shows preparation progress and offers **Cancel preparation**. Hardware encoding is preferred when available, with a CPU fallback. When a job is still running, the stream endpoint follows the growing file so playback can start before the whole transcode finishes.

### Keyboard shortcuts

| Key | Action |
| --- | --- |
| `Space` / `K` | Play or pause |
| `←` / `→` | Seek 5 seconds |
| `J` / `L` | Seek 10 seconds |
| `↑` / `↓` | Volume up or down |
| `M` | Mute |
| `F` | Toggle fullscreen |
| `C` | Cycle subtitle tracks |
| `[` / `]` | Subtitle delay earlier or later |
| `Esc` | Close menus or exit native fullscreen |

### Subtitles

Text subtitle tracks are extracted to WebVTT on demand. SRT and VTT tracks use the browser's native caption rendering, so they keep standard cue positioning and participate in picture-in-picture.

ASS and SSA tracks are rendered by JASSUB on an overlay canvas, preserving their original fonts and positioning. The Text color setting overrides the ASS primary text color; other ASS styling stays authored by the subtitle file. If JASSUB fails to load, the player falls back to the extracted WebVTT track.

The subtitle menu provides:

- **Track selection**, including Off.
- **Delay** from -5.0s to +5.0s in 0.1s steps, with Reset.
- **Text color** for native captions and ASS primary text color.
- **Size, background, and position** for SRT/VTT cues.

ASS subtitles intentionally keep the size, background, and position authored in the subtitle file. The position control does not move ASS captions. JASSUB captions are also not rendered in picture-in-picture; PiP works for the video itself.

## Desktop App

The programmatic desktop entry point is `desktop_app.py`. It starts the Web UI and opens it in a native window without a console.

To build the standalone Windows executable with Nuitka:

```bat
.venv\Scripts\python -m nuitka --mode=app --low-memory --output-dir=build\desktop desktop_app.py
```

The onefile build can take a long time because it compiles the Python application and packages its runtime dependencies. Do not interrupt the compiler once it starts. The resulting executable is produced inside the output directory as `AniWorldDesktop.exe`.

The current Windows build is a onefile executable and does not include an auto-updater. Keep the previous executable as a rollback if you replace it.

## Downloader Features

The upstream downloader features remain available:

- Download individual episodes, whole seasons or series, and movies.
- Search supported sites, track your download queue, and browse results in the Web UI.
- Choose available audio and subtitle languages, with fallback to other stream hosters.
- Customize supported naming templates and output formats, including MKV/MP4 for video; naming support varies by backend.
- Watch through external players, with AniSkip and Anime4K support where applicable.

The Web UI also supports local accounts, optional OIDC SSO, custom CSS, and background shaders. SSO alongside local login requires both `--web-auth` and `--web-sso`; `--web-force-sso` enables SSO-only authentication. A JSON API and optional Discord request bot let you connect it to other tools. Features and language availability vary by site.

For CAPTCHA browser visibility, manual solving, timeouts, and debug logs, see [CAPTCHA configuration](https://www.phoenixthrush.com/AniWorld-Downloader-Docs/configuration#captcha-solving).

## Supported Sites

These three sites have working download providers. The home page is a single Discover feed: AniList supplies the catalogue and metadata, while Re:Anime availability is merged in and preferred for downloads. There are no per-site tabs or browse rows. When you download a title, enabled sources are tried automatically in order: Re:Anime, then 9anime, then Miruro, and you can switch source inside the download dialog if needed.

| Site | Base URL | Content | Languages |
| --- | --- | --- | --- |
| 9anime | `https://9anime.org.lv` | Anime and anime movies | English Sub, English Dub |
| Miruro | `https://miruro.tv` | Anime and anime movies | English Sub, English Dub |
| Re:Anime | `https://reanime.to` | Anime and anime movies | English Sub, English Dub |

Turn a site off in **Settings → Sites** to stop using it as a download source. See the [supported sites documentation](https://www.phoenixthrush.com/AniWorld-Downloader-Docs/supported-sites) for live-check details and IP/VPN differences.

### Stream Hosters

Sites list the titles; stream hosters provide the video links.

`VOE` · `Vidmoly` · `Vidoza` · `Doodstream` · `Filemoon` · `Gupload` · `MegaPlay` · `Vidara` · `MiruroHop` · `MiruroBee` · `MiruroSun` · `MiruroBun` · `ReAnimeHD1` · `ReAnimeHD2`

Miruro and Re:Anime also ship their own hosters (`Miruro*`, `ReAnime*`), which are what those two sites list first.

If a hoster fails, the downloader can try others in your configured fallback order, provided the title offers them in the selected language. It does not automatically switch languages. See [live provider checks](https://www.phoenixthrush.com/AniWorld-Downloader-Docs/contributing#live-provider-checks) to repeat these checks.

## CLI Usage

Replace `SUPPORTED_URL` with an episode, season, series, or movie URL from a supported site:

```bash
aniworld "SUPPORTED_URL"
```

To choose a language and provider without opening the menu:

```bash
aniworld --no-menu --language "English Sub" --provider MiruroHop "https://miruro.tv/watch/P6joTcOcZ5MAg745EfyST5b3IZR8Vs9w/even-the-student-council-has-its-holes/episode/1"
```

For all options, more examples, or your installed version:

```bash
aniworld --help
aniworld --examples
aniworld --version
```

When working from this checkout, use `.venv\Scripts\aniworld.exe` on Windows to ensure you are running the fork rather than an upstream installation.

## Docker

Save [`docker-compose.yaml`](docker-compose.yaml) in a folder on your machine. From that folder, create the download directory and start the app:

```bash
mkdir -p Downloads
docker compose up -d
```

Open [localhost:8080](http://localhost:8080) when the container is ready. The image includes FFmpeg, Chromium for captcha handling, and the EPUB extra. Chromium setup runs only when an operation needs a browser and reuses an existing installation.

> **Note:** `docker-compose.yaml` still pulls `ghcr.io/phoenixthrush/aniworld-downloader:latest` from the upstream project, so a container does **not** contain the changes in this fork. Point `image:` at your own build if you need them.

The terminal menu in the Docker image offers only Download and uses your configured download folder.

- Downloads are saved to `./Downloads` on your machine.
- The `aniworld-data` volume keeps the database, `.env`, and custom themes across container recreation.
- Use `docker compose logs -f` to view logs and `docker compose down` to stop the app.

To update the image and restart:

```bash
docker compose pull
docker compose up -d
```

The Compose file includes configuration examples. Set persistent options in its `environment:` block, or load a host `.env` file using `env_file`. Settings marked *resets after restart* in the Web UI only affect the running process.

## Configuration and Integrations

Configuration lives in `~/.aniworld/.env` by default. Set `ANIWORLD_INSTALL_FOLDER` to change the app data directory. See [`src/aniworld/.env.example`](src/aniworld/.env.example) for available settings and defaults.

Many settings can be changed in the Web UI. Those marked *resets after restart* must also be set in your `.env` or deployment environment to persist. Saved themes, database records, and Discord bot settings are stored separately and survive restarts when the app data is retained.

**Optional features:** the standard installation includes the Web UI and terminal dependencies. Install an extra for EPUB output, OIDC login, Discord requests, or a desktop window:

```bash
python -m pip install "aniworld[epub]"
python -m pip install "aniworld[sso]"
python -m pip install "aniworld[discord]"
python -m pip install "aniworld[desktop]"
```

Use `"aniworld[all]"` to install the first three extras. Docker builds include them; the standalone build workflow includes the EPUB extra, plus the desktop extra on Windows. The desktop extra is separate from `all`; add it explicitly when running the native window from a source checkout.

**Desktop:** the `desktop` extra adds the `-wD` / `--desktop` flag, which serves the Web UI in a native window instead of a browser tab. This is currently Windows-only and uses the WebView2 runtime. `--web-ui` is unchanged for LAN and remote use.

**API:** search, manage the queue, and access library and settings operations through JSON endpoints. Create a key in **Settings → API Keys**, then send it with your requests:

```bash
curl -H "X-API-Key: YOUR_API_KEY" http://localhost:8080/api/queue
```

Keys have read, read-and-download, or full-access permissions. They cannot manage other API keys. The settings page includes an endpoint reference with examples.

**Appearance:** use **Settings → Appearance** for custom CSS and background shaders. The [`themes/`](themes) directory contains a light theme and a documented CSS template. For community themes and installation instructions, see [aniworld-themes](https://github.com/SiroxCW/aniworld-themes) by SiroxCW. To recover from a theme that hides controls, open `/settings?nocss=1`.

**Python:** all public site models are available from `aniworld` or `aniworld.models`. Site search lives in `aniworld.web.sitesearch`. The [`examples/`](examples) directory demonstrates models, metadata, and downloads.

## Development

See [`DEV_NOTES.md`](DEV_NOTES.md) for a compact map of the codebase, including the library playback pipeline, queue, providers, and Web UI structure.

From a source checkout:

```bash
python -m pip install -e ".[all,test,desktop]"
pytest
```

On Windows:

```bat
.venv\Scripts\ruff.exe check src/aniworld/ tests/
.venv\Scripts\python.exe -m pytest
node --check src/aniworld/web/static/library-watch.js
```

Automated tests run offline. CI also runs Ruff checks. Development notes are kept locally and are not part of the repository.

## Known Limitations

- ASS subtitles keep their authored size, background, and position. The appearance controls for those properties apply only to SRT/VTT captions.
- JASSUB captions do not render inside picture-in-picture.
- The standalone desktop build is Windows-only and relatively large.
- There is no desktop auto-updater yet.
- The Docker Compose file uses the upstream image unless you point it at a fork build.

## Contributing

Bug reports, fixes, provider updates, and documentation improvements are welcome. Please check existing [issues](https://github.com/momons2x/AniWorld-Downloader/issues) first. For a bug report, include your operating system, installation method, app and Python versions, the command or steps you used, and relevant logs.

To work on the current development branch:

```bash
git clone --branch models https://github.com/momons2x/AniWorld-Downloader.git
cd AniWorld-Downloader
python -m pip install -e ".[all,test,desktop]"
pytest
```

Automated tests run offline. See the [testing guide](https://www.phoenixthrush.com/AniWorld-Downloader-Docs/contributing) for automated tests and live provider checks. Keep pull requests focused and explain what changed and how you tested it.

### Contributors

Thank you to everyone who reports issues, shares ideas, and contributes code.

<a href="https://github.com/momons2x/AniWorld-Downloader/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=momons2x/AniWorld-Downloader" alt="AniWorld Downloader contributors" />
</a>

### Credits

AniWorld Downloader uses [mpv](https://github.com/mpv-player/mpv), [IINA](https://github.com/iina/iina), [Syncplay](https://github.com/Syncplay/syncplay), [Anime4K](https://github.com/bloc97/Anime4K), [AniSkip](https://api.aniskip.com/api-docs), [JASSUB](https://github.com/ThaUnknown/jassub), [esbuild](https://esbuild.github.io/), [flag-icons](https://github.com/lipis/flag-icons), [new-domain-check](https://github.com/Yezun-hikari/new-domain-check), and [fake-useragent](https://github.com/fake-useragent/fake-useragent).

JASSUB is bundled with its worker, WASM, font, license, and third-party notices under `src/aniworld/web/static/vendor/jassub/`.

### Other Cool Projects

- [Jellyfin-AniWorld-Downloader](https://github.com/SiroxCW/Jellyfin-AniWorld-Downloader) by SiroxCW — browse and download AniWorld content from Jellyfin.
- [aniworld-themes](https://github.com/SiroxCW/aniworld-themes) by SiroxCW — community themes and background shaders for the Web UI.
- [AniSeerr](https://github.com/Yezun-hikari/AniSeerr) by Yezun-hikari — connect Seerr requests to AniWorld Downloader.
- [AniBridge](https://github.com/Zzackllack/AniBridge) by Zzackllack — connect supported catalogues to automation tools through FastAPI.
- [AniLoader](https://github.com/WimWamWom/AniLoader) by WimWamWom — a web-based download manager with automation.

## Support and Community

For help, check the [documentation](https://www.phoenixthrush.com/AniWorld-Downloader-Docs/), open a [GitHub issue](https://github.com/momons2x/AniWorld-Downloader/issues), or join the upstream [Discord](https://discord.gg/BfDvrKd8V5). You can also reach the upstream maintainer at [contact@phoenixthrush.com](mailto:contact@phoenixthrush.com).

If the project has been useful, a star, a contribution, or a [donation](https://github.com/sponsors/phoenixthrush) is always appreciated. Thanks for being part of it.

## Legal Disclaimer

AniWorld Downloader is a client-side tool that saves downloads to locations you choose. It does not operate a media-hosting service for third-party sites.

You are responsible for how you use it and for following the laws and terms that apply where you live. The project is provided "as is". Its maintainers are not responsible for third-party content, external links, or the availability, accuracy, legality, or reliability of outside services.

Questions about content hosted by another service should be directed to that service.

## Star History

<a href="https://www.star-history.com/?type=date&repos=momons2x%2FAniWorld-Downloader">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=momons2x/AniWorld-Downloader&type=date&theme=dark&legend=top-left&sealed_token=2w3mvLwCvYdC3Bq9vEfw-I3us7ocvtgOppVR5_etK2ZoymoZesVxuElMPDB0v_x46GEhBSkjWsN6bgleOwD5k0xC-LI-o4eh1Cq4iJAIRP-GBwweIiP7UqcOt7Vn9BjC_-Wv0iuJbxmfs8Xn2QAiwgq0TuOu5LLJkkbTleDugs-IwWF7ZYz5hvUPkc6-" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=momons2x/AniWorld-Downloader&type=date&legend=top-left&sealed_token=2w3mvLwCvYdC3Bq9vEfw-I3us7ocvtgOppVR5_etK2ZoymoZesVxuElMPDB0v_x46GEhBSkjWsN6bgleOwD5k0xC-LI-o4eh1Cq4iJAIRP-GBwweIiP7UqcOt7Vn9BjC_-Wv0iuJbxmfs8Xn2QAiwgq0TuOu5LLJkkbTleDugs-IwWF7ZYz5hvUPkc6-" />
    <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=momons2x/AniWorld-Downloader&type=date&legend=top-left&sealed_token=2w3mvLwCvYdC3Bq9vEfw-I3us7ocvtgOppVR5_etK2ZoymoZesVxuElMPDB0v_x46GEhBSkjWsN6bgleOwD5k0xC-LI-o4eh1Cq4iJAIRP-GBwweIiP7UqcOt7Vn9BjC_-Wv0iuJbxmfs8Xn2QAiwgq0TuOu5LLJkkbTleDugs-IwWF7ZYz5hvUPkc6-" />
 </picture>
</a>

## License

AniWorld Downloader is available under the [MIT License](LICENSE).
