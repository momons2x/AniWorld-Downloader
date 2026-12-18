"""Discovery lists for the My Anime tab.

Re:Anime's catalogue is preferred when it has the list (latest, trending and
title search) because those titles can be downloaded right away. AniList fills
the rest of the page, powers the richer lists, and remains the metadata
fallback for details. Responses stay small (<= 24 per page).
"""

from datetime import date

from ..logger import get_logger
from .settings_store import site_enabled

logger = get_logger(__name__)

ANILIST_URL = "https://graphql.anilist.co"

# The official AniList genre list; the API requires exact casing.
DISCOVER_GENRES = (
    "Action",
    "Adventure",
    "Comedy",
    "Drama",
    "Ecchi",
    "Fantasy",
    "Horror",
    "Mahou Shoujo",
    "Mecha",
    "Music",
    "Mystery",
    "Psychological",
    "Romance",
    "Sci-Fi",
    "Slice of Life",
    "Sports",
    "Supernatural",
    "Thriller",
)

# Popular AniList tags offered as quick filters alongside the genres (the API
# exposes these as the `tag` argument, not as genres; casing must match).
DISCOVER_TAGS = (
    "Isekai",
    "Reincarnation",
    "Detective",
    "Vampire",
    "Zombie",
    "Cyberpunk",
    "Female Protagonist",
    "Male Protagonist",
    "Super Power",
    "Space",
    "Survival",
    "Dystopian",
    "Post-Apocalyptic",
    "Tragedy",
    "Military",
    "School",
    "Magic",
    "Historical",
    "Educational",
    "Found Family",
    "Gore",
    "Boys' Love",
    "Yuri",
    "Cute Girls Doing Cute Things",
    "Otaku Culture",
    "Cosplay",
    "Idol",
    "Food",
    "Travel",
    "Photography",
    "School Club",
    "Martial Arts",
    "Boxing",
    "Cycling",
    "Baseball",
    "Football",
    "Tennis",
    "Swimming",
    "Camping",
    "Fishing",
    "Astronomy",
    "Writing",
    "Fashion",
    "Robots",
    "Artificial Intelligence",
    "Gambling",
    "Shogi",
    "Poker",
    "Mafia",
    "Yakuza",
    "Religion",
    "Cult",
)

DISCOVER_KINDS = ("trending", "latest", "season", "top", "random")

_FIELDS = (
    "id title { english romaji native } genres coverImage { extraLarge large }"
    " averageScore seasonYear episodes status format duration"
)
_DETAILS_FIELDS = (
    "id title { english romaji native } genres coverImage { extraLarge large }"
    " bannerImage averageScore seasonYear episodes status format duration"
    " description externalLinks { id site url }"
)

_SORTS = {
    "trending": "TRENDING_DESC",
    "latest": "START_DATE_DESC",
    "season": "POPULARITY_DESC",
    "top": "SCORE_DESC",
    "random": "POPULARITY_DESC",
}


def current_season(today=None):
    """Current AniList season window, e.g. ("FALL", 2026)."""
    today = today or date.today()
    month = today.month
    if month in (12, 1, 2):
        return "WINTER", today.year + (1 if month == 12 else 0)
    if month in (3, 4, 5):
        return "SPRING", today.year
    if month in (6, 7, 8):
        return "SUMMER", today.year
    return "FALL", today.year


