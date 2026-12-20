"""Offline tests for the Re:Anime (flixcloud) provider."""

import tomllib
from pathlib import Path

from aniworld.config import Audio, Subtitles
from aniworld.models.common import ProviderData
from aniworld.models.reanime import ReanimeEpisode, ReanimeSeries
from aniworld.models.reanime import _api as reanime_api
from aniworld.models.reanime._api import (
    anime_id_from_url,
    episode_from_url,
    episode_url_for,
    parse_subtitles,
    series_url_for,
)
from aniworld.providers import resolve_provider

ROOT = Path(__file__).resolve().parents[1]

ANIME_ID = "even-the-student-council-has-its-holes-6ayeba"
SERIES_URL = f"https://reanime.cz/anime/{ANIME_ID}"
EPISODE_URL = f"https://reanime.cz/watch/{ANIME_ID}?ep=1"

SEARCH_ITEM = {
    "anime_id": ANIME_ID,
    "anilist_id": 191656,
    "mal_id": 61578,
    "title": {
        "english": "Even the Student Council Has Its Holes!",
        "romaji": "Seitokai ni mo Ana wa Aru!",
        "native": "",
    },
    "cover_image": {
        "extra_large": "https://s4.anilist.co/file/anilistcdn/media/anime/cover/large/bx.jpg",
        "large": "https://s4.anilist.co/file/anilistcdn/media/anime/cover/medium/bx.jpg",
    },
    "genres": ["Comedy", "Ecchi", "Slice of Life"],
    "season_year": 2026,
    "episodes": 12,
    "subbed": 5,
    "dubbed": 1,
}

META = {
    "anime_id": ANIME_ID,
    "cover_image": {"extra_large": "https://s4.anilist.co/x/large.jpg"},
    "title": {
        "english": "Even the Student Council Has Its Holes!",
        "romaji": "Seitokai ni mo Ana wa Aru!",
    },
}

RECORD = {
    "anime_id": ANIME_ID,
    "title": {
        "english": "Even the Student Council Has Its Holes!",
        "romaji": "Seitokai ni mo Ana wa Aru!",
    },
    "description": "This is Fujinasu Academy, a private high school.",
    "genres": ["Comedy", "Ecchi"],
    "season_year": 2026,
    "cover_image": {"extra_large": "https://s4.anilist.co/x/large.jpg"},
    "imdb_id": "tt43650242",
    "format": "TV",
    "status": "Releasing",
}

SERVERS = [
    {
        "serverName": "HD-1",
        "dataLink": "https://flixcloud.cc/e/dt6euqqbw6oo?v=1",
        "dataType": "sub",
    },
    {
        "serverName": "HD-1",
        "dataLink": "https://flixcloud.cc/e/dt6euqqbw6oo?v=1",
        "dataType": "dub",
    },
    {
        "serverName": "HD-2",
        "dataLink": "https://flixcloud.cc/e/dt6euqqbw6oo?v=2",
        "dataType": "sub",
    },
]

EMBED_PAGE = """<script>
data = {
  subtitles: [
    {url: "https://vault.example/subs/ep_eng.srt", language: "English (SDH)", format: "srt", default: true},
    {url: "https://vault.example/subs/ep_jpn.srt", language: "Japanese (SDH)", format: "srt", default: false}
  ]
};
</script>
"""


def _patch(monkeypatch):
    monkeypatch.setattr(
        "aniworld.models.reanime.series.fetch_meta", lambda anime_id: META
    )
    monkeypatch.setattr(
        "aniworld.models.reanime.series.search_exact",
        lambda keyword, anime_id: SEARCH_ITEM,
    )
    monkeypatch.setattr(
        "aniworld.models.reanime.series.fetch_anime_record",
        lambda anime_id: RECORD,
    )
    monkeypatch.setattr(
        "aniworld.models.reanime.episode.flix_servers",
        lambda anilist_id, number, mal_id=None: SERVERS,
    )
    monkeypatch.setattr(
        "aniworld.models.reanime.episode.fetch_embed_page",
        lambda url: EMBED_PAGE,
    )


def test_search_cards_carry_discovery_fields(monkeypatch):
    monkeypatch.setattr(
        reanime_api, "search_animes", lambda keyword, limit=5: [SEARCH_ITEM]
    )

    card = reanime_api.query_animes("student council", limit=5)[0]

    assert card["anime_id"] == ANIME_ID
    assert card["anilist_id"] == 191656
    assert card["title_romaji"] == "Seitokai ni mo Ana wa Aru!"
    assert card["year"] == 2026
    assert card["genres"] == ["Comedy", "Ecchi", "Slice of Life"]
    assert card["subbed"] == 5
    assert card["dubbed"] == 1


def test_url_helpers():
    assert anime_id_from_url(SERIES_URL) == ANIME_ID
    assert anime_id_from_url(EPISODE_URL) == ANIME_ID
    assert episode_from_url(EPISODE_URL) == 1
    assert episode_url_for(
        ANIME_ID, "Even the Student Council Has Its Holes!", 3
    ).endswith("?ep=3")


