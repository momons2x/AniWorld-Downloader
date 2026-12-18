"""Library, genre and page endpoints."""

import curl_cffi.requests
import niquests
import pytest

from aniworld.web import db, library
from aniworld.web.views import api_discover, api_media


@pytest.fixture(autouse=True)
def empty_browse_cache():
    """The browse cache lives for the process, clear it between tests."""
    api_media._browse_cache.clear()
    yield
    api_media._browse_cache.clear()


@pytest.mark.parametrize("site", ["reanime", "nineanime", "miruro"])
def test_search_errors_are_reported_without_exposing_exception_details(
    client, monkeypatch, caplog, site
):
    from aniworld.web import sitesearch

    def fail(keyword):
        raise RuntimeError("private-session-value")

    monkeypatch.setitem(sitesearch.SITE_SEARCH, site, fail)
    response = client.post("/api/search", json={"site": site, "keyword": "test"})
    assert response.status_code == 502
    assert "error" in response.get_json()
    assert "results" not in response.get_json()
    assert "private-session-value" not in response.get_data(as_text=True)
    assert "private-session-value" not in caplog.text


def test_search_distinguishes_no_matches_from_upstream_failure(client, monkeypatch):
    monkeypatch.setitem(api_media.sitesearch.SITE_SEARCH, "nineanime", lambda keyword: [])
    response = client.post("/api/search", json={"site": "nineanime", "keyword": "test"})
    assert response.status_code == 200
    assert response.get_json() == {"results": []}


def test_aggregate_search_can_still_skip_a_failed_source(monkeypatch):
    from aniworld.web import sitesearch

    def fail(keyword):
        raise RuntimeError("upstream down")

    monkeypatch.setattr(sitesearch, "MOVIE_SITES", ("miruro", "reanime"))
    monkeypatch.setitem(sitesearch.SITE_SEARCH, "miruro", fail)
    monkeypatch.setitem(
        sitesearch.SITE_SEARCH,
        "reanime",
        lambda keyword: [
            {"title": "Example", "url": "https://re-anime.to/anime/example"}
        ],
    )
    assert sitesearch.aggregate("test", "movie")[0]["site"] == "reanime"


# ---------------------------------------------------------------------------
# Library
# ---------------------------------------------------------------------------
def test_locations_are_listed(client, downloads):
    body = client.get("/api/library/locations").get_json()
    assert body["locations"][0]["path"] == str(downloads)


def test_titles_are_listed(client, episode_file):
    episode_file("Naruto", 1, 1)
    titles = client.get("/api/library/titles").get_json()["titles"]
    assert [t["folder"] for t in titles] == ["Naruto"]


