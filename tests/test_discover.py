"""Offline tests for the AniList discovery layer (My Anime -> Discover)."""

import pytest

import aniworld.web.discover as dmod
from aniworld.models.reanime import _api as reanime_api
from aniworld.web import discover


@pytest.fixture(autouse=True)
def offline_reanime(monkeypatch):
    """Every test starts with Re:Anime offline; live tests override one call."""
    monkeypatch.setattr(dmod, "_reanime_cards", lambda kind, search=None: [])
    monkeypatch.setattr(reanime_api, "search_animes", lambda *args, **kwargs: [])
    monkeypatch.setattr(reanime_api, "fetch_anime_record", lambda *args, **kwargs: {})
    monkeypatch.setattr(reanime_api, "fetch_meta", lambda *args, **kwargs: {})


def _page(media, info=None):
    return {
        "data": {
            "Page": {
                "pageInfo": info
                or {"total": 1, "currentPage": 1, "lastPage": 1, "hasNextPage": False},
                "media": media,
            }
        }
    }


MEDIA = {
    "id": 20,
    "title": {"english": "Naruto", "romaji": "NARUTO"},
    "genres": ["Action", "Adventure"],
    "coverImage": {
        "extraLarge": "https://cdn.example/cover.jpg",
        "large": "https://cdn.example/small.jpg",
    },
    "averageScore": 80,
    "seasonYear": 2002,
    "episodes": 220,
    "status": "FINISHED",
    "format": "TV",
}


def test_list_anime_trending_shape(monkeypatch):
    calls = []

    def fake(query, variables):
        calls.append(query)
        return _page([MEDIA])

    monkeypatch.setattr(dmod, "_post", fake)
    result = dmod.list_anime(kind="trending")
    assert result["results"] == [
        {
            "anilist_id": 20,
            "title": "Naruto",
            "title_romaji": "NARUTO",
            "cover": "https://cdn.example/cover.jpg",
            "year": 2002,
            "genres": ["Action", "Adventure"],
            "score": 80,
            "episodes": 220,
            "status": "FINISHED",
            "format": "TV",
        }
    ]
    assert (
        result["page"] == 1 and result["last_page"] == 1 and result["has_next"] is False
    )
    assert "TRENDING_DESC" in calls[0]


def test_list_anime_passes_genre_and_never_adult(monkeypatch):
    def fake(query, variables):
        assert 'genre: "Fantasy"' in query
        assert "isAdult: false" in query
        return _page([MEDIA])

    monkeypatch.setattr(dmod, "_post", fake)
    dmod.list_anime(kind="top", genre="Fantasy", page=2)

    # malformed genre silently dropped rather than exploding
    def fake2(query, variables):
        assert "genre:" not in query
        return _page([MEDIA])

    monkeypatch.setattr(dmod, "_post", fake2)
    dmod.list_anime(genre="NotARealGenre")


def test_list_anime_passes_tag_and_drops_unknown(monkeypatch):
    def fake(query, variables):
        assert 'tag: "Isekai"' in query
        return _page([MEDIA])

    monkeypatch.setattr(dmod, "_post", fake)
    dmod.list_anime(genre="Fantasy", tag="Isekai")

    def fake2(query, variables):
        assert "tag:" not in query
        return _page([MEDIA])

    monkeypatch.setattr(dmod, "_post", fake2)
    dmod.list_anime(tag="NotARealTag")


def test_list_anime_random_uses_random_page(monkeypatch):
    seen_pages = []

    def fake(query, variables):
        seen_pages.append(variables.get("page"))
        return _page(
            [MEDIA],
            info={
                "total": 5000,
                "currentPage": variables.get("page") or 1,
                "lastPage": 250,
                "hasNextPage": True,
            },
        )

    monkeypatch.setattr(dmod, "_post", fake)
    result = dmod.list_anime(kind="random", page=1)
    assert 1 <= result["page"] <= 250
    assert result["page"] in seen_pages


def test_get_anime_maps_details(monkeypatch):
    def fake(query, variables):
        return {
            "data": {
                "Media": {
                    **MEDIA,
                    "description": "<p>Long ago, the Fourth Hokage...</p>",
                    "bannerImage": "https://cdn.example/banner.jpg",
                    "externalLinks": [
                        {
                            "id": 1,
                            "site": "Twitter",
                            "url": "https://x",
                            "type": "SOCIAL",
                        }
                    ],
                }
            }
        }

    monkeypatch.setattr(dmod, "_post", fake)
    item = dmod.get_anime(20)
    assert item["anilist_id"] == 20
    assert item["title"] == "Naruto"
    assert "Long ago" in item["description"]
    assert item["banner"] == "https://cdn.example/banner.jpg"
    assert item["external_links"][0]["site"] == "Twitter"


def test_get_anime_missing_returns_none(monkeypatch):
    monkeypatch.setattr(
        dmod, "_post", lambda query, variables: {"data": {"Media": None}}
    )
    assert dmod.get_anime(999999) is None


