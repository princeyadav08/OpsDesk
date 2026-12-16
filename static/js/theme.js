/*
  OpsDesk theme switch
  Path: static/js/theme.js

  Load it in <head> WITHOUT defer, so the saved theme is applied before the page
  is painted (no white flash in night mode).

  Buttons in templates:
    <button data-theme-set="light">Light</button>
    <button data-theme-set="dark">Night</button>
    <button data-accent-set="green">Green</button>
    <button data-accent-set="gold">Gold</button>
    <button data-accent-set="blue">Blue</button>
*/
(function () {
  "use strict";

  var THEMES = ["light", "dark"];
  var ACCENTS = ["green", "gold", "blue"];
  var DEFAULT_THEME = "light";
  var DEFAULT_ACCENT = "green";
  var root = document.documentElement;

  function read(key) {
    try { return window.localStorage.getItem(key); } catch (e) { return null; }
  }
  function write(key, value) {
    try { window.localStorage.setItem(key, value); } catch (e) { /* private mode: ignore */ }
  }
  function pick(value, allowed, fallback) {
    return allowed.indexOf(value) !== -1 ? value : fallback;
  }

  function setTheme(name) {
    var theme = pick(name, THEMES, DEFAULT_THEME);
    root.setAttribute("data-theme", theme);
    write("opsdesk-theme", theme);
  }
  function setAccent(name) {
    var accent = pick(name, ACCENTS, DEFAULT_ACCENT);
    root.setAttribute("data-accent", accent);
    write("opsdesk-accent", accent);
  }

  // Apply the saved choice right away.
  setTheme(read("opsdesk-theme"));
  setAccent(read("opsdesk-accent"));

  // Wire the buttons once the page is ready.
  document.addEventListener("click", function (event) {
    var themeBtn = event.target.closest && event.target.closest("[data-theme-set]");
    if (themeBtn) { setTheme(themeBtn.getAttribute("data-theme-set")); return; }
    var accentBtn = event.target.closest && event.target.closest("[data-accent-set]");
    if (accentBtn) { setAccent(accentBtn.getAttribute("data-accent-set")); }
  });

  window.OpsDeskTheme = { setTheme: setTheme, setAccent: setAccent };
})();
