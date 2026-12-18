"""Regression checks for configuration rendered into the Web UI."""

import json
import re

import pytest


def _site_config(client):
    response = client.get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    config = re.search(
        r'<script id="site-config" type="application/json">(.*?)</script>',
        html,
        re.DOTALL,
    )
    assert config is not None
    return json.loads(config.group(1))


@pytest.mark.parametrize(
    ("site", "languages"),
    [
        ("nineanime", ["English Sub", "English Dub"]),
        ("miruro", ["English Sub", "English Dub"]),
        ("reanime", ["English Sub", "English Dub"]),
    ],
)
def test_home_renders_site_languages(client, site, languages):
    settings = _site_config(client)
    assert settings["SITE_LANGUAGES"][site] == languages
    assert settings["DEFAULT_LANGUAGE"] == "English Sub"
    assert settings["AUTOSYNC_ENABLED"] is False
    assert "VOE" in settings["STATIC_PROVIDERS"]


def test_home_filters_languages_by_default(client):
    settings = _site_config(client)
    assert settings["SHOW_ALL_LANGUAGES"] is False
    assert settings["ENGLISH_SUB_DISABLED"] is False


def test_home_offers_every_language_when_asked(client, monkeypatch):
    monkeypatch.setenv("ANIWORLD_SHOW_ALL_LANGUAGES", "1")
    monkeypatch.setenv("ANIWORLD_DISABLE_ENGLISH_SUB", "1")
    settings = _site_config(client)
    assert settings["SHOW_ALL_LANGUAGES"] is True
    # The page still has to drop English Sub itself, the probe no longer does
    assert settings["ENGLISH_SUB_DISABLED"] is True


def test_home_config_lists_enabled_sources(client):
    settings = _site_config(client)
    assert settings["ENABLED_SITES"] == ["nineanime", "miruro", "reanime"]
    assert settings["SITE_LABELS"]["reanime"] == "Re:Anime"
    assert "GENRE_SITES" not in settings


def test_the_home_page_is_unified_discover_without_site_switches(client):
    response = client.get("/")
    assert b'id="siteSwitch"' not in response.data
    assert b'data-site="local"' not in response.data
    assert b'id="myAnimeMode"' not in response.data
    assert b'id="discoverControls"' in response.data
    assert b'id="discoverGenreList"' in response.data
    assert b'id="discoverTagList"' in response.data
    assert b"browse-section" not in response.data
    assert b"data-row=" not in response.data


def test_source_override_lives_only_in_the_download_modal(client):
    html = client.get("/").get_data(as_text=True)
    assert 'id="seriesSourceRow"' in html
    assert 'id="changeSourceBtn"' in html
    assert 'id="sourcePicker"' in html
    discover_overlay = html.split('id="discoverOverlay"', 1)[1].split(
        'id="seriesOverlay"', 1
    )[0]
    assert "changeSourceBtn" not in discover_overlay
    assert "seriesSourceRow" not in discover_overlay
