/* Library grid.
 *
 * Every downloaded title as a poster card; the card is a real link to the
 * watch page so keyboard, middle-click and "open in new tab" all work.
 */

(function () {
  const tree = document.getElementById("libraryTree");
  const refreshBtn = document.getElementById("libraryRefresh");
  const showHiddenCheckbox = document.getElementById("libraryShowHidden");

  let locations = [];
  let showHidden = false;
  let loadToken = 0;
  let metaObserver = null;
  let entriesByKey = {};
  let entriesByLocation = [];
  let mergeContext = null;
  const metaCache = {};
  const metaRequests = {};

  function locationQuery(location) {
    if (!location) return "";
    const params = new URLSearchParams();
    if (location.custom_path_id) params.set("path_id", location.custom_path_id);
    if (location.lang_folder) params.set("lang_folder", location.lang_folder);
    return params.toString();
  }

  function locationName(location) {
    return location.lang_folder
      ? `${location.label} / ${location.lang_folder}`
      : location.label;
  }

  /* The same folder name can exist under several locations, so every cache
     key and DOM hook carries the location with it. */
  function metaKey(folder, location) {
    return `${(location && location.custom_path_id) || ""}|${
      (location && location.lang_folder) || ""
    }|${folder}`;
  }

  function watchHref(folder, location, folders, episodeInfo) {
    const params = new URLSearchParams();
    params.set("folder", folder);
    (folders && folders.length ? folders : [folder]).forEach((name) => {
      if (name !== folder) params.append("group_folder", name);
    });
    if (location && location.custom_path_id) params.set("path_id", location.custom_path_id);
    if (location && location.lang_folder) params.set("lang_folder", location.lang_folder);
    if (episodeInfo) {
      params.set("season", episodeInfo.season);
      params.set("episode", String(episodeInfo.episode));
    }
    return `/library/watch?${params.toString()}`;
  }

  function locationOfCard(card) {
    const node = card && card.closest("[data-location]");
    return locations[Number(node && node.dataset.location)];
  }

  function entryOfCard(card) {
    const item = card && entriesByKey[card.dataset.metaKey];
    return item ? item.entry : null;
  }

  function clock(seconds) {
    const total = Math.max(0, Math.round(Number(seconds) || 0));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const rest = total % 60;
    if (hours) {
      return `${hours}:${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}`;
    }
    return `${minutes}:${String(rest).padStart(2, "0")}`;
  }

  function message(text) {
    return `<div class="empty-state">${esc(text)}</div>`;
  }

  /* esc() leaves quotes alone, which is fine in text but not inside an
     attribute; titles come from disk and can contain anything. */
  function attr(value) {
    return esc(value == null ? "" : String(value))
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function errorState(text) {
    return `<div class="empty-state" role="alert">
      <div>${esc(text)}</div>
      <button type="button" class="btn btn-secondary empty-state-action" data-action="retry-library">
        ${esc(t("common.retry", "Try again"))}
      </button>
    </div>`;
  }

  async function fetchMeta(folder, location) {
    const key = metaKey(folder, location);
    if (metaCache[key] !== undefined) return metaCache[key];
    const query = locationQuery(location);
    try {
      const data = await apiFetch(
        `/api/library/meta?folder=${encodeURIComponent(folder)}${query ? `&${query}` : ""}`
      );
      return (metaCache[key] = data);
    } catch (e) {
      return (metaCache[key] = null);
    }
  }

  function cardSubtitle(meta) {
    if (!meta || !meta.genres || !meta.genres.length) return "";
    return meta.genres.slice(0, 2).join(", ");
  }

  /* The titles payload already carries whatever the DB knows; seed the cache
     from it so cached titles render without a second request per card. */
  function seedMeta(entry, location) {
    if (!entry || typeof entry !== "object" || entry.hidden) return;
    const hasMeta =
      entry.poster_url || entry.score || entry.year || (entry.genres || []).length;
    if (!hasMeta) return;
    const key = metaKey(entry.folder, location);
    if (metaCache[key] !== undefined) return;
    metaCache[key] = {
      cover: entry.poster_url || null,
      score: entry.score || null,
      year: entry.year || null,
      genres: entry.genres || [],
    };
  }

  function renderCard(entry, location) {
    const folder = typeof entry === "string" ? entry : entry.folder;
    const hidden = Boolean(typeof entry === "object" && entry && entry.hidden);
    const title = (typeof entry === "object" && entry && entry.title) || folder;
    const folders = (entry && entry.folders) || [folder];
    const memberCount = entry && entry.member_count ? entry.member_count : folders.length;
    const similar = (entry && entry.similar_folders) || [];
    const key = metaKey(folder, location);
    const meta = hidden ? {} : metaCache[key] || {};
    const cover = meta.cover;
    const score = meta.score || null;
    const subtitleParts = [];
    if (memberCount > 1) {
      subtitleParts.push(
        t("library.folder_count", "{count} folders", { count: memberCount })
      );
    }
    const genres = cardSubtitle(meta);
    if (genres) subtitleParts.push(genres);
    if (similar.length) {
      subtitleParts.push(t("library.possible_duplicate", "Possible duplicate"));
    }
    const subtitle = hidden
      ? t("library.hidden", "Hidden")
      : subtitleParts.join(" · ");
    const hideLabel = hidden
      ? t("library.unhide", "Unhide")
      : t("library.hide", "Hide");

    let poster;
    if (hidden) {
      poster = '<div class="lib-hidden-cover" aria-hidden="true">🙈</div>';
    } else if (cover) {
      poster = `<img src="${esc(cover)}" alt="" loading="lazy" decoding="async" />`;
    } else {
      poster = '<div class="lib-card-placeholder" aria-hidden="true">&#127916;</div>';
    }

    return `
    <div class="poster-card lib-card${hidden ? " is-hidden" : ""}"
         data-folder="${attr(folder)}" data-meta-key="${attr(key)}">
      <a class="lib-card-link" href="${attr(watchHref(folder, location, folders))}">
        <div class="lib-poster">
          ${poster}
          <span class="lib-card-score" ${score ? "" : "hidden"}>${score ? `&#9733; ${esc(String(score))}` : ""}</span>
        </div>
        <span class="downloaded-badge" aria-hidden="true">&#10003;</span>
        <span class="lib-card-play" aria-hidden="true">&#9654;</span>
        <div class="info">
          <div class="title" title="${attr(title)}">${esc(title)}</div>
          <div class="subtitle" ${subtitle ? "" : "hidden"}>${esc(subtitle)}</div>
        </div>
      </a>
      <div class="lib-card-menu">
        <button
          class="lib-card-menu-btn"
          type="button"
          data-action="card-menu"
          aria-haspopup="true"
          aria-expanded="false"
          title="${attr(t("library.actions", "Actions"))}"
          aria-label="${attr(`${t("library.actions", "Actions")} ${title}`)}"
        >&#8943;</button>
        <div class="lib-card-menu-pop" hidden>
          <button
            class="lib-card-menu-item"
            type="button"
            data-action="merge-title"
          >${esc(t("library.merge", "Merge with…"))}</button>
          ${
            folders.length > 1
              ? `<button class="lib-card-menu-item" type="button" data-action="split-title">${esc(
                  t("library.split", "Split series")
                )}</button>`
              : ""
          }
          <button
            class="lib-card-menu-item"
            type="button"
            data-action="toggle-hidden"
            data-hidden="${hidden ? "1" : "0"}"
          >${hidden ? "👁 " : "🙈 "}${esc(hideLabel)}</button>
          <button
            class="lib-card-menu-item lib-card-menu-danger"
            type="button"
            data-action="delete-title"
          >${esc(t("library.delete", "Delete…"))}</button>
        </div>
      </div>
    </div>`;
  }

  /* Meta (AniList lookups) trickle in after the cards are already on screen:
     refresh the card in place as each lookup lands. */
  function updateCard(key) {
    const meta = metaCache[key];
    if (!meta) return;
    const card = tree.querySelector(`.lib-card[data-meta-key="${CSS.escape(key)}"]`);
    if (!card) return;
    const poster = card.querySelector(".lib-poster");
    if (poster && meta.cover) {
      let image = poster.querySelector("img");
      if (!image) {
        image = document.createElement("img");
        image.alt = "";
        image.loading = "lazy";
        image.decoding = "async";
        poster.prepend(image);
      }
      image.src = meta.cover;
      const placeholder = poster.querySelector(".lib-card-placeholder");
      if (placeholder) placeholder.hidden = true;
    }
    const subtitle = card.querySelector(".subtitle");
    if (subtitle) {
      subtitle.textContent = cardSubtitle(meta);
      subtitle.hidden = !subtitle.textContent;
    }
    const score = card.querySelector(".lib-card-score");
    if (score) {
      score.textContent = meta.score ? `★ ${meta.score}` : "";
      score.hidden = !meta.score;
    }
  }

  function requestMeta(key, card) {
    const request = metaRequests[key];
    if (!request) return;
    fetchMeta(request.folder, request.location).then(() => updateCard(key));
  }

  function scheduleMeta(entries) {
    // Without IntersectionObserver, fall back to firing everything at once.
    const supportsLazy = "IntersectionObserver" in window;
    if (supportsLazy && !metaObserver) {
      metaObserver = new IntersectionObserver(
        (observed) => {
          observed.forEach((item) => {
            if (!item.isIntersecting) return;
            metaObserver.unobserve(item.target);
            requestMeta(item.target.dataset.metaKey, item.target);
          });
        },
        { rootMargin: "300px 0px" }
      );
    }
    entries.forEach(({ folder, location }) => {
      const key = metaKey(folder, location);
      metaRequests[key] = { folder, location };
      if (metaCache[key] !== undefined) return;
      const card = tree.querySelector(`.lib-card[data-meta-key="${CSS.escape(key)}"]`);
      if (!card) return;
      if (metaObserver) metaObserver.observe(card);
      else requestMeta(key, card);
    });
  }

  function renderTitles(entries, location) {
    return `<div class="browse-grid">${entries
      .map((entry) => renderCard(entry, location))
      .join("")}</div>`;
  }

  function renderContinue(items) {
    const container = document.getElementById("libraryContinue");
    if (!container) return;
    if (!items || !items.length) {
      container.hidden = true;
      container.innerHTML = "";
      return;
    }
    const cards = items.map((item) => {
      const location = {
        custom_path_id: item.custom_path_id,
        lang_folder: item.lang_folder,
      };
      const href = watchHref(item.folder, location, item.folders, {
        season: item.season,
        episode: item.episode,
      });
      const label =
        item.season === "movie"
          ? t("library.movie", "Movie")
          : `S${String(item.season).padStart(2, "0")}E${String(
              item.episode
            ).padStart(3, "0")}`;
      const poster = item.poster_url
        ? `<img src="${esc(item.poster_url)}" alt="" loading="lazy" decoding="async" />`
        : '<span class="lib-card-placeholder" aria-hidden="true">&#127916;</span>';
      return `
        <a class="lib-continue-card" href="${attr(href)}">
          <span class="lib-continue-poster">
            ${poster}
            <span class="lib-continue-play" aria-hidden="true">&#9654;</span>
          </span>
          <span class="lib-continue-body">
            <span class="lib-continue-title" title="${attr(item.title)}">${esc(item.title)}</span>
            <span class="lib-continue-meta">${esc(label)} · ${clock(item.position)}</span>
          </span>
        </a>`;
    });
    container.innerHTML = `
      <div class="lib-section-title">${esc(
        t("library.continue", "Continue watching")
      )}</div>
      <div class="lib-continue-grid">${cards.join("")}</div>`;
    container.hidden = false;
  }

  async function load() {
    const token = ++loadToken;
    const scrollY = window.scrollY;
    entriesByKey = {};
    if (metaObserver) metaObserver.disconnect();
    tree.setAttribute("aria-busy", "true");
    tree.innerHTML = message(t("common.loading", "Loading..."));
    const continuePromise = apiFetch("/api/library/continue")
      .then((data) => data.items || [])
      .catch(() => []);
    try {
      let data;
      try {
        data = await apiFetch("/api/library/locations");
      } catch (error) {
        tree.innerHTML = errorState(t("library.load_failed", "Failed to load library."));
        return;
      }
      if (token !== loadToken) return;
      locations = data.locations || [];

      if (!locations.length) {
        renderContinue(await continuePromise);
        tree.innerHTML = message(t("library.empty", "No downloaded content found."));
        return;
      }

      const titlesQuery = (location) => {
        const query = locationQuery(location);
        return `/api/library/titles?${query}${showHidden ? `${query ? "&" : ""}include_hidden=1` : ""}`;
      };

      const perLocation = await Promise.all(
        locations.map(async (location) => {
          try {
            const titles = await apiFetch(titlesQuery(location));
            return titles.titles || [];
          } catch (error) {
            return null;
          }
        })
      );
      if (token !== loadToken) return;

      const failedLocations = perLocation.filter((titles) => titles === null).length;
      const foldersPerLocation = perLocation.map((titles) => {
        if (!titles) return [];
        const series = titles.filter((entry) => (entry.categories || []).includes("series"));
        const movies = titles.filter((entry) => (entry.categories || []).includes("movies"));
        return [...series, ...movies];
      });
      entriesByLocation = foldersPerLocation;

      if (!foldersPerLocation.some((folders) => folders.length)) {
        tree.innerHTML = failedLocations
          ? errorState(t("library.load_failed", "Failed to load library."))
          : message(t("library.no_titles", "This folder is empty."));
        return;
      }

      // Titles whose meta is already in the DB paint fully on first render.
      locations.forEach((location, index) => {
        foldersPerLocation[index].forEach((entry) => {
          seedMeta(entry, location);
          entriesByKey[metaKey(entry.folder, location)] = { entry, location };
        });
      });
      renderContinue(await continuePromise);

      const showHeaders = locations.length > 1;
      tree.innerHTML = locations
        .map((location, index) => {
          const folders = foldersPerLocation[index];
          if (!folders.length) return "";
          return `
        <div class="library-node" data-location="${index}">
          ${showHeaders ? `<div class="lib-section-title">${esc(locationName(location))}</div>` : ""}
          ${renderTitles(folders, location)}
        </div>`;
        })
        .join("");

      if (failedLocations) {
        tree.insertAdjacentHTML(
          "afterbegin",
          `<div class="library-load-error" role="alert">
            ${esc(t("library.load_failed", "Failed to load library."))}
            <button type="button" class="btn btn-secondary" data-action="retry-library">
              ${esc(t("common.retry", "Try again"))}
            </button>
          </div>`
        );
      }

      // One lookup per card, only once the card is near the viewport; each
      // fills its own card in as it lands.
      const requests = [];
      locations.forEach((location, index) => {
        foldersPerLocation[index]
          .filter((entry) => !entry.hidden)
          .forEach((entry) => requests.push({ folder: entry.folder, location }));
      });
      scheduleMeta(requests);

      // Keep the reader where they were instead of snapping to the top.
      requestAnimationFrame(() => {
        if (token === loadToken && scrollY > 0) window.scrollTo(0, scrollY);
      });
    } finally {
      if (token === loadToken) tree.setAttribute("aria-busy", "false");
    }
  }

  function locationPayload(location, folders) {
    const payload = { folders };
    if (location && location.custom_path_id) payload.custom_path_id = location.custom_path_id;
    if (location && location.lang_folder) payload.lang_folder = location.lang_folder;
    return payload;
  }

  async function toggleHidden(button) {
    const card = button.closest(".lib-card");
    if (!card) return;
    const entry = entryOfCard(card);
    const location = locationOfCard(card);
    const folders = (entry && entry.folders) || [card.dataset.folder];
    const hidden = button.dataset.hidden !== "1";
    const payload = locationPayload(location, folders);
    payload.hidden = hidden;
    button.disabled = true;
    try {
      await apiFetch("/api/library/hide", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      delete metaCache[card.dataset.metaKey];
      load();
    } catch (error) {
      button.disabled = false;
      showToast(error.message);
    }
  }

  /* Every card carries its own popup; only one may be open at a time. */
  function closeMenus(except) {
    tree.querySelectorAll(".lib-card-menu-pop").forEach((pop) => {
      if (pop === except) return;
      pop.hidden = true;
      const trigger = pop.parentElement && pop.parentElement.firstElementChild;
      if (trigger) trigger.setAttribute("aria-expanded", "false");
    });
  }

  async function deleteTitle(button) {
    const card = button.closest(".lib-card");
    if (!card) return;
    const entry = entryOfCard(card);
    const location = locationOfCard(card);
    const folders = (entry && entry.folders) || [card.dataset.folder];
    const name = (entry && entry.title) || card.dataset.folder;
    const suffix =
      folders.length > 1
        ? t("library.confirm_folders", " This removes {count} folders.", {
            count: folders.length,
          })
        : "";
    const message =
      t("library.confirm_title", 'Really delete all of "{name}"?', { name }) + suffix;
    if (!window.confirm(message)) return;

    const payload = locationPayload(location, folders);
    button.disabled = true;
    try {
      await apiFetch("/api/library/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      delete metaCache[card.dataset.metaKey];
      showToast(t("library.deleted", "Deleted"));
      load();
    } catch (error) {
      button.disabled = false;
      showToast(error.message);
    }
  }

  async function splitTitle(button) {
    const card = button.closest(".lib-card");
    if (!card) return;
    const entry = entryOfCard(card);
    const location = locationOfCard(card);
    const folders = (entry && entry.folders) || [];
    if (folders.length < 2) return;
    const message = t(
      "library.confirm_split",
      "Split these {count} folders into separate series?",
      { count: folders.length }
    );
    if (!window.confirm(message)) return;
    button.disabled = true;
    try {
      await apiFetch("/api/library/split", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(locationPayload(location, folders)),
      });
      showToast(t("library.split_done", "Split"));
      load();
    } catch (error) {
      button.disabled = false;
      showToast(error.message);
    }
  }

  function openMerge(button) {
    const card = button.closest(".lib-card");
    if (!card) return;
    const entry = entryOfCard(card);
    const location = locationOfCard(card);
    if (!entry) return;
    const locationIndex = Number(
      card.closest("[data-location]") &&
        card.closest("[data-location]").dataset.location
    );
    const other = (entriesByLocation[locationIndex] || []).filter(
      (candidate) => candidate.group_key !== entry.group_key
    );
    if (!other.length) {
      showToast(t("library.no_merge_targets", "No other titles in this location."));
      return;
    }
    mergeContext = { entry, location, other };
    const similar = new Set(entry.similar_folders || []);
    const list = document.getElementById("mergeList");
    list.innerHTML = other
      .map((candidate) => {
        const suggested = candidate.folders.some((folder) => similar.has(folder));
        return `
          <label class="lib-merge-option">
            <input type="checkbox" value="${attr(candidate.folder)}" ${suggested ? "checked" : ""} />
            <span class="lib-merge-copy">
              <span class="lib-merge-title">${esc(candidate.title)}</span>
              <span class="lib-merge-folders">${esc(candidate.folders.join(" · "))}</span>
            </span>
            ${suggested ? `<span class="lib-merge-tag">${esc(t("library.suggested", "Suggested"))}</span>` : ""}
          </label>`;
      })
      .join("");
    const title = document.getElementById("mergeTitle");
    if (title) title.textContent = t("library.merge_title", "Merge titles");
    openModal("mergeOverlay");
  }

  async function confirmMerge() {
    if (!mergeContext) return;
    const checked = Array.from(
      document.querySelectorAll("#mergeList input[type=checkbox]:checked")
    ).map((input) => input.value);
    const selected = mergeContext.other.filter((candidate) =>
      checked.includes(candidate.folder)
    );
    if (!selected.length) {
      showToast(t("library.merge_choose", "Choose at least one title to merge."));
      return;
    }
    const folders = [
      ...mergeContext.entry.folders,
      ...selected.flatMap((candidate) => candidate.folders),
    ];
    const button = document.getElementById("mergeConfirm");
    if (button) button.disabled = true;
    try {
      await apiFetch("/api/library/merge", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(locationPayload(mergeContext.location, folders)),
      });
      closeModal("mergeOverlay");
      showToast(t("library.merge_done", "Merged"));
      load();
    } catch (error) {
      showToast(error.message);
    } finally {
      if (button) button.disabled = false;
    }
  }

  tree.addEventListener("click", (event) => {
    const action = event.target.closest("[data-action]");
    if (!action) return;
    const name = action.dataset.action;
    if (name === "retry-library") {
      event.preventDefault();
      load();
      return;
    }
    if (name === "card-menu") {
      event.preventDefault();
      const wrap = action.closest(".lib-card-menu");
      const pop = wrap && wrap.querySelector(".lib-card-menu-pop");
      if (!pop) return;
      const opening = pop.hidden;
      closeMenus(opening ? pop : null);
      pop.hidden = !opening;
      action.setAttribute("aria-expanded", String(opening));
      return;
    }
    if (name === "toggle-hidden") {
      event.preventDefault();
      closeMenus();
      toggleHidden(action);
      return;
    }
    if (name === "merge-title") {
      event.preventDefault();
      closeMenus();
      openMerge(action);
      return;
    }
    if (name === "split-title") {
      event.preventDefault();
      closeMenus();
      splitTitle(action);
      return;
    }
    if (name === "delete-title") {
      event.preventDefault();
      closeMenus();
      deleteTitle(action);
    }
  });

  // Clicking off a card, or Escape, puts the popup away.
  document.addEventListener("click", (event) => {
    if (!event.target.closest(".lib-card-menu")) closeMenus();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeMenus();
  });

  // Broken posters fall back to the placeholder without an inline handler.
  tree.addEventListener(
    "error",
    (event) => {
      const image = event.target;
      if (!image || image.tagName !== "IMG") return;
      const poster = image.closest(".lib-poster");
      if (!poster) return;
      image.remove();
      const placeholder = poster.querySelector(".lib-card-placeholder");
      if (placeholder) placeholder.hidden = false;
    },
    true
  );

  const mergeConfirm = document.getElementById("mergeConfirm");
  if (mergeConfirm) mergeConfirm.addEventListener("click", confirmMerge);

  if (refreshBtn) refreshBtn.addEventListener("click", load);
  if (showHiddenCheckbox) {
    showHiddenCheckbox.addEventListener("change", () => {
      showHidden = showHiddenCheckbox.checked;
      load();
    });
  }
  load();
})();
