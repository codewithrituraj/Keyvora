(function () {
  "use strict";

  var STORAGE_KEY = "keyvora_theme";
  var btn = document.getElementById("theme-toggle");

  function getTheme() {
    return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem(STORAGE_KEY, theme);
    } catch (e) {}
    window.dispatchEvent(new CustomEvent("keyvora:themechange", { detail: { theme: theme } }));
  }

  if (btn) {
    btn.addEventListener("click", function () {
      applyTheme(getTheme() === "dark" ? "light" : "dark");
    });
  }
})();