def test_current_season_windows():
    from datetime import date

    assert discover.current_season(date(2026, 1, 15)) == ("WINTER", 2026)
    assert discover.current_season(date(2026, 4, 1)) == ("SPRING", 2026)
    assert discover.current_season(date(2026, 7, 1)) == ("SUMMER", 2026)
    assert discover.current_season(date(2026, 12, 20)) == ("WINTER", 2027)


def test_discover_genres_leave_adult_out():
    assert "Hentai" not in discover.DISCOVER_GENRES
    assert discover.DISCOVER_KINDS == (
        "trending",
        "latest",
        "season",
        "top",
        "random",
    )


def test_discover_tags_are_popular_anilist_tags():
    assert "Isekai" in discover.DISCOVER_TAGS
    assert "Reincarnation" in discover.DISCOVER_TAGS
    assert "Cute Girls Doing Cute Things" in discover.DISCOVER_TAGS
    assert "Boys' Love" in discover.DISCOVER_TAGS
    assert "Hentai" not in discover.DISCOVER_TAGS
    assert discover.DISCOVER_TAGS


REANIME_CARD = {
    "anilist_id": 20,
    "anime_id": "naruto-abc",
    "title": "Naruto",
    "title_romaji": "NARUTO",
    "poster_url": "https://cdn.example/reanime-cover.jpg",
    "year": 2002,
    "genres": ["Action", "Adventure"],
    "episodes": 220,
    "subbed": 5,
    "dubbed": 1,
    "format": "TV",
    "status": "Releasing",
    "url": "https://reanime.cz/anime/naruto-abc",
}

OTHER_MEDIA = {
    **MEDIA,
    "id": 21,
    "title": {"english": "Bleach", "romaji": "BLEACH"},
}


def test_trending_prefers_reanime_and_fills_from_anilist(monkeypatch):
    unique = {**REANIME_CARD, "anilist_id": 22, "anime_id": "bleach-abc"}
    monkeypatch.setattr(
        dmod, "_reanime_cards", lambda kind, search=None: [REANIME_CARD, unique]
    )
    monkeypatch.setattr(
        dmod, "_post", lambda query, variables: _page([MEDIA, OTHER_MEDIA])
    )

    result = dmod.list_anime(kind="trending", per_page=3)

    assert [item["anilist_id"] for item in result["results"]] == [20, 22, 21]
    first = result["results"][0]
    assert first["source"] == "reanime"
    assert first["available"] is True
    assert first["reanime_id"] == "naruto-abc"
    assert first["reanime_url"] == "https://reanime.cz/anime/naruto-abc"


def test_search_uses_reanime_first(monkeypatch):
    searched = []

    def cards(kind, search=None):
        searched.append(search)
        return [REANIME_CARD]

    monkeypatch.setattr(dmod, "_reanime_cards", cards)
    monkeypatch.setattr(dmod, "_post", lambda query, variables: _page([MEDIA]))

    result = dmod.list_anime(kind="top", search="naruto")

    assert searched == ["naruto"]
    assert result["results"][0]["source"] == "reanime"


def test_reanime_genre_filter_and_tag_skip(monkeypatch):
    monkeypatch.setattr(
        dmod, "_reanime_cards", lambda kind, search=None: [REANIME_CARD]
    )
    monkeypatch.setattr(dmod, "_post", lambda query, variables: _page([MEDIA]))

    filtered = dmod.list_anime(kind="trending", genre="Comedy")
    assert all(item.get("source") != "reanime" for item in filtered["results"])

    def fail(*args, **kwargs):
        raise AssertionError("tags must not query Re:Anime")

    monkeypatch.setattr(dmod, "_reanime_cards", fail)
    tagged = dmod.list_anime(kind="trending", tag="Isekai")
    assert tagged["results"][0]["anilist_id"] == 20


def test_reanime_failure_falls_back_to_anilist(monkeypatch):
    def fail(kind, search=None):
        raise RuntimeError("offline")

    monkeypatch.setattr(dmod, "_reanime_cards", fail)
    monkeypatch.setattr(dmod, "_post", lambda query, variables: _page([MEDIA]))

    result = dmod.list_anime(kind="trending")

    assert result["results"][0]["anilist_id"] == 20
    assert "source" not in result["results"][0]


def test_reanime_keeps_the_page_when_anilist_fails(monkeypatch):
    monkeypatch.setattr(
        dmod, "_reanime_cards", lambda kind, search=None: [REANIME_CARD]
    )

    def fail(query, variables):
        raise RuntimeError("offline")

    monkeypatch.setattr(dmod, "_post", fail)
    result = dmod.list_anime(kind="trending")

    assert result["results"][0]["source"] == "reanime"
    assert result["has_next"] is False


def test_latest_kind_uses_reanime_latest(monkeypatch):
    kinds = []

    def cards(kind, search=None):
        kinds.append(kind)
        return [REANIME_CARD]

    monkeypatch.setattr(dmod, "_reanime_cards", cards)
    seen = []

    def fake_post(query, variables):
        seen.append(query)
        return _page([MEDIA])

    monkeypatch.setattr(dmod, "_post", fake_post)
    dmod.list_anime(kind="latest")

    assert kinds == ["latest"]
    assert "status: RELEASING" in seen[0]


