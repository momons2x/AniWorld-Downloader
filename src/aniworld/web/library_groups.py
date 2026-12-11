"""Logical grouping of duplicate library folders.

Grouping is computed from cached metadata and folder names. Only manual
merge/split decisions are persisted; automatic groups can be rebuilt at any
time without touching the filesystem.
"""

from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher

IMDB_RE = re.compile(r"\[imdbid-(?:tt)?(\d+)\]", re.IGNORECASE)

AUTO_SIMILARITY = 0.90
SUGGEST_SIMILARITY = 0.78
MIN_FUZZY_LENGTH = 6
DISTINGUISHER_RE = re.compile(
    r"\b(movie|film|ova|ona|special|specials|season|part|cour|final|recap|short|"
    r"picture drama|ii|iii|iv|v|vi|vii|viii|ix|x)\b",
    re.IGNORECASE,
)


def normalize_title(value):
    text = str(value or "").casefold().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def folder_year(folder):
    match = re.search(r"\(((?:19|20)\d{2})(?:-(?:19|20)\d{2})?\)", str(folder or ""))
    return int(match.group(1)) if match else None


def folder_imdb_id(folder):
    match = IMDB_RE.search(str(folder or ""))
    return match.group(1) if match else None


def make_record(folder, meta=None, display_title=None):
    meta = meta or {}
    titles = [
        meta.get("title_en"),
        meta.get("title_romaji"),
        display_title,
        folder,
    ]
    seen = []
    for title in titles:
        normalized = normalize_title(title)
        if normalized and normalized not in seen:
            seen.append(normalized)
    return {
        "folder": str(folder),
        "titles": seen,
        "year": meta.get("year") or folder_year(folder),
        "anilist_id": meta.get("anilist_id"),
        "mal_id": meta.get("mal_id"),
        "imdb_id": folder_imdb_id(folder),
    }


def _similarity(first, second):
    best = 0.0
    for left in first["titles"]:
        for right in second["titles"]:
            if len(left.replace(" ", "")) < MIN_FUZZY_LENGTH:
                continue
            if len(right.replace(" ", "")) < MIN_FUZZY_LENGTH:
                continue
            left_compact = left.replace(" ", "")
            right_compact = right.replace(" ", "")
            best = max(
                best,
                SequenceMatcher(None, left, right).ratio(),
                SequenceMatcher(None, left_compact, right_compact).ratio(),
            )
    return best


def _same_known_year(first, second):
    if first["year"] and second["year"]:
        return first["year"] == second["year"]
    return False


def _distinct_extension(first, second):
    for left in first["titles"]:
        for right in second["titles"]:
            if left.startswith(right + " "):
                extra = left[len(right) + 1 :]
            elif right.startswith(left + " "):
                extra = right[len(left) + 1 :]
            else:
                continue
            if DISTINGUISHER_RE.search(extra) or re.search(r"\b\d+\b", extra):
                return True
    return False


def _group_key(scope, folders):
    seed = f"{scope}|{'|'.join(sorted(folders))}".encode()
    return "auto:" + hashlib.sha1(seed).hexdigest()[:16]


def build_groups(records, overrides=None, scope=""):
    """Return logical groups for one library location.

    ``records`` come from make_record(); ``overrides`` maps folder names to a
    persisted ``manual:`` or ``solo:`` group key.
    """
    overrides = overrides or {}
    parent = {record["folder"]: record["folder"] for record in records}

    def find(name):
        while parent[name] != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    def union(left, right):
        left_root = find(left)
        right_root = find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    by_folder = {record["folder"]: record for record in records}
    locked = set()

    manual_members = {}
    for folder, key in overrides.items():
        if folder not in by_folder:
            continue
        if str(key).startswith("solo:"):
            locked.add(folder)
            continue
        manual_members.setdefault(str(key), []).append(folder)
    for members in manual_members.values():
        for member in members[1:]:
            union(members[0], member)
        locked.update(members)

    automatic = [
        record["folder"] for record in records if record["folder"] not in locked
    ]

    for field in ("anilist_id", "mal_id", "imdb_id"):
        buckets = {}
        for folder in automatic:
            value = by_folder[folder].get(field)
            if value:
                buckets.setdefault(str(value), []).append(folder)
        for members in buckets.values():
            for member in members[1:]:
                union(members[0], member)

    exact = {}
    for folder in automatic:
        record = by_folder[folder]
        for title in record["titles"]:
            exact.setdefault((title, record["year"] or ""), []).append(folder)
    for members in exact.values():
        for member in members[1:]:
            union(members[0], member)

    for index, left in enumerate(automatic):
        left_record = by_folder[left]
        for right in automatic[index + 1 :]:
            if find(left) == find(right):
                continue
            right_record = by_folder[right]
            if not _same_known_year(left_record, right_record):
                continue
            if _distinct_extension(left_record, right_record):
                continue
            if _similarity(left_record, right_record) >= AUTO_SIMILARITY:
                union(left, right)

    groups = {}
    for folder in by_folder:
        groups.setdefault(find(folder), []).append(folder)

    suggestions = {folder: set() for folder in by_folder}
    for index, left_record in enumerate(records):
        for right_record in records[index + 1 :]:
            if find(left_record["folder"]) == find(right_record["folder"]):
                continue
            left_year = left_record["year"]
            right_year = right_record["year"]
            if left_year and right_year and left_year != right_year:
                continue
            if _distinct_extension(left_record, right_record):
                continue
            score = _similarity(left_record, right_record)
            if score < SUGGEST_SIMILARITY:
                continue
            if (not left_year or not right_year) and score < AUTO_SIMILARITY:
                continue
            suggestions[left_record["folder"]].add(right_record["folder"])
            suggestions[right_record["folder"]].add(left_record["folder"])

    result = []
    folder_group = {}
    for members in groups.values():
        members.sort(key=str.casefold)
        keys = [str(overrides.get(folder, "")) for folder in members]
        manual_key = next((key for key in keys if key.startswith("manual:")), "")
        solo_key = next((key for key in keys if key.startswith("solo:")), "")
        if manual_key:
            key = manual_key
        elif len(members) == 1 and solo_key:
            key = solo_key
        else:
            key = _group_key(scope, members)
        suggested = sorted(
            {
                folder
                for member in members
                for folder in suggestions.get(member, set())
                if folder not in members
            },
            key=str.casefold,
        )
        item = {"key": key, "folders": members, "similar": suggested}
        result.append(item)
        for member in members:
            folder_group[member] = item

    result.sort(key=lambda item: item["folders"][0].casefold())
    return result
