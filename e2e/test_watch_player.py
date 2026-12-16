"""Browser regressions for the library watch player."""

from __future__ import annotations

import base64
from urllib.parse import parse_qs, urlencode, urlparse

import pytest

from e2e import media

TIMEOUT = 120_000


def open_episode(page, base_url, episode):
    query = urlencode(
        {
            "folder": media.TITLE,
            "season": media.SEASON,
            "episode": episode,
        }
    )
    page.goto(f"{base_url}/library/watch?{query}", wait_until="domcontentloaded")
    page.wait_for_selector("#watchEpisodes .watch-ep", timeout=TIMEOUT)
    page.wait_for_function(
        "() => Boolean(document.getElementById('watchPlayer').currentSrc)",
        timeout=TIMEOUT,
    )
    page.wait_for_function(
        "() => document.getElementById('watchCancel').hidden",
        timeout=TIMEOUT,
    )


def test_merged_series_lists_and_plays_episodes_from_every_folder(page, live_server):
    page.goto(f"{live_server}/library", wait_until="domcontentloaded")
    card = page.locator(f'.lib-card[data-folder="{media.TITLE}"]')
    card.wait_for(timeout=TIMEOUT)
    assert page.locator(".lib-card").count() == 1
    assert "2 folders" in card.inner_text()

    card.locator(".lib-card-link").click()
    page.wait_for_selector("#watchEpisodes .watch-ep", timeout=TIMEOUT)
    assert page.locator("#watchEpisodes .watch-ep").count() == 3

    merged = page.locator(
        f'#watchEpisodes .watch-ep[data-season="{media.SEASON}"]'
        f'[data-episode="{media.MERGED_EPISODE}"]'
    )
    merged.click()
    page.wait_for_function(
        """(folder) => {
          const video = document.getElementById('watchPlayer');
          return video.dataset.folder === folder && Boolean(video.currentSrc);
        }""",
        arg=media.DUPLICATE_TITLE,
        timeout=TIMEOUT,
    )
    assert page.locator("#watchEpisodes .watch-ep.active").count() == 1


def test_continue_watching_resumes_the_grouped_episode(page, live_server):
    payload = {
        "folder": media.DUPLICATE_TITLE,
        "season": int(media.SEASON),
        "episode": media.MERGED_EPISODE,
        "position": 42,
    }
    page.goto(f"{live_server}/library", wait_until="domcontentloaded")
    page.evaluate(
        """async (payload) => {
          const response = await fetch('/api/library/progress', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          });
          if (!response.ok) throw new Error('progress failed');
        }""",
        payload,
    )

    page.goto(f"{live_server}/library", wait_until="domcontentloaded")
    card = page.locator("#libraryContinue .lib-continue-card")
    card.wait_for(timeout=TIMEOUT)
    assert "S01E003" in card.inner_text()
    query = parse_qs(urlparse(card.get_attribute("href")).query)
    assert query["season"] == [media.SEASON]
    assert query["episode"] == [str(media.MERGED_EPISODE)]
    assert query["folder"] == [media.TITLE]
    assert query["group_folder"] == [media.DUPLICATE_TITLE]


def wait_for_jassub(page):
    page.wait_for_function(
        """() => {
          const canvas = document.querySelector('canvas.JASSUB');
          const track = document.querySelector('track[data-watch-track]');
          return Boolean(
            canvas &&
            canvas.width > 0 &&
            canvas.height > 0 &&
            document.querySelectorAll('canvas.JASSUB').length === 1 &&
            track &&
            track.track &&
            track.track.mode === 'disabled' &&
            document.getElementById('watchPlayer').readyState >= 2
          );
        }""",
        timeout=TIMEOUT,
    )


def wait_for_vtt(page):
    page.wait_for_selector("track[data-watch-track]", state="attached", timeout=TIMEOUT)
    page.wait_for_function(
        """() => {
          const element = document.querySelector('track[data-watch-track]');
          return Boolean(
            element &&
            element.track &&
            element.track.mode === 'showing' &&
            element.track.cues &&
            element.track.cues.length
          );
        }""",
        timeout=TIMEOUT,
    )
    page.wait_for_function(
        "() => document.getElementById('watchPlayer').readyState >= 2",
        timeout=TIMEOUT,
    )


