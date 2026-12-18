/* Home page: unified Discover, search, automatic source fallback and the download modal. */

(function () {
  const el = (id) => document.getElementById(id);

  const searchInput = el("searchInput");
  const searchBtn = el("searchBtn");
  const resultsGrid = el("results");
  const discoverKindList = el("discoverKindList");
  const discoverGenreBar = el("discoverGenreBar");
  const discoverGenreList = el("discoverGenreList");
  const discoverTagBar = el("discoverTagBar");
  const discoverTagList = el("discoverTagList");
  const discoverMore = el("discoverMore");
  const discoverMoreBtn = el("discoverMoreBtn");
  const discoverOverlay = el("discoverOverlay");
  const discoverBody = el("discoverBody");

  const seriesOverlay = el("seriesOverlay");
  const seriesLoading = el("seriesLoading");
  const seriesContent = el("seriesContent");
  const seriesSourceRow = el("seriesSourceRow");
  const seriesSource = el("seriesSource");
  const changeSourceBtn = el("changeSourceBtn");
  const sourcePicker = el("sourcePicker");
  const sourceOptions = el("sourceOptions");
  const languageSelect = el("languageSelect");
  const providerSelect = el("providerSelect");
  const customPathRow = el("customPathRow");
  const customPathSelect = el("customPathSelect");
  const autosyncRow = el("autosyncRow");
  const autosyncExclude = el("autosyncExclude");
  const accordion = el("seasonAccordion");
  const episodeSpinner = el("episodeSpinner");
  const selectAll = el("selectAll");
  const downloadSelectedBtn = el("downloadSelectedBtn");
  const downloadAllBtn = el("downloadAllBtn");

  const SCRAPE_TIMEOUT_MS = 60000;
  const SOURCE_ORDER = ["reanime", "nineanime", "miruro"];

  const LANGUAGE_BADGES = {
    "English Sub": { flags: ["jp", "gb"], text: "Sub", css: "badge-english-sub" },
    "English Dub": { flags: ["gb"], text: "Dub", css: "badge-english-dub" },
    "Indonesian Sub": { flags: ["jp"], text: "Sub", css: "badge-english-sub" },
    Japanese: { flags: ["jp"], text: "Dub", css: "badge-english-dub" }
  };

  const DISCOVER_GENRES = [
    "Action", "Adventure", "Comedy", "Drama", "Ecchi", "Fantasy",
    "Horror", "Mahou Shoujo", "Mecha", "Music", "Mystery", "Psychological",
    "Romance", "Sci-Fi", "Slice of Life", "Sports", "Supernatural", "Thriller"
  ];
  const DISCOVER_TAGS = [
    "Isekai", "Reincarnation", "Detective", "Vampire", "Zombie", "Cyberpunk",
    "Female Protagonist", "Male Protagonist", "Super Power", "Space",
    "Survival", "Dystopian", "Post-Apocalyptic", "Tragedy", "Military",
    "School", "Magic", "Historical", "Educational", "Found Family", "Gore",
    "Boys' Love", "Yuri", "Cute Girls Doing Cute Things", "Otaku Culture",
    "Cosplay", "Idol", "Food", "Travel", "Photography", "School Club",
    "Martial Arts", "Boxing", "Cycling", "Baseball", "Football", "Tennis",
    "Swimming", "Camping", "Fishing", "Astronomy", "Writing", "Fashion",
    "Robots", "Artificial Intelligence", "Gambling", "Shogi", "Poker",
    "Mafia", "Yakuza", "Religion", "Cult"
  ];

  const discover = {
    kind: "trending",
    genre: "",
    tag: "",
    page: 1,
    hasNext: false,
    loading: false,
    requestId: 0,
    items: []
  };

  let downloadedFolders = [];
  let seriesSite = "nineanime";
  let discoverContext = null;

  const isEnabledSite = (site) => (window.ENABLED_SITES || []).includes(site);
  const enabledSourceOrder = () => SOURCE_ORDER.filter(isEnabledSite);
  const siteLabel = (site) => (window.SITE_LABELS || {})[site] || site;

  /* This has to stay the same rule as folder_matches_title on the server, or
     the badge on a card and the ticks inside it end up disagreeing. */
  const DECORATION_OPENERS = "([{";
  const DECORATION_SEPARATORS = "-\u2013\u2014_~.";

  function normalizeTitle(value) {
    return decodeEntities(value || "")
      .replace(/[\u2018\u2019]/g, "'")
      .replace(/[\u201C\u201D]/g, '"')
      .replace(/[<>:"/\\|?*]/g, "")
      .toLowerCase()
      .replace(/\s+/g, " ")
      .trim();
  }

  function isDecoration(rest) {
    if (!rest) return true;
    if (DECORATION_OPENERS.includes(rest[0])) return true;
    if (DECORATION_SEPARATORS.includes(rest[0])) {
      const tail = rest.slice(1).trimStart();
      return Boolean(tail) && (/[0-9]/.test(tail[0]) || DECORATION_OPENERS.includes(tail[0]));
    }
    return false;
  }

  function isDownloaded(title) {
    const normalized = normalizeTitle(title);
    if (!normalized) return false;
    return downloadedFolders.some((folder) => {
      const name = normalizeTitle(folder);
      if (!name.startsWith(normalized)) return false;
      return isDecoration(name.slice(normalized.length).trimStart());
    });
  }

  async function loadDownloadedFolders() {
    try {
      const data = await apiFetch("/api/downloaded-folders");
      downloadedFolders = data.folders || [];
    } catch (e) {
      downloadedFolders = [];
    }
  }

  /* ===== Discover ===== */
  function renderDiscoverGenres() {
    discoverGenreBar.hidden = !DISCOVER_GENRES.length;
    discoverGenreList.innerHTML = DISCOVER_GENRES
      .map(
        (genre) =>
          `<button type="button" class="genre-chip" role="listitem" data-genre="${esc(genre)}">${esc(genre)}</button>`
      )
      .join("");
    discoverGenreList
      .querySelectorAll(".genre-chip")
      .forEach((chip) => chip.classList.toggle("active", chip.dataset.genre === discover.genre));
  }

  function renderDiscoverTags() {
    discoverTagBar.hidden = !DISCOVER_TAGS.length;
    discoverTagList.innerHTML = DISCOVER_TAGS
      .map(
        (tag) =>
          `<button type="button" class="genre-chip" role="listitem" data-tag="${esc(tag)}">${esc(tag)}</button>`
      )
      .join("");
    discoverTagList
      .querySelectorAll(".genre-chip")
      .forEach((chip) => chip.classList.toggle("active", chip.dataset.tag === discover.tag));
  }

  function discoverCard(item) {
    const title = item.title || item.title_romaji || "";
    const meta = [item.year, item.score ? `★ ${item.score}` : ""]
      .filter(Boolean)
      .join(" · ");
    const subtitle = (item.genres || []).slice(0, 2).join(", ");
    const reanime = item.reanime_id
      ? `<span class="discover-source-badge">${esc(t("myanime.on_reanime", "Re:Anime"))}</span>`
      : "";
    return `
      <div class="poster-card" data-anilist="${item.anilist_id}"
        data-reanime="${esc(item.reanime_id || "")}">
        ${reanime}
        <img src="${esc(item.cover || "")}" alt="" loading="lazy" onerror="this.style.display='none'" />
        <div class="info">
          <div class="title" title="${esc(title)}">${esc(title)}</div>
          ${subtitle ? `<div class="subtitle">${esc(subtitle)}</div>` : ""}
          ${meta ? `<div class="subtitle">${esc(meta)}</div>` : ""}
        </div>
      </div>`;
  }

  async function loadDiscover(reset) {
    if (!reset && discover.loading) return;
    const requestId = ++discover.requestId;
    discover.loading = true;
    if (reset) {
      discover.page = 1;
      discover.items = [];
      resultsGrid.innerHTML = `<div class="empty-state">${t("common.loading", "Loading...")}</div>`;
      discoverMore.hidden = true;
    }
    discoverMoreBtn.disabled = true;
    const params = new URLSearchParams({
      kind: discover.kind,
      page: String(discover.page)
    });
    if (discover.genre) params.set("genre", discover.genre);
    if (discover.tag) params.set("tag", discover.tag);
    const query = searchInput.value.trim();
    if (query) params.set("q", query);
    try {
      const data = await apiFetch(`/api/discover?${params.toString()}`);
      if (requestId !== discover.requestId) return;
      const before = discover.items.length;
      discover.items = discover.items.concat(data.results || []);
      discover.hasNext = Boolean(data.has_next);
      discover.page = Number(data.page || discover.page) + (data.has_next ? 1 : 0);
      if (!discover.items.length) {
        resultsGrid.innerHTML = `<div class="empty-state">${t("index.no_results", "No results found.")}</div>`;
      } else if (reset) {
        resultsGrid.innerHTML = `<div class="browse-grid">${discover.items.map(discoverCard).join("")}</div>`;
      } else {
        const fresh = discover.items.slice(before);
        const grid = resultsGrid.querySelector(".browse-grid");
        if (grid) {
          grid.insertAdjacentHTML("beforeend", fresh.map(discoverCard).join(""));
        } else {
          resultsGrid.innerHTML = `<div class="browse-grid">${discover.items.map(discoverCard).join("")}</div>`;
        }
      }
      discoverMore.hidden = !discover.hasNext;
    } catch (error) {
      if (requestId !== discover.requestId) return;
      if (reset) {
        resultsGrid.innerHTML = `<div class="empty-state" role="alert">${esc(error.message)}</div>`;
        discoverMore.hidden = true;
      }
    } finally {
      if (requestId === discover.requestId) {
        discover.loading = false;
        discoverMoreBtn.disabled = false;
      }
    }
  }

  function openDiscoverDetails(anilistId, reanimeId) {
    discoverContext = null;
    discoverBody.innerHTML = `<div class="empty-state">${t("common.loading", "Loading...")}</div>`;
    openModal("discoverOverlay");
    const query = reanimeId ? `?reanime_id=${encodeURIComponent(reanimeId)}` : "";
    apiFetch(`/api/discover/anime/${anilistId}${query}`)
      .then((item) => {
        if (!discoverOverlay.classList.contains("open")) return;
        renderDiscoverDetails(item);
      })
      .catch((error) => {
        discoverBody.textContent = error.message;
      });
  }

  function buildDiscoverContext(item) {
    const titles = [];
    const push = (value) => {
      const clean = String(value || "").trim();
      if (!clean) return;
      const normalized = normalizeTitle(clean);
      if (!titles.some((title) => normalizeTitle(title) === normalized)) {
        titles.push(clean);
      }
    };
    push(item.title);
    push(item.title_romaji);
    if (item.reanime) push(item.reanime.title);
    return {
      title: item.title || "",
      titleRomaji: item.title_romaji || "",
      reanime: item.reanime || null,
      titles
    };
  }

  async function searchSourceForTitles(site, titles) {
    let fallback = null;
    const wanted = new Set(titles.map(normalizeTitle).filter(Boolean));
    for (const keyword of titles) {
      try {
        const data = await apiSend("/api/search", "POST", { keyword, site }, {
          timeoutMs: SCRAPE_TIMEOUT_MS
        });
        const results = data.results || [];
        if (!results.length) continue;
        const exact = results.find((result) => wanted.has(normalizeTitle(result.title)));
        if (exact) return { site, url: exact.url, exact: true };
        if (!fallback) fallback = { site, url: results[0].url, exact: false };
      } catch (error) {
        /* try the next spelling or source */
      }
    }
    return fallback;
  }

  async function resolveDownloadSource(context) {
    const enabled = enabledSourceOrder();
    if (enabled.includes("reanime") && context.reanime && context.reanime.url) {
      return { site: "reanime", url: context.reanime.url, exact: true };
    }
    let fallback = null;
    for (const site of enabled) {
      if (site === "reanime") continue;
      const source = await searchSourceForTitles(site, context.titles);
      if (source && source.exact) return source;
      if (source && !fallback) fallback = source;
    }
    return fallback;
  }

  function renderDiscoverDetails(item) {
    const title = item.title || item.title_romaji || "";
    const reanime = item.reanime || null;
    const metaLine = [
      item.year,
      item.format,
      item.status ? String(item.status).toLowerCase() : "",
      item.score ? `★ ${item.score}` : "",
      item.episodes ? `${item.episodes} ${t("library.episodes", "ep")}` : ""
    ]
      .filter(Boolean)
      .join(" · ");
    const availability = [];
    if (reanime) {
      availability.push(
        `<span class="discover-availability-label">${esc(
          t("myanime.available_reanime", "Available on Re:Anime")
        )}</span>`
      );
      if (Number(reanime.subbed) > 0) {
        availability.push(
          `<span>${esc(`${reanime.subbed} ${t("myanime.subbed", "sub")}`)}</span>`
        );
      }
      if (Number(reanime.dubbed) > 0) {
        availability.push(
          `<span>${esc(`${reanime.dubbed} ${t("myanime.dubbed", "dub")}`)}</span>`
        );
      }
    }
    const locallyDownloaded = isDownloaded(title);
    discoverBody.innerHTML = `
      <div class="series-header">
        <img id="discoverPoster" alt="" ${item.cover ? `src="${esc(item.cover)}"` : ""} />
        <div class="series-meta">
          <h2>${esc(title)}</h2>
          <div class="series-genres">${esc((item.genres || []).join(", "))}</div>
          <div class="series-year">${esc(metaLine)}</div>
          ${availability.length ? `<div class="discover-availability">${availability.join("")}</div>` : ""}
          <div class="series-desc">${esc(item.description || "")}</div>
          <div class="discover-auto-note">${esc(
            t("myanime.auto_source", "Source is chosen automatically when you download.")
          )}</div>
        </div>
      </div>
      <div class="modal-actions">
        ${locallyDownloaded ? `<button class="btn btn-secondary" data-discover-watch>${t("myanime.watch_library", "Watch in library")}</button>` : ""}
        <button class="btn btn-primary" data-discover-download>${t("index.download_selected", "Download")}</button>
      </div>`;
    const watchBtn = discoverBody.querySelector("[data-discover-watch]");
    if (watchBtn) {
      watchBtn.addEventListener("click", () => {
        window.location.href = `/library?folder=${encodeURIComponent(title)}`;
      });
    }
    const downloadBtn = discoverBody.querySelector("[data-discover-download]");
    downloadBtn.addEventListener("click", async () => {
      if (downloadBtn.disabled) return;
      const label = downloadBtn.textContent;
      downloadBtn.disabled = true;
      downloadBtn.textContent = t("index.finding_source", "Finding source...");
      const context = buildDiscoverContext(item);
      try {
        const source = await resolveDownloadSource(context);
        if (!source) {
          throw new Error(t("index.no_source_found", "No enabled source has this title."));
        }
        discoverContext = context;
        closeModal("discoverOverlay");
        await openSeries(source.url, source.site, context);
      } catch (error) {
        showToast(error.message);
        downloadBtn.disabled = false;
        downloadBtn.textContent = label;
      }
    });
  }

  /* ===== Source fallback / override ===== */
  function renderSourceRow() {
    const sites = enabledSourceOrder();
    if (!discoverContext || sites.length <= 1) {
      seriesSourceRow.hidden = true;
      sourcePicker.hidden = true;
      changeSourceBtn.setAttribute("aria-expanded", "false");
      return;
    }
    seriesSourceRow.hidden = false;
    seriesSource.textContent = `${t("index.source", "Source")}: ${siteLabel(seriesSite)}`;
    changeSourceBtn.hidden = false;
    changeSourceBtn.setAttribute("aria-expanded", "false");
    sourcePicker.hidden = true;
    sourceOptions.innerHTML = sites
      .map(
        (site) =>
          `<button type="button" class="genre-chip${site === seriesSite ? " active" : ""}" role="listitem"
            data-source="${esc(site)}">${esc(siteLabel(site))}</button>`
      )
      .join("");
  }

  async function resolveSourceForSite(site, context) {
    if (site === "reanime" && context.reanime && context.reanime.url) {
      return { site, url: context.reanime.url };
    }
    return searchSourceForTitles(site, context.titles);
  }

  if (changeSourceBtn) {
    changeSourceBtn.addEventListener("click", () => {
      const show = sourcePicker.hidden;
      sourcePicker.hidden = !show;
      changeSourceBtn.setAttribute("aria-expanded", String(show));
    });
  }

  if (sourceOptions) {
    sourceOptions.addEventListener("click", async (event) => {
      const button = event.target.closest("[data-source]");
      if (!button || !discoverContext) return;
      const site = button.dataset.source;
      if (site === seriesSite) {
        sourcePicker.hidden = true;
        changeSourceBtn.setAttribute("aria-expanded", "false");
        return;
      }
      button.disabled = true;
      try {
        const source = await resolveSourceForSite(site, discoverContext);
        if (!source) {
          throw new Error(t("index.no_results_on_source", "No results on that source."));
        }
        await openSeries(source.url, site, discoverContext);
      } catch (error) {
        showToast(error.message);
        button.disabled = false;
      }
    });
  }

  /* ===== Series modal ===== */
  let openToken = 0;
  let seriesUrl = "";
  let seriesTitle = "";
  let seasons = [];
  let episodeCache = {};
  let episodeLoads = {};
  let availableProviders = null;

  async function loadCustomPaths(site) {
    let paths = [];
    try {
      const data = await apiFetch("/api/custom-paths");
      if (site !== seriesSite) return;
      paths = data.paths || [];
    } catch (e) {
      if (site !== seriesSite) return;
      paths = [];
    }

    customPathRow.hidden = paths.length === 0;
    customPathSelect.innerHTML = `<option value="">${t("index.default", "Default")}</option>`;
    paths.forEach((path) => {
      const option = document.createElement("option");
      option.value = String(path.id);
      option.textContent = path.name;
      customPathSelect.appendChild(option);
    });

    // Pre-select a path that was marked as the default for this site
    const preferred = paths.find((path) =>
      (path.default_sites || "").split(",").includes(site)
    );
    customPathSelect.value = preferred ? String(preferred.id) : "";
  }

  // Skeleton while loading, real content only once everything is in
  function showSkeleton(loading) {
    seriesLoading.hidden = !loading;
    seriesContent.hidden = loading;
  }

  function resetModal() {
    el("seriesPoster").removeAttribute("src");
    el("seriesTitle").textContent = "";
    el("seriesGenres").textContent = "";
    el("seriesYear").textContent = "";
    el("seriesDesc").textContent = "";
    seriesSource.textContent = "";
    sourceOptions.innerHTML = "";
    sourcePicker.hidden = true;
    changeSourceBtn.setAttribute("aria-expanded", "false");
    accordion.innerHTML = "";
    selectAll.checked = false;
    episodeCache = {};
    episodeLoads = {};
    availableProviders = null;
  }

  function rebuildLanguageOptions() {
    const languages = (
      window.SITE_LANGUAGES[seriesSite] || window.SITE_LANGUAGES.nineanime || []
    ).filter((language) => !(window.ENGLISH_SUB_DISABLED && language === "English Sub"));
    languageSelect.innerHTML = languages
      .map((language) => `<option value="${esc(language)}">${esc(language)}</option>`)
      .join("");
    if (languages.includes(window.DEFAULT_LANGUAGE)) {
      languageSelect.value = window.DEFAULT_LANGUAGE;
    }
  }

  function fillProviderSelect(providers) {
    providerSelect.innerHTML = providers
      .map((name) => `<option value="${esc(name)}">${esc(name)}</option>`)
      .join("");
    providerSelect.value = providers.includes("VOE") ? "VOE" : providers[0] || "";
  }

  function updateProviderSelect() {
    const forLanguage = availableProviders && availableProviders[languageSelect.value];
    if (forLanguage && forLanguage.length) {
      fillProviderSelect(forLanguage);
    } else {
      fillProviderSelect(window.STATIC_PROVIDERS);
    }
  }

  // Hide language options the title does not actually offer. The probe only
  // sees the first episode, so this can be switched off in the settings.
  function restrictLanguages() {
    if (!availableProviders || window.SHOW_ALL_LANGUAGES) return;
    const offered = Object.keys(availableProviders);
    if (!offered.length) return;

    const previous = languageSelect.value;
    Array.from(languageSelect.options).forEach((option) => {
      option.hidden = !offered.includes(option.value);
    });

    const visible = Array.from(languageSelect.options).filter((option) => !option.hidden);
    if (visible.length && !visible.some((option) => option.value === previous)) {
      languageSelect.value = visible[0].value;
    }
  }

  async function fetchProviders(episodeUrl) {
    try {
      const data = await apiFetch(`/api/providers?url=${encodeURIComponent(episodeUrl)}`, {
        timeoutMs: SCRAPE_TIMEOUT_MS
      });
      availableProviders = data.providers || null;
      restrictLanguages();
      updateProviderSelect();
    } catch (e) {
      // keep the static provider list when the probe fails
    }
  }

  languageSelect.addEventListener("change", updateProviderSelect);

  async function openSeries(url, site, context = null) {
    if (context) discoverContext = context;
    seriesSite = site || enabledSourceOrder()[0] || "nineanime";
    const token = ++openToken;
    seriesUrl = url;
    seriesTitle = "";
    resetModal();
    showSkeleton(true);
    renderSourceRow();
    openModal("seriesOverlay");

    rebuildLanguageOptions();
    fillProviderSelect(window.STATIC_PROVIDERS);
    loadCustomPaths(seriesSite);
    loadAutosyncExclusion(url);

    try {
      const [series, seasonData] = await Promise.all([
        apiFetch(`/api/series?url=${encodeURIComponent(url)}`, { timeoutMs: SCRAPE_TIMEOUT_MS }),
        apiFetch(`/api/seasons?url=${encodeURIComponent(url)}`, { timeoutMs: SCRAPE_TIMEOUT_MS })
      ]);
      if (token !== openToken) return;

      seriesTitle = series.title || "Unknown";
      el("seriesTitle").innerHTML = `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(seriesTitle)}</a>`;
      if (series.poster_url) el("seriesPoster").src = series.poster_url;
      el("seriesGenres").textContent = (series.genres || []).join(", ");
      el("seriesYear").textContent = series.release_year || "";
      el("seriesDesc").textContent = series.description || "";

      seasons = seasonData.seasons || [];
      // Wait for the first season's episodes so the list is populated on reveal
      const firstEpisodes = await buildAccordion(token);
      if (token !== openToken) return;

      // The provider probe narrows the language/provider selects, so resolve it
      // before revealing or the dropdowns would visibly change afterwards
      if (firstEpisodes.length) {
        await fetchProviders(firstEpisodes[0].url);
        if (token !== openToken) return;
      }

      showSkeleton(false);
    } catch (error) {
      if (token !== openToken) return;
      showSkeleton(false);
      // Leaving the modal blank would look like a hang
      el("seriesTitle").textContent = t("index.load_failed", "Failed to load title");
      el("seriesDesc").textContent = error.message;
      accordion.innerHTML = "";
      episodeSpinner.classList.remove("active");
      showToast(`${t("index.load_failed", "Failed to load title")}: ${error.message}`);
    }
  }

  // Only meaningful for aniworld titles, that is all Auto-Sync looks at
  async function loadAutosyncExclusion(url) {
    if (!autosyncRow) return;
    autosyncRow.hidden = true;
    if (!window.AUTOSYNC_ENABLED || !url.includes("aniworld.to/")) return;
    try {
      const data = await apiFetch(
        `/api/autosync/excluded?url=${encodeURIComponent(url)}`
      );
      autosyncExclude.checked = Boolean(data.excluded);
      autosyncRow.hidden = false;
    } catch (e) {
      autosyncRow.hidden = true;
    }
  }

  if (autosyncExclude) {
    autosyncExclude.addEventListener("change", async () => {
      try {
        await apiSend("/api/autosync/excluded", "POST", {
          series_url: seriesUrl,
          title: seriesTitle,
          excluded: autosyncExclude.checked
        });
        showToast(
          autosyncExclude.checked
            ? t("index.autosync_excluded", "Excluded from Auto-Sync")
            : t("index.autosync_included", "Included in Auto-Sync again")
        );
      } catch (error) {
        showToast(error.message);
        autosyncExclude.checked = !autosyncExclude.checked;
      }
    });
  }

  function seasonLabel(season, count) {
    const shown = typeof count === "number" ? count : season.episode_count;
    const name = season.are_movies
      ? t("index.movies", "Movies")
      : `${t("index.season", "Season")} ${season.season_number}`;
    return typeof shown === "number" ? `${name} (${shown})` : name;
  }

  // Returns the first season's episodes so the caller can wait for them
  async function buildAccordion(token) {
    accordion.innerHTML = "";
    if (!seasons.length) {
      accordion.innerHTML = `<div class="accordion-message">${t("index.no_episodes", "No episodes available.")}</div>`;
      return [];
    }

    seasons.forEach((season, index) => {
      const section = document.createElement("div");
      section.className = "season-section";
      section.dataset.index = String(index);
      section.innerHTML = `
        <div class="season-header${index === 0 ? " expanded" : ""}">
          <span class="season-label"><span class="arrow">&#9654;</span> ${esc(seasonLabel(season))}</span>
          <label class="checkbox" style="margin:0">
            <input type="checkbox" data-season-all="${index}" />
            <span>${t("index.all", "All")}</span>
          </label>
        </div>
        <div class="season-body${index === 0 ? " expanded" : ""}" id="seasonBody-${index}">
          <div class="accordion-message">${t("index.loading_episodes", "Loading episodes...")}</div>
        </div>`;
      accordion.appendChild(section);
    });

    return loadEpisodes(0, token);
  }

  function episodesUrl(season) {
    let url = `/api/episodes?url=${encodeURIComponent(season.url || seriesUrl)}`;
    if (!season.url) {
      url += `&series_url=${encodeURIComponent(seriesUrl)}`;
    }
    return url;
  }

  function loadEpisodes(index, token = openToken) {
    if (episodeCache[index]) return Promise.resolve(episodeCache[index]);
    if (episodeLoads[index]) return episodeLoads[index];

    const season = seasons[index];
    const body = el(`seasonBody-${index}`);
    if (!season || !body) return Promise.resolve([]);

    episodeLoads[index] = apiFetch(episodesUrl(season), { timeoutMs: SCRAPE_TIMEOUT_MS })
      .then((data) => {
        if (token !== openToken) return [];
        const episodes = data.episodes || [];
        episodeCache[index] = episodes;
        renderEpisodes(index, episodes);
        return episodes;
      })
      .catch(() => {
        if (token === openToken) {
          body.innerHTML = `<div class="accordion-message">${t("index.episodes_failed", "Failed to load episodes.")}</div>`;
        }
        return [];
      })
      .finally(() => {
        delete episodeLoads[index];
      });

    return episodeLoads[index];
  }

  function renderBadges(labels) {
    if (!labels || !labels.length) return "";
    const badges = labels
      .map((label) => {
        const badge = LANGUAGE_BADGES[label];
        if (!badge) {
          return `<span class="lang-badge">${esc(label)}</span>`;
        }
        const flags = badge.flags
          .map((flag) => `<img src="/static/flags/${flag}.svg" alt="" aria-hidden="true" />`)
          .join("");
        return `<span class="lang-badge ${badge.css}" title="${esc(label)}">${flags}${badge.text}</span>`;
      })
      .join("");
    return `<span class="lang-badges">${badges}</span>`;
  }

  function renderEpisodes(index, episodes) {
    const body = el(`seasonBody-${index}`);
    const section = accordion.querySelector(`[data-index="${index}"]`);
    if (!body || !section) return;

    if (!episodes.length) {
      body.innerHTML = `<div class="accordion-message">${t("index.no_episodes", "No episodes available.")}</div>`;
      return;
    }

    body.innerHTML = episodes
      .map((episode) => {
        const name = episode.title_en;
        const title = name
          ? `<span class="ep-title">${esc(name)}</span>`
          : `<span class="ep-title ep-title-missing">${t("index.not_available", "[Not available]")}</span>`;
        const done = episode.downloaded ? '<span class="ep-done">&#10003;</span>' : "";
        const value = episode.url;

        return `
          <div class="episode-item">
            <input type="checkbox" value="${esc(value)}" data-season="${index}" />
            <span class="ep-num">E${episode.episode_number}</span>
            ${done}
            <div class="ep-main">${title}${renderBadges(episode.available_languages)}</div>
          </div>`;
      })
      .join("");

    // Refresh the header now that the real episode count is known
    const label = section.querySelector(".season-label");
    const allDone = episodes.every((episode) => episode.downloaded);
    label.innerHTML =
      `<span class="arrow">&#9654;</span> ${esc(seasonLabel(seasons[index], episodes.length))}` +
      (allDone ? ' <span class="ep-done">&#10003;</span>' : "");
  }

  accordion.addEventListener("click", async (event) => {
    if (event.target.closest(".checkbox")) return;
    const header = event.target.closest(".season-header");
    if (!header) return;

    const section = header.closest(".season-section");
    const index = Number(section.dataset.index);
    const body = section.querySelector(".season-body");
    if (!body.classList.contains("expanded") && !episodeCache[index]) {
      await loadEpisodes(index);
    }
    header.classList.toggle("expanded");
    body.classList.toggle("expanded");
  });

  accordion.addEventListener("change", async (event) => {
    const seasonAll = event.target.dataset.seasonAll;
    if (seasonAll !== undefined) {
      const index = Number(seasonAll);
      if (!episodeCache[index]) await loadEpisodes(index);
      el(`seasonBody-${index}`)
        .querySelectorAll("input[type=checkbox]")
        .forEach((box) => {
          box.checked = event.target.checked;
        });
    }
    syncSelectAll();
  });

  function syncSelectAll() {
    const boxes = accordion.querySelectorAll(".episode-item input[type=checkbox]");
    selectAll.checked = boxes.length > 0 && Array.from(boxes).every((box) => box.checked);
  }

  selectAll.addEventListener("change", async () => {
    if (selectAll.checked) await loadAllSeasons();
    accordion.querySelectorAll("input[type=checkbox]").forEach((box) => {
      box.checked = selectAll.checked;
    });
  });

  async function loadAllSeasons() {
    let nextIndex = 0;
    async function worker() {
      while (nextIndex < seasons.length) {
        const index = nextIndex++;
        await loadEpisodes(index);
      }
    }
    const workerCount = Math.min(2, seasons.length);
    await Promise.all(Array.from({ length: workerCount }, () => worker()));
  }

  /* ===== Download ===== */
  function selector(all) {
    return all
      ? ".episode-item input[type=checkbox]"
      : ".episode-item input[type=checkbox]:checked";
  }

  function collectEpisodes(all) {
    const boxes = Array.from(accordion.querySelectorAll(selector(all)));
    return boxes.map((box) => box.value);
  }

  async function startDownload(all) {
    if (all) {
      episodeSpinner.classList.add("active");
      await loadAllSeasons();
      episodeSpinner.classList.remove("active");
    }

    const episodes = collectEpisodes(all);
    if (!episodes.length) {
      showToast(
        all
          ? t("index.no_episodes", "No episodes available.")
          : t("index.no_episodes_selected", "No episodes selected.")
      );
      return;
    }

    const body = {
      episodes,
      title: seriesTitle,
      series_url: seriesUrl,
      language: languageSelect.value,
      provider: providerSelect.value
    };
    if (customPathSelect.value) body.custom_path_id = Number(customPathSelect.value);

    downloadAllBtn.disabled = true;
    downloadSelectedBtn.disabled = true;
    try {
      await apiSend("/api/download", "POST", body);
      showToast(t("index.queued", "Added to download queue"));
      if (window.refreshQueue) window.refreshQueue();
    } catch (error) {
      showToast(error.message);
    } finally {
      downloadAllBtn.disabled = false;
      downloadSelectedBtn.disabled = false;
    }
  }

  downloadSelectedBtn.addEventListener("click", () => startDownload(false));
  downloadAllBtn.addEventListener("click", () => startDownload(true));

  seriesOverlay.addEventListener("modal-closed", () => {
    openToken += 1;
    discoverContext = null;
  });

  /* ===== Events ===== */
  discoverKindList.addEventListener("click", (event) => {
    const button = event.target.closest("[data-kind]");
    if (!button) return;
    discover.kind = button.dataset.kind;
    discover.page = 1;
    discoverKindList
      .querySelectorAll("[data-kind]")
      .forEach((item) => item.classList.toggle("active", item === button));
    loadDiscover(true);
  });

  discoverGenreList.addEventListener("click", (event) => {
    const chip = event.target.closest(".genre-chip");
    if (!chip) return;
    discover.genre = discover.genre === chip.dataset.genre ? "" : chip.dataset.genre;
    renderDiscoverGenres();
    discover.page = 1;
    loadDiscover(true);
  });

  discoverTagList.addEventListener("click", (event) => {
    const chip = event.target.closest(".genre-chip");
    if (!chip) return;
    discover.tag = discover.tag === chip.dataset.tag ? "" : chip.dataset.tag;
    renderDiscoverTags();
    discover.page = 1;
    loadDiscover(true);
  });

  discoverMoreBtn.addEventListener("click", () => loadDiscover(false));

  document.addEventListener("click", (event) => {
    const card = event.target.closest("[data-anilist]");
    if (!card) return;
    openDiscoverDetails(
      Number(card.dataset.anilist),
      card.dataset.reanime || ""
    );
  });

  discoverOverlay.addEventListener("click", (event) => {
    if (event.target.closest("[data-discover-close]") || event.target === discoverOverlay) {
      closeModal("discoverOverlay");
    }
  });

  searchBtn.addEventListener("click", () => loadDiscover(true));
  searchInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") loadDiscover(true);
  });
  searchInput.addEventListener("input", () => loadDiscover(true));

  renderDiscoverGenres();
  renderDiscoverTags();
  discoverKindList
    .querySelectorAll("[data-kind]")
    .forEach((button) => button.classList.toggle("active", button.dataset.kind === discover.kind));
  loadDownloadedFolders().then(() => loadDiscover(true));
})();
