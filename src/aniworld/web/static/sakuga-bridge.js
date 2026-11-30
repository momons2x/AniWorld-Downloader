/* Bridges the sakuga-vfx controls into the app without rewriting the page
   scripts. Loaded after common.js and the component scripts, before the
   page's own scripts, so anything that calls showToast already gets the
   sakuga toast. */

(function () {
  "use strict";

  var THEME_KEY = "aniworld-theme";
  var root = document.documentElement;

  function currentTheme() {
    return root.getAttribute("data-theme") === "dark" ? "dark" : "light";
  }

  function applyTheme(theme) {
    if (theme === "dark") {
      root.setAttribute("data-theme", "dark");
    } else {
      root.removeAttribute("data-theme");
    }
    document.dispatchEvent(new CustomEvent("aniworld:theme", { detail: theme }));
  }

  function wireThemeToggle() {
    var button = document.getElementById("themeToggle");
    if (!button) return;

    function paint() {
      var dark = currentTheme() === "dark";
      button.setAttribute("aria-pressed", dark ? "true" : "false");
      button.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
      button.setAttribute("title", dark ? "Light theme" : "Dark theme");
    }

    button.addEventListener("click", function () {
      var next = currentTheme() === "dark" ? "light" : "dark";
      try {
        localStorage.setItem(THEME_KEY, next);
      } catch (error) {
        /* private mode: the toggle still works for this page */
      }
      applyTheme(next);
      paint();
    });

    paint();
  }

  function wireToast() {
    var host = document.getElementById("sakugaToast");
    if (!host || typeof host.show !== "function") return;

    window.showToast = function (message) {
      host.show(message);
    };
  }

  // <sakuga-input> exposes value and disabled, but the page scripts also set
  // .placeholder when the site changes. Map that property onto the attribute
  // the component already watches, without touching the component file.
  function patchInputPlaceholder() {
    var Input = customElements.get("sakuga-input");
    if (!Input || Object.getOwnPropertyDescriptor(Input.prototype, "placeholder")) return;
    Object.defineProperty(Input.prototype, "placeholder", {
      configurable: true,
      get: function () {
        return this.getAttribute("placeholder") || "";
      },
      set: function (value) {
        this.setAttribute("placeholder", value == null ? "" : String(value));
      }
    });
  }

  // The native input used autofocus; a custom element does not, so forward it
  // to the inner field (the component uses delegatesFocus).
  function focusAutofocus() {
    var field = document.querySelector("sakuga-input[autofocus]");
    if (field && typeof field.focus === "function") field.focus();
  }

  function ready(fn) {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", fn, { once: true });
    } else {
      fn();
    }
  }

  ready(function () {
    patchInputPlaceholder();
    wireThemeToggle();
    wireToast();
    focusAutofocus();
  });

  window.SakugaBridge = {
    applyTheme: applyTheme,
    currentTheme: currentTheme
  };
})();
