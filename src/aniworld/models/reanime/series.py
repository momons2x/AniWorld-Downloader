"""Re:Anime series model."""

import re
from html import unescape

try:
    from ...config import REANIME_SERIES_PATTERN
    from ..common import run_each
    from ..common.common import clean_title
except ImportError:
    from aniworld.config import REANIME_SERIES_PATTERN
    from aniworld.models.common import run_each
    from aniworld.models.common.common import clean_title

from ._api import anime_id_from_url, fetch_anime_record, fetch_meta, search_exact


def _clean_text(value):
    text = re.sub(r"<[^>]+>", " ", value or "")
    return unescape(re.sub(r"\s+", " ", text)).strip()


def _safe_mapping(fetch, *args):
    try:
        value = fetch(*args)
    except Exception:
        return {}
    return value if isinstance(value, dict) else {}


def _title_text(source):
    title = source.get("title") if isinstance(source, dict) else None
    if not isinstance(title, dict):
        return ""
    return (
        title.get("english")
        or title.get("romaji")
        or title.get("native")
        or title.get("user_preferred")
        or ""
    ).strip()


def _cover_url(source):
    cover = source.get("cover_image") if isinstance(source, dict) else None
    if isinstance(cover, str) and cover:
        return cover
    if isinstance(cover, dict):
        url = cover.get("extra_large") or cover.get("large") or cover.get("medium")
        if url:
            return url
    return (
        source.get("coverUrl") or source.get("cover_url") or ""
        if isinstance(source, dict)
        else ""
    )


def _external_id(source, key):
    if not isinstance(source, dict):
        return None
    external = source.get("externalIds") or source.get("external_ids") or {}
    if not isinstance(external, dict):
        return None
    value = external.get(key)
    if isinstance(value, list) and value:
        value = value[0]
    return value


def _count(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class ReanimeSeries:
    """A Re:Anime series entry (their own /anime/<id> pages)."""

    def __init__(self, url):
        if not self.__is_valid_reanime_series_url(url):
            raise ValueError(f"Invalid Re:Anime series URL: {url}")

        self.url = url

        self.__title = None
        self.__description = None
        self.__genres = None
        self.__release_year = None
        self.__poster_url = None
        self.__imdb = None
        self.__anilist_id = None
        self.__mal_id = None
        self.__seasons = None
        self.__meta = None
        self.__search = None
        self.__record = None

    @staticmethod
    def __is_valid_reanime_series_url(url):
        return bool(url and REANIME_SERIES_PATTERN.match(url))

    @property
    def anime_id(self):
        return anime_id_from_url(self.url)

    @property
    def _meta(self):
        if self.__meta is None:
            self.__meta = _safe_mapping(fetch_meta, self.anime_id)
        return self.__meta

    @property
    def _record(self):
        if self.__record is None:
            self.__record = _safe_mapping(fetch_anime_record, self.anime_id)
        return self.__record

    @property
    def anilist_id(self):
        if self.__anilist_id is None:
            self.__anilist_id = (
                (self._search or {}).get("anilist_id")
                or self._record.get("anilist_id")
                or self._meta.get("anilist_id")
                or _external_id(self._record, "anilist")
                or _external_id(self._meta, "anilist")
            )
        return self.__anilist_id

    @property
    def mal_id(self):
        if self.__mal_id is None:
            self.__mal_id = (
                (self._search or {}).get("mal_id")
                or self._record.get("mal_id")
                or self._meta.get("mal_id")
                or _external_id(self._record, "mal")
                or _external_id(self._meta, "mal")
            )
        return self.__mal_id

    @property
    def _search(self):
        if self.__search is None:
            title = self.title
            if not title:
                return None
            try:
                self.__search = search_exact(title, self.anime_id)
            except Exception:
                self.__search = None
        return self.__search

    @property
    def title(self):
        if self.__title is None:
            self.__title = _title_text(self._meta) or _title_text(self._record)
        return self.__title

    @property
    def title_cleaned(self):
        return clean_title(self.title or "")

    @property
    def description(self):
        if self.__description is None:
            self.__description = _clean_text(
                self._record.get("description") or self._meta.get("description") or ""
            )
        return self.__description

    @property
    def genres(self):
        if self.__genres is None:
            genres = (
                (self._search or {}).get("genres")
                or self._record.get("genres")
                or self._meta.get("genres")
                or []
            )
            self.__genres = [
                genre for genre in genres if isinstance(genre, str) and genre.strip()
            ]
        return self.__genres

    @property
    def release_year(self):
        if self.__release_year is None:
            year = (
                (self._search or {}).get("season_year")
                or self._meta.get("season_year")
                or self._record.get("season_year")
                or self._record.get("seasonYear")
            )
            self.__release_year = str(year) if year else ""
        return self.__release_year

    @property
    def poster_url(self):
        if self.__poster_url is None:
            self.__poster_url = (
                _cover_url(self._search or {})
                or _cover_url(self._meta)
                or _cover_url(self._record)
            )
        return self.__poster_url

    @property
    def imdb(self):
        if self.__imdb is None:
            self.__imdb = (
                _external_id(self._search or {}, "imdb")
                or self._record.get("imdb_id")
                or self._meta.get("imdb_id")
                or _external_id(self._record, "imdb")
                or _external_id(self._meta, "imdb")
            )
        return self.__imdb

    @property
    def episode_count(self):
        return int(self.episode_counts.get("raw") or 0)

    @property
    def episode_counts(self):
        sources = [self._search or {}, self._meta, self._record]
        nested = []
        for source in sources:
            counts = source.get("episodeCounts") or source.get("episode_counts")
            if isinstance(counts, dict):
                nested.append(counts)

        def pick(key, *fallbacks):
            for source in sources:
                value = _count(source.get(key))
                if value is not None:
                    return value
            for counts in nested:
                value = _count(counts.get(key))
                if value is not None:
                    return value
            for fallback in fallbacks:
                for source in sources:
                    value = _count(source.get(fallback))
                    if value is not None:
                        return value
            return None

        return {
            "raw": pick("raw", "episodes", "episodeCount"),
            "sub": pick("sub", "subbed"),
            "dub": pick("dub", "dubbed"),
        }

    @property
    def seasons(self):
        if self.__seasons is None:
            from .season import ReanimeSeason

            self.__seasons = [ReanimeSeason(self.url, series=self)]
        return self.__seasons

    @property
    def season_count(self):
        return len(self.seasons)

    def download(self):
        run_each(self.seasons[0].episodes, "download")

    def watch(self):
        run_each(self.seasons[0].episodes, "watch")

    def syncplay(self):
        run_each(self.seasons[0].episodes, "syncplay")
