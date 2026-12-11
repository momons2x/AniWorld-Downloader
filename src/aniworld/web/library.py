"""Library browsing.

Everything is loaded on demand: listing the locations only checks that the
directories exist, opening a location lists its folder names, and only opening
a single title walks that one folder. Nothing ever scans the whole tree.
"""

import re
import shutil
import uuid

from ..logger import get_logger
from . import anilist, db, library_groups, paths
from .media import EPISODE_RE

logger = get_logger(__name__)

VIDEO_EXTENSIONS = {
    ".mkv",
    ".mp4",
    ".avi",
    ".webm",
    ".flv",
    ".mov",
    ".wmv",
    ".m4v",
    ".ts",
}


class LibraryError(ValueError):
    """Raised for an invalid library request."""


def _resolve_base(custom_path_id, lang_folder):
    """Turn the request parameters into a directory, rejecting anything unknown."""
    if custom_path_id:
        base = paths.custom_path_base(custom_path_id)
        if base is None:
            raise LibraryError("Custom path not found")
    else:
        base = paths.default_download_path()

    if lang_folder:
        if lang_folder not in paths.ALL_LANG_FOLDERS:
            raise LibraryError("Invalid language folder")
        base = base / lang_folder
    return base


def list_locations():
    """Browsable roots, one entry per (download path x language folder)."""
    separated = paths.lang_separation_enabled()
    locations = []

    for label, path_id, root in paths.download_roots():
        if not separated:
            locations.append(
                {
                    "label": label,
                    "custom_path_id": path_id,
                    "lang_folder": None,
                    "path": str(root),
                    "exists": root.is_dir(),
                }
            )
            continue

        for folder in paths.ALL_LANG_FOLDERS:
            base = root / folder
            if not base.is_dir():
                continue
            locations.append(
                {
                    "label": label,
                    "custom_path_id": path_id,
                    "lang_folder": folder,
                    "path": str(base),
                    "exists": True,
                }
            )

    return {"lang_separation": separated, "locations": locations}


def list_titles(custom_path_id=None, lang_folder=None):
    """Folder names inside one location. A single iterdir, no recursion."""
    base = _resolve_base(custom_path_id, lang_folder)
    if not base.is_dir():
        return []

    skip = set(paths.ALL_LANG_FOLDERS) if not lang_folder else set()
    try:
        entries = list(base.iterdir())
    except OSError as exc:
        logger.warning("Could not read %s: %s", base, exc)
        return []

    titles = [
        entry.name
        for entry in entries
        if entry.is_dir() and entry.name not in skip and not entry.name.startswith(".")
    ]
    titles.sort(key=str.lower)
    return titles


def _movie_files(target):
    """Video files with no SxxExx pattern, e.g. a standalone film. Stable order.

    ".temp_" is excluded wherever it appears in the name, not just as a
    prefix: an in-progress download can carry it as an infix (e.g.
    "Title.temp_full.mkv"), which a prefix-only check would miss and list
    as a finished file.
    """
    files = [
        f
        for f in target.rglob("*")
        if f.is_file()
        and ".temp_" not in f.name
        and f.suffix.lower() in VIDEO_EXTENSIONS
        and not EPISODE_RE.search(f.name)
    ]
    files.sort(key=lambda f: f.name.lower())
    return files


def classify_title(target):
    """Whether a title folder has numbered seasons, movie files, or both.

    A folder-scoped walk (only this title, never the whole tree), used to
    sort a title into the "series" and/or "movies" groups in the library
    view. In-progress (.temp_) files count too: they already carry the
    SxxExx marker, or lack of it, in their filename, so classification does
    not have to wait for the download to finish.
    """
    has_series = False
    has_movies = False
    for file in target.rglob("*"):
        if not file.is_file():
            continue
        if EPISODE_RE.search(file.name):
            has_series = True
        elif file.suffix.lower() in VIDEO_EXTENSIONS:
            has_movies = True
    return has_series, has_movies


def _resolve_targets(base, folder, folders=None):
    names = []
    for name in [folder, *(folders or [])]:
        if name and name not in names:
            names.append(name)
    targets = []
    for name in names:
        target = _safe_child(base, name)
        if target is not None and target.is_dir():
            targets.append((name, target))
    if not targets:
        raise LibraryError("Title not found")
    return targets


def _better_episode(current, candidate):
    if current is None:
        return True
    return (candidate["size"], candidate["mtime"]) > (
        current["size"],
        current["mtime"],
    )


