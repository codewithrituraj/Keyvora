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
  var survivalBestsGrid = document.getElementById("survival-bests-grid");
  var certificatesList = document.getElementById("certificates-list");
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
    var isAuth = window.KeyvoraAuth && window.KeyvoraAuth.getState().authenticated;
    if (!recent.length) {
      recentBody.innerHTML = '<tr><td colspan="7" class="xp-subtext">No tests recorded yet.</td></tr>';
    } else {
      recent.forEach(function (r) {
        var tr = document.createElement("tr");
        var label = r.language ? r.level + " (" + r.language + ")" : r.level;
        var dateStr = r.created_at ? String(r.created_at).slice(0, 10) : "Today";
        var sym = r.symbol_accuracy !== null && r.symbol_accuracy !== undefined
          ? r.symbol_accuracy + "%"
          : "—";

        var certTd = document.createElement("td");
        if ((r.duration || 0) < 60) {
          certTd.innerHTML = '<span class="xp-subtext">—</span>';
        } else if (!isAuth) {
          certTd.innerHTML = '<span class="xp-subtext">Sign in</span>';
        } else if (r.certificate_id && window.KeyvoraCerts) {
          var wrap = document.createElement("div");
          wrap.className = "table-cert-actions";
          window.KeyvoraCerts.renderIssuedButtons(wrap, {
            verification_id: r.certificate_id,
            image_url: "/api/certificates/" + r.certificate_id + "/image",
            verify_url: window.location.origin + "/verify/" + r.certificate_id,
          });
          certTd.appendChild(wrap);
        } else if (r.id && window.KeyvoraCerts) {
          var getBtn = document.createElement("button");
          getBtn.type = "button";
          getBtn.className = "secondary-btn cert-table-btn";
          getBtn.textContent = "Get certificate";
          getBtn.addEventListener("click", function () {
            getBtn.disabled = true;
            getBtn.textContent = "Issuing...";
            window.KeyvoraCerts.requestCertificate(r.id, function (certData) {
              var wrap = document.createElement("div");
              wrap.className = "table-cert-actions";
              window.KeyvoraCerts.renderIssuedButtons(wrap, certData);
              certTd.innerHTML = "";
              certTd.appendChild(wrap);
            });
          });
          certTd.appendChild(getBtn);
        } else {
          certTd.innerHTML = '<span class="xp-subtext">—</span>';
        }

        tr.innerHTML =
          '<td class="cap-cell">' + label + "</td>" +
          "<td>" + r.duration + "s</td>" +
          "<td><strong>" + Math.round(r.wpm) + "</strong></td>" +
          "<td>" + r.accuracy + "%</td>" +
          "<td>" + sym + "</td>" +
          "<td>" + dateStr + "</td>";
        tr.appendChild(certTd);
        recentBody.appendChild(tr);
      });
    }

    if (certificatesList) {
      var certs = prog.certificates || [];
      certificatesList.innerHTML = "";
      if (!certs.length) {
        certificatesList.innerHTML =
          '<p class="xp-subtext">Complete any 60s+ test while signed in, then click "Get certificate" on the results screen or in Recent Tests below.</p>';
      } else {
        certs.forEach(function (c) {
          var card = document.createElement("div");
          card.className = "best-card";
          card.innerHTML =
            '<span class="best-label">' + c.level + " · " + c.duration + "s · " + c.date + "</span>" +
            '<strong class="best-wpm">' + c.wpm + " WPM</strong>" +
            '<span class="best-acc">' + c.accuracy + "% acc · " + c.verification_id + "</span>";
          var actions = document.createElement("div");
          actions.className = "table-cert-actions";
          actions.style.marginTop = "0.5rem";
          if (window.KeyvoraCerts) {
            window.KeyvoraCerts.renderIssuedButtons(actions, {
              verification_id: c.verification_id,
              image_url: "/api/certificates/" + c.verification_id + "/image",
              verify_url: window.location.origin + "/verify/" + c.verification_id,
            });
          }
          card.appendChild(actions);
          certificatesList.appendChild(card);
        });
      }
    }
  }

  function renderSurvivalBests(bestsMap) {
    if (!survivalBestsGrid) return;
    var keys = Object.keys(bestsMap || {});
    survivalBestsGrid.innerHTML = "";
    if (!keys.length) {
      survivalBestsGrid.innerHTML = '<p class="xp-subtext">Play Survival Mode to record a high score.</p>';
      return;
    }
    keys.sort().forEach(function (lvl) {
      var b = bestsMap[lvl];
      var item = document.createElement("div");
      item.className = "best-card";
      item.innerHTML =
        '<span class="best-label">' + lvl + "</span>" +
        '<strong class="best-wpm">' + b.score + " pts</strong>" +
        '<span class="best-acc">Wave ' + b.wave + " · " + Math.round(b.wpm) + " WPM</span>";
      survivalBestsGrid.appendChild(item);
    });
  }

  function renderBattleStats(data) {
    var guestHint = document.getElementById("battle-guest-hint");
    var statsContent = document.getElementById("battle-stats-content");
    if (!guestHint || !statsContent) return;

    if (!data || !data.authenticated) {
      guestHint.classList.remove("hidden");
      statsContent.classList.add("hidden");
      return;
    }
    guestHint.classList.add("hidden");
    statsContent.classList.remove("hidden");

    var playedEl = document.getElementById("bat-played");
    var wlEl = document.getElementById("bat-wl");
    var winrateEl = document.getElementById("bat-winrate");
    var bestWpmEl = document.getElementById("bat-best-wpm");
    var bodyEl = document.getElementById("recent-battles-body");

    if (playedEl) playedEl.textContent = String(data.battles_played || 0);
    if (wlEl) wlEl.textContent = (data.wins || 0) + " / " + (data.losses || 0);
    if (winrateEl) winrateEl.textContent = (data.win_rate || 0) + "%";
    if (bestWpmEl) bestWpmEl.textContent = String(Math.round(data.best_wpm || 0));

    if (!bodyEl) return;
    bodyEl.innerHTML = "";
    var battles = data.recent_battles || [];
    if (!battles.length) {
      bodyEl.innerHTML = '<tr><td colspan="6" class="xp-subtext">No battles recorded yet.</td></tr>';
      return;
    }
    battles.forEach(function (b) {
      var tr = document.createElement("tr");
      var modeLabel = b.mode === "timed" ? ("Timed " + (b.duration || 60) + "s") : "Race";
      var lvlLabel = b.language ? (b.level + " (" + b.language + ")") : b.level;
      var dateStr = b.finished_at ? new Date(b.finished_at).toLocaleDateString() : "";
      tr.innerHTML =
        '<td><span class="battle-res-badge is-' + b.result + '">' + b.result.toUpperCase() + "</span></td>" +
        "<td>" + (b.opponent_name || "Opponent") + " (" + Math.round(b.opponent_wpm || 0) + " WPM)</td>" +
        "<td>" + lvlLabel + " · " + modeLabel + "</td>" +
        "<td><strong>" + Math.round(b.wpm) + "</strong></td>" +
        "<td>" + Math.round(b.accuracy) + "%</td>" +
        "<td>" + dateStr + "</td>";
      bodyEl.appendChild(tr);
    });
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
        fetch("/api/survival/best").then(function (r) { return r.json(); }),
        fetch("/api/battle/stats").then(function (r) { return r.json(); }),
      ]).then(function (res) {
        renderProfile(res[0]);
        renderProgress(res[1]);
        if (window.KeyvoraHeatmap) {
          window.KeyvoraHeatmap.render(heatmapEl, heatmapTipEl, res[2].keys || []);
        }
        renderSurvivalBests(res[3].bests || {});
        renderBattleStats(res[4]);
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
      renderSurvivalBests(window.KeyvoraGuestStore.getGuestSurvivalBests());
      renderBattleStats({ authenticated: false });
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
