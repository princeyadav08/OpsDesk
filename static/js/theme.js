/*
  OpsDesk theme
  Path: static/js/theme.js

  Load it in <head> WITHOUT defer, so the theme is applied before the page is painted
  (no white flash in night mode).

  Signed-in pages: the server writes the person's saved choice (Settings page) into <html>
  (data-theme, data-accent, data-prefs="server"). This file only checks it and keeps a copy in this
  browser, so the login page (where nobody is known yet) can use the same look.
  The Settings page calls OpsDeskTheme.setTheme / setAccent to preview a choice before it is saved.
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

  if (root.getAttribute("data-prefs") === "server") {
    setTheme(root.getAttribute("data-theme"));
    setAccent(root.getAttribute("data-accent"));
  } else {
    setTheme(read("opsdesk-theme"));
    setAccent(read("opsdesk-accent"));
  }

  window.OpsDeskTheme = { setTheme: setTheme, setAccent: setAccent };
})();