def cue_state(page):
    return page.evaluate(
        """() => {
          const element = document.querySelector('track[data-watch-track]');
          const track = element && element.track;
          const cue = track && track.cues && track.cues[0];
          return {
            mode: track ? track.mode : null,
            count: track && track.cues ? track.cues.length : 0,
            firstStart: cue ? cue.startTime : null,
            firstLine: cue ? cue.line : null,
          };
        }"""
    )


def show_caption(page, at=1.0):
    page.evaluate(
        """(at) => {
          const video = document.getElementById('watchPlayer');
          video.pause();
          video.currentTime = at;
          video.play();
        }""",
        at,
    )
    page.wait_for_timeout(1200)
    page.evaluate("() => document.getElementById('watchPlayer').pause()")
    page.wait_for_timeout(300)


def canvas_colors(page):
    png = page.locator("canvas.JASSUB").screenshot()
    encoded = base64.b64encode(png).decode("ascii")
    return page.evaluate(
        """async (encoded) => {
          const image = new Image();
          image.src = 'data:image/png;base64,' + encoded;
          await image.decode();
          const canvas = document.createElement('canvas');
          canvas.width = image.naturalWidth;
          canvas.height = image.naturalHeight;
          const context = canvas.getContext('2d');
          context.drawImage(image, 0, 0);
          const data = context.getImageData(0, 0, canvas.width, canvas.height).data;
          let opaque = 0;
          let white = 0;
          let green = 0;
          let cyan = 0;
          for (let index = 0; index < data.length; index += 4) {
            const red = data[index];
            const greenValue = data[index + 1];
            const blue = data[index + 2];
            const alpha = data[index + 3];
            if (alpha < 32) continue;
            opaque += 1;
            if (red > 180 && greenValue > 180 && blue > 180) white += 1;
            if (greenValue > 100 && greenValue > red + 35 && greenValue > blue + 35) {
              green += 1;
            }
            if (greenValue > 100 && blue > 100 && red < greenValue - 30) {
              cyan += 1;
            }
          }
          return { width: canvas.width, height: canvas.height, opaque, white, green, cyan };
        }""",
        encoded,
    )


def open_subtitle_menu(page):
    menu = page.locator("#wpMenuSubs")
    if not menu.is_visible():
        page.click("#wpCc")
    menu.wait_for(state="visible", timeout=TIMEOUT)


def change_color(page, label):
    before = page.locator("canvas.JASSUB").element_handle()
    open_subtitle_menu(page)
    page.locator("#wpSubsColor button", has_text=label).click()
    page.wait_for_function(
        """(before) => Boolean(
          before &&
          !before.isConnected &&
          document.querySelectorAll('canvas.JASSUB').length === 1
        )""",
        arg=before,
        timeout=TIMEOUT,
    )
    wait_for_jassub(page)


def test_ass_subtitles_render_and_toggle_without_stray_canvases(page, live_server):
    open_episode(page, live_server, media.ASS_EPISODE)
    wait_for_jassub(page)
    assert page.locator("canvas.JASSUB").count() == 1

    open_subtitle_menu(page)
    page.locator("#wpSubsList .wp-menu-item", has_text="Off").click()
    page.wait_for_selector("canvas.JASSUB", state="detached", timeout=TIMEOUT)
    assert page.locator("canvas.JASSUB").count() == 0

    open_subtitle_menu(page)
    page.locator("#wpSubsList .wp-menu-item", has_text="English").click()
    wait_for_jassub(page)
    assert page.locator("canvas.JASSUB").count() == 1


def test_ass_text_color_restarts_jassub_and_changes_canvas_pixels(page, live_server):
    open_episode(page, live_server, media.ASS_EPISODE)
    wait_for_jassub(page)
    show_caption(page)
    default = canvas_colors(page)
    assert default["opaque"] > 100, default
    assert default["white"] > 50, default

    change_color(page, "Green")
    show_caption(page)
    green = canvas_colors(page)
    assert green["green"] > 100, green

    change_color(page, "Cyan")
    show_caption(page)
    cyan = canvas_colors(page)
    assert cyan["cyan"] > 100, cyan
    assert page.locator("canvas.JASSUB").count() == 1


