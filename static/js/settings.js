/*
  OpsDesk Settings page
  Path: static/js/settings.js

  Shows a theme or accent colour at once when it is chosen (before Save), and plays the test sound.
*/
(function () {
  "use strict";

  document.addEventListener("change", function (event) {
    var input = event.target;
    var theme = window.OpsDeskTheme;
    if (!theme || !input || input.type !== "radio") { return; }
    if (input.hasAttribute("data-preview-theme")) { theme.setTheme(input.value); }
    if (input.hasAttribute("data-preview-accent")) { theme.setAccent(input.value); }
  });

  var button = document.querySelector("[data-test-sound]");
  var status = document.querySelector("[data-sound-status]");
  if (button) {
    button.addEventListener("click", function () {
      var played = !!(window.OpsDeskAlert && window.OpsDeskAlert.beep(true));
      if (status) { status.textContent = played ? "Playing the sound." : "This browser cannot play sounds."; }
    });
  }
})();