def read_title(folder, custom_path_id=None, lang_folder=None, folders=None):
    """Seasons and episode files of one logical title.

    A logical title can span several folders after a merge. Every member is
    walked, duplicate episode numbers keep the largest (then newest) file and
    each row carries the folder that owns it, so playback resolves the right
    source without moving anything on disk.
    """
    base = _resolve_base(custom_path_id, lang_folder)
    targets = _resolve_targets(base, folder, folders)
    names = [name for name, _target in targets]

    seasons = {}
    for name, target in targets:
        for file in target.rglob("*"):
            if not file.is_file() or ".temp_" in file.name:
                continue
            match = EPISODE_RE.search(file.name)
            if not match:
                continue

            season = str(int(match.group(1)))
            episode = int(match.group(2))
            try:
                stat = file.stat()
            except OSError:
                stat = None
            entry = {
                "episode": episode,
                "file": file.name,
                "folder": name,
                "size": stat.st_size if stat else 0,
                "mtime": stat.st_mtime if stat else 0,
                "is_video": file.suffix.lower() in VIDEO_EXTENSIONS,
            }
            entries = seasons.setdefault(season, {})
            if _better_episode(entries.get(episode), entry):
                entries[episode] = entry

    movie_candidates = {}
    for name, target in targets:
        for file in _movie_files(target):
            try:
                stat = file.stat()
            except OSError:
                stat = None
            entry = {
                "episode": 0,
                "file": file.name,
                "folder": name,
                "size": stat.st_size if stat else 0,
                "mtime": stat.st_mtime if stat else 0,
                "is_video": True,
            }
            key = file.name.casefold()
            if _better_episode(movie_candidates.get(key), entry):
                movie_candidates[key] = entry

    ordered_seasons = {}
    for season, entries in seasons.items():
        ordered = sorted(entries.values(), key=lambda e: e["episode"])
        for entry in ordered:
            entry.pop("mtime", None)
        ordered_seasons[season] = ordered
    seasons = ordered_seasons

    if movie_candidates:
        movies = sorted(
            movie_candidates.values(),
            key=lambda e: (e["file"].casefold(), e["folder"].casefold()),
        )
        for index, entry in enumerate(movies, 1):
            entry["episode"] = index
            entry.pop("mtime", None)
        seasons["movie"] = movies

    total_size = 0
    total_episodes = 0
    for entries in seasons.values():
        for entry in entries:
            total_size += entry["size"]
            if entry["is_video"]:
                total_episodes += 1

    return {
        "folder": folder,
        "folders": names,
        "hidden": all(db.is_library_hidden(name) for name in names),
        "positions": db.get_playback_positions_for_folders(names),
        "seasons": seasons,
        "total_episodes": total_episodes,
        "total_size": total_size,
    }


def find_video(
    folder,
    season,
    episode,
    custom_path_id=None,
    lang_folder=None,
    file_name=None,
):
    """Resolve one video file inside a title, for playback.

    Mirrors the layout read_title() exposes: numbered seasons use the
    SxxExx filename pattern, "movie" season uses the unpatterned files in
    order. Returns (Path, suffix) or raises LibraryError.
    """
    base = _resolve_base(custom_path_id, lang_folder)
    target = _safe_child(base, folder)
    if target is None or not target.is_dir():
        raise LibraryError("Title not found")

    if file_name:
        candidate = _named_video(target, file_name, season, episode)
        if candidate is None:
            raise LibraryError("Video not found")
        return candidate, candidate.suffix.lower()

    if str(season) == "movie":
        movie_files = _movie_files(target)
        index = int(episode) - 1
        if index < 0 or index >= len(movie_files):
            raise LibraryError("Video not found")
        return movie_files[index], movie_files[index].suffix.lower()

    wanted = int(episode)
    wanted_season = int(season)
    for file in target.rglob("*"):
        if not file.is_file() or ".temp_" in file.name:
            continue
        match = EPISODE_RE.search(file.name)
        if (
            match
            and int(match.group(1)) == wanted_season
            and int(match.group(2)) == wanted
        ):
            return file, file.suffix.lower()

    raise LibraryError("Video not found")


def _safe_child(base, folder):
    """Resolve `folder` inside `base`, refusing traversal and separators."""
    name = str(folder or "")
    if not name or "/" in name or "\\" in name or "\x00" in name or ".." in name:
        return None
    child = base / name
    try:
        child.resolve().relative_to(base.resolve())
    except (ValueError, OSError):
        return None
    return child