def _post(query, variables):
    import niquests

    response = niquests.post(
        ANILIST_URL,
        json={"query": query, "variables": variables},
        headers={"Accept": "application/json", "Accept-Encoding": "gzip, deflate"},
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


def _clean(text):
    import re

    text = re.sub(r"<[^>]+>", "", text or "")
    return re.sub(r"\s+", " ", text).strip()


def _summarize(media):
    title = media.get("title") or {}
    cover = media.get("coverImage") or {}
    return {
        "anilist_id": media.get("id"),
        "title": title.get("english") or title.get("romaji") or "",
        "title_romaji": title.get("romaji") or "",
        "cover": cover.get("extraLarge") or cover.get("large") or "",
        "year": media.get("seasonYear"),
        "genres": media.get("genres") or [],
        "score": media.get("averageScore"),
        "episodes": media.get("episodes"),
        "status": media.get("status") or "",
        "format": media.get("format") or "",
    }


def _summarize_details(media):
    item = _summarize(media)
    title = media.get("title") or {}
    item.update(
        {
            "title_native": title.get("native") or "",
            "description": _clean(media.get("description") or ""),
            "banner": media.get("bannerImage") or "",
            "duration": media.get("duration"),
            "external_links": media.get("externalLinks") or [],
        }
    )
    return item


def _media_args(kind, genre, search=None, tag=None):
    args = ["type: ANIME", f"sort: {_SORTS[kind]}", "isAdult: false"]
    if genre:
        args.append(f'genre: "{genre}"')
    if tag:
        args.append(f'tag: "{tag}"')
    if search:
        args.append(f'search: "{search}"')
    if kind == "latest" and not search:
        args.append("status: RELEASING")
    return ", ".join(args)


def _reanime_cards(kind, search=None):
    """Re:Anime's own list for a kind, or a title search."""
    from ..models.reanime import _api as reanime_api

    if search:
        return reanime_api.query_animes(search, limit=24) or []
    if kind == "trending":
        return reanime_api.fetch_trending_animes(24) or []
    if kind == "latest":
        return reanime_api.fetch_latest_animes(24) or []
    return []


def _reanime_summary(card):
    """One Re:Anime card in the same shape as an AniList discovery item."""
    try:
        anilist_id = int(card.get("anilist_id"))
    except (TypeError, ValueError):
        return None
    title = card.get("title") or ""
    if not title:
        return None
    return {
        "anilist_id": anilist_id,
        "title": title,
        "title_romaji": card.get("title_romaji") or "",
        "cover": card.get("poster_url") or "",
        "year": card.get("year"),
        "genres": card.get("genres") or [],
        "score": None,
        "episodes": card.get("episodes"),
        "status": card.get("status") or "",
        "format": card.get("format") or "",
        "source": "reanime",
        "available": True,
        "reanime_id": card.get("anime_id"),
        "reanime_url": card.get("url") or "",
        "subbed": card.get("subbed"),
        "dubbed": card.get("dubbed"),
    }


def _reanime_page(kind, genre, tag, page, per_page, search=None):
    """Re:Anime results for the first page, or [] when it cannot help."""
    if not site_enabled("reanime") or page != 1 or tag:
        return []
    try:
        cards = _reanime_cards(kind, search=search)
    except Exception as exc:
        logger.warning("Re:Anime discovery failed (%s)", type(exc).__name__)
        return []

    results = []
    for card in cards:
        item = _reanime_summary(card)
        if not item:
            continue
        if genre and genre.casefold() not in {
            str(value).casefold() for value in item["genres"]
        }:
            continue
        results.append(item)
        if len(results) >= per_page:
            break
    return results


def _merge_results(primary, fallback, per_page):
    """Re:Anime hits first, then AniList fills the page without duplicates."""
    merged = []
    seen = set()
    for item in [*primary, *fallback]:
        key = item.get("anilist_id")
        if key is None:
            key = (str(item.get("title") or "").casefold(), item.get("year"))
        if key in seen:
            continue
        seen.add(key)
        merged.append(item)
        if len(merged) >= per_page:
            break
    return merged


def _anilist_page(kind, genre, search, tag, page, per_page):
    args = _media_args(kind, genre, search=search, tag=tag)
    if kind == "season":
        season_name, year = current_season()
        args += f", season: {season_name}, seasonYear: {year}"
    query = f"""query($page: Int, $perPage: Int) {{ Page(page: $page, perPage: $perPage) {{ pageInfo {{ total currentPage lastPage hasNextPage }} media({args}) {{ {_FIELDS} }} }} }}"""
    data = (_post(query, {"page": page, "perPage": per_page}) or {}).get("data") or {}
    page_data = data.get("Page") or {}
    info = page_data.get("pageInfo") or {}
    return {
        "results": [_summarize(m) for m in page_data.get("media") or []],
        "page": page,
        "last_page": info.get("lastPage") or page,
        "has_next": bool(info.get("hasNextPage")),
    }


def list_anime(kind="trending", genre=None, page=1, per_page=24, search=None, tag=None):
    """One discovery page: {results, page, last_page, has_next}."""
    if kind not in DISCOVER_KINDS:
        kind = "trending"
    if genre and genre not in DISCOVER_GENRES:
        genre = None
    if tag and tag not in DISCOVER_TAGS:
        tag = None
    if search:
        search = str(search).strip()[:80] or None
    page = max(1, int(page or 1))
    per_page = max(1, min(int(per_page or 24), 50))

    if kind == "random" and not search:
        return _random_page(genre, per_page, tag=tag)

    reanime = _reanime_page(kind, genre, tag, page, per_page, search=search)
    try:
        result = _anilist_page(kind, genre, search, tag, page, per_page)
    except Exception:
        if not reanime:
            raise
        return {
            "results": reanime,
            "page": 1,
            "last_page": 1,
            "has_next": False,
        }
    if reanime:
        result["results"] = _merge_results(reanime, result["results"], per_page)
    return result


def _random_page(genre, per_page, tag=None):
    import random

    args = _media_args("random", genre, tag=tag)
    probe_query = f"""query {{ Page(page: 1, perPage: 1) {{ pageInfo {{ lastPage }} media({args}) {{ id }} }} }}"""
    probe = (_post(probe_query, {}) or {}).get("data") or {}
    last_page = ((probe.get("Page") or {}).get("pageInfo") or {}).get("lastPage") or 1
    page = random.randint(1, max(1, last_page))
    query = f"""query($page: Int, $perPage: Int) {{ Page(page: $page, perPage: $perPage) {{ pageInfo {{ total currentPage lastPage hasNextPage }} media({args}) {{ {_FIELDS} }} }} }}"""
    data = (_post(query, {"page": page, "perPage": per_page}) or {}).get("data") or {}
    page_data = data.get("Page") or {}
    info = page_data.get("pageInfo") or {}
    return {
        "results": [_summarize(m) for m in page_data.get("media") or []],
        "page": page,
        "last_page": info.get("lastPage") or page,
        "has_next": bool(info.get("hasNextPage")),
    }


def _reanime_title(record):
    title = record.get("title")
    if not isinstance(title, dict):
        return str(title or record.get("title_romaji") or "")
    return (
        title.get("english")
        or title.get("romaji")
        or title.get("native")
        or title.get("user_preferred")
        or ""
    )


def _reanime_match(items, anilist_id, title):
    for item in items or []:
        if str(item.get("anilist_id") or "") == str(anilist_id or ""):
            return item
    wanted = str(title or "").strip().casefold()
    if not wanted:
        return None
    for item in items or []:
        if _reanime_title(item).strip().casefold() == wanted:
            return item
    return None


def _reanime_details(reanime_id=None, anilist_id=None, title=None):
    """Re:Anime availability/details, or None when it cannot be resolved."""
    if not site_enabled("reanime"):
        return None
    from ..models.reanime import _api as reanime_api

    try:
        if reanime_id:
            try:
                record = reanime_api.fetch_anime_record(reanime_id) or {}
            except Exception:
                record = {}
            if not record:
                record = reanime_api.fetch_meta(reanime_id) or {}
        elif title:
            record = _reanime_match(
                reanime_api.search_animes(title, limit=5),
                anilist_id,
                title,
            )
        else:
            return None
    except Exception as exc:
        logger.warning("Re:Anime details failed (%s)", type(exc).__name__)
        return None
    if not record:
        return None

    anime_id = record.get("anime_id") or reanime_id
    resolved_title = _reanime_title(record) or str(title or "")
    title_block = record.get("title") if isinstance(record.get("title"), dict) else {}
    cover = record.get("cover_image") or {}
    return {
        "anime_id": anime_id,
        "url": reanime_api.series_url_for(anime_id, resolved_title) if anime_id else "",
        "title": resolved_title,
        "title_romaji": record.get("title_romaji") or title_block.get("romaji") or "",
        "cover": cover.get("extra_large")
        or cover.get("large")
        or record.get("poster_url")
        or "",
        "year": record.get("season_year") or record.get("year"),
        "genres": record.get("genres") or [],
        "episodes": record.get("episodes"),
        "subbed": record.get("subbed"),
        "dubbed": record.get("dubbed"),
        "format": record.get("format") or "",
        "status": record.get("status") or "",
        "description": _clean(record.get("description") or ""),
        "imdb_id": record.get("imdb_id") or "",
    }


def _reanime_only_details(reanime, anilist_id=None):
    return {
        "anilist_id": anilist_id,
        "title": reanime.get("title") or "",
        "title_romaji": reanime.get("title_romaji") or "",
        "cover": reanime.get("cover") or "",
        "year": reanime.get("year"),
        "genres": reanime.get("genres") or [],
        "score": None,
        "episodes": reanime.get("episodes"),
        "status": reanime.get("status") or "",
        "format": reanime.get("format") or "",
        "title_native": "",
        "description": reanime.get("description") or "",
        "banner": "",
        "duration": None,
        "external_links": [],
        "reanime": reanime,
        "available": True,
    }


def get_anime(anilist_id, reanime_id=None):
    """Full details record for the details panel, or None."""
    if not anilist_id and not reanime_id:
        return None

    media = None
    error = None
    if anilist_id:
        query = f"""query($id: Int) {{ Media(id: $id, type: ANIME) {{ {_DETAILS_FIELDS} }} }}"""
        try:
            data = (_post(query, {"id": int(anilist_id)}) or {}).get("data") or {}
            media = data.get("Media")
        except Exception as exc:
            error = exc

    item = _summarize_details(media) if media else None
    title = (item or {}).get("title") or (item or {}).get("title_romaji") or ""
    reanime = _reanime_details(reanime_id, anilist_id, title)

    if item is None:
        if not reanime:
            if error is not None:
                raise error
            return None
        return _reanime_only_details(reanime, anilist_id)

    if reanime:
        item["reanime"] = reanime
        item["available"] = True
        for field in ("description", "year", "episodes", "format", "status"):
            if item.get(field) in (None, "") and reanime.get(field) not in (None, ""):
                item[field] = reanime[field]
        if not item.get("title"):
            item["title"] = reanime.get("title") or ""
        if not item.get("title_romaji"):
            item["title_romaji"] = reanime.get("title_romaji") or ""
        if not item.get("cover"):
            item["cover"] = reanime.get("cover") or ""
        if not item.get("genres"):
            item["genres"] = reanime.get("genres") or []
    return item
