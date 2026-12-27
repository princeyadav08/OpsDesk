/*
  OpsDesk dashboard: refreshes the numbers and charts without reloading the page.
  Path: static/js/dashboard.js

  It asks the server (the address in data-stats-url) for fresh numbers every few seconds
  while this tab is open and visible, and updates what is on the page.
  It needs no library and contacts only your own OpsDesk server.
  If the server cannot be reached, the page simply keeps showing the last numbers.
*/
(function () {
  "use strict";

  var root = document.querySelector("[data-dashboard]");
  if (!root) { return; }

  var url = root.getAttribute("data-stats-url");
  var who = root.getAttribute("data-user");
  var INTERVAL = 15000;
  var lastTotal = null;
  var timer = null;
  var busy = false;
  var stopped = false;

  function find(attribute, value) {
    return root.querySelector("[" + attribute + '="' + value + '"]');
  }
  function setText(node, text) {
    if (node && node.textContent !== String(text)) { node.textContent = String(text); }
  }
  function setLive(text, offline) {
    var line = root.querySelector("[data-live]");
    if (!line) { return; }
    line.classList.toggle("is-offline", !!offline);
    var label = line.querySelector("[data-live-text]");
    if (label) { label.textContent = text; }
  }

  function showBars(kind, items) {
    items.forEach(function (item) {
      var key = kind + ":" + item.value;
      var bar = find("data-bar", key);
      if (bar) { bar.setAttribute("width", item.width); }
      setText(find("data-bar-count", key), item.count);
    });
  }

  function showDays(days) {
    days.forEach(function (day) {
      var column = find("data-day", day.date);
      if (column) {
        column.setAttribute("y", day.y);
        column.setAttribute("height", day.height);
      }
      var count = find("data-day-count", day.date);
      if (count) {
        count.setAttribute("y", day.text_y);
        setText(count, day.count);
      }
    });
  }

  function notice(total) {
    if (lastTotal !== null && total > lastTotal) {
      if (root.getAttribute("data-sound") === "1" && window.OpsDeskAlert) { window.OpsDeskAlert.beep(false); }
      var line = root.querySelector("[data-live]");
      if (line && !root.querySelector("[data-new-ticket]")) {
        var note = document.createElement("a");
        note.className = "live-new";
        note.setAttribute("data-new-ticket", "");
        note.href = window.location.pathname;
        note.textContent = "A new ticket arrived. Reload to see it in the list.";
        line.appendChild(note);
      }
    }
    lastTotal = total;
  }

  function show(data) {
    data.status.forEach(function (item) { setText(find("data-stat", item.value), item.count); });
    if (data.workload) {
      setText(find("data-workload", "unassigned"), data.workload.unassigned);
      setText(find("data-workload", "mine"), data.workload.mine);
    }
    showBars("status", data.status);
    showBars("priority", data.priority);
    showDays(data.days);
    setText(root.querySelector("[data-total]"), data.total);
    notice(data.total);
  }

  function refresh() {
    if (stopped || busy || document.hidden) { return; }
    busy = true;
    fetch(url, { credentials: "same-origin", headers: { "Accept": "application/json" } })
      .then(function (response) {
        if (response.redirected && response.url.indexOf("/login/") !== -1) {
          // The server closed this session (for example after a long time without activity).
          stopped = true;
          window.clearInterval(timer);
          setLive("You were signed out. Reload this page to sign in again.", true);
          return null;
        }
        var type = response.headers.get("Content-Type") || "";
        if (!response.ok || type.indexOf("application/json") === -1) {
          throw new Error("not json");  // for example the login page after the session ended
        }
        return response.json();
      })
      .then(function (data) {
        if (data === null) { return; }
        if (String(data.user) !== who) {
          // Someone else signed in from another tab of this browser: show nothing of theirs here.
          stopped = true;
          window.clearInterval(timer);
          setLive("You signed in as someone else in another tab. Reload this page.", true);
          return;
        }
        show(data);
        setLive("Live \u00b7 updated " + data.updated, false);
      })
      .catch(function () {
        setLive("Offline \u00b7 showing the last numbers, trying again", true);
      })
      .then(function () { busy = false; });
  }

  function start() {
    if (timer === null) { timer = window.setInterval(refresh, INTERVAL); }
  }

  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) { refresh(); }
  });

  // The first numbers are already in the page; remember the total to notice new tickets.
  var first = root.querySelector("[data-total]");
  if (first) { lastTotal = parseInt(first.textContent, 10) || 0; }
  if (root.getAttribute("data-live-refresh") === "0") {
    stopped = true;  // the person turned live refresh off in Settings
    setLive("Live refresh is off. You can turn it on in Settings.", true);
  } else {
    start();
  }
})();