def _named_video(target, file_name, season=None, episode=None):
    """Find one exact video filename anywhere inside a title folder."""
    name = str(file_name or "")
    if _safe_child(target, name) is None:
        return None
    fallback = None
    for candidate in target.rglob("*"):
        if (
            not candidate.is_file()
            or candidate.name != name
            or candidate.suffix.lower() not in VIDEO_EXTENSIONS
        ):
            continue
        if str(season) == "movie":
            return candidate
        match = EPISODE_RE.search(candidate.name)
        if (
            match
            and str(int(match.group(1))) == str(int(season))
            and (episode is None or int(match.group(2)) == int(episode))
        ):
            return candidate
        if fallback is None:
            fallback = candidate
    return fallback


def delete(
    folder,
    season=None,
    episode=None,
    custom_path_id=None,
    lang_folder=None,
    file_name=None,
):
    """Delete a whole title, one season, a single episode, or one movie file."""
    base = _resolve_base(custom_path_id, lang_folder)
    target = _safe_child(base, folder)
    if target is None:
        raise LibraryError("Invalid folder name")
    if not target.is_dir():
        raise LibraryError("Nothing found to delete")

    if season is None:
        shutil.rmtree(target, ignore_errors=True)
        db.delete_library_meta(folder)
        db.delete_playback_positions(folder)
        db.delete_library_group_override(folder, custom_path_id, lang_folder)
        return 1

    if file_name:
        candidate = _named_video(target, file_name, season, episode)
        if candidate is None:
            raise LibraryError("Nothing found to delete")
        try:
            candidate.unlink()
        except OSError as exc:
            raise LibraryError("Could not delete file") from exc
        _prune_empty(target)
        return 1

    if str(season) == "movie":
        movie_files = _movie_files(target)
        if episode is not None:
            index = int(episode) - 1
            if index < 0 or index >= len(movie_files):
                raise LibraryError("Nothing found to delete")
            movie_files = [movie_files[index]]
        deleted = 0
        for file in movie_files:
            try:
                file.unlink()
                deleted += 1
            except OSError:
                pass
        _prune_empty(target)
        if deleted == 0:
            raise LibraryError("Nothing found to delete")
        return deleted

    if episode is not None:
        pattern = re.compile(
            rf"S{int(season):02d}E{int(episode):03d}(?!\d)", re.IGNORECASE
        )
    else:
        pattern = re.compile(rf"S{int(season):02d}E\d{{2,3}}", re.IGNORECASE)

    deleted = 0
    for file in list(target.rglob("*")):
        if file.is_file() and pattern.search(file.name):
            try:
                file.unlink()
                deleted += 1
            except OSError:
                pass

    _prune_empty(target)
    if deleted == 0:
        raise LibraryError("Nothing found to delete")
    return deleted


