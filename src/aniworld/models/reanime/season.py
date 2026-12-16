"""Re:Anime season model: episodes 1..aired with sub/dub badges."""

try:
    from ..common import run_each
except ImportError:
    from aniworld.models.common import run_each

from ._api import episode_url_for


class ReanimeSeason:
    """One flat season; every entry of the series is a single season."""

    def __init__(self, url, series=None):
        self.url = url
        self._series = series
        self.__episodes = None

    @property
    def series(self):
        if self._series is None:
            from .series import ReanimeSeries

            self._series = ReanimeSeries(self.url)
        return self._series

    @property
    def season_number(self):
        return 1

    @property
    def episode_count(self):
        return len(self.episodes)

    @property
    def episodes(self):
        if self.__episodes is None:
            self.__episodes = self.__extract_episodes()
        return self.__episodes

    @property
    def episode_languages(self):
        counts = self.series.episode_counts or {}

        def _count(key):
            try:
                return int(counts.get(key) or 0)
            except (TypeError, ValueError):
                return 0

        sub_count = _count("sub")
        dub_count = _count("dub")
        if counts.get("sub") is None and counts.get("dub") is None:
            return {}
        if not sub_count and not dub_count:
            return {}

        languages = {}
        for item in self.episodes:
            available = []
            if item.episode_number <= sub_count:
                available.append("English Sub")
            if item.episode_number <= dub_count:
                available.append("English Dub")
            if not available:
                available = [item.language]
            languages[item.episode_number] = tuple(available)
        return languages

    def __extract_episodes(self):
        from .episode import ENGLISH_DUB, ENGLISH_SUB, ReanimeEpisode

        planned = self.series.episode_count
        counts = self.series.episode_counts or {}

        def _count(key):
            try:
                return int(counts.get(key) or 0)
            except (TypeError, ValueError):
                return 0

        sub_count = _count("sub")
        dub_count = _count("dub")
        if counts.get("sub") is not None or counts.get("dub") is not None:
            total = max(sub_count, dub_count)
        else:
            total = 0
        total = total or planned

        anime_id = self.series.anime_id
        title = self.series.title or self.series.anime_id or "anime"
        title_slug = title
        episodes = []
        for number in range(1, total + 1):
            language = ENGLISH_SUB
            if dub_count > 0 and (sub_count == 0 or number > sub_count):
                language = ENGLISH_DUB
            episodes.append(
                ReanimeEpisode(
                    url=episode_url_for(anime_id, title_slug, number),
                    series=self.series,
                    season=self,
                    episode_number=number,
                    title_en=f"{title} Episode {number}",
                    language=language,
                )
            )
        return episodes

    def download(self):
        run_each(self.episodes, "download")

    def watch(self):
        run_each(self.episodes, "watch")

    def syncplay(self):
        run_each(self.episodes, "syncplay")