def test_titles_of_a_custom_path(client, episode_file, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    path_id = db.add_custom_path("Other", str(other))
    episode_file("Naruto", 1, 1, base=other)
    body = client.get(f"/api/library/titles?path_id={path_id}").get_json()
    assert [t["folder"] for t in body["titles"]] == ["Naruto"]


def test_a_bad_path_id_is_a_400(client):
    assert client.get("/api/library/titles?path_id=4242").status_code == 400


def test_a_non_numeric_path_id_is_treated_as_the_default(client, episode_file):
    episode_file("Naruto", 1, 1)
    assert client.get("/api/library/titles?path_id=abc").status_code == 200


def test_one_title_is_read(client, episode_file):
    episode_file("Naruto", 1, 1)
    body = client.get("/api/library/title?folder=Naruto").get_json()
    assert body["total_episodes"] == 1
    assert body["seasons"]["1"][0]["episode"] == 1


def test_reading_needs_a_folder(client):
    assert client.get("/api/library/title").status_code == 400


def test_reading_a_missing_title_is_a_400(client):
    assert client.get("/api/library/title?folder=Nope").status_code == 400


@pytest.mark.parametrize("folder", ["../../etc", "..", "a/b"])
def test_reading_refuses_traversal(client, folder):
    assert client.get(f"/api/library/title?folder={folder}").status_code == 400


def test_a_title_can_be_deleted(client, episode_file, downloads):
    episode_file("Naruto", 1, 1)
    body = client.post("/api/library/delete", json={"folder": "Naruto"}).get_json()
    assert body == {"ok": True, "deleted": 1}
    assert not (downloads / "Naruto").exists()


def test_an_episode_can_be_deleted(client, episode_file):
    episode_file("Naruto", 1, 1)
    episode_file("Naruto", 1, 2)
    response = client.post(
        "/api/library/delete", json={"folder": "Naruto", "season": 1, "episode": 1}
    )
    assert response.get_json()["deleted"] == 1
    assert (
        client.get("/api/library/title?folder=Naruto").get_json()["total_episodes"] == 1
    )


def test_deleting_needs_a_folder(client):
    assert client.post("/api/library/delete", json={}).status_code == 400


def test_deleting_something_missing_is_a_400(client):
    assert (
        client.post("/api/library/delete", json={"folder": "Nope"}).status_code == 400
    )


def test_every_library_endpoint_closes_when_the_library_is_off(client, monkeypatch):
    monkeypatch.setenv("ANIWORLD_ENABLE_LIBRARY", "0")
    assert client.get("/api/library/locations").status_code == 404
    assert client.get("/api/library/titles").status_code == 404
    assert client.get("/api/library/title?folder=x").status_code == 404
    assert client.post("/api/library/delete", json={"folder": "x"}).status_code == 404


# ---------------------------------------------------------------------------
# Genres
# ---------------------------------------------------------------------------
@pytest.fixture
def genres(monkeypatch):
    from aniworld.web import sitesearch

    listing = [
        {"name": "Action", "slug": "action"},
        {"name": "Mecha", "slug": "mecha"},
    ]
    monkeypatch.setattr(sitesearch, "genres", lambda site: listing)

    pages = {}

    def fetch(slug, page=1):
        return pages.get((slug, page))

    monkeypatch.setattr(api_media, "fetch_genre_animes", fetch)
    return pages


def test_the_genre_list_is_served(client, genres):
    body = client.get("/api/genres").get_json()
    assert [genre["slug"] for genre in body["genres"]] == ["action", "mecha"]


def test_a_genre_page_is_served_with_proxied_posters(client, genres):
    genres[("mecha", 1)] = {
        "results": [
            {
                "title": "BULLBUSTER",
                "url": "https://aniworld.to/anime/stream/bullbuster",
                "genre": "Mecha",
                "poster_url": "https://aniworld.to/p.jpg",
            }
        ],
        "has_more": True,
    }
    body = client.get("/api/genre?slug=mecha").get_json()
    assert body["page"] == 1
    assert body["has_more"] is True
    assert body["results"][0]["title"] == "BULLBUSTER"
    assert body["results"][0]["poster_url"].startswith("/api/proxy-image?url=")


def test_a_later_page_is_requested(client, genres):
    genres[("mecha", 2)] = {"results": [], "has_more": False}
    assert client.get("/api/genre?slug=mecha&page=2").get_json()["page"] == 2


@pytest.mark.parametrize("slug", ["", "../../etc/passwd", "action/../mecha"])
def test_invalid_genre_path_is_rejected(client, genres, slug):
    assert client.get(f"/api/genre?slug={slug}").status_code == 400


def test_genre_missing_from_discovery_can_be_requested(client, genres):
    genres[("new-genre", 1)] = {"results": [], "has_more": False}
    assert client.get("/api/genre?slug=new-genre").status_code == 200


def test_site_404_is_reported(client, monkeypatch):
    import niquests

    def fetch(slug, page=1):
        response = niquests.Response()
        response.status_code = 404
        response.raise_for_status()

    monkeypatch.setattr(api_media, "fetch_genre_animes", fetch)
    response = client.get("/api/genre?slug=missing")
    assert response.status_code == 404
    assert response.get_json()["error"] == "Genre not available: missing"


def test_a_non_numeric_page_is_a_400(client, genres):
    assert client.get("/api/genre?slug=mecha&page=abc").status_code == 400


@pytest.mark.parametrize("page", ["0", "-5"])
def test_a_page_below_one_is_clamped(client, genres, page):
    genres[("mecha", 1)] = {"results": [], "has_more": False}
    assert client.get(f"/api/genre?slug=mecha&page={page}").get_json()["page"] == 1


def test_a_failed_genre_fetch_is_a_500(client, genres):
    assert client.get("/api/genre?slug=mecha").status_code == 500


def test_genre_pages_are_cached(client, genres, monkeypatch):
    calls = []

    def fetch(slug, page=1):
        calls.append((slug, page))
        return {"results": [], "has_more": False}

    monkeypatch.setattr(api_media, "fetch_genre_animes", fetch)
    client.get("/api/genre?slug=mecha")
    client.get("/api/genre?slug=mecha")
    assert calls == [("mecha", 1)], "the second call comes from the cache"


def test_different_pages_are_cached_separately(client, genres, monkeypatch):
    calls = []

    def fetch(slug, page=1):
        calls.append((slug, page))
        return {"results": [], "has_more": False}

    monkeypatch.setattr(api_media, "fetch_genre_animes", fetch)
    client.get("/api/genre?slug=mecha&page=1")
    client.get("/api/genre?slug=mecha&page=2")
    assert calls == [("mecha", 1), ("mecha", 2)]


def test_an_unknown_site_offers_no_genres(client):
    assert client.get("/api/genres?site=unknown").get_json() == {"genres": []}
    assert client.get("/api/genre?site=unknown&slug=action").status_code == 400


@pytest.mark.parametrize("library", [niquests, curl_cffi.requests])
@pytest.mark.parametrize("status", [404, 422, 503])
def test_genre_http_errors_return_json(client, monkeypatch, library, status):
    def fetch(slug, page):
        response = library.Response()
        response.status_code = status
        raise library.exceptions.HTTPError("upstream error", response=response)

    monkeypatch.setattr(api_media, "fetch_genre_animes", fetch)
    response = client.get("/api/genre?site=nineanime&slug=Action")
    assert response.status_code == (404 if status == 404 else 502)
    assert response.get_json() == {
        "error": "Genre not available: Action"
        if status == 404
        else "Failed to fetch genre Action"
    }
    assert "genre:nineanime:Action:1" not in api_media._browse_cache


@pytest.mark.parametrize("library", [niquests, curl_cffi.requests])
def test_genre_timeouts_return_json(client, monkeypatch, library):
    def fetch(slug, page):
        raise library.exceptions.Timeout("upstream timed out")

    monkeypatch.setattr(api_media, "fetch_genre_animes", fetch)
    response = client.get("/api/genre?site=nineanime&slug=Action")
    assert response.status_code == 502
    assert response.get_json() == {"error": "Failed to fetch genre Action"}
    assert "genre:nineanime:Action:1" not in api_media._browse_cache


def test_the_genre_list_is_cached_per_site(client, monkeypatch):
    from aniworld.web import sitesearch

    calls = []

    def listing(site):
        calls.append(site)
        return [{"name": "Horror", "slug": "horror"}]

    monkeypatch.setattr(sitesearch, "GENRE_SITES", ("miruro", "reanime"))
    monkeypatch.setattr(sitesearch, "genres", listing)
    client.get("/api/genres?site=miruro")
    client.get("/api/genres?site=miruro")
    client.get("/api/genres?site=reanime")
    assert calls == ["miruro", "reanime"], "only the second miruro call is cached"


@pytest.fixture
def genre_listing(monkeypatch):
    """The genre endpoint reaches the site through one paginated fetcher."""
    calls = []

    def fetch(slug, page=1):
        calls.append((slug, page))
        return {
            "results": [
                {
                    "title": f"Movie {n}",
                    "url": f"https://x/{n}",
                    "poster_url": f"https://x/{n}.jpg",
                }
                for n in range(page * 30 - 30, page * 30)
            ],
            "has_more": page < 3,
        }

    monkeypatch.setattr(api_media, "fetch_genre_animes", fetch)
    return calls


def test_every_page_is_its_own_fetch(client, genre_listing):
    body = client.get("/api/genre?site=nineanime&slug=Horror&page=2").get_json()
    assert genre_listing == [("Horror", 2)]
    assert [item["title"] for item in body["results"]] == [
        f"Movie {n}" for n in range(30, 60)
    ]
    assert body["has_more"] is True


def test_the_end_of_a_listing_reports_no_more(client, monkeypatch):
    monkeypatch.setattr(
        api_media,
        "fetch_genre_animes",
        lambda slug, page=1: {
            "results": [
                {
                    "title": "Nosferatu",
                    "url": "https://x/1",
                    "poster_url": "https://x/p.jpg",
                }
            ],
            "has_more": False,
        },
    )
    body = client.get("/api/genre?site=nineanime&slug=horror").get_json()
    assert body["has_more"] is False
    assert body["results"][0]["poster_url"].startswith("/api/proxy-image?url=")


def test_a_title_the_normaliser_drops_does_not_end_the_listing(client, monkeypatch):
    """An empty page is the site's answer, not a reason to stop paging."""
    monkeypatch.setattr(
        api_media,
        "fetch_genre_animes",
        lambda slug, page=1: {"results": [], "has_more": True},
    )
    body = client.get("/api/genre?site=nineanime&slug=horror").get_json()
    assert body["results"] == []
    assert body["has_more"] is True


def test_a_genre_a_site_does_not_have_is_a_404(client, monkeypatch):
    def results(slug, page=1):
        raise ValueError(f"Genre not available: {slug}")

    monkeypatch.setattr(api_media, "fetch_genre_animes", results)
    response = client.get("/api/genre?site=nineanime&slug=missing")
    assert response.status_code == 404
    assert response.get_json()["error"] == "Genre not available: missing"


# ---------------------------------------------------------------------------
# Browse rows
# ---------------------------------------------------------------------------
def test_a_browse_row_is_served_from_the_cache(client):
    """The row views hold their fetch function directly, so the cache is
    seeded here rather than stubbing the fetch."""
    import time

    api_media._browse_cache["nineanime_latest"] = (
        time.time(),
        [{"title": "Naruto", "url": "https://x", "poster_url": "https://x/p.jpg"}],
    )
    body = client.get("/api/nineanime-latest").get_json()
    assert body["results"][0]["title"] == "Naruto"
    assert body["results"][0]["poster_url"].startswith("/api/proxy-image?url=")


def test_a_browse_row_that_fails_is_a_500(client, monkeypatch):
    monkeypatch.setattr(api_media, "_cached", lambda key, fetch, **kwargs: None)
    assert client.get("/api/nineanime-latest").status_code == 500


def test_a_failed_fetch_is_not_cached(monkeypatch):
    """A blip must not blank the row for the next hour."""
    calls = []

    def flaky():
        calls.append(1)
        raise RuntimeError("upstream down")

    assert api_media._cached("row", flaky) is None
    assert api_media._cached("row", flaky) is None
    assert len(calls) == 2, "it is tried again rather than served from a cached failure"


def test_a_good_fetch_is_cached(monkeypatch):
    calls = []

    def once():
        calls.append(1)
        return [{"title": "Naruto"}]

    assert api_media._cached("row", once) == [{"title": "Naruto"}]
    assert api_media._cached("row", once) == [{"title": "Naruto"}]
    assert len(calls) == 1


def test_a_stale_cache_entry_is_refetched(monkeypatch):
    import time

    calls = []

    def fetch():
        calls.append(1)
        return ["fresh"]

    api_media._browse_cache["row"] = (time.time() - api_media.BROWSE_TTL - 1, ["stale"])
    assert api_media._cached("row", fetch) == ["fresh"]
    assert len(calls) == 1


# ---------------------------------------------------------------------------
# Random
# ---------------------------------------------------------------------------
def test_every_site_tab_can_be_drawn_from():
    from aniworld.web.media import SITE_KEYS

    assert set(api_media._RANDOM_FETCHERS) == set(SITE_KEYS)


def test_a_random_pick_comes_from_the_asked_for_site(client, monkeypatch):
    monkeypatch.setattr(
        api_media,
        "_RANDOM_FETCHERS",
        {"nineanime": lambda: [{"url": "https://9anime.org.lv/anime/a"}]},
    )
    assert client.get("/api/random?site=nineanime").get_json() == {
        "url": "https://9anime.org.lv/anime/a"
    }


def test_random_needs_a_site_that_has_a_listing(client):
    for query in ("", "site=", "site=htv", "site=local"):
        assert client.get(f"/api/random?{query}").status_code == 400, query


def test_a_random_listing_that_fails_is_a_502(client, monkeypatch):
    def boom():
        raise RuntimeError("upstream down")

    monkeypatch.setattr(api_media, "_RANDOM_FETCHERS", {"miruro": boom})
    response = client.get("/api/random?site=miruro")
    assert response.status_code == 502
    assert response.get_json() == {
        "error": "Failed to fetch a random title from miruro"
    }
    assert "random:miruro" not in api_media._browse_cache


def test_an_empty_random_listing_is_a_500(client, monkeypatch):
    monkeypatch.setattr(api_media, "_RANDOM_FETCHERS", {"reanime": list})
    response = client.get("/api/random?site=reanime")
    assert response.status_code == 500
    assert response.get_json() == {"error": "No titles to pick from on reanime"}


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def test_the_home_page_renders(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"AniWorld" in response.data


def test_the_settings_page_renders(client):
    assert client.get("/settings").status_code == 200


def test_the_library_page_renders(client):
    assert client.get("/library").status_code == 200


def test_the_watch_page_uses_the_custom_player(client):
    body = client.get("/library/watch?folder=Example").data
    assert b'id="watchPlayer"' in body
    assert b'id="wpControls"' in body
    assert b'id="wpSeekInput"' in body
    assert b'id="wpFull"' in body
    assert b'id="wpCc"' in body
    assert b'id="wpSubsColor"' in body
    assert b'id="wpSubsPos"' in body
    assert b'id="wpSubsDelayValue"' in body
    assert b'id="wpSkip"' in body
    assert b'id="wpSkipPrefList"' in body
    assert b'watch-video" controls' not in body


def test_adult_sites_are_never_rendered(client):
    body = client.get("/").data
    assert b'data-site="htv"' not in body
    assert b'data-site="hentaihaven"' not in body


def test_the_discover_filters_are_on_the_home_page(client):
    body = client.get("/").data
    assert b'id="discoverGenreList"' in body
    assert b'id="discoverTagList"' in body
    assert b'id="genreList"' not in body


def test_discover_stays_available_when_the_library_is_off(client, monkeypatch):
    monkeypatch.setenv("ANIWORLD_ENABLE_LIBRARY", "0")
    monkeypatch.setattr(
        api_discover.discover,
        "list_anime",
        lambda **kwargs: {
            "results": [],
            "page": 1,
            "last_page": 1,
            "has_next": False,
        },
    )
    monkeypatch.setattr(
        api_discover.discover,
        "get_anime",
        lambda *args, **kwargs: {"anilist_id": 20, "title": "Naruto"},
    )
    assert client.get("/library").status_code == 404
    assert client.get("/api/discover?kind=trending").status_code == 200
    assert client.get("/api/discover/anime/20").status_code == 200


def test_the_favicon_is_served(client):
    assert client.get("/favicon.ico").status_code == 200


def test_an_unknown_page_is_a_404(client):
    assert client.get("/nope").status_code == 404


# ---------------------------------------------------------------------------
# Playback + AniList metadata endpoints
# ---------------------------------------------------------------------------
def test_meta_endpoint_returns_anilist_metadata(client, episode_file, monkeypatch):
    episode_file("Naruto", 1, 1)

    def fake_get(folder, refresh=False):
        return {
            "anilist_id": 20,
            "mal_id": 20,
            "title_en": "Naruto",
            "genres": ["Action"],
            "score": 78,
            "year": 2002,
            "format": "TV",
            "status": "FINISHED",
            "cover": "https://cdn.example/cover.jpg",
            "banner": "https://cdn.example/banner.jpg",
        }

    monkeypatch.setattr("aniworld.web.views.api_library.anilist.get_meta", fake_get)
    response = client.get("/api/library/meta?folder=Naruto")
    assert response.status_code == 200
    data = response.get_json()
    assert data["title_en"] == "Naruto"
    assert data["mal_id"] == 20
    assert data["score"] == 78


def test_meta_endpoint_404_without_a_match(client, episode_file, monkeypatch):
    episode_file("Naruto", 1, 1)
    monkeypatch.setattr(
        "aniworld.web.views.api_library.anilist.get_meta", lambda folder, refresh=False: None
    )
    assert client.get("/api/library/meta?folder=Naruto").status_code == 404


def test_library_meta_keeps_the_mal_id(fresh_db):
    db.set_library_meta("Naruto", {"anilist_id": 20, "mal_id": 20})
    assert db.get_library_meta("Naruto")["mal_id"] == 20


def test_skip_endpoint_returns_normalised_results(client, episode_file, monkeypatch):
    episode_file("Naruto", 1, 3)
    db.set_library_meta("Naruto", {"anilist_id": 20, "mal_id": 20})
    calls = {}

    def fake_skip(mal_id, episode_number, episode_length):
        calls.update(
            mal_id=mal_id,
            episode_number=episode_number,
            episode_length=episode_length,
        )
        return {
            "found": True,
            "results": [{"type": "op", "start": 12.5, "end": 102.75}],
        }

    monkeypatch.setattr(
        "aniworld.web.views.api_library.aniskip.get_web_skip_times", fake_skip
    )
    response = client.get(
        "/api/library/skip-times?folder=Naruto&season=1&episode=3&length=1420.5"
    )
    assert response.status_code == 200
    assert response.get_json() == {
        "found": True,
        "results": [{"type": "op", "start": 12.5, "end": 102.75}],
    }
    assert calls == {"mal_id": 20, "episode_number": 3, "episode_length": 1420}


def test_skip_endpoint_refreshes_old_metadata_without_a_mal_id(
    client, episode_file, monkeypatch
):
    episode_file("Naruto", 1, 1)
    calls = []

    def fake_meta(folder, refresh=False):
        calls.append(refresh)
        return {"anilist_id": 20, "mal_id": 20 if refresh else None}

    monkeypatch.setattr(
        "aniworld.web.views.api_library.anilist.get_meta", fake_meta
    )
    monkeypatch.setattr(
        "aniworld.web.views.api_library.aniskip.get_web_skip_times",
        lambda *args: {"found": False, "results": []},
    )
    response = client.get(
        "/api/library/skip-times?folder=Naruto&season=1&episode=1&length=1420"
    )
    assert response.status_code == 200
    assert calls == [False, True]


def test_skip_endpoint_is_quiet_without_metadata(client, episode_file, monkeypatch):
    episode_file("Naruto", 1, 1)
    monkeypatch.setattr(
        "aniworld.web.views.api_library.anilist.get_meta",
        lambda folder, refresh=False: None,
    )
    monkeypatch.setattr(
        "aniworld.web.views.api_library.aniskip.get_web_skip_times",
        lambda *args: pytest.fail("AniSkip should not be called"),
    )
    response = client.get(
        "/api/library/skip-times?folder=Naruto&season=1&episode=1&length=1420"
    )
    assert response.status_code == 200
    assert response.get_json() == {"found": False, "results": []}


def test_skip_endpoint_needs_an_episode_length(client, monkeypatch):
    monkeypatch.setattr(
        "aniworld.web.views.api_library.aniskip.get_web_skip_times",
        lambda *args: pytest.fail("AniSkip should not be called"),
    )
    response = client.get(
        "/api/library/skip-times?folder=Naruto&season=1&episode=1&length=0"
    )
    assert response.status_code == 200
    assert response.get_json() == {"found": False, "results": []}


def test_skip_endpoint_skips_movies_without_a_lookup(client, monkeypatch):
    monkeypatch.setattr(
        "aniworld.web.views.api_library.aniskip.get_web_skip_times",
        lambda *args: pytest.fail("AniSkip should not be called"),
    )
    response = client.get(
        "/api/library/skip-times?folder=Naruto&season=movie&episode=1"
    )
    assert response.status_code == 200
    assert response.get_json() == {"found": False, "results": []}


def test_play_endpoint_mints_token_and_streams(client, episode_file, monkeypatch):
    episode_file("Naruto", 1, 1)
    from aniworld.web import playback

    def fake_start_async(
        folder,
        season,
        episode,
        custom_path_id=None,
        lang_folder=None,
        file_name=None,
    ):
        src, _ = __import__("aniworld.web.library", fromlist=["find_video"]).find_video(
            folder, season, episode
        )
        return {"status": "ready", "token": playback.register(src, source_path=src)}

    monkeypatch.setattr(playback, "start_async", fake_start_async)
    response = client.post(
        "/api/library/play",
        json={"folder": "Naruto", "season": 1, "episode": 1},
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "ready"
    assert data["token"]
    assert "Naruto S01E001.mkv" in data["label"]

    stream = client.get(f"/api/library/stream?token={data['token']}")
    assert stream.status_code in (200, 206)
    assert stream.headers.get("Accept-Ranges") == "bytes"


def test_play_endpoint_passes_audio_and_force_transcode(client, episode_file, monkeypatch):
    src = episode_file("Naruto", 1, 1)
    from aniworld.web import playback

    captured = {}

    def fake_start_async(
        folder,
        season,
        episode,
        custom_path_id=None,
        lang_folder=None,
        audio_ordinal=None,
        force_transcode=False,
        file_name=None,
    ):
        captured.update(
            audio_ordinal=audio_ordinal, force_transcode=force_transcode
        )
        token = playback.register(
            src,
            source_path=src,
            audio_tracks=[
                {"ordinal": 0, "language": "ja", "label": "Japanese", "codec": "aac", "channels": 2, "default": False}
            ],
            subtitle_tracks=[
                {"index": 2, "language": "en", "label": "English", "codec": "ass", "default": True, "forced": False}
            ],
            selected_audio=1,
            mode="remux",
        )
        return {"status": "ready", "token": token}

    monkeypatch.setattr(playback, "start_async", fake_start_async)
    response = client.post(
        "/api/library/play",
        json={
            "folder": "Naruto",
            "season": 1,
            "episode": 1,
            "audio": 1,
            "force_transcode": True,
        },
    )
    assert response.status_code == 200
    data = response.get_json()
    assert captured == {"audio_ordinal": 1, "force_transcode": True}
    assert data["selected_audio"] == 1
    assert data["mode"] == "remux"
    assert data["audio_tracks"][0]["ordinal"] == 0
    assert data["subtitle_tracks"][0]["url"].startswith(
        "/api/library/subtitles?token="
    )
    assert data["subtitle_tracks"][0]["ass_url"].endswith("&format=ass")


def test_play_endpoint_rejects_invalid_audio(client, episode_file):
    episode_file("Naruto", 1, 1)
    response = client.post(
        "/api/library/play",
        json={"folder": "Naruto", "season": 1, "episode": 1, "audio": "nope"},
    )
    assert response.status_code == 400


def test_subtitle_endpoint_validates_token_and_track(client):
    from aniworld.web import playback

    token = playback.register("x.mp4", source_path="x.mp4")
    assert client.get(f"/api/library/subtitles?token={token}&track=1").status_code == 400
    assert client.get("/api/library/subtitles?token=nope&track=1").status_code == 400
    assert client.get("/api/library/subtitles").status_code == 400
    assert (
        client.get(f"/api/library/subtitles?token={token}&track=1&format=exe").status_code
        == 400
    )


def test_stream_endpoint_uses_session_mime(client, tmp_path):
    from aniworld.web import playback

    path = tmp_path / "clip.webm"
    path.write_bytes(b"x" * 16)
    token = playback.register(path, source_path=path, mime="video/webm")
    response = client.get(f"/api/library/stream?token={token}")
    assert response.status_code in (200, 206)
    assert response.mimetype == "video/webm"


def test_play_endpoint_returns_job_while_preparing(client, episode_file, monkeypatch):
    episode_file("Naruto", 1, 1)
    from aniworld.web import playback

    monkeypatch.setattr(
        playback, "start_async", lambda *a, **k: {"status": "preparing", "job": "abc"}
    )
    response = client.post(
        "/api/library/play",
        json={"folder": "Naruto", "season": 1, "episode": 1},
    )
    assert response.status_code == 202
    assert response.get_json() == {"status": "preparing", "job": "abc"}


def test_play_status_unknown_job(client):
    response = client.get("/api/library/play/status?job=nope")
    assert response.status_code == 400
    response = client.get("/api/library/play/status")
    assert response.status_code == 400


def test_stream_endpoint_rejects_bad_tokens(client):
    response = client.get("/api/library/stream?token=nope")
    assert response.status_code == 400
    response = client.get("/api/library/stream")
    assert response.status_code == 400


def test_play_endpoint_validates_input(client):
    response = client.post("/api/library/play", json={})
    assert response.status_code == 400
    response = client.post(
        "/api/library/play", json={"folder": "Naruto", "season": 1, "episode": 9}
    )
    assert response.status_code == 400


def test_hide_endpoint_filters_titles(client, episode_file):
    episode_file("Naruto", 1, 1)
    episode_file("Secret", 1, 1)
    response = client.post(
        "/api/library/hide", json={"folder": "Secret", "hidden": True}
    )
    assert response.get_json() == {"ok": True, "hidden": True}
    titles = client.get("/api/library/titles").get_json()["titles"]
    assert [title["folder"] for title in titles] == ["Naruto"]
    shown = client.get("/api/library/titles?include_hidden=1").get_json()["titles"]
    assert [title["folder"] for title in shown] == ["Naruto", "Secret"]
    assert [title["hidden"] for title in shown] == [False, True]


def test_hide_endpoint_needs_a_folder(client):
    assert client.post("/api/library/hide", json={}).status_code == 400


def test_hide_endpoint_closes_when_the_library_is_off(client, monkeypatch):
    monkeypatch.setenv("ANIWORLD_ENABLE_LIBRARY", "0")
    assert client.post("/api/library/hide", json={"folder": "x"}).status_code == 404


def test_titles_include_cached_anilist_metadata(client, episode_file):
    episode_file("Naruto", 1, 1)
    db.set_library_meta(
        "Naruto",
        {
            "anilist_id": 20,
            "title_en": "Naruto",
            "title_romaji": "NARUTO",
            "cover": "https://cdn.example/cover.jpg",
            "genres": ["Action", "Adventure"],
            "score": 82,
            "year": 2002,
        },
    )
    title = client.get("/api/library/titles").get_json()["titles"][0]
    assert title["genres"] == ["Action", "Adventure"]
    assert title["poster_url"] == "https://cdn.example/cover.jpg"
    assert title["year"] == 2002
    assert title["score"] == 82


# ---------------------------------------------------------------------------
# Logical series groups
# ---------------------------------------------------------------------------
def test_titles_endpoint_merges_duplicate_folders(client, episode_file):
    episode_file("Dupe (2026)", 1, 1)
    episode_file("Dupe (2026) [imdbid-tt1234567]", 1, 2)

    titles = client.get("/api/library/titles").get_json()["titles"]
    assert len(titles) == 1
    assert titles[0]["member_count"] == 2
    assert len(titles[0]["folders"]) == 2


def test_title_endpoint_reads_all_group_folders(client, episode_file):
    episode_file("Dupe (2026)", 1, 1)
    episode_file("Dupe (2026) [imdbid-tt1234567]", 1, 2)

    body = client.get(
        "/api/library/title?folder=Dupe%20(2026)"
        "&group_folder=Dupe%20(2026)%20%5Bimdbid-tt1234567%5D"
    ).get_json()
    assert body["total_episodes"] == 2
    assert [episode["episode"] for episode in body["seasons"]["1"]] == [1, 2]


def test_merge_and_split_endpoints(client, episode_file):
    episode_file("First Show (2026)", 1, 1)
    episode_file("Second Show (2026)", 1, 1)

    response = client.post(
        "/api/library/merge",
        json={"folders": ["First Show (2026)", "Second Show (2026)"]},
    )
    assert response.status_code == 200
    assert response.get_json()["group_key"].startswith("manual:")
    assert len(client.get("/api/library/titles").get_json()["titles"]) == 1

    response = client.post(
        "/api/library/split",
        json={"folders": ["First Show (2026)", "Second Show (2026)"]},
    )
    assert response.status_code == 200
    assert response.get_json() == {"ok": True, "split": 2}
    assert len(client.get("/api/library/titles").get_json()["titles"]) == 2


def test_continue_endpoint_returns_group_item(client, episode_file):
    episode_file("Dupe (2026)", 1, 1)
    episode_file("Dupe (2026) [imdbid-tt1234567]", 1, 2)
    db.set_playback_position("Dupe (2026) [imdbid-tt1234567]", 1, 2, 90)

    items = client.get("/api/library/continue").get_json()["items"]
    assert len(items) == 1
    assert items[0]["source_folder"] == "Dupe (2026) [imdbid-tt1234567]"
    assert items[0]["episode"] == 2
    assert items[0]["position"] == 90
    assert len(items[0]["folders"]) == 2


def test_hide_endpoint_hides_every_group_folder(client, episode_file):
    episode_file("Dupe (2026)", 1, 1)
    episode_file("Dupe (2026) [imdbid-tt1234567]", 1, 2)
    folders = ["Dupe (2026)", "Dupe (2026) [imdbid-tt1234567]"]

    response = client.post(
        "/api/library/hide", json={"folders": folders, "hidden": True}
    )
    assert response.get_json() == {"ok": True, "hidden": True}
    assert client.get("/api/library/titles").get_json()["titles"] == []
    shown = client.get("/api/library/titles?include_hidden=1").get_json()["titles"]
    assert len(shown) == 1
    assert shown[0]["hidden"] is True


def test_delete_endpoint_deletes_every_group_folder(client, episode_file, downloads):
    episode_file("Dupe (2026)", 1, 1)
    episode_file("Dupe (2026) [imdbid-tt1234567]", 1, 2)
    folders = ["Dupe (2026)", "Dupe (2026) [imdbid-tt1234567]"]

    response = client.post("/api/library/delete", json={"folders": folders})
    assert response.get_json() == {"ok": True, "deleted": 2}
    assert not (downloads / folders[0]).exists()
    assert not (downloads / folders[1]).exists()


def test_delete_season_skips_group_members_without_that_season(
    client, episode_file, downloads
):
    episode_file("First Show (2026)", 1, 1)
    episode_file("Second Show (2026)", 2, 1)
    folders = ["First Show (2026)", "Second Show (2026)"]

    response = client.post(
        "/api/library/delete", json={"folders": folders, "season": 2}
    )
    assert response.get_json() == {"ok": True, "deleted": 1}
    assert (downloads / folders[0] / "Season 1").exists()
    assert not (downloads / folders[1]).exists()


def test_play_endpoint_passes_the_selected_group_file(client, episode_file, monkeypatch):
    episode_file("Dupe (2026)", 1, 2)
    from aniworld.web import playback

    captured = {}

    def fake_start_async(
        folder,
        season,
        episode,
        custom_path_id=None,
        lang_folder=None,
        audio_ordinal=None,
        force_transcode=False,
        file_name=None,
    ):
        captured.update(folder=folder, file_name=file_name)
        src = library.find_video(folder, season, episode, file_name=file_name)
        return {"status": "ready", "token": playback.register(src[0], source_path=src[0])}

    monkeypatch.setattr(playback, "start_async", fake_start_async)
    response = client.post(
        "/api/library/play",
        json={
            "folder": "Dupe (2026)",
            "season": 1,
            "episode": 2,
            "file": "Dupe (2026) S01E002.mkv",
        },
    )
    assert response.status_code == 200
    assert captured == {
        "folder": "Dupe (2026)",
        "file_name": "Dupe (2026) S01E002.mkv",
    }


def test_merging_needs_two_existing_folders(client, episode_file):
    episode_file("Only Show (2026)", 1, 1)
    response = client.post(
        "/api/library/merge", json={"folders": ["Only Show (2026)"]}
    )
    assert response.status_code == 400
    assert "two" in response.get_json()["error"]