def _prune_empty(root):
    """Remove directories left empty after a delete, deepest first."""
    for path in sorted(root.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass
    try:
        root.rmdir()
    except OSError:
        pass


def set_hidden(folder, hidden, custom_path_id=None, lang_folder=None):
    """Hide (or show) one library folder without touching its files."""
    base = _resolve_base(custom_path_id, lang_folder)
    target = _safe_child(base, folder)
    if target is None or not target.is_dir():
        raise LibraryError("Title not found")
    hidden = bool(hidden)
    db.set_library_hidden(folder, hidden)
    return hidden


def _build_library_groups(
    custom_path_id=None,
    lang_folder=None,
    include_hidden=False,
    classify=True,
):
    base = _resolve_base(custom_path_id, lang_folder)
    titles = list_titles(custom_path_id, lang_folder)
    hidden_names = db.get_library_hidden()

    records = []
    meta_by_folder = {}
    categories_by_folder = {}
    for folder in titles:
        cached = db.get_library_meta(folder) or {}
        meta_by_folder[folder] = cached
        if classify:
            target = _safe_child(base, folder)
            has_series, has_movies = classify_title(target) if target else (True, False)
            categories = [
                c
                for c, flag in (("series", has_series), ("movies", has_movies))
                if flag
            ]
            categories_by_folder[folder] = categories or ["series"]
        else:
            categories_by_folder[folder] = ["series"]
        records.append(
            library_groups.make_record(
                folder,
                cached,
                anilist.clean_search_title(folder),
            )
        )

    overrides = db.get_library_group_overrides(custom_path_id, lang_folder)
    scope = f"{int(custom_path_id or 0)}|{lang_folder or ''}"
    groups = library_groups.build_groups(records, overrides, scope=scope)

    result = []
    for group in groups:
        members = group["folders"]
        hidden = all(folder in hidden_names for folder in members)
        if hidden and not include_hidden:
            continue

        metas = [meta_by_folder.get(folder) or {} for folder in members]
        canonical = next(
            (
                folder
                for folder in members
                if (meta_by_folder.get(folder) or {}).get("title_en")
            ),
            members[0],
        )
        ordered_members = [canonical] + [
            folder for folder in members if folder != canonical
        ]

        display_title = next(
            (
                meta.get("title_en") or meta.get("title_romaji")
                for meta in metas
                if meta.get("title_en") or meta.get("title_romaji")
            ),
            canonical,
        )
        cover = next((meta.get("cover") for meta in metas if meta.get("cover")), "")
        year = next((meta.get("year") for meta in metas if meta.get("year")), None)
        score = next(
            (meta.get("score") for meta in metas if meta.get("score") is not None),
            None,
        )
        genres = next((meta.get("genres") for meta in metas if meta.get("genres")), [])
        categories = []
        for folder in ordered_members:
            for category in categories_by_folder.get(folder, []):
                if category not in categories:
                    categories.append(category)
        if not categories:
            categories = ["series"]

        result.append(
            {
                "folder": canonical,
                "folders": ordered_members,
                "group_key": group["key"],
                "title": display_title,
                "poster_url": cover,
                "year": year,
                "score": score,
                "genres": genres,
                "categories": categories,
                "hidden": hidden,
                "member_count": len(ordered_members),
                "similar_folders": group["similar"],
            }
        )
    return result


def list_titles_with_meta(custom_path_id=None, lang_folder=None, include_hidden=False):
    """One entry per logical title, with member folders and merged metadata."""
    return _build_library_groups(
        custom_path_id,
        lang_folder,
        include_hidden=include_hidden,
    )


def merge_folders(folders, custom_path_id=None, lang_folder=None):
    """Persist a manual merge for two or more existing folders."""
    base = _resolve_base(custom_path_id, lang_folder)
    names = []
    for folder in folders or []:
        name = str(folder or "")
        target = _safe_child(base, name)
        if target is None or not target.is_dir():
            raise LibraryError("Title not found")
        if name not in names:
            names.append(name)
    if len(names) < 2:
        raise LibraryError("Select at least two titles to merge")
    key = "manual:" + uuid.uuid4().hex
    db.set_library_group_overrides(custom_path_id, lang_folder, names, key)
    return key


def split_folders(folders, custom_path_id=None, lang_folder=None):
    """Persist a manual split so automatic matching will not re-merge."""
    base = _resolve_base(custom_path_id, lang_folder)
    names = []
    for folder in folders or []:
        name = str(folder or "")
        target = _safe_child(base, name)
        if target is None or not target.is_dir():
            raise LibraryError("Title not found")
        if name not in names:
            names.append(name)
    if not names:
        raise LibraryError("Select at least one title to split")
    for name in names:
        key = f"solo:{uuid.uuid4().hex}"
        db.set_library_group_overrides(custom_path_id, lang_folder, [name], key)
    return len(names)


def continue_watching(limit=12, custom_path_id=None, lang_folder=None):
    """Recent playback rows collapsed to one logical title each."""
    rows = db.list_recent_playback(limit=300)
    if not rows:
        return []

    folder_entries = {}
    for location in list_locations().get("locations", []):
        if not location.get("exists"):
            continue
        if (
            custom_path_id is not None
            and location.get("custom_path_id") != custom_path_id
        ):
            continue
        if lang_folder and location.get("lang_folder") != lang_folder:
            continue
        try:
            groups = _build_library_groups(
                location.get("custom_path_id"),
                location.get("lang_folder"),
                classify=False,
            )
        except LibraryError:
            continue
        for entry in groups:
            for folder in entry["folders"]:
                folder_entries.setdefault(
                    folder,
                    {
                        **entry,
                        "custom_path_id": location.get("custom_path_id"),
                        "lang_folder": location.get("lang_folder"),
                    },
                )

    seen = set()
    result = []
    for row in rows:
        entry = folder_entries.get(row["folder"])
        if not entry or entry["group_key"] in seen:
            continue
        seen.add(entry["group_key"])
        result.append(
            {
                "folder": entry["folder"],
                "folders": entry["folders"],
                "group_key": entry["group_key"],
                "title": entry["title"],
                "poster_url": entry["poster_url"],
                "year": entry["year"],
                "score": entry["score"],
                "custom_path_id": entry["custom_path_id"],
                "lang_folder": entry["lang_folder"],
                "source_folder": row["folder"],
                "season": str(row["season"]),
                "episode": int(row["episode"]),
                "position": int(row["position"] or 0),
                "updated_at": row["updated_at"],
            }
        )
        if len(result) >= int(limit):
            break
    return result


def custom_path_labels():
    return {entry["id"]: entry["name"] for entry in db.get_custom_paths()}