def test_native_captions_apply_position_and_delay(page, live_server):
    open_episode(page, live_server, media.VTT_EPISODE)
    wait_for_vtt(page)
    initial = cue_state(page)
    assert initial["mode"] == "showing"
    assert initial["count"] >= 4
    assert initial["firstLine"] == -6
    assert initial["firstStart"] == pytest.approx(0.5, abs=0.1)

    open_subtitle_menu(page)
    page.locator("#wpSubsPos button", has_text="Raised").click()
    page.wait_for_function(
        """() => {
          const element = document.querySelector('track[data-watch-track]');
          const cue = element && element.track && element.track.cues && element.track.cues[0];
          return Boolean(cue && cue.line === -8);
        }""",
        timeout=TIMEOUT,
    )
    assert cue_state(page)["firstLine"] == -8

    open_subtitle_menu(page)
    page.locator("#wpSubsPos button", has_text="Low").click()
    page.wait_for_function(
        """() => {
          const element = document.querySelector('track[data-watch-track]');
          const cue = element && element.track && element.track.cues && element.track.cues[0];
          return Boolean(cue && cue.line === 'auto');
        }""",
        timeout=TIMEOUT,
    )
    assert cue_state(page)["firstLine"] == "auto"

    page.locator("#watchPlayerShell").focus()
    for _ in range(10):
        page.keyboard.press("]")
    page.wait_for_timeout(300)
    assert page.locator("#wpSubsDelayValue").text_content() == "+1.0s"
    assert cue_state(page)["firstStart"] == pytest.approx(1.5, abs=0.1)

    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#watchEpisodes .watch-ep", timeout=TIMEOUT)
    wait_for_vtt(page)
    assert page.locator("#wpSubsDelayValue").text_content() == "+1.0s"
    assert cue_state(page)["firstStart"] == pytest.approx(1.5, abs=0.1)

    open_subtitle_menu(page)
    page.click("#wpSubsDelayReset")
    page.wait_for_timeout(300)
    assert page.locator("#wpSubsDelayValue").text_content() == "0.0s"
    assert cue_state(page)["firstStart"] == pytest.approx(0.5, abs=0.1)


def test_jassub_failure_falls_back_to_native_vtt(page, live_server):
    page.route(
        "**/static/vendor/jassub/jassub.bundle.js",
        lambda route: route.abort(),
    )
    open_episode(page, live_server, media.ASS_EPISODE)
    wait_for_vtt(page)
    assert page.locator("canvas.JASSUB").count() == 0
    state = cue_state(page)
    assert state["mode"] == "showing"
    assert state["count"] >= 4


def test_shortcuts_buffering_and_next_episode_controls(page, live_server):
    open_episode(page, live_server, media.ASS_EPISODE)
    shell = page.locator("#watchPlayerShell")
    shell.focus()

    page.keyboard.press("Shift+/")
    shortcuts = page.locator("#wpMenuShortcuts")
    shortcuts.wait_for(state="visible", timeout=TIMEOUT)
    assert "Seek 5 seconds" in shortcuts.inner_text()
    assert "Next episode" in shortcuts.inner_text()
    page.keyboard.press("Escape")
    shortcuts.wait_for(state="hidden", timeout=TIMEOUT)

    assert (
        page.evaluate(
            """() => {
          const video = document.getElementById('watchPlayer');
          video.dispatchEvent(new Event('waiting'));
          return document.getElementById('wpBuffering').hidden;
        }"""
        )
        is False
    )
    assert (
        page.evaluate(
            """() => {
          document.getElementById('watchPlayer').dispatchEvent(
            new Event('playing')
          );
          return document.getElementById('wpBuffering').hidden;
        }"""
        )
        is True
    )

    assert page.locator("#wpNext").is_visible()
    shell.focus()
    page.keyboard.press("n")
    page.wait_for_function(
        """(episode) => {
          const video = document.getElementById('watchPlayer');
          return video.dataset.episode === episode;
        }""",
        arg=str(media.VTT_EPISODE),
        timeout=TIMEOUT,
    )
    assert page.locator("#wpNext").is_hidden()
