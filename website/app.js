/* ==========================================================================
   GrowthPilot v2.0 — UI Controller (Theme, 18-Module Navigation & Copy)
   ========================================================================== */
(function () {
  "use strict";

  const THEME_KEY = "growthpilot_theme_v2";

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    const btn = document.getElementById("site-theme-toggle");
    if (btn) {
      btn.setAttribute("aria-label", theme === "light" ? "Switch to dark graphite theme" : "Switch to light theme");
      btn.textContent = theme === "light" ? "DARK" : "LIGHT";
    }
  }

  function initThemeToggle() {
    let saved = "dark";
    try {
      saved = localStorage.getItem(THEME_KEY) || "dark";
    } catch {
      saved = "dark";
    }
    applyTheme(saved);
    const btn = document.getElementById("site-theme-toggle");
    if (!btn) return;
    btn.addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
      try {
        localStorage.setItem(THEME_KEY, next);
      } catch {
        // ignore storage errors
      }
      applyTheme(next);
    });
  }

  function activateModule(moduleId) {
    const targetId = String(moduleId || "overview").replace(/^#/, "");
    const panes = document.querySelectorAll(".module-pane");
    const buttons = document.querySelectorAll(".rail-btn[data-module]");
    if (!panes.length) return;

    let matched = false;
    panes.forEach((pane) => {
      const isMatch = pane.getAttribute("data-module") === targetId;
      pane.classList.toggle("is-active", isMatch);
      if (isMatch) matched = true;
    });

    if (!matched) {
      panes[0].classList.add("is-active");
    }

    const activeId = matched ? targetId : panes[0].getAttribute("data-module");
    buttons.forEach((btn) => {
      const isMatch = btn.getAttribute("data-module") === activeId;
      btn.classList.toggle("is-active", isMatch);
      btn.setAttribute("aria-current", isMatch ? "true" : "false");
    });
  }

  function initModuleNavigation() {
    const buttons = document.querySelectorAll(".rail-btn[data-module]");
    if (!buttons.length) return;

    buttons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const mod = btn.getAttribute("data-module");
        activateModule(mod);
        if (history.replaceState) history.replaceState(null, "", `#${mod}`);
      });
    });

    document.querySelectorAll("[data-jump-module]").forEach((el) => {
      el.addEventListener("click", (ev) => {
        const mod = el.getAttribute("data-jump-module");
        if (!mod) return;
        ev.preventDefault();
        activateModule(mod);
        const ws = document.getElementById("command-center");
        if (ws) ws.scrollIntoView({ behavior: "smooth", block: "start" });
        if (mod === "scanner") {
          const inp = document.getElementById("scan-url-input");
          if (inp) setTimeout(() => inp.focus(), 250);
        }
      });
    });

    const initialHash = location.hash ? location.hash.slice(1) : "overview";
    activateModule(initialHash);
  }

  function initCopyButtons() {
    document.querySelectorAll("[data-copy-target]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const targetId = btn.getAttribute("data-copy-target");
        const el = targetId ? document.getElementById(targetId) : null;
        if (!el) return;
        const text = el.textContent || "";
        try {
          await navigator.clipboard.writeText(text);
          const prev = btn.textContent;
          btn.textContent = "COPIED";
          setTimeout(() => {
            btn.textContent = prev;
          }, 1400);
        } catch {
          btn.textContent = "COPY FAILED";
        }
      });
    });
  }

  function init() {
    initThemeToggle();
    initModuleNavigation();
    initCopyButtons();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
