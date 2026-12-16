/* Watch page for one library title.
 *
 * Left: video player. Right: episode list. Query params carry the folder.
 */

(function () {
  const params = new URLSearchParams(window.location.search);
  const folder = params.get("folder") || "";
  const groupFolders = params.getAll("group_folder").filter(Boolean);
  const pathId = params.get("path_id") || "";
  const langFolder = params.get("lang_folder") || "";

  const video = document.getElementById("watchPlayer");
  const status = document.getElementById("watchStatus");
  const cancelBtn = document.getElementById("watchCancel");
  const crumb = document.getElementById("watchCrumbTitle");
  const titleEl = document.getElementById("watchTitle");
  const metaEl = document.getElementById("watchMeta");
  const descEl = document.getElementById("watchDesc");
  const hero = document.getElementById("watchHero");
  const cover = document.getElementById("watchCover");
  const playAll = document.getElementById("watchPlayAll");
  const autoNext = document.getElementById("watchAutoNext");
  const deleteTitle = document.getElementById("watchDeleteTitle");
  const seasonSelect = document.getElementById("watchSeasonSelect");
  const searchInput = document.getElementById("watchSearch");
  const countEl = document.getElementById("watchCount");
  const episodesEl = document.getElementById("watchEpisodes");
  const shell = document.getElementById("watchPlayerShell");
  const centerBtn = document.getElementById("wpCenter");
  const playBtn = document.getElementById("wpPlay");
  const muteBtn = document.getElementById("wpMute");
  const volumeInput = document.getElementById("wpVolume");
  const curEl = document.getElementById("wpCur");
  const durEl = document.getElementById("wpDur");
  const seek = document.getElementById("wpSeek");
  const seekInput = document.getElementById("wpSeekInput");
  const seekFill = document.getElementById("wpSeekFill");
  const seekBuffer = document.getElementById("wpSeekBuffer");
  const seekThumb = document.getElementById("wpSeekThumb");
  const seekTip = document.getElementById("wpSeekTip");
  const ccBtn = document.getElementById("wpCc");
  const nextBtn = document.getElementById("wpNext");
  const helpBtn = document.getElementById("wpHelp");
  const settingsBtn = document.getElementById("wpSettings");
  const pipBtn = document.getElementById("wpPip");
  const fullBtn = document.getElementById("wpFull");
  const subsMenu = document.getElementById("wpMenuSubs");
  const settingsMenu = document.getElementById("wpMenuSettings");
  const shortcutsMenu = document.getElementById("wpMenuShortcuts");
  const bufferingEl = document.getElementById("wpBuffering");
  const subsList = document.getElementById("wpSubsList");
  const subsSizeEl = document.getElementById("wpSubsSize");
  const subsBgEl = document.getElementById("wpSubsBg");
  const subsColorEl = document.getElementById("wpSubsColor");
  const subsPosEl = document.getElementById("wpSubsPos");
  const subsDelayValue = document.getElementById("wpSubsDelayValue");
  const subsDelayMinus = document.getElementById("wpSubsDelayMinus");
  const subsDelayPlus = document.getElementById("wpSubsDelayPlus");
  const subsDelayReset = document.getElementById("wpSubsDelayReset");
  const speedList = document.getElementById("wpSpeedList");
  const audioSection = document.getElementById("wpAudioSection");
  const audioList = document.getElementById("wpAudioList");
  const skipBtn = document.getElementById("wpSkip");
  const skipPrefList = document.getElementById("wpSkipPrefList");

  let details = null;
  let flatEpisodes = [];
  let currentIndex = -1;
  let activeSeason = null;
  let streamJob = null; // transcode job id while the current episode is still being written
  let streamingCache = false; // current source is the still-growing cache stream
  let lastPayload = null; // last /play response (token, tracks, mode...)
  let pendingResume = null;
  let restoredThisPlay = false;
  let retriedTranscode = false;
  let autoPlayPending = false;
  let pollGeneration = 0;
  let lastProgressSave = 0;
  const prewarmed = new Set();
  /* Player state. Tracks come from the last /play payload; the appearance and
     volume preferences are global, the subtitle/audio choice is per folder. */
  let audioTracks = [];
  let subtitleTracks = [];
  let selectedAudio = null;
  let selectedSubIndex = "";
  let subsSize = "m";
  let subsBg = "solid";
  let subsColor = "white";
  let subsPos = "standard";
  let subsDelay = 0;
  let activeTextTrack = null;
  let captionCueTimes = new WeakMap();
  let captionCueMeta = new WeakMap();
  let jassub = null;
  let jassubRequest = 0;
  let jassubModulePromise = null;
  let jassubActiveTrack = null;
  let jassubActiveElement = null;
  let seeking = false;
  let menuOpen = null;
  let hideTimer = null;
  let clickTimer = null;
  let nativeFullscreen = false;
  let autoSkip = false;
  let skipTimes = [];
  let activeSkip = null;
  let skipLoadedKey = "";
  let skipRequest = 0;
  const skippedIntervals = new Set();
  const PLAYER_PREF = {
    volume: "aniworld.player.volume",
    muted: "aniworld.player.muted",
    rate: "aniworld.player.rate",
    subsSize: "aniworld.player.subsSize",
    subsBg: "aniworld.player.subsBg",
    subsColor: "aniworld.player.subsColor",
    subsPos: "aniworld.player.subsPos",
    autoSkip: "aniworld.player.autoSkip",
  };
  const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];

  crumb.textContent = folder || "Library";
  document.title = folder ? `${folder} - Library` : "Library";

  function locationQuery() {
    const query = new URLSearchParams();
    if (pathId) query.set("path_id", pathId);
    if (langFolder) query.set("lang_folder", langFolder);
    return query.toString();
  }

  function groupQuery() {
    const query = new URLSearchParams();
    groupFolders.forEach((name) => query.append("group_folder", name));
    return query.toString();
  }

  function episodeSource(item) {
    return (item && item.folder) || folder;
  }

  /* esc() leaves quotes alone, which is fine in text but not inside an
     attribute; season keys come from disk and can contain anything. */
  function attr(value) {
    return esc(value == null ? "" : String(value))
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function seasonLabel(key) {
    return key === "movie"
      ? t("library.movies", "Movies")
      : `${t("index.season", "Season")} ${key}`;
  }

  function episodeLabel(season, episode) {
    return season === "movie"
      ? t("library.movie", "Movie")
      : `E${String(episode).padStart(3, "0")}`;
  }

  /* Sleep between status polls. While the tab is hidden the interval stretches
     to 5s so a backgrounded player does not run a request loop, and the next
     poll fires the moment the tab becomes visible again. */
  function wait(ms) {
    return new Promise((resolve) => {
      if (!document.hidden) {
        setTimeout(resolve, ms);
        return;
      }
      let timer = null;
      const done = () => {
        if (timer) clearTimeout(timer);
        document.removeEventListener("visibilitychange", onVisible);
        resolve();
      };
      const onVisible = () => {
        if (!document.hidden) done();
      };
      timer = setTimeout(done, Math.max(ms, 5000));
      document.addEventListener("visibilitychange", onVisible);
    });
  }

  function setBuffering(active) {
    if (!bufferingEl) return;
    bufferingEl.hidden = !active;
  }

  /* Error inside the live status region, optionally with a retry action. */
  function showStatus(message, onRetry) {
    setBuffering(false);
    status.hidden = false;
    status.textContent = message;
    if (!onRetry) return;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-secondary watch-retry";
    button.textContent = t("common.retry", "Try again");
    button.addEventListener("click", onRetry);
    status.appendChild(button);
  }

  function prefKey(kind) {
    return `aniworld.watch.${kind}.${folder}`;
  }

  function getPref(kind) {
    try {
      return localStorage.getItem(prefKey(kind));
    } catch (e) {
      return null;
    }
  }

  function setPref(kind, value) {
    try {
      if (value == null || value === "") localStorage.removeItem(prefKey(kind));
      else localStorage.setItem(prefKey(kind), String(value));
    } catch (e) {
      /* storage can be disabled; preferences are optional */
    }
  }

  function preferredAudio() {
    const pref = getPref("audio");
    if (pref == null || pref === "") return undefined;
    const ordinal = Number(pref);
    return Number.isInteger(ordinal) ? ordinal : undefined;
  }

  function getGlobalPref(key) {
    try {
      return localStorage.getItem(key);
    } catch (e) {
      return null;
    }
  }

  function setGlobalPref(key, value) {
    try {
      if (value == null || value === "") localStorage.removeItem(key);
      else localStorage.setItem(key, String(value));
    } catch (e) {
      /* storage can be disabled; preferences are optional */
    }
  }

  function fmtTime(seconds) {
    const total = Number.isFinite(seconds) && seconds > 0 ? Math.floor(seconds) : 0;
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = total % 60;
    if (h > 0) {
      return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    }
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  function statusText(state) {
    if (state.stage === "probing") {
      return t("library.probing", "Checking video...");
    }
    if (state.stage === "finalizing") {
      return t("library.finalizing", "Finishing up...");
    }
    const pct = Math.round(state.progress || 0);
    if (pct <= 0) {
      return t("library.preparing", "Preparing video, this can take a moment...");
    }
    return t("library.preparing_pct", "Preparing video... {pct}%").replace(
      "{pct}",
      String(pct)
    );
  }

  function streamUrl(token) {
    const query = new URLSearchParams();
    if (pathId) query.set("path_id", pathId);
    if (langFolder) query.set("lang_folder", langFolder);
    return `/api/library/stream?token=${encodeURIComponent(token)}${query.toString() ? `&${query.toString()}` : ""}`;
  }

  function destroyJassub() {
    jassubRequest += 1;
    const instance = jassub;
    jassub = null;
    jassubActiveTrack = null;
    jassubActiveElement = null;
    if (instance) {
      Promise.resolve(instance.destroy()).catch(() => {});
    }
  }

  function removeStrayJassubCanvases() {
    shell.querySelectorAll("canvas.JASSUB").forEach((canvas) => canvas.remove());
  }

  function loadJassub() {
    if (!jassubModulePromise) {
      jassubModulePromise = import("/static/vendor/jassub/jassub.bundle.js")
        .then((mod) => mod.default || mod)
        .catch((error) => {
          jassubModulePromise = null;
          throw error;
        });
    }
    return jassubModulePromise;
  }

  const ASS_TEXT_COLORS = {
    white: "00FFFFFF",
    yellow: "0000FFFF",
    cyan: "00FFFF00",
    green: "0000FF00",
  };

  function applyAssTextColor(text) {
    const color = ASS_TEXT_COLORS[subsColor] || ASS_TEXT_COLORS.white;
    const slash = String.fromCharCode(92);
    const regexSlash = slash + slash;
    const inlinePattern = new RegExp(
      regexSlash + "(1?c)&H[0-9A-Fa-f]+&",
      "gi"
    );
    const lines = String(text).split(/\r?\n/);
    let section = "";
    let styleFormat = null;
    let styleChanged = false;
    for (let index = 0; index < lines.length; index += 1) {
      const trimmed = lines[index].trim();
      if (trimmed.startsWith("[") && trimmed.endsWith("]")) {
        section = trimmed.toLowerCase();
        styleFormat = null;
        continue;
      }
      if (section !== "[v4+ styles]" && section !== "[v4 styles]") continue;
      if (/^format\s*:/i.test(trimmed)) {
        styleFormat = trimmed
          .replace(/^format\s*:/i, "")
          .split(",")
          .map((part) => part.trim());
        continue;
      }
      if (!styleFormat || !/^style\s*:/i.test(trimmed)) continue;
      const colorIndex = styleFormat.indexOf("PrimaryColour");
      if (colorIndex < 0) continue;
      const parts = lines[index].split(",");
      if (colorIndex >= parts.length) continue;
      parts[colorIndex] = `&H${color}`;
      lines[index] = parts.join(",");
      styleChanged = true;
    }
    let output = lines.join("\n");
    if (output.search(inlinePattern) >= 0) {
      output = output.replace(
        inlinePattern,
        (match, prefix) => slash + prefix + "&H" + color + "&"
      );
    } else if (!styleChanged) {
      output = output
        .split("\n")
        .map((line) => {
          if (!/^dialogue\s*:/i.test(line)) return line;
          const parts = line.split(",");
          if (parts.length < 10) return line;
          parts[9] = "{" + slash + "c&H" + color + "&}" + parts[9];
          return parts.join(",");
        })
        .join("\n");
    }
    return output;
  }

  function restartJassub() {
    if (!jassub || !jassubActiveTrack || !jassubActiveElement) return;
    const track = jassubActiveTrack;
    const element = jassubActiveElement;
    destroyJassub();
    startJassub(track, element).then((active) => {
      if (active || !element.isConnected) return;
      if (String(track.index) === selectedSubIndex) {
        activateSubtitleTrack(element, track);
      }
    });
  }

  async function startJassub(track, element) {
    const request = ++jassubRequest;
    let instance = null;
    try {
      const JASSUB = await loadJassub();
      if (request !== jassubRequest || String(track.index) !== selectedSubIndex) {
        return false;
      }
      const response = await fetch(track.ass_url, { cache: "force-cache" });
      if (!response.ok) throw new Error(`ASS download failed: ${response.status}`);
      const subContent = applyAssTextColor(await response.text());
      const base = "/static/vendor/jassub";
      instance = new JASSUB({
        video,
        subContent,
        workerUrl: `${base}/jassub-worker.bundle.js`,
        wasmUrl: `${base}/wasm/jassub-worker.wasm`,
        wasmWorkerUrl: `${base}/wasm/jassub-worker.js`,
        modernWasmUrl: `${base}/wasm/jassub-worker-modern.wasm`,
        modernWasmWorkerUrl: `${base}/wasm/jassub-worker-modern.js`,
        availableFonts: { "liberation sans": `${base}/default.woff2` },
        defaultFont: "liberation sans",
        queryFonts: false,
        timeOffset: -subsDelay,
      });
      jassub = instance;
      await instance.ready;
      if (request !== jassubRequest || String(track.index) !== selectedSubIndex) {
        if (jassub === instance) jassub = null;
        Promise.resolve(instance.destroy()).catch(() => {});
        return false;
      }
      for (const textTrack of video.textTracks) textTrack.mode = "disabled";
      activeTextTrack = null;
      if (element.track) element.track.mode = "disabled";
      jassubActiveTrack = track;
      jassubActiveElement = element;
      updateCcButton();
      return true;
    } catch (error) {
      if (jassub === instance) jassub = null;
      if (jassubActiveElement === element) {
        jassubActiveTrack = null;
        jassubActiveElement = null;
      }
      if (instance) Promise.resolve(instance.destroy()).catch(() => {});
      if (request === jassubRequest) removeStrayJassubCanvases();
      console.warn("JASSUB unavailable, using WebVTT fallback", error);
      return false;
    }
  }

  function clearTextTracks() {
    destroyJassub();
    removeStrayJassubCanvases();
    video.querySelectorAll("track[data-watch-track]").forEach((el) => el.remove());
    activeTextTrack = null;
  }

  function formatSubsDelay(value) {
    const rounded = Math.round(value * 10) / 10;
    if (Math.abs(rounded) < 0.05) return "0.0s";
    return `${rounded > 0 ? "+" : "-"}${Math.abs(rounded).toFixed(1)}s`;
  }

  function updateSubsDelayUI() {
    subsDelayValue.textContent = formatSubsDelay(subsDelay);
    subsDelayMinus.disabled = subsDelay <= -5;
    subsDelayPlus.disabled = subsDelay >= 5;
    subsDelayReset.disabled = subsDelay === 0;
  }

  /* Native cue rendering already handles positioning and accessibility. Shift
     the cue times instead of drawing a second caption layer, so the offset
     also survives fullscreen and picture-in-picture. The default line is
     lifted clear of the controls; explicit cue positions are left alone. */
  function applySubsCues() {
    const track = activeTextTrack;
    if (!track || !track.cues) return;
    for (const cue of track.cues) {
      let original = captionCueTimes.get(cue);
      if (!original) {
        original = { start: cue.startTime, end: cue.endTime };
        captionCueTimes.set(cue, original);
      }
      const start = Math.max(0, original.start + subsDelay);
      const end = Math.max(start + 0.05, original.end + subsDelay);
      cue.startTime = start;
      cue.endTime = end;

      let meta = captionCueMeta.get(cue);
      if (!meta) {
        meta = { line: cue.line, snapToLines: cue.snapToLines };
        captionCueMeta.set(cue, meta);
      }
      const autoLine =
        meta.line === "auto" || meta.line == null || meta.line === "";
      if (subsPos !== "low" && autoLine) {
        cue.snapToLines = true;
        cue.line = subsPos === "raised" ? -8 : -6;
      } else {
        cue.line = meta.line;
        cue.snapToLines = meta.snapToLines;
      }
    }
    if (track.mode === "showing") {
      track.mode = "hidden";
      track.mode = "showing";
    }
  }

  function setSubsDelay(value, options) {
    const next = Math.max(-5, Math.min(5, Math.round(Number(value) * 10) / 10));
    subsDelay = Math.abs(next) < 0.05 ? 0 : next;
    if (!options || options.persist !== false) {
      setPref("subsDelay", subsDelay === 0 ? "" : subsDelay.toFixed(1));
    }
    updateSubsDelayUI();
    if (jassub) jassub.timeOffset = -subsDelay;
    applySubsCues();
    updateCcButton();
  }

  function shiftSubsDelay(delta) {
    setSubsDelay(subsDelay + delta);
  }

  function updateCcButton() {
    const on = !!selectedSubIndex;
    ccBtn.classList.toggle("is-active", on);
    let title = on
      ? t("player.subtitles_on", "Subtitles on")
      : t("player.subtitles", "Subtitles");
    if (on && subsDelay !== 0) title += ` (${formatSubsDelay(subsDelay)})`;
    ccBtn.title = title;
    ccBtn.setAttribute("aria-label", title);
  }

  function activateSubtitleTrack(element, track) {
    if (!element.isConnected) return;
    for (const textTrack of video.textTracks) textTrack.mode = "disabled";
    activeTextTrack = element.track || null;
    if (!activeTextTrack) {
      for (const textTrack of video.textTracks) {
        if (textTrack.label === track.label) {
          activeTextTrack = textTrack;
          break;
        }
      }
    }
    if (!activeTextTrack) return;
    activeTextTrack.mode = "showing";
    applySubsCues();
    updateCcButton();
  }

  function applySubtitleSelection() {
    clearTextTracks();
    if (!lastPayload) {
      updateCcButton();
      return;
    }
    const track = subtitleTracks.find(
      (item) => String(item.index) === selectedSubIndex
    );
    if (!track) {
      for (const textTrack of video.textTracks) textTrack.mode = "disabled";
      updateCcButton();
      return;
    }
    const useJassub =
      /^(ass|ssa)$/i.test(String(track.codec || "")) && !!track.ass_url;
    const element = document.createElement("track");
    element.kind = "subtitles";
    element.label = track.label;
    element.srclang = track.language || "und";
    element.src = track.url;
    element.default = false;
    element.dataset.watchTrack = "1";
    element.addEventListener("load", () => {
      if (useJassub && jassub) return;
      activateSubtitleTrack(element, track);
    });
    element.addEventListener("error", () => {
      if (useJassub && jassub) return;
      activeTextTrack = null;
      updateCcButton();
    });
    video.appendChild(element);
    if (useJassub) {
      startJassub(track, element).then((active) => {
        if (active || !element.isConnected) return;
        if (String(track.index) === selectedSubIndex) {
          activateSubtitleTrack(element, track);
        }
      });
    } else {
      if (element.track) element.track.mode = "showing";
      setTimeout(() => activateSubtitleTrack(element, track), 0);
    }
    updateCcButton();
  }

  /* One row in a player menu: check mark, label and an optional right-hand
     badge (a language code, "5.1"...). */
  function menuItem(label, checked, onSelect, badge) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "wp-menu-item";
    button.setAttribute("role", "menuitemradio");
    button.setAttribute("aria-checked", checked ? "true" : "false");
    const check = document.createElement("span");
    check.className = "wp-menu-check";
    check.textContent = "\u2713";
    const text = document.createElement("span");
    text.className = "wp-menu-label";
    text.textContent = label;
    button.appendChild(check);
    button.appendChild(text);
    if (badge) {
      const tag = document.createElement("span");
      tag.className = "wp-menu-badge";
      tag.textContent = badge;
      button.appendChild(tag);
    }
    button.addEventListener("click", onSelect);
    return button;
  }

  function renderSubsMenu() {
    subsList.innerHTML = "";
    subsList.appendChild(
      menuItem(
        t("player.subtitles_off", "Off"),
        selectedSubIndex === "",
        () => chooseSubtitle("")
      )
    );
    subtitleTracks.forEach((track) => {
      const label =
        track.label ||
        t("player.track", "Track {n}", { n: track.index });
      const lang =
        track.language && track.language !== "und"
          ? String(track.language).toUpperCase()
          : "";
      subsList.appendChild(
        menuItem(
          label,
          String(track.index) === selectedSubIndex,
          () => chooseSubtitle(String(track.index)),
          lang
        )
      );
    });
  }

  function renderAudioMenu() {
    audioList.innerHTML = "";
    const multiple = audioTracks.length > 1;
    audioSection.hidden = !multiple;
    if (!multiple) return;
    audioTracks.forEach((track) => {
      const label = `${track.label}${track.channels > 2 ? ` (${track.channels}ch)` : ""}`;
      audioList.appendChild(
        menuItem(
          label,
          track.ordinal === selectedAudio,
          () => chooseAudio(track.ordinal)
        )
      );
    });
  }

  function toggleItem(label, checked, onSelect) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "wp-menu-item";
    button.setAttribute("role", "menuitemcheckbox");
    button.setAttribute("aria-checked", checked ? "true" : "false");
    const check = document.createElement("span");
    check.className = "wp-menu-check";
    check.textContent = "\u2713";
    const text = document.createElement("span");
    text.className = "wp-menu-label";
    text.textContent = label;
    button.appendChild(check);
    button.appendChild(text);
    button.addEventListener("click", onSelect);
    return button;
  }

  function renderSkipMenu() {
    skipPrefList.innerHTML = "";
    skipPrefList.appendChild(
      toggleItem(
        t("player.auto_skip", "Auto-skip intro/outro"),
        autoSkip,
        () => {
          autoSkip = !autoSkip;
          setGlobalPref(PLAYER_PREF.autoSkip, autoSkip ? "1" : "0");
          renderSkipMenu();
          updateSkipButton();
        }
      )
    );
  }

  function intervalKey(item) {
    return `${item.type}:${item.start}:${item.end}`;
  }

  function skipInterval(item) {
    if (!item) return;
    skippedIntervals.add(intervalKey(item));
    const duration = Number.isFinite(video.duration) ? video.duration : 0;
    const target = duration
      ? Math.min(duration, item.end + 0.01)
      : item.end;
    seekTo(target);
    updateSkipButton();
  }

  function updateSkipButton() {
    const current = Number.isFinite(video.currentTime) ? video.currentTime : 0;
    const item = skipTimes.find(
      (entry) =>
        current >= entry.start &&
        current < entry.end &&
        !skippedIntervals.has(intervalKey(entry))
    );
    if (!item) {
      activeSkip = null;
      skipBtn.hidden = true;
      return;
    }
    if (autoSkip) {
      activeSkip = item;
      skipInterval(item);
      return;
    }
    activeSkip = item;
    const label =
      item.type === "ed"
        ? t("player.skip_outro", "Skip outro")
        : item.type === "recap"
          ? t("player.skip_recap", "Skip recap")
          : t("player.skip_intro", "Skip intro");
    skipBtn.textContent = label;
    skipBtn.hidden = false;
  }

  async function loadSkipTimes(season, episode, length) {
    const key = `${season}:${episode}`;
    if (key === skipLoadedKey) return;
    const generation = ++skipRequest;
    skipTimes = [];
    activeSkip = null;
    skippedIntervals.clear();
    skipBtn.hidden = true;
    if (season === "movie" || !folder) {
      skipLoadedKey = key;
      return;
    }
    if (!Number.isFinite(length) || length <= 0) {
      skipLoadedKey = "";
      return;
    }
    skipLoadedKey = key;

    const query = new URLSearchParams({
      folder,
      season: String(season),
      episode: String(episode),
    });
    if (pathId) query.set("path_id", pathId);
    if (langFolder) query.set("lang_folder", langFolder);
    if (Number.isFinite(length) && length > 0) {
      query.set("length", String(Math.round(length)));
    }
    try {
      const data = await apiFetch(
        `/api/library/skip-times?${query.toString()}`
      );
      if (generation !== skipRequest) return;
      skipTimes = Array.isArray(data.results) ? data.results : [];
    } catch (_) {
      if (generation !== skipRequest) return;
      skipTimes = [];
    }
    updateSkipButton();
  }

  function chooseSubtitle(value) {
    selectedSubIndex = value == null ? "" : String(value);
    setPref("subs", selectedSubIndex === "" ? "off" : selectedSubIndex);
    applySubtitleSelection();
    renderSubsMenu();
  }

  function chooseAudio(ordinal) {
    const value = Number(ordinal);
    if (!Number.isInteger(value) || value === selectedAudio) return;
    setPref("audio", value);
    selectedAudio = value;
    renderAudioMenu();
    const item = flatEpisodes[currentIndex];
    if (!item) return;
    const resume = video.currentTime > 0 ? video.currentTime : undefined;
    closeMenus();
    play(item.season, item.episode, currentIndex, { audio: value, resume });
  }

  function renderTracks(payload) {
    lastPayload = payload;
    audioTracks = payload.audio_tracks || [];
    subtitleTracks = payload.subtitle_tracks || [];

    const preferred = preferredAudio();
    const preferredMatch = audioTracks.find(
      (track) => preferred != null && track.ordinal === preferred
    );
    const selected =
      preferredMatch ||
      audioTracks.find((track) => track.ordinal === payload.selected_audio) ||
      audioTracks[0];
    selectedAudio = selected ? selected.ordinal : null;

    const prefSubs = getPref("subs");
    const englishSub = subtitleTracks.find((track) =>
      /^en/i.test(String(track.language || ""))
    );
    const onlySub = subtitleTracks.length === 1 ? subtitleTracks[0] : null;
    const subMatch =
      prefSubs === "off"
        ? null
        : subtitleTracks.find((track) => String(track.index) === prefSubs) ||
          subtitleTracks.find((track) => track.default) ||
          englishSub ||
          onlySub ||
          null;
    selectedSubIndex = subMatch ? String(subMatch.index) : "";

    ccBtn.hidden = subtitleTracks.length === 0;
    renderSubsMenu();
    renderAudioMenu();
    applySubtitleSelection();
  }

  async function watchJob(jobId, token, generation) {
    let failures = 0;
    for (;;) {
      await wait(failures ? Math.min(5000, 600 * 2 ** failures) : 600);
      if (generation !== pollGeneration) return;
      let state;
      try {
        state = await apiFetch(
          `/api/library/play/status?job=${encodeURIComponent(jobId)}`
        );
        failures = 0;
      } catch (e) {
        failures += 1;
        if (e.status === 400 || e.status === 404 || failures >= 6) {
          const gone = e.status === 400 || e.status === 404;
          streamJob = null;
          streamingCache = false;
          cancelBtn.hidden = true;
          showStatus(
            e.message || t(
              "library.play_failed",
              "This video could not be played."
            ),
            gone
              ? null
              : () => {
                  // Transient network trouble: the job may still be alive
                  // server-side, so pick the poll back up where it left off.
                  if (generation !== pollGeneration) return;
                  streamJob = jobId;
                  streamingCache = true;
                  cancelBtn.hidden = false;
                  status.hidden = true;
                  watchJob(jobId, token, generation);
                }
          );
          return;
        }
        continue;
      }
      if (generation !== pollGeneration) return;
      if (state.status === "cancelling") {
        status.hidden = false;
        status.textContent = t("library.cancelling", "Cancelling...");
        cancelBtn.hidden = true;
        continue;
      }
      if (state.status === "error" || state.status === "cancelled") {
        streamJob = null;
        streamingCache = false;
        cancelBtn.hidden = true;
        const message = state.error || t(
          "library.cancelled",
          "Preparation cancelled."
        );
        const item = flatEpisodes[currentIndex];
        if (state.status === "error" && item) {
          showStatus(message, () =>
            play(item.season, item.episode, currentIndex)
          );
        } else {
          status.hidden = false;
          status.textContent = message;
        }
        return;
      }
      if (state.status === "ready") {
        const wasStreaming = streamingCache;
        const wasPaused = video.paused;
        streamJob = null;
        streamingCache = false;
        cancelBtn.hidden = true;
        if (!lastPayload) return;
        const durationUnknown =
          !Number.isFinite(video.duration) || video.duration <= 0;
        if (durationUnknown || video.ended || wasStreaming) {
          const resume = video.currentTime > 0 ? video.currentTime : undefined;
          attachStream(
            { ...lastPayload, token: state.token || token, job: null },
            { resume, autoplay: !wasStreaming || !wasPaused }
          );
        } else {
          tryAutoPlay();
          status.hidden = true;
        }
        return;
      }
      status.hidden = false;
      status.textContent = statusText(state);
    }
  }

  function tryAutoPlay() {
    if (!autoPlayPending) return;
    autoPlayPending = false;
    video.play()
      .then(() => {
        status.hidden = true;
        prewarmNext();
      })
      .catch(() => {
        status.textContent = t("library.press_play", "Press play to start.");
      });
  }

  function attachStream(payload, options) {
    options = options || {};
    setBuffering(false);
    lastPayload = payload;
    streamJob = payload.job || null;
    streamingCache = !!payload.job;
    cancelBtn.hidden = !streamJob;
    cancelBtn.disabled = false;
    pendingResume = Number.isFinite(options.resume) ? options.resume : null;
    restoredThisPlay = pendingResume != null;
    autoPlayPending = options.autoplay !== false;
    pollGeneration += 1;
    const generation = pollGeneration;
    video.removeAttribute("src");
    clearTextTracks();
    video.load();
    video.src = streamUrl(payload.token);
    renderTracks(payload);
    if (autoPlayPending) {
      video.play()
        .then(() => {
          autoPlayPending = false;
          status.hidden = true;
          prewarmNext();
        })
        .catch(() => {
          if (video.readyState >= 3) tryAutoPlay();
        });
    }
    if (streamJob) watchJob(streamJob, payload.token, generation);
    const item = flatEpisodes[currentIndex];
    if (item) {
      loadSkipTimes(item.season, item.episode, payload.duration);
      syncUrl(item.season, item.episode);
    }
  }

  function nextEpisode() {
    if (currentIndex < 0) return null;
    return (
      flatEpisodes
        .slice(currentIndex + 1)
        .find((item) => item.is_video) || null
    );
  }

  function playNext() {
    const next = nextEpisode();
    if (next) play(next.season, next.episode, flatEpisodes.indexOf(next));
  }

  function updateNextButton() {
    if (!nextBtn) return;
    nextBtn.hidden = !nextEpisode();
  }

  function prewarmNext() {
    const key = `${video.dataset.season || ""}:${video.dataset.episode || ""}`;
    if (prewarmed.has(key)) return;
    prewarmed.add(key);
    const next = nextEpisode();
    if (!next) return;
    const audio = preferredAudio();
    apiSend("/api/library/play", "POST", {
      folder: episodeSource(next),
      file: next.file,
      season: next.season === "movie" ? next.season : Number(next.season),
      episode: Number(next.episode),
      ...(pathId ? { custom_path_id: pathId } : {}),
      ...(langFolder ? { lang_folder: langFolder } : {}),
      ...(audio != null ? { audio } : {}),
    }).catch(() => {});
  }

  function savedPosition() {
    const season = String(video.dataset.season || "");
    const episode = String(video.dataset.episode || "");
    return details && details.positions && details.positions[season]
      ? details.positions[season][episode]
      : undefined;
  }

  function savePosition(force, keepalive) {
    const now = Date.now();
    if (!force && now - lastProgressSave < 10000) return;
    lastProgressSave = now;
    const season = video.dataset.season;
    const episode = video.dataset.episode;
    if (!season || !episode) return;
    const position = Math.round(video.currentTime || 0);
    apiSend(
      "/api/library/progress",
      "POST",
      {
        folder: video.dataset.folder || folder,
        season: season === "movie" ? season : Number(season),
        episode: Number(episode),
        position,
        ...(pathId ? { custom_path_id: pathId } : {}),
        ...(langFolder ? { lang_folder: langFolder } : {}),
      },
      keepalive ? { keepalive: true } : undefined
    ).catch(() => {});
    if (details && details.positions) {
      details.positions[season] = details.positions[season] || {};
      details.positions[season][episode] = position;
    }
  }

  video.addEventListener("canplay", tryAutoPlay);
  video.addEventListener("canplay", () => setBuffering(false));
  video.addEventListener("waiting", () => {
    if (video.src && !video.ended) setBuffering(true);
  });
  video.addEventListener("stalled", () => {
    if (video.src && !video.ended && !video.paused) setBuffering(true);
  });
  video.addEventListener("playing", () => {
    autoPlayPending = false;
    setBuffering(false);
    status.hidden = true;
  });

  video.addEventListener("loadedmetadata", () => {
    if (restoredThisPlay) {
      const pending = pendingResume;
      pendingResume = null;
      if (pending != null && pending > 0) {
        const duration = Number.isFinite(video.duration) ? video.duration : 0;
        if (!duration || pending < duration - 1) video.currentTime = pending;
      }
      return;
    }
    restoredThisPlay = true;
    const position = savedPosition();
    const duration = Number.isFinite(video.duration) ? video.duration : 0;
    if (position && position > 10 && (!duration || position < duration - 10)) {
      video.currentTime = position;
    }
  });

  video.addEventListener("timeupdate", () => {
    if (!video.paused && !video.ended) savePosition(false);
  });
  video.addEventListener("pause", () => {
    setBuffering(false);
    savePosition(true);
  });
  window.addEventListener("pagehide", () => savePosition(true, true));
  video.addEventListener("ended", () => {
    if (streamJob) return; // the cache is still growing; not a real ending
    cancelBtn.hidden = true;
    savePosition(true);
    const season = video.dataset.season;
    const episode = video.dataset.episode;
    if (details && details.positions && details.positions[season]) {
      delete details.positions[season][episode];
    }
  });

  cancelBtn.addEventListener("click", async () => {
    const jobId = streamJob;
    if (!jobId) return;
    cancelBtn.disabled = true;
    status.hidden = false;
    status.textContent = t("library.cancelling", "Cancelling...");
    try {
      await apiSend("/api/library/play/cancel", "POST", { job: jobId });
      cancelBtn.hidden = true;
    } catch (error) {
      cancelBtn.disabled = false;
      status.hidden = false;
      status.textContent = error.message;
    }
  });

  video.addEventListener("error", async () => {
    if (streamJob) {
      status.hidden = false;
      status.textContent = t(
        "library.preparing",
        "Preparing video, this can take a moment..."
      );
      return; // watchJob reattaches once the file is complete
    }
    if (!lastPayload) return;
    if (retriedTranscode || lastPayload.mode === "transcode") {
      const message = t(
        "library.play_failed",
        "This video could not be played."
      );
      const failed = flatEpisodes[currentIndex];
      if (!failed) {
        status.hidden = false;
        status.textContent = message;
        return;
      }
      showStatus(message, () => {
        retriedTranscode = false;
        const item = flatEpisodes[currentIndex];
        if (!item) return;
        const resume = video.currentTime > 0 ? video.currentTime : undefined;
        play(item.season, item.episode, currentIndex, {
          forceTranscode: true,
          resume,
        });
      });
      return;
    }
    retriedTranscode = true;
    const item = flatEpisodes[currentIndex];
    if (!item) return;
    const resume = video.currentTime > 0 ? video.currentTime : undefined;
    status.hidden = false;
    status.textContent = t(
      "library.retrying",
      "Playback failed, trying a full transcode..."
    );
    try {
      await play(item.season, item.episode, currentIndex, {
        forceTranscode: true,
        resume,
      });
    } catch (error) {
      status.textContent = error.message;
    }
  });

  async function play(season, episode, index, options) {
    options = options || {};
    const item = flatEpisodes[index];
    const sourceFolder = episodeSource(item);
    const sameEpisode =
      video.dataset.season === String(season) &&
      video.dataset.episode === String(episode) &&
      video.dataset.folder === sourceFolder;
    if (!sameEpisode) retriedTranscode = false;
    savePosition(true);
    currentIndex = index;
    markActive();

    if (
      sameEpisode &&
      video.src &&
      options.audio == null &&
      !options.forceTranscode
    ) {
      if (video.paused) {
        await video.play().catch(() => {});
      } else {
        video.pause();
      }
      return;
    }

    const audio =
      options.audio != null ? Number(options.audio) : preferredAudio();
    status.hidden = false;
    cancelBtn.hidden = true;
    status.textContent = t(
      "library.preparing",
      "Preparing video, this can take a moment..."
    );
    try {
      const data = await apiSend("/api/library/play", "POST", {
        folder: sourceFolder,
        file: item ? item.file : undefined,
        season: season === "movie" ? season : Number(season),
        episode: Number(episode),
        ...(pathId ? { custom_path_id: pathId } : {}),
        ...(langFolder ? { lang_folder: langFolder } : {}),
        ...(audio != null ? { audio } : {}),
        ...(options.forceTranscode ? { force_transcode: true } : {}),
      });
      // Only now does this episode become "the current one": until the server
      // answers, the player still holds the previous video and its progress
      // must keep saving under the previous episode's key.
      video.dataset.season = String(season);
      video.dataset.episode = String(episode);
      video.dataset.folder = sourceFolder;
      attachStream(data, { resume: options.resume });
    } catch (error) {
      showStatus(error.message, () => play(season, episode, index, options));
    }
  }

  function syncUrl(season, episode) {
    const query = new URLSearchParams(window.location.search);
    query.set("season", season);
    query.set("episode", String(episode));
    history.replaceState(null, "", `${window.location.pathname}?${query.toString()}`);
  }

  function markActive() {
    episodesEl.querySelectorAll(".watch-ep").forEach((row) => {
      row.classList.toggle("active", Number(row.dataset.index) === currentIndex);
    });
    const active = episodesEl.querySelector(".watch-ep.active");
    if (active) active.scrollIntoView({ block: "nearest" });
    updateNextButton();
  }

  function renderEpisodes() {
    const term = (searchInput.value || "").trim().toLowerCase();
    let visible = flatEpisodes;
    if (term) {
      visible = flatEpisodes.filter(
        (item) =>
          item.file.toLowerCase().includes(term) ||
          String(item.episode).includes(term) ||
          episodeLabel(item.season, item.episode).toLowerCase().includes(term)
      );
    }
    countEl.textContent = visible.length;
    updateNextButton();

    if (!visible.length) {
      episodesEl.innerHTML = `<div class="empty-state">${esc(t("library.no_episodes", "No episodes found."))}</div>`;
      return;
    }

    let group = "";
    const html = [];
    visible.forEach((item) => {
      const label = seasonLabel(item.season);
      if (label !== group) {
        group = label;
        html.push(`
        <div class="watch-season-head">
          <span class="watch-season-label">${esc(label)}</span>
          <button class="icon-btn watch-season-delete" data-delete-season="${attr(item.season)}" title="${attr(t("common.delete", "Delete"))}" aria-label="${attr(`${t("common.delete", "Delete")} ${label}`)}">&#10005;</button>
        </div>`);
      }
      const index = flatEpisodes.indexOf(item);
      html.push(`
        <div class="watch-ep ${index === currentIndex ? "active" : ""}" data-index="${index}" data-season="${esc(item.season)}" data-episode="${item.episode}">
          <span class="watch-ep-thumb">
            ${item.is_video ? "&#9654;" : ""}
          </span>
          <span class="watch-ep-body">
            <span class="watch-ep-num">${esc(episodeLabel(item.season, item.episode))}</span>
            <span class="watch-ep-file" title="${esc(item.file)}">${esc(item.file)}</span>
            <span class="watch-ep-size">${formatSize(item.size)}</span>
          </span>
          <button class="icon-btn watch-ep-delete" data-delete-episode title="${t("common.delete", "Delete")}">&times;</button>
        </div>`);
    });
    episodesEl.innerHTML = html.join("");
  }

  function buildFlatEpisodes() {
    flatEpisodes = [];
    const keys = Object.keys(details.seasons).sort((a, b) => {
      if (a === "movie") return 1;
      if (b === "movie") return -1;
      return Number(a) - Number(b);
    });
    keys.forEach((key) => {
      (details.seasons[key] || []).forEach((episode) => {
        flatEpisodes.push({ season: key, ...episode });
      });
    });
  }

  function renderSeasons() {
    const keys = Object.keys(details.seasons).sort((a, b) => {
      if (a === "movie") return 1;
      if (b === "movie") return -1;
      return Number(a) - Number(b);
    });
    if (keys.length <= 1) return;
    seasonSelect.hidden = false;
    seasonSelect.innerHTML = keys
      .map((key) => `<option value="${esc(key)}">${esc(seasonLabel(key))}</option>`)
      .join("");
    activeSeason = keys[0];
    seasonSelect.value = keys[0];
  }

  function renderMeta(meta) {
    if (!meta) {
      titleEl.textContent = folder;
      return;
    }
    if (meta.cover) {
      cover.src = meta.cover;
      cover.hidden = false;
      video.poster = meta.cover;
    }
    if (meta.banner) {
      hero.style.backgroundImage = `url('${meta.banner}')`;
    }
    const displayTitle = meta.title_en || meta.title_romaji || folder;
    titleEl.textContent = displayTitle;
    crumb.textContent = displayTitle;
    document.title = `${displayTitle} - Library`;
    const parts = [];
    if (meta.year) parts.push(meta.year);
    if (meta.score) parts.push(`&#9733; ${meta.score}`);
    if (meta.genres && meta.genres.length) parts.push(meta.genres.slice(0, 4).join(", "));
    metaEl.innerHTML = parts.join(" &middot; ");
    descEl.textContent = meta.description || "";
  }

  async function deleteEpisode(row) {
    if (!window.confirm(t("library.confirm_episode", "Really delete this episode?"))) return;
    const item = flatEpisodes[Number(row.dataset.index)];
    if (!item) return;
    const season = row.dataset.season;
    const episode = Number(row.dataset.episode);
    try {
      await apiSend("/api/library/delete", "POST", {
        folder: episodeSource(item),
        file: item.file,
        season: season === "movie" ? season : Number(season),
        episode,
        ...(pathId ? { custom_path_id: pathId } : {}),
        ...(langFolder ? { lang_folder: langFolder } : {}),
      });
      showToast(t("library.deleted", "Deleted"));
      await loadTitle();
    } catch (error) {
      showToast(error.message);
    }
  }

  async function deleteSeason(season) {
    const label = seasonLabel(season);
    const message = t(
      "library.confirm_season",
      'Really delete every episode of "{name}"?',
      { name: label }
    );
    if (!window.confirm(message)) return;
    try {
      await apiSend("/api/library/delete", "POST", {
        folders: (details && details.folders) || [folder],
        season: season === "movie" ? season : Number(season),
        ...(pathId ? { custom_path_id: pathId } : {}),
        ...(langFolder ? { lang_folder: langFolder } : {}),
      });
      showToast(t("library.deleted", "Deleted"));
      // The last season leaves nothing behind, so the folder itself is gone.
      if (!(await loadTitle())) window.location.href = "/library";
    } catch (error) {
      showToast(error.message);
    }
  }

  async function loadTitle() {
    const query = [locationQuery(), groupQuery()].filter(Boolean).join("&");
    const encoded = encodeURIComponent(folder);
    episodesEl.innerHTML = `<div class="empty-state">${esc(t("common.loading", "Loading..."))}</div>`;
    try {
      details = await apiFetch(
        `/api/library/title?folder=${encoded}${query ? `&${query}` : ""}`
      );
    } catch (error) {
      episodesEl.innerHTML = `<div class="empty-state" role="alert">
        <div>${esc(error.message || t("common.failed", "Failed"))}</div>
        <button type="button" class="btn btn-secondary empty-state-action" data-action="retry-title">
          ${esc(t("common.retry", "Try again"))}
        </button>
      </div>`;
      return false;
    }
    buildFlatEpisodes();
    renderSeasons();
    renderEpisodes();
    return true;
  }

  /* Jump straight to ?season=&episode= when the URL asks for it, but only if
     nothing is already playing (a retry after a failed load must not restart
     the episode the user is watching). */
  async function resumeFromUrl() {
    if (currentIndex >= 0) return;
    const seasonParam = params.get("season");
    const episodeParam = params.get("episode");
    if (!seasonParam || !episodeParam) return;
    const index = flatEpisodes.findIndex(
      (item) => item.season === seasonParam && String(item.episode) === episodeParam
    );
    const item = flatEpisodes[index];
    if (item && item.is_video) await play(item.season, item.episode, index);
  }

  episodesEl.addEventListener("click", async (event) => {
    const retryBtn = event.target.closest('[data-action="retry-title"]');
    if (retryBtn) {
      retryBtn.disabled = true;
      if (await loadTitle()) resumeFromUrl();
      return;
    }
    const seasonBtn = event.target.closest("[data-delete-season]");
    if (seasonBtn) {
      event.stopPropagation();
      await deleteSeason(seasonBtn.dataset.deleteSeason);
      return;
    }
    const deleteBtn = event.target.closest("[data-delete-episode]");
    if (deleteBtn) {
      event.stopPropagation();
      await deleteEpisode(deleteBtn.closest(".watch-ep"));
      return;
    }
    const row = event.target.closest(".watch-ep");
    if (!row) return;
    const index = Number(row.dataset.index);
    const item = flatEpisodes[index];
    if (!item || !item.is_video) return;
    await play(item.season, item.episode, index);
  });

  searchInput.addEventListener("input", renderEpisodes);

  /* ===== Custom player ===== */

  function renderSeg(container, options, current, onPick) {
    container.innerHTML = "";
    options.forEach((option) => {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = option.label;
      if (option.value === current) button.classList.add("is-active");
      button.addEventListener("click", (event) => {
        event.stopPropagation();
        onPick(option.value);
      });
      container.appendChild(button);
    });
  }

  function applySubsAppearance() {
    shell.classList.toggle("subs-size-s", subsSize === "s");
    shell.classList.toggle("subs-size-l", subsSize === "l");
    shell.classList.toggle("subs-bg-off", subsBg === "off");
    shell.classList.toggle("subs-bg-dim", subsBg === "dim");
    shell.classList.toggle("subs-bg-solid", subsBg === "solid");
    shell.classList.toggle("subs-color-yellow", subsColor === "yellow");
    shell.classList.toggle("subs-color-cyan", subsColor === "cyan");
    shell.classList.toggle("subs-color-green", subsColor === "green");
    renderSeg(
      subsSizeEl,
      [
        { value: "s", label: t("player.size_small", "Small") },
        { value: "m", label: t("player.size_normal", "Normal") },
        { value: "l", label: t("player.size_large", "Large") },
      ],
      subsSize,
      (value) => {
        subsSize = value;
        setGlobalPref(PLAYER_PREF.subsSize, value);
        applySubsAppearance();
      }
    );
    renderSeg(
      subsBgEl,
      [
        { value: "off", label: t("player.bg_off", "Outline") },
        { value: "dim", label: t("player.bg_dim", "Dim") },
        { value: "solid", label: t("player.bg_solid", "Solid") },
      ],
      subsBg,
      (value) => {
        subsBg = value;
        setGlobalPref(PLAYER_PREF.subsBg, value);
        applySubsAppearance();
      }
    );
    renderSeg(
      subsColorEl,
      [
        { value: "white", label: t("player.color_white", "White") },
        { value: "yellow", label: t("player.color_yellow", "Yellow") },
        { value: "cyan", label: t("player.color_cyan", "Cyan") },
        { value: "green", label: t("player.color_green", "Green") },
      ],
      subsColor,
      (value) => {
        subsColor = value;
        setGlobalPref(PLAYER_PREF.subsColor, value);
        applySubsAppearance();
        restartJassub();
      }
    );
    renderSeg(
      subsPosEl,
      [
        { value: "low", label: t("player.position_low", "Low") },
        { value: "standard", label: t("player.position_standard", "Standard") },
        { value: "raised", label: t("player.position_raised", "Raised") },
      ],
      subsPos,
      (value) => {
        subsPos = value;
        setGlobalPref(PLAYER_PREF.subsPos, value);
        applySubsCues();
      }
    );
    updateSubsDelayUI();
  }

  function setRate(rate) {
    video.playbackRate = rate;
    setGlobalPref(PLAYER_PREF.rate, rate);
    renderSpeedMenu();
  }

  function applyRate() {
    const stored = parseFloat(getGlobalPref(PLAYER_PREF.rate));
    const rate =
      Number.isFinite(stored) && stored >= 0.25 && stored <= 4 ? stored : 1;
    video.defaultPlaybackRate = rate;
    video.playbackRate = rate;
    renderSpeedMenu();
  }

  function renderSpeedMenu() {
    speedList.innerHTML = "";
    SPEEDS.forEach((rate) => {
      const label =
        rate === 1 ? t("player.speed_normal", "Normal") : `${rate}x`;
      speedList.appendChild(
        menuItem(
          label,
          Math.abs(video.playbackRate - rate) < 0.01,
          () => setRate(rate)
        )
      );
    });
  }

  function togglePlay() {
    if (video.paused || video.ended) {
      video.play().catch(() => {});
    } else {
      video.pause();
    }
  }

  function seekTo(seconds) {
    const duration = Number.isFinite(video.duration) ? video.duration : 0;
    if (!duration) return;
    video.currentTime = Math.max(0, Math.min(duration, seconds));
    updateSeek();
  }

  function seekBy(delta) {
    seekTo((video.currentTime || 0) + delta);
  }

  function updateBuffer() {
    const duration = Number.isFinite(video.duration) ? video.duration : 0;
    if (!duration || !video.buffered || !video.buffered.length) {
      seekBuffer.style.width = "0%";
      return;
    }
    let end = 0;
    for (let i = 0; i < video.buffered.length; i += 1) {
      end = Math.max(end, video.buffered.end(i));
    }
    seekBuffer.style.width = `${Math.min(100, (end / duration) * 100)}%`;
  }

  function updateSeek() {
    const duration = Number.isFinite(video.duration) ? video.duration : 0;
    const current = Number.isFinite(video.currentTime) ? video.currentTime : 0;
    const pct = duration ? Math.max(0, Math.min(1, current / duration)) * 100 : 0;
    if (!seeking) {
      seekFill.style.width = `${pct}%`;
      seekThumb.style.left = `${pct}%`;
      seekInput.value = String(Math.round(pct * 10));
      curEl.textContent = fmtTime(current);
    }
    seekInput.setAttribute(
      "aria-valuetext",
      `${fmtTime(current)} / ${fmtTime(duration)}`
    );
    durEl.textContent = fmtTime(duration);
    updateBuffer();
  }

  function updateMuteButton() {
    const muted = video.muted || video.volume === 0;
    muteBtn.classList.toggle("is-muted", muted);
    const label = muted
      ? t("player.unmute", "Unmute")
      : t("player.mute", "Mute");
    muteBtn.setAttribute("aria-label", label);
    muteBtn.title = label;
  }

  function applyVolume() {
    const stored = parseFloat(getGlobalPref(PLAYER_PREF.volume));
    video.volume = Number.isFinite(stored)
      ? Math.max(0, Math.min(1, stored))
      : 1;
    video.muted = getGlobalPref(PLAYER_PREF.muted) === "1";
    volumeInput.value = String(video.volume);
    updateMuteButton();
  }

  function setVolume(value) {
    const volume = Math.max(0, Math.min(1, value));
    video.volume = volume;
    if (volume > 0) video.muted = false;
    volumeInput.value = String(volume);
    setGlobalPref(PLAYER_PREF.volume, volume);
    setGlobalPref(PLAYER_PREF.muted, video.muted ? "1" : "0");
    updateMuteButton();
  }

  function fullscreenElement() {
    return (
      document.fullscreenElement || document.webkitFullscreenElement || null
    );
  }

  function nativeFullscreenApi() {
    const api = window.pywebview && window.pywebview.api;
    if (!api || typeof api.toggle_native_fullscreen !== "function") return null;
    return api;
  }

  function setFullscreenVisual(active) {
    shell.classList.toggle("is-fullscreen", active);
    document.body.classList.toggle("player-fullscreen", active);
    const label = active
      ? t("player.exit_fullscreen", "Exit fullscreen")
      : t("player.fullscreen", "Fullscreen");
    fullBtn.setAttribute("aria-label", label);
    fullBtn.title = label;
  }

  async function syncNativeFullscreen() {
    const api = nativeFullscreenApi();
    if (!api || typeof api.native_fullscreen !== "function") return;
    try {
      nativeFullscreen = Boolean(await api.native_fullscreen());
      setFullscreenVisual(nativeFullscreen);
    } catch (_) {}
  }

  async function toggleFullscreen() {
    if (fullscreenElement()) {
      if (document.exitFullscreen) {
        const result = document.exitFullscreen();
        if (result && typeof result.catch === "function") result.catch(() => {});
      } else if (document.webkitExitFullscreen) {
        document.webkitExitFullscreen();
      }
      return;
    }

    const api = nativeFullscreenApi();
    if (nativeFullscreen) {
      if (!api) {
        nativeFullscreen = false;
        setFullscreenVisual(false);
        return;
      }
      try {
        nativeFullscreen = Boolean(await api.toggle_native_fullscreen());
        setFullscreenVisual(nativeFullscreen);
      } catch (_) {
        // Keep the current state: the desktop window is still fullscreen.
      }
      return;
    }

    if (api) {
      try {
        nativeFullscreen = Boolean(await api.toggle_native_fullscreen());
        setFullscreenVisual(nativeFullscreen);
        return;
      } catch (_) {
        // Fall through to the browser API if the native call fails.
      }
    }

    const request = shell.requestFullscreen || shell.webkitRequestFullscreen;
    if (request) {
      const result = request.call(shell);
      if (result && typeof result.catch === "function") result.catch(() => {});
      return;
    }
    if (video.webkitEnterFullscreen) video.webkitEnterFullscreen();
  }

  function updateFullscreenState() {
    setFullscreenVisual(fullscreenElement() === shell || nativeFullscreen);
  }

  function togglePip() {
    if (
      !document.pictureInPictureEnabled ||
      typeof video.requestPictureInPicture !== "function"
    ) {
      return;
    }
    const active = document.pictureInPictureElement;
    const action = active
      ? document.exitPictureInPicture()
      : video.requestPictureInPicture();
    if (action && typeof action.catch === "function") action.catch(() => {});
  }

  function closeMenus() {
    menuOpen = null;
    subsMenu.hidden = true;
    settingsMenu.hidden = true;
    shortcutsMenu.hidden = true;
    ccBtn.setAttribute("aria-expanded", "false");
    settingsBtn.setAttribute("aria-expanded", "false");
    helpBtn.setAttribute("aria-expanded", "false");
    shell.classList.remove("menu-open");
    poke();
  }

  function toggleMenu(menu, button) {
    const willOpen = menu.hidden;
    closeMenus();
    if (!willOpen) return;
    menuOpen = menu;
    menu.hidden = false;
    button.setAttribute("aria-expanded", "true");
    shell.classList.add("menu-open");
    shell.classList.remove("is-idle");
    clearTimeout(hideTimer);
  }

  function showControls() {
    shell.classList.remove("is-idle");
  }

  function poke() {
    showControls();
    clearTimeout(hideTimer);
    if (!video.paused && !video.ended && !menuOpen) {
      hideTimer = setTimeout(() => {
        if (!video.paused && !menuOpen) shell.classList.add("is-idle");
      }, 2500);
    }
  }

  function updatePlayState() {
    const playing = !video.paused && !video.ended;
    shell.classList.toggle("is-playing", playing);
    const label = playing
      ? t("player.pause", "Pause")
      : t("player.play", "Play");
    playBtn.setAttribute("aria-label", label);
    playBtn.title = label;
    centerBtn.setAttribute("aria-label", label);
    centerBtn.title = label;
    if (playing) {
      poke();
    } else {
      clearTimeout(hideTimer);
      showControls();
    }
  }

  function cycleSubtitles() {
    if (selectedSubIndex) {
      chooseSubtitle("");
      return;
    }
    const pref = getPref("subs");
    const match =
      subtitleTracks.find((track) => String(track.index) === pref) ||
      subtitleTracks.find((track) => track.default) ||
      subtitleTracks[0];
    if (match) chooseSubtitle(String(match.index));
  }

  function initPlayer() {
    subsSize = getGlobalPref(PLAYER_PREF.subsSize) || "m";
    subsBg = getGlobalPref(PLAYER_PREF.subsBg) || "solid";
    subsColor = getGlobalPref(PLAYER_PREF.subsColor) || "white";
    subsPos = getGlobalPref(PLAYER_PREF.subsPos) || "standard";
    const storedDelay = parseFloat(getPref("subsDelay"));
    subsDelay = Number.isFinite(storedDelay)
      ? Math.max(-5, Math.min(5, Math.round(storedDelay * 10) / 10))
      : 0;
    autoSkip = getGlobalPref(PLAYER_PREF.autoSkip) === "1";
    applySubsAppearance();
    renderSkipMenu();
    applyVolume();
    applyRate();
    updatePlayState();
    updateSeek();
    if (!document.pictureInPictureEnabled) pipBtn.hidden = true;
    syncNativeFullscreen();
    window.addEventListener("pywebviewready", syncNativeFullscreen);

    playBtn.addEventListener("click", togglePlay);
    centerBtn.addEventListener("click", togglePlay);

    video.addEventListener("click", () => {
      clearTimeout(clickTimer);
      clickTimer = setTimeout(togglePlay, 200);
    });
    video.addEventListener("dblclick", () => {
      clearTimeout(clickTimer);
      toggleFullscreen();
    });

    video.addEventListener("play", updatePlayState);
    video.addEventListener("pause", updatePlayState);
    video.addEventListener("ended", updatePlayState);
    video.addEventListener("timeupdate", updateSeek);
    video.addEventListener("timeupdate", updateSkipButton);
    video.addEventListener("seeked", updateSkipButton);
    video.addEventListener("durationchange", updateSeek);
    video.addEventListener("progress", updateBuffer);
    video.addEventListener("loadedmetadata", () => {
      applyRate();
      updateSeek();
      const item = flatEpisodes[currentIndex];
      if (item) loadSkipTimes(item.season, item.episode, video.duration);
      updateSkipButton();
    });
    video.addEventListener("ratechange", renderSpeedMenu);
    video.addEventListener("volumechange", () => {
      volumeInput.value = String(video.volume);
      updateMuteButton();
    });

    muteBtn.addEventListener("click", () => {
      video.muted = !video.muted;
      setGlobalPref(PLAYER_PREF.muted, video.muted ? "1" : "0");
      updateMuteButton();
    });
    volumeInput.addEventListener("input", () => {
      setVolume(Number(volumeInput.value));
    });

    seekInput.addEventListener("input", () => {
      seeking = true;
      const duration = Number.isFinite(video.duration) ? video.duration : 0;
      const pct = Number(seekInput.value) / 10;
      seekFill.style.width = `${pct}%`;
      seekThumb.style.left = `${pct}%`;
      curEl.textContent = fmtTime((pct / 100) * duration);
    });
    seekInput.addEventListener("change", () => {
      const duration = Number.isFinite(video.duration) ? video.duration : 0;
      const pct = Number(seekInput.value) / 10;
      if (duration) video.currentTime = (pct / 100) * duration;
      seeking = false;
      updateSeek();
    });
    seekInput.addEventListener("pointercancel", () => {
      seeking = false;
      updateSeek();
    });

    seek.addEventListener("pointermove", (event) => {
      const duration = Number.isFinite(video.duration) ? video.duration : 0;
      const rect = seek.getBoundingClientRect();
      if (!rect.width) return;
      const ratio = Math.max(
        0,
        Math.min(1, (event.clientX - rect.left) / rect.width)
      );
      seekTip.hidden = false;
      seekTip.textContent = fmtTime(ratio * duration);
      seekTip.style.left = `${ratio * 100}%`;
    });
    seek.addEventListener("pointerleave", () => {
      seekTip.hidden = true;
    });

    ccBtn.addEventListener("click", (event) => {
      event.stopPropagation();
      renderSubsMenu();
      toggleMenu(subsMenu, ccBtn);
    });
    subsDelayMinus.addEventListener("click", () => shiftSubsDelay(-0.1));
    subsDelayPlus.addEventListener("click", () => shiftSubsDelay(0.1));
    subsDelayReset.addEventListener("click", () => setSubsDelay(0));
    settingsBtn.addEventListener("click", (event) => {
      event.stopPropagation();
      renderSpeedMenu();
      renderAudioMenu();
      renderSkipMenu();
      toggleMenu(settingsMenu, settingsBtn);
    });
    nextBtn.addEventListener("click", playNext);
    helpBtn.addEventListener("click", (event) => {
      event.stopPropagation();
      toggleMenu(shortcutsMenu, helpBtn);
    });
    pipBtn.addEventListener("click", togglePip);
    fullBtn.addEventListener("click", toggleFullscreen);
    skipBtn.addEventListener("click", () => {
      if (activeSkip) skipInterval(activeSkip);
    });

    document.addEventListener("fullscreenchange", updateFullscreenState);
    document.addEventListener("webkitfullscreenchange", updateFullscreenState);

    document.addEventListener("click", (event) => {
      if (!menuOpen) return;
      if (menuOpen.contains(event.target)) return;
      if (event.target.closest("#wpCc, #wpSettings")) return;
      closeMenus();
    });

    shell.addEventListener("pointermove", poke);
    shell.addEventListener("pointerleave", () => {
      if (!video.paused && !menuOpen) shell.classList.add("is-idle");
    });
    shell.addEventListener("focusin", showControls);
    shell.addEventListener("touchstart", poke, { passive: true });

    document.addEventListener("keydown", (event) => {
      if (document.body.dataset.modal === "open") return;
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      const target = event.target;
      const tag = target && target.tagName ? target.tagName.toLowerCase() : "";
      if (
        tag === "input" ||
        tag === "select" ||
        tag === "textarea" ||
        (target && target.isContentEditable)
      ) {
        return;
      }
      const key = event.key;
      if (key === "Escape") {
        if (menuOpen) {
          closeMenus();
          event.preventDefault();
          return;
        }
        if (nativeFullscreen) {
          toggleFullscreen();
          event.preventDefault();
          return;
        }
      }
      if (key === "?" || key === "/") {
        toggleMenu(shortcutsMenu, helpBtn);
        event.preventDefault();
        return;
      }
      if (tag === "button") return;
      switch (key) {
        case " ":
        case "k":
        case "K":
          togglePlay();
          event.preventDefault();
          break;
        case "ArrowLeft":
          seekBy(-5);
          event.preventDefault();
          break;
        case "ArrowRight":
          seekBy(5);
          event.preventDefault();
          break;
        case "j":
        case "J":
          seekBy(-10);
          event.preventDefault();
          break;
        case "l":
        case "L":
          seekBy(10);
          event.preventDefault();
          break;
        case "ArrowUp":
          setVolume(video.volume + 0.05);
          event.preventDefault();
          break;
        case "ArrowDown":
          setVolume(video.volume - 0.05);
          event.preventDefault();
          break;
        case "m":
        case "M":
          muteBtn.click();
          event.preventDefault();
          break;
        case "f":
        case "F":
          toggleFullscreen();
          event.preventDefault();
          break;
        case "c":
        case "C":
          cycleSubtitles();
          event.preventDefault();
          break;
        case "n":
        case "N":
          playNext();
          event.preventDefault();
          break;
        case "[":
          shiftSubsDelay(-0.1);
          event.preventDefault();
          break;
        case "]":
          shiftSubsDelay(0.1);
          event.preventDefault();
          break;
        default:
          break;
      }
    });
  }

  seasonSelect.addEventListener("change", () => {
    const chapter = seasonSelect.value;
    activeSeason = chapter;
    const first = flatEpisodes.find((item) => item.season === chapter && item.is_video);
    if (first) play(first.season, first.episode, flatEpisodes.indexOf(first));
  });

  playAll.addEventListener("click", () => {
    const first = flatEpisodes.find((item) => item.is_video);
    if (first) play(first.season, first.episode, flatEpisodes.indexOf(first));
  });

  video.addEventListener("ended", () => {
    setBuffering(false);
    if (streamJob || !autoNext.checked) return;
    playNext();
  });

  deleteTitle.addEventListener("click", async () => {
    const folders = (details && details.folders) || [folder];
    const name =
      (details && details.title) || (titleEl.textContent !== "..." ? titleEl.textContent : folder);
    const suffix =
      folders.length > 1
        ? t("library.confirm_folders", " This removes {count} folders.", {
            count: folders.length,
          })
        : "";
    const message =
      t("library.confirm_title", 'Really delete all of "{name}"?', { name }) + suffix;
    if (!window.confirm(message)) return;
    try {
      await apiSend("/api/library/delete", "POST", {
        folders,
        ...(pathId ? { custom_path_id: pathId } : {}),
        ...(langFolder ? { lang_folder: langFolder } : {}),
      });
      window.location.href = "/library";
    } catch (error) {
      showToast(error.message);
    }
  });

  async function boot() {
    if (!folder) {
      episodesEl.innerHTML = `<div class="empty-state">${esc(t("library.no_titles", "This folder is empty."))}</div>`;
      return;
    }
    await loadTitle();

    const meta = await apiFetch(
      `/api/library/meta?folder=${encodeURIComponent(folder)}${locationQuery() ? `&${locationQuery()}` : ""}`
    ).catch(() => null);
    renderMeta(meta);

    await resumeFromUrl();
  }

  initPlayer();
  boot();
})();