def test_resolver_script_is_available_at_runtime():
    from aniworld.extractors.provider.reanime import _resolver_script

    assert _resolver_script().is_file()


def test_resolver_script_is_in_wheels_and_nuitka_builds():
    include = (
        "src/aniworld/models/reanime/flixcloud_resolve.js="
        "aniworld/models/reanime/flixcloud_resolve.js"
    )
    for entrypoint in ("desktop_app.py", "src/aniworld/__main__.py"):
        assert include in (ROOT / entrypoint).read_text(encoding="utf-8")

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    package_data = project["tool"]["setuptools"]["package-data"]["aniworld"]
    assert "models/reanime/*.js" in package_data


def test_fetch_embed_page_uses_iframe_fetch_metadata(monkeypatch):
    captured = {}

    class Response:
        text = "<html>embed</html>"

        def raise_for_status(self):
            return None

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()

    monkeypatch.setattr(reanime_api.GLOBAL_SESSION, "get", fake_get)

    assert reanime_api.fetch_embed_page("https://flixcloud.cc/e/example") == (
        "<html>embed</html>"
    )
    assert captured["headers"]["Referer"] == "https://reanime.cz/"
    assert captured["headers"]["Sec-Fetch-Dest"] == "iframe"


def test_parse_subtitles():
    entries = parse_subtitles(EMBED_PAGE)
    assert entries == [
        {
            "url": "https://vault.example/subs/ep_eng.srt",
            "language": "English (SDH)",
            "default": True,
        },
        {
            "url": "https://vault.example/subs/ep_jpn.srt",
            "language": "Japanese (SDH)",
            "default": False,
        },
    ]


def test_resolve_provider_distinguishes_series_and_episode():
    series = resolve_provider(SERIES_URL)
    episode = resolve_provider(EPISODE_URL)
    legacy_series = resolve_provider(SERIES_URL.replace(".cz", ".to"))
    assert series is not None and series.name == "ReAnime"
    assert episode is not None and episode.name == "ReAnime"
    assert legacy_series is not None and legacy_series.name == "ReAnime"
    assert series.series_pattern.match(SERIES_URL)
    assert not series.series_pattern.match(EPISODE_URL)
    assert episode.episode_pattern.match(EPISODE_URL)


def test_series_metadata_and_season(monkeypatch):
    _patch(monkeypatch)
    series = ReanimeSeries(SERIES_URL)
    assert series.title == "Even the Student Council Has Its Holes!"
    assert series.release_year == "2026"
    assert series.genres == ["Comedy", "Ecchi", "Slice of Life"]
    assert series.description.startswith("This is Fujinasu Academy")
    assert series.imdb == "tt43650242"
    assert series.episode_count == 12
    season = series.seasons[0]
    assert season.episode_count == 5
    assert list(season.episode_languages.items()) == [
        (1, ("English Sub", "English Dub")),
        (2, ("English Sub",)),
        (3, ("English Sub",)),
        (4, ("English Sub",)),
        (5, ("English Sub",)),
    ]
    assert season.episodes[0].url.endswith("?ep=1")


def test_episode_provider_data_and_subtitles(monkeypatch):
    _patch(monkeypatch)
    episode = ReanimeEpisode(EPISODE_URL)
    assert episode.episode_number == 1
    assert episode.language == "English Sub"
    assert episode.anilist_id if hasattr(episode, "anilist_id") else True
    assert episode.available_providers() == ("ReAnimeHD1", "ReAnimeHD2")
    assert episode.provider_attempt_order()[0] == "ReAnimeHD1"
    assert isinstance(episode.provider_data, ProviderData)
    assert episode.provider_link(provider="ReAnimeHD1") == (
        "https://flixcloud.cc/e/dt6euqqbw6oo?v=1"
    )
    assert episode._normalize_language("English Sub") == (
        Audio.JAPANESE,
        Subtitles.ENGLISH,
    )
    assert episode._normalize_language("English Dub") == (Audio.ENGLISH, Subtitles.NONE)
    assert episode._subtitle_source() == "https://vault.example/subs/ep_eng.srt"
    assert episode._episode_path.name == (
        "Even the Student Council Has Its Holes! S01E001.mkv"
    )


def test_dub_episode_uses_dub_embed(monkeypatch):
    _patch(monkeypatch)
    episode = ReanimeEpisode(EPISODE_URL, selected_language="English Dub")
    assert episode.provider_link() == "https://flixcloud.cc/e/dt6euqqbw6oo?v=1"


def test_series_url_for_and_episode_url_roundtrip():
    series_url = series_url_for(ANIME_ID, "Even the Student Council Has Its Holes!")
    assert series_url == SERIES_URL