def test_get_anime_adds_reanime_availability(monkeypatch):
    monkeypatch.setattr(
        dmod, "_post", lambda query, variables: {"data": {"Media": MEDIA}}
    )
    monkeypatch.setattr(
        reanime_api,
        "fetch_anime_record",
        lambda anime_id: {
            "anime_id": anime_id,
            "title": {"english": "Naruto", "romaji": "NARUTO"},
            "description": "A ninja story.",
            "genres": ["Action"],
            "season_year": 2002,
            "cover_image": {"extra_large": "https://cdn.example/reanime.jpg"},
            "subbed": 5,
            "dubbed": 1,
        },
    )

    item = dmod.get_anime(20, reanime_id="naruto-abc")

    assert item["available"] is True
    assert item["reanime"]["anime_id"] == "naruto-abc"
    assert item["reanime"]["url"] == "https://reanime.cz/anime/naruto-abc"


def test_get_anime_finds_reanime_by_title(monkeypatch):
    monkeypatch.setattr(
        dmod, "_post", lambda query, variables: {"data": {"Media": MEDIA}}
    )
    monkeypatch.setattr(
        reanime_api, "search_animes", lambda title, limit=5: [REANIME_CARD]
    )

    item = dmod.get_anime(20)

    assert item["reanime"]["anime_id"] == "naruto-abc"


def test_get_anime_falls_back_to_reanime_when_anilist_fails(monkeypatch):
    def fail(query, variables):
        raise RuntimeError("offline")

    monkeypatch.setattr(dmod, "_post", fail)
    monkeypatch.setattr(
        reanime_api,
        "fetch_anime_record",
        lambda anime_id: {
            "anime_id": anime_id,
            "title": {"english": "Naruto"},
            "description": "A ninja story.",
            "season_year": 2002,
            "genres": ["Action"],
            "cover_image": {"large": "https://cdn.example/reanime.jpg"},
        },
    )

    item = dmod.get_anime(20, reanime_id="naruto-abc")

    assert item["title"] == "Naruto"
    assert item["description"] == "A ninja story."
    assert item["available"] is True


def test_get_anime_uses_meta_when_record_fails(monkeypatch):
    monkeypatch.setattr(
        dmod, "_post", lambda query, variables: {"data": {"Media": MEDIA}}
    )
    monkeypatch.setattr(
        reanime_api,
        "fetch_anime_record",
        lambda anime_id: (_ for _ in ()).throw(RuntimeError("offline")),
    )
    monkeypatch.setattr(
        reanime_api,
        "fetch_meta",
        lambda anime_id: {
            "anime_id": anime_id,
            "title": {"english": "Naruto"},
            "description": "A ninja story.",
            "season_year": 2002,
            "genres": ["Action"],
        },
    )

    item = dmod.get_anime(20, reanime_id="naruto-abc")

    assert item["available"] is True
    assert item["reanime"]["description"] == "A ninja story."


def test_get_anime_ignores_reanime_failure(monkeypatch):
    monkeypatch.setattr(
        dmod, "_post", lambda query, variables: {"data": {"Media": MEDIA}}
    )
    monkeypatch.setattr(
        reanime_api,
        "fetch_anime_record",
        lambda anime_id: (_ for _ in ()).throw(RuntimeError("offline")),
    )

    item = dmod.get_anime(20, reanime_id="naruto-abc")

    assert item["title"] == "Naruto"
    assert "reanime" not in item


def test_disabled_reanime_is_not_merged_into_discovery(monkeypatch):
    monkeypatch.setenv("ANIWORLD_ENABLE_REANIME", "0")
    calls = []
    monkeypatch.setattr(
        dmod,
        "_reanime_cards",
        lambda kind, search=None: calls.append(1) or [REANIME_CARD],
    )
    monkeypatch.setattr(dmod, "_post", lambda query, variables: _page([MEDIA]))

    result = dmod.list_anime(kind="trending")

    assert calls == []
    assert [item["anilist_id"] for item in result["results"]] == [20]
    assert "reanime_id" not in result["results"][0]


def test_disabled_reanime_details_are_skipped(monkeypatch):
    monkeypatch.setenv("ANIWORLD_ENABLE_REANIME", "0")
    calls = []
    monkeypatch.setattr(
        dmod, "_post", lambda query, variables: {"data": {"Media": MEDIA}}
    )
    monkeypatch.setattr(
        reanime_api,
        "fetch_anime_record",
        lambda anime_id: calls.append(1) or {},
    )
    monkeypatch.setattr(
        reanime_api,
        "search_animes",
        lambda title, limit=5: calls.append(1) or [],
    )

    item = dmod.get_anime(20, reanime_id="naruto-abc")

    assert calls == []
    assert "reanime" not in item
