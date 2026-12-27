/*
  OpsDesk alert sound
  Path: static/js/alert.js

  A short double beep made by the browser itself (no sound file, no download, nothing leaves OpsDesk).
  Browsers only allow sound after the person has clicked or pressed a key on the page once,
  so the first click prepares the sound and, until then, a beep is skipped quietly.
*/
(function () {
  "use strict";

  var context = null;

  function create() {
    if (context) { return context; }
    var Maker = window.AudioContext || window.webkitAudioContext;
    if (!Maker) { return null; }
    try { context = new Maker(); } catch (e) { context = null; }
    return context;
  }

  function prepare() {
    var ctx = create();
    if (ctx && ctx.state === "suspended") { ctx.resume(); }
  }
  ["click", "keydown", "touchstart"].forEach(function (name) {
    document.addEventListener(name, prepare, { passive: true });
  });

  function play(ctx) {
    var start = ctx.currentTime;
    [0, 0.22].forEach(function (offset) {
      var tone = ctx.createOscillator();
      var volume = ctx.createGain();
      tone.type = "sine";
      tone.frequency.value = 880;
      volume.gain.setValueAtTime(0.0001, start + offset);
      volume.gain.exponentialRampToValueAtTime(0.25, start + offset + 0.02);
      volume.gain.exponentialRampToValueAtTime(0.0001, start + offset + 0.18);
      tone.connect(volume);
      volume.connect(ctx.destination);
      tone.start(start + offset);
      tone.stop(start + offset + 0.2);
    });
  }

  // beep(true) is for a click of the person (the Test button); beep() is for an alert that comes by itself.
  function beep(fromClick) {
    var ctx = fromClick ? create() : context;
    if (!ctx) { return false; }
    if (ctx.state === "running") { play(ctx); return true; }
    if (fromClick) { ctx.resume().then(function () { play(ctx); }); return true; }
    return false;
  }

  window.OpsDeskAlert = { beep: beep };
})();
