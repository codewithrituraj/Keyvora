(function () {
  "use strict";

  var ROWS = [
    ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "="],
    ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p", "[", "]"],
    ["a", "s", "d", "f", "g", "h", "j", "k", "l", ";", "'"],
    ["z", "x", "c", "v", "b", "n", "m", ",", ".", "/"],
    [" "],
  ];

  function classifyKey(stat) {
    if (!stat || stat.attempts < 3) return "gray";
    var errRate = stat.mistakes / stat.attempts;
    if (errRate > 0.12) return "red";
    if (stat.avg_ms > 240) return "yellow";
    return "green";
  }

  function formatKeyLabel(k) {
    return k === " " ? "Space" : k.toUpperCase();
  }

  function render(containerEl, tipEl, keyStatsList) {
    if (!containerEl) return;
    var map = {};
    (keyStatsList || []).forEach(function (item) {
      var k = String(item.key || "").toLowerCase();
      if (!map[k]) {
        map[k] = { attempts: item.attempts, mistakes: item.mistakes, avg_ms: item.avg_ms };
      } else {
        var total = map[k].attempts + item.attempts;
        map[k].avg_ms = total > 0
          ? ((map[k].avg_ms * map[k].attempts) + (item.avg_ms * item.attempts)) / total
          : map[k].avg_ms;
        map[k].attempts = total;
        map[k].mistakes += item.mistakes;
      }
    });

    containerEl.innerHTML = "";
    ROWS.forEach(function (rowKeys) {
      var rowEl = document.createElement("div");
      rowEl.className = "qwerty-row";
      rowKeys.forEach(function (k) {
        var stat = map[k];
        var state = classifyKey(stat);
        var keyBtn = document.createElement("button");
        keyBtn.type = "button";
        keyBtn.className = "qwerty-key" + (k === " " ? " qwerty-space" : "");
        keyBtn.dataset.state = state;
        keyBtn.textContent = formatKeyLabel(k);

        var showTip = function () {
          if (!tipEl) return;
          if (!stat || stat.attempts === 0) {
            tipEl.textContent = formatKeyLabel(k) + ": No keystrokes recorded yet.";
            return;
          }
          var acc = (((stat.attempts - stat.mistakes) / stat.attempts) * 100).toFixed(1);
          tipEl.textContent =
            formatKeyLabel(k) + " — " + acc + "% accuracy · " +
            Math.round(stat.avg_ms) + "ms avg (" + stat.attempts + " hits)";
        };

        keyBtn.addEventListener("mouseenter", showTip);
        keyBtn.addEventListener("focus", showTip);
        keyBtn.addEventListener("click", showTip);
        rowEl.appendChild(keyBtn);
      });
      containerEl.appendChild(rowEl);
    });
  }

  window.KeyvoraHeatmap = { render: render, classifyKey: classifyKey };
})();
