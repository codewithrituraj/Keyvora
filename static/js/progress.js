(function () {
  "use strict";

  var pageEl = document.getElementById("progress-page");
  if (!pageEl) return;

  var guestBanner = document.getElementById("progress-guest-banner");
  var progressSigninBtn = document.getElementById("progress-signin-btn");

  var levelEl = document.getElementById("prog-level");
  var xpFillEl = document.getElementById("prog-xp-fill");
  var xpTextEl = document.getElementById("prog-xp-text");
  var streakEl = document.getElementById("prog-streak");
  var totalTestsEl = document.getElementById("prog-total-tests");
  var timeTypedEl = document.getElementById("prog-time-typed");

  var granBtns = document.querySelectorAll(".gran-btn");
  var timelineCanvas = document.getElementById("progress-timeline-chart");
  var calendarEl = document.getElementById("activity-calendar");
  var heatmapEl = document.getElementById("cumulative-heatmap");
  var heatmapTipEl = document.getElementById("cumulative-heatmap-tip");
  var bestsGrid = document.getElementById("bests-grid");
  var badgesGrid = document.getElementById("badges-grid");
  var recentBody = document.getElementById("recent-tests-body");

  var recoveryCard = document.getElementById("recovery-email-card");
  var recoveryForm = document.getElementById("recovery-email-form");
  var recoveryInput = document.getElementById("recovery-email-input");
  var recoveryStatus = document.getElementById("recovery-email-status");

  var currentGran = "daily";

  function bucketKey(isoStr, gran) {
    var d = new Date(isoStr);
    if (isNaN(d.getTime())) return "unknown";
    var y = d.getFullYear();
    var m = String(d.getMonth() + 1).padStart(2, "0");
    var day = String(d.getDate()).padStart(2, "0");
    if (gran === "monthly") return y + "-" + m;
    if (gran === "weekly") {
      var tmp = new Date(Date.UTC(y, d.getMonth(), d.getDate()));
      var dayNum = tmp.getUTCDay() || 7;
      tmp.setUTCDate(tmp.getUTCDate() + 4 - dayNum);
      var yearStart = new Date(Date.UTC(tmp.getUTCFullYear(), 0, 1));
      var weekNo = Math.ceil((((tmp - yearStart) / 86400000) + 1) / 7);
      return tmp.getUTCFullYear() + "-W" + String(weekNo).padStart(2, "0");
    }
    return y + "-" + m + "-" + day;
  }

  function buildGuestProgress(gran) {
    var store = window.KeyvoraGuestStore;
    var rows = store ? store.getGuestResults() : [];
    var bests = {};
    var calendar = {};
    var buckets = {};
    var totalSeconds = 0;

    rows.forEach(function (r) {
      totalSeconds += r.duration || 0;
      var dayKey = bucketKey(r.created_at || new Date().toISOString(), "daily");
      calendar[dayKey] = (calendar[dayKey] || 0) + 1;

      var bk = bucketKey(r.created_at || new Date().toISOString(), gran);
      if (!buckets[bk]) buckets[bk] = [];
      buckets[bk].push(r);

      var pbKey = r.level + "_" + r.duration;
      if (!bests[pbKey] || r.wpm > bests[pbKey].wpm) {
        bests[pbKey] = {
          level: r.level,
          duration: r.duration,
          wpm: Math.round(r.wpm * 10) / 10,
          accuracy: Math.round(r.accuracy * 10) / 10,
        };
      }
    });

    var timeline = Object.keys(buckets).sort().map(function (label) {
      var grp = buckets[label];
      var n = grp.length;
      return {
        label: label,
        wpm: Math.round((grp.reduce(function (a, x) { return a + x.wpm; }, 0) / n) * 10) / 10,
        accuracy: Math.round((grp.reduce(function (a, x) { return a + x.accuracy; }, 0) / n) * 10) / 10,
      };
    });

    return {
      total_tests: rows.length,
      total_seconds: totalSeconds,
      bests: bests,
      timeline: timeline,
      calendar: calendar,
      recent: rows.slice(-25).reverse(),
    };
  }

  function formatDurationTotal(sec) {
    if (sec < 60) return sec + "s";
    var mins = Math.round(sec / 60);
    if (mins < 60) return mins + "m";
    var hrs = Math.floor(mins / 60);
    var rem = mins % 60;
    return hrs + "h " + rem + "m";
  }

  function renderProfile(profile) {
    if (!profile) return;
    levelEl.textContent = String(profile.level || 1);
    streakEl.textContent = (profile.streak || 0) + "d";
    var span = Math.max(1, (profile.xp_next || 100) - (profile.xp_floor || 0));
    var pct = Math.min(100, Math.max(0, ((profile.xp - (profile.xp_floor || 0)) / span) * 100));
    xpFillEl.style.width = pct.toFixed(1) + "%";
    xpTextEl.textContent = profile.xp + " / " + profile.xp_next + " XP";

    badgesGrid.innerHTML = "";
    (profile.badges || []).forEach(function (b) {
      var card = document.createElement("div");
      card.className = "badge-card " + (b.unlocked ? "is-unlocked" : "is-locked");
      card.innerHTML =
        '<div class="badge-icon">' + (b.unlocked ? "★" : "🔒") + "</div>" +
        '<div class="badge-info"><strong>' + b.name + "</strong><span>" + b.desc + "</span></div>";
      badgesGrid.appendChild(card);
    });
  }

  function renderCalendar(calendarMap) {
    if (!calendarEl) return;
    calendarEl.innerHTML = "";
    var today = new Date();
    var totalDays = 112; // 16 weeks
    for (var i = totalDays - 1; i >= 0; i--) {
      var d = new Date(today);
      d.setDate(today.getDate() - i);
      var y = d.getFullYear();
      var m = String(d.getMonth() + 1).padStart(2, "0");
      var day = String(d.getDate()).padStart(2, "0");
      var key = y + "-" + m + "-" + day;
      var count = calendarMap[key] || 0;
      var lvl = count === 0 ? 0 : (count === 1 ? 1 : (count <= 3 ? 2 : 3));

      var cell = document.createElement("div");
      cell.className = "cal-cell cal-lvl-" + lvl;
      cell.title = key + ": " + count + " test" + (count === 1 ? "" : "s");
      calendarEl.appendChild(cell);
    }
  }

  function renderProgress(prog) {
    totalTestsEl.textContent = String(prog.total_tests || 0);
    timeTypedEl.textContent = formatDurationTotal(prog.total_seconds || 0);

    // Timeline Chart
    if (window.KeyvoraChart && timelineCanvas) {
      var labels = (prog.timeline || []).map(function (t) { return t.label; });
      var wpms = (prog.timeline || []).map(function (t) { return t.wpm; });
      var accs = (prog.timeline || []).map(function (t) { return t.accuracy; });
      window.KeyvoraChart.draw(timelineCanvas, labels, wpms, accs);
    }

    // Calendar
    renderCalendar(prog.calendar || {});

    // Personal Bests
    var bestKeys = Object.keys(prog.bests || {});
    bestsGrid.innerHTML = "";
    if (!bestKeys.length) {
      bestsGrid.innerHTML = '<p class="xp-subtext">Complete a test to record your first personal best.</p>';
    } else {
      bestKeys.sort().forEach(function (k) {
        var b = prog.bests[k];
        var item = document.createElement("div");
        item.className = "best-card";
        item.innerHTML =
          '<span class="best-label">' + b.level + " · " + b.duration + "s</span>" +
          '<strong class="best-wpm">' + Math.round(b.wpm) + " WPM</strong>" +
          '<span class="best-acc">' + b.accuracy + "% acc</span>";
        bestsGrid.appendChild(item);
      });
    }

    // Recent tests
    recentBody.innerHTML = "";
    var recent = prog.recent || [];
    if (!recent.length) {
      recentBody.innerHTML = '<tr><td colspan="6" class="xp-subtext">No tests recorded yet.</td></tr>';
    } else {
      recent.forEach(function (r) {
        var tr = document.createElement("tr");
        var label = r.language ? r.level + " (" + r.language + ")" : r.level;
        var dateStr = r.created_at ? String(r.created_at).slice(0, 10) : "Today";
        var sym = r.symbol_accuracy !== null && r.symbol_accuracy !== undefined
          ? r.symbol_accuracy + "%"
          : "—";
        tr.innerHTML =
          '<td class="cap-cell">' + label + "</td>" +
          "<td>" + r.duration + "s</td>" +
          "<td><strong>" + Math.round(r.wpm) + "</strong></td>" +
          "<td>" + r.accuracy + "%</td>" +
          "<td>" + sym + "</td>" +
          "<td>" + dateStr + "</td>";
        recentBody.appendChild(tr);
      });
    }
  }

  function loadAll() {
    var auth = window.KeyvoraAuth ? window.KeyvoraAuth.getState() : { authenticated: false };
    var isAuth = Boolean(auth && auth.authenticated);

    if (guestBanner) guestBanner.classList.toggle("hidden", isAuth);
    if (recoveryCard) recoveryCard.classList.toggle("hidden", !isAuth);
    if (isAuth && auth.user && auth.user.email && recoveryInput) {
      recoveryInput.value = auth.user.email;
    }

    if (isAuth) {
      Promise.all([
        fetch("/api/profile").then(function (r) { return r.json(); }),
        fetch("/api/progress?granularity=" + currentGran).then(function (r) { return r.json(); }),
        fetch("/api/heatmap").then(function (r) { return r.json(); }),
      ]).then(function (res) {
        renderProfile(res[0]);
        renderProgress(res[1]);
        if (window.KeyvoraHeatmap) {
          window.KeyvoraHeatmap.render(heatmapEl, heatmapTipEl, res[2].keys || []);
        }
      });
    } else if (window.KeyvoraGuestStore) {
      renderProfile(window.KeyvoraGuestStore.getGuestProfile());
      renderProgress(buildGuestProgress(currentGran));
      if (window.KeyvoraHeatmap) {
        window.KeyvoraHeatmap.render(
          heatmapEl,
          heatmapTipEl,
          window.KeyvoraGuestStore.getGuestHeatmap()
        );
      }
    }
  }

  granBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      currentGran = btn.dataset.gran || "daily";
      granBtns.forEach(function (b) {
        b.classList.toggle("is-active", b === btn);
      });
      loadAll();
    });
  });

  if (progressSigninBtn && window.KeyvoraAuth) {
    progressSigninBtn.addEventListener("click", function () {
      window.KeyvoraAuth.openModal();
    });
  }

  if (recoveryForm) {
    recoveryForm.addEventListener("submit", function (e) {
      e.preventDefault();
      var auth = window.KeyvoraAuth ? window.KeyvoraAuth.getState() : {};
      fetch("/api/profile/email", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: recoveryInput.value.trim(),
          csrf_token: auth.csrf_token || "",
        }),
      })
        .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, b: b }; }); })
        .then(function (res) {
          if (res.ok) {
            recoveryStatus.textContent = "Recovery email saved.";
          } else {
            recoveryStatus.textContent = res.b.detail || "Could not save email.";
          }
        });
    });
  }

  window.addEventListener("keyvora:authchange", loadAll);
  window.addEventListener("keyvora:themechange", loadAll);
  loadAll();
})();
