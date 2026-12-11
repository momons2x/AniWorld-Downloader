"""Browser regressions for Re:Anime-first discovery."""

from __future__ import annotations

import json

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
    "reanime_url": "https://reanime.to/anime/naruto-abc",
    "subbed": 5,
    "dubbed": 1,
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
        "url": "https://reanime.to/anime/naruto-abc",
        "title": "Naruto",
        "subbed": 5,
        "dubbed": 1,
    },
}


def test_discover_prefers_reanime_availability(page, live_server):
    requested = []

    def handler(route):
        url = route.request.url
        requested.append(url)
        payload = (
            DETAILS
            if "/anime/" in url
            else {
                "results": [LIST_ITEM],
                "page": 1,
                "last_page": 1,
                "has_next": False,
            }
        )
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(payload),
        )

    page.route("**/api/discover**", handler)
    page.goto(f"{live_server}/", wait_until="domcontentloaded")
    page.wait_for_function("document.body.dataset.site", timeout=TIMEOUT)
    page.click('[data-site="local"]')
    page.wait_for_function("document.body.dataset.site === 'local'", timeout=TIMEOUT)
    page.click('[data-mode="discover"]')
    page.wait_for_function(
        "document.body.classList.contains('discover-mode')", timeout=TIMEOUT
    )

    card = page.locator('.poster-card[data-anilist="20"]')
    card.wait_for(timeout=TIMEOUT)
    assert card.locator(".discover-source-badge").inner_text() == "Re:Anime"
    assert card.get_attribute("data-reanime") == "naruto-abc"

    card.click()
    page.wait_for_selector("#discoverOverlay .discover-availability", timeout=TIMEOUT)
    assert (
        page.locator("#discoverOverlay .discover-availability-label").inner_text()
        == "Available on Re:Anime"
    )
    chips = page.locator("#discoverOverlay [data-provider]")
    assert chips.first.get_attribute("data-provider") == "reanime"
    assert "active" in (chips.first.get_attribute("class") or "")
    assert any("reanime_id=naruto-abc" in url for url in requested)
