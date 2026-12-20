"""Browser regressions for the unified Re:Anime-first home page."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

TIMEOUT = 30_000

LIST_ITEM = {
    "anilist_id": 20,
    "title": "Naruto",
    "title_romaji": "NARUTO",
    "cover": "",
    "year": 2002,
    "genres": ["Action", "Adventure"],
    "score": None,
    "episodes": 220,
    "status": "Releasing",
    "format": "TV",
    "source": "reanime",
    "available": True,
    "reanime_id": "naruto-abc",
    "reanime_url": "https://reanime.cz/anime/naruto-abc",
    "subbed": 5,
    "dubbed": 1,
}

NO_REANIME_ITEM = {
    key: value
    for key, value in LIST_ITEM.items()
    if key
    not in {
        "source",
        "available",
        "reanime_id",
        "reanime_url",
        "subbed",
        "dubbed",
    }
}

DETAILS = {
    **LIST_ITEM,
    "title_native": "",
    "description": "A ninja story.",
    "banner": "",
    "duration": 24,
    "external_links": [],
    "reanime": {
        "anime_id": "naruto-abc",
        "url": "https://reanime.cz/anime/naruto-abc",
        "title": "Naruto",
        "subbed": 5,
        "dubbed": 1,
    },
}

NO_REANIME_DETAILS = {
    **NO_REANIME_ITEM,
    "title_native": "",
    "description": "A ninja story.",
    "banner": "",
    "duration": 24,
    "external_links": [],
}

SEARCH_URLS = {
    "nineanime": "https://9anime.org.lv/naruto",
    "miruro": "https://miruro.tv/watch/naruto",
    "reanime": "https://reanime.cz/anime/naruto-abc",
}


def _install_api(page, item, details, *, empty_sites=(), search_overrides=None):
    requested = []
    search_overrides = search_overrides or {}

    def handler(route):
        request = route.request
        url = request.url
        parsed = urlparse(url)
        path = parsed.path
        if path == "/api/downloaded-folders":
            payload = {"folders": []}
        elif path == "/api/custom-paths":
            payload = {"paths": []}
        elif path == "/api/discover":
            payload = {
                "results": [item],
                "page": 1,
                "last_page": 1,
                "has_next": False,
            }
        elif path.startswith("/api/discover/anime/"):
            requested.append(("discover", url))
            payload = details
        elif path == "/api/search":
            body = json.loads(request.post_data or "{}")
            site = body.get("site", "")
            requested.append(("search", site, body.get("keyword", "")))
            if site in empty_sites:
                results = []
            elif site in search_overrides:
                results = search_overrides[site]
            else:
                results = [
                    {
                        "title": "Naruto",
                        "url": SEARCH_URLS.get(site, ""),
                        "poster_url": "",
                    }
                ]
            payload = {"results": results}
        elif path == "/api/series":
            series_url = parse_qs(parsed.query).get("url", [""])[0]
            requested.append(("series", series_url))
            payload = {
                "title": "Naruto",
                "poster_url": "",
                "description": "A ninja story.",
                "genres": ["Action", "Adventure"],
                "release_year": "2002",
            }
        elif path == "/api/seasons":
            series_url = parse_qs(parsed.query).get("url", [""])[0]
            payload = {
                "seasons": [
                    {
                        "url": f"{series_url}/season/1",
                        "season_number": 1,
                        "episode_count": 1,
                        "are_movies": False,
                    }
                ]
            }
        elif path == "/api/episodes":
            episode_url = parse_qs(parsed.query).get("url", [""])[0]
            payload = {
                "episodes": [
                    {
                        "url": f"{episode_url}/episode/1",
                        "episode_number": 1,
                        "title_en": "Enter Naruto",
                        "downloaded": False,
                        "available_languages": ["English Sub"],
                        "page_count": 0,
                    }
                ]
            }
        elif path == "/api/providers":
            payload = {"providers": {"English Sub": ["VOE", "Filemoon"]}}
        else:
            payload = {}
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(payload),
        )

    page.route("**/api/**", handler)
    return requested


def _open_card(page, live_server):
    page.goto(f"{live_server}/", wait_until="domcontentloaded")
    card = page.locator('.poster-card[data-anilist="20"]')
    card.wait_for(timeout=TIMEOUT)
    assert page.locator("#siteSwitch").count() == 0
    assert page.locator("#myAnimeMode").count() == 0
    return card


def _wait_for_series(page, source):
    page.wait_for_selector("#seriesOverlay.open", timeout=TIMEOUT)
    page.wait_for_selector("#seriesContent:not([hidden])", timeout=TIMEOUT)
    page.wait_for_function(
        "source => document.querySelector('#seriesSource')?.textContent.includes(source)",
        arg=source,
        timeout=TIMEOUT,
    )


def test_unified_home_auto_downloads_reanime_and_can_change_source(page, live_server):
    requested = _install_api(page, LIST_ITEM, DETAILS)
    card = _open_card(page, live_server)

    assert card.locator(".discover-source-badge").inner_text() == "Re:Anime"
    assert card.get_attribute("data-reanime") == "naruto-abc"

    card.click()
    page.wait_for_selector("#discoverOverlay .discover-availability", timeout=TIMEOUT)
    assert (
        page.locator("#discoverOverlay .discover-availability-label").inner_text()
        == "Available on Re:Anime"
    )
    assert page.locator("#discoverOverlay [data-provider]").count() == 0
    assert any("reanime_id=naruto-abc" in str(entry) for entry in requested)

    page.click("[data-discover-download]")
    _wait_for_series(page, "Re:Anime")
    assert ("series", "https://reanime.cz/anime/naruto-abc") in requested
    assert not any(entry[0] == "search" for entry in requested)

    page.click("#changeSourceBtn")
    page.wait_for_selector("#sourcePicker:not([hidden])", timeout=TIMEOUT)
    page.click('#sourceOptions [data-source="miruro"]')
    page.wait_for_function(
        "document.querySelector('#seriesSource')?.textContent.includes('Miruro')",
        timeout=TIMEOUT,
    )
    assert ("search", "miruro", "Naruto") in requested
    assert ("series", "https://miruro.tv/watch/naruto") in requested


def test_auto_fallback_prefers_exact_match_from_a_later_source(page, live_server):
    requested = _install_api(
        page,
        NO_REANIME_ITEM,
        NO_REANIME_DETAILS,
        search_overrides={
            "nineanime": [
                {
                    "title": "Naruto Shippuden",
                    "url": "https://9anime.org.lv/naruto-shippuden",
                    "poster_url": "",
                }
            ]
        },
    )
    card = _open_card(page, live_server)

    card.click()
    page.wait_for_selector("#discoverOverlay", timeout=TIMEOUT)
    page.click("[data-discover-download]")
    _wait_for_series(page, "Miruro")

    assert ("search", "nineanime", "Naruto") in requested
    assert ("search", "miruro", "Naruto") in requested
    assert ("series", "https://miruro.tv/watch/naruto") in requested
    assert not any("naruto-shippuden" in str(entry) for entry in requested)
    assert not any(
        entry[0] == "search" and entry[1] == "reanime" for entry in requested
    )