def test_series_metadata_falls_back_to_record(monkeypatch):
    monkeypatch.setattr(
        "aniworld.models.reanime.series.fetch_meta",
        lambda anime_id: (_ for _ in ()).throw(RuntimeError("offline")),
    )
    record = {**RECORD, "episodes": 12, "subbed": 5, "dubbed": 1}
    monkeypatch.setattr(
        "aniworld.models.reanime.series.fetch_anime_record", lambda anime_id: record
    )
    monkeypatch.setattr(
        "aniworld.models.reanime.series.search_exact", lambda keyword, anime_id: None
    )

    series = ReanimeSeries(SERIES_URL)

    assert series.title == "Even the Student Council Has Its Holes!"
    assert series.release_year == "2026"
    assert series.genres == ["Comedy", "Ecchi"]
    assert series.poster_url.endswith("/large.jpg")
    assert series.imdb == "tt43650242"
    assert series.episode_count == 12
    assert series.episode_counts == {"raw": 12, "sub": 5, "dub": 1}
    assert series.seasons[0].episode_count == 5


def test_series_reads_nested_record_counts_and_external_ids(monkeypatch):
    record = {
        "title": RECORD["title"],
        "episodeCounts": {"raw": 1180, "sub": 1180, "dub": 1159},
        "externalIds": {"anilist": ["21"], "mal": ["21"], "imdb": ["tt0388629"]},
        "seasonYear": 1999,
        "coverUrl": "https://cdn.example/one-piece.jpg",
    }
    monkeypatch.setattr(
        "aniworld.models.reanime.series.fetch_meta", lambda anime_id: {}
    )
    monkeypatch.setattr(
        "aniworld.models.reanime.series.fetch_anime_record", lambda anime_id: record
    )
    monkeypatch.setattr(
        "aniworld.models.reanime.series.search_exact", lambda keyword, anime_id: None
    )

    series = ReanimeSeries(SERIES_URL)

    assert series.anilist_id == "21"
    assert series.mal_id == "21"
    assert series.imdb == "tt0388629"
    assert series.release_year == "1999"
    assert series.poster_url == "https://cdn.example/one-piece.jpg"
    assert series.episode_count == 1180
    assert series.episode_counts == {"raw": 1180, "sub": 1180, "dub": 1159}


def test_season_uses_largest_available_language_count(monkeypatch):
    _patch(monkeypatch)
    item = {**SEARCH_ITEM, "subbed": 5, "dubbed": 7}
    monkeypatch.setattr(
        "aniworld.models.reanime.series.search_exact", lambda keyword, anime_id: item
    )

    season = ReanimeSeries(SERIES_URL).seasons[0]

    assert season.episode_count == 7
    assert [episode.language for episode in season.episodes] == [
        "English Sub",
        "English Sub",
        "English Sub",
        "English Sub",
        "English Sub",
        "English Dub",
        "English Dub",
    ]
    assert season.episode_languages[1] == ("English Sub", "English Dub")
    assert season.episode_languages[5] == ("English Sub", "English Dub")
    assert season.episode_languages[6] == ("English Dub",)


def test_season_unknown_counts_defer_language_detection(monkeypatch):
    _patch(monkeypatch)
    item = {**SEARCH_ITEM, "subbed": None, "dubbed": None}
    monkeypatch.setattr(
        "aniworld.models.reanime.series.search_exact", lambda keyword, anime_id: item
    )

    season = ReanimeSeries(SERIES_URL).seasons[0]

    assert season.episode_count == 12
    assert season.episode_languages == {}
    assert season.episodes[0].language == "English Sub"


def test_record_normalization_flattens_counts_and_ids():
    record = reanime_api._normalize_record(
        {
            "id": "one-piece-xamk74",
            "episodeCounts": {"raw": 1180, "sub": 1180, "dub": 1159},
            "externalIds": {"anilist": ["21"], "mal": ["21"], "imdb": ["tt0388629"]},
        }
    )

    assert record["anilist_id"] == "21"
    assert record["mal_id"] == "21"
    assert record["imdb_id"] == "tt0388629"
    assert record["episodes"] == 1180
    assert record["subbed"] == 1180
    assert record["dubbed"] == 1159


def test_web_series_episode_rows_for_reanime(monkeypatch, client):
    _patch(monkeypatch)

    seasons = client.get(f"/api/seasons?url={SERIES_URL}").get_json()["seasons"]
    assert seasons == [
        {
            "url": SERIES_URL,
            "season_number": 1,
            "episode_count": 5,
            "are_movies": False,
        }
    ]

    response = client.get(f"/api/episodes?url={SERIES_URL}&series_url={SERIES_URL}")
    assert response.status_code == 200
    rows = response.get_json()["episodes"]
    assert [row["episode_number"] for row in rows] == [1, 2, 3, 4, 5]
    assert rows[0]["available_languages"] == ["English Sub", "English Dub"]
    assert rows[1]["available_languages"] == ["English Sub"]
    assert rows[0]["title_en"].endswith("Episode 1")
