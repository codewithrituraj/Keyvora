(function () {
  "use strict";

  var survivalBtn = document.getElementById("survival-mode-btn");
  var survivalStage = document.getElementById("survival-stage");
  if (!survivalBtn || !survivalStage) return;

  var typingStage = document.getElementById("typing-stage");
  var resultsPanel = document.getElementById("results-panel");
  var customPanel = document.getElementById("custom-panel");
  var devLangBar = document.getElementById("dev-lang-bar");
  var levelBtns = document.querySelectorAll(".level-btn");
  var timerBtns = document.querySelectorAll(".timer-btn");

  var diffBtns = document.querySelectorAll(".survival-diff-btn");
  var arenaEl = document.getElementById("survival-arena");
  var mobileInput = document.getElementById("survival-mobile-input");
  var tapHint = document.getElementById("survival-tap-hint");
  var pauseOverlay = document.getElementById("survival-pause-overlay");
  var gameoverEl = document.getElementById("survival-gameover");

  var scoreEl = document.getElementById("surv-score");
  var comboEl = document.getElementById("surv-combo");
  var waveEl = document.getElementById("surv-wave");
  var livesEl = document.getElementById("surv-lives");
  var wpmEl = document.getElementById("surv-wpm");
  var restartBtn = document.getElementById("survival-restart-btn");
  var pauseBtn = document.getElementById("survival-pause-btn");
  var resumeBtn = document.getElementById("survival-resume-btn");
  var playAgainBtn = document.getElementById("survival-play-again-btn");

  var goScoreEl = document.getElementById("go-score");
  var goWordsEl = document.getElementById("go-words");
  var goComboEl = document.getElementById("go-combo");
  var goWaveEl = document.getElementById("go-wave");
  var goWpmEl = document.getElementById("go-wpm");
  var goAccEl = document.getElementById("go-acc");
  var goBestEl = document.getElementById("go-best");

  var reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var s = {
    active: false,
    level: "beginner",
    pool: [],
    poolIdx: 0,
    falling: [], // { id, text, el, x, y, speed, typed }
    lockedId: null,
    nextId: 1,
    lives: 5,
    score: 0,
    comboStreak: 0,
    multiplier: 1,
    longestCombo: 0,
    wave: 1,
    wordsDestroyed: 0,
    correctKeystrokes: 0,
    totalKeystrokes: 0,
    paused: false,
    over: false,
    startTime: 0,
    pausedAt: 0,
    pausedTotalMs: 0,
    lastFrame: 0,
    spawnTimerMs: 0,
    rafId: null,
  };

  function getGuestBest(level) {
    if (window.KeyvoraGuestStore) {
      var b = window.KeyvoraGuestStore.getGuestSurvivalBests();
      return b[level] ? b[level].score : 0;
    }
    return 0;
  }

  function renderLives() {
    if (!livesEl) return;
    livesEl.innerHTML = "";
    for (var i = 0; i < 5; i++) {
      var bar = document.createElement("span");
      bar.className = "life-bar" + (i < s.lives ? " is-alive" : " is-lost");
      bar.setAttribute("aria-hidden", "true");
      livesEl.appendChild(bar);
    }
    livesEl.setAttribute("aria-label", s.lives + " of 5 lives remaining");
  }

  function updateHUD() {
    if (scoreEl) scoreEl.textContent = String(s.score);
    if (comboEl) comboEl.textContent = "x" + s.multiplier;
    if (waveEl) waveEl.textContent = String(s.wave);
    if (wpmEl) {
      var elapsedSec = Math.max(1, (Date.now() - s.startTime - s.pausedTotalMs) / 1000);
      var wpm = Math.round((s.correctKeystrokes / 5) / (elapsedSec / 60));
      wpmEl.textContent = String(wpm);
    }
    renderLives();
  }

  function fetchWordPool(level) {
    return fetch("/api/words?level=" + encodeURIComponent(level) + "&count=200")
      .then(function (r) { return r.json(); })
      .then(function (d) { return d.words || []; });
  }

  function pickNextWord() {
    if (s.poolIdx >= s.pool.length - 15) {
      fetchWordPool(s.level).then(function (more) {
        s.pool = s.pool.concat(more);
      }).catch(function () {});
    }
    // Ramp word length in later waves
    var minLen = s.wave >= 6 ? 5 : (s.wave >= 3 ? 4 : 2);
    for (var tries = 0; tries < 12 && s.poolIdx < s.pool.length; tries++) {
      var w = s.pool[s.poolIdx++];
      if (w && w.length >= minLen) return w;
    }
    return s.pool[s.poolIdx++ % Math.max(1, s.pool.length)] || "keyvora";
  }

  function spawnWord() {
    if (!arenaEl || s.over || s.paused) return;
    var text = pickNextWord();
    var el = document.createElement("div");
    el.className = "survival-word";
    for (var i = 0; i < text.length; i++) {
      var span = document.createElement("span");
      span.className = "sw-char";
      span.textContent = text[i];
      el.appendChild(span);
    }
    arenaEl.appendChild(el);

    var arenaW = arenaEl.clientWidth || 700;
    var wordW = el.offsetWidth || 90;
    var maxX = Math.max(12, arenaW - wordW - 16);
    var x = 12 + Math.random() * maxX;
    var baseSpeed = s.level === "master" ? 48 : (s.level === "learner" ? 38 : 30);
    var speed = baseSpeed + (s.wave - 1) * 7 + Math.random() * 10;

    el.style.transform = "translate3d(" + x + "px, 0px, 0)";
    s.falling.push({
      id: s.nextId++,
      text: text,
      el: el,
      x: x,
      y: 0,
      speed: speed,
      typed: 0,
    });
  }

  function renderWordProgress(wObj) {
    var chars = wObj.el.children;
    for (var i = 0; i < chars.length; i++) {
      chars[i].classList.toggle("is-typed", i < wObj.typed);
    }
    wObj.el.classList.toggle("is-locked", s.lockedId === wObj.id);
  }

  function destroyWord(wObj, completed) {
    if (completed && !reducedMotion) {
      wObj.el.classList.add("is-burst");
      setTimeout(function () { wObj.el.remove(); }, 180);
    } else {
      wObj.el.remove();
    }
    s.falling = s.falling.filter(function (item) { return item.id !== wObj.id; });
    if (s.lockedId === wObj.id) s.lockedId = null;
  }

  function resetCombo() {
    s.comboStreak = 0;
    s.multiplier = 1;
  }

  function handleTypingChar(ch) {
    if (!s.active || s.paused || s.over || !ch || ch.length !== 1) return;
    s.totalKeystrokes++;

    var target = null;
    if (s.lockedId !== null) {
      target = s.falling.find(function (w) { return w.id === s.lockedId; }) || null;
      if (!target) s.lockedId = null;
    }

    if (!target) {
      // Lock onto lowest (closest to danger line) word starting with ch
      var candidates = s.falling.filter(function (w) { return w.text[0] === ch; });
      if (candidates.length > 0) {
        candidates.sort(function (a, b) { return b.y - a.y; });
        target = candidates[0];
        s.lockedId = target.id;
      } else {
        resetCombo();
        updateHUD();
        return;
      }
    }

    if (target.text[target.typed] === ch) {
      s.correctKeystrokes++;
      target.typed++;
      renderWordProgress(target);

      if (target.typed >= target.text.length) {
        s.wordsDestroyed++;
        s.comboStreak++;
        if (s.comboStreak > s.longestCombo) s.longestCombo = s.comboStreak;
        s.multiplier = Math.min(5, 1 + Math.floor(s.comboStreak / 3));
        s.score += (10 + target.text.length * 3) * s.multiplier;
        s.wave = 1 + Math.floor(s.wordsDestroyed / 5);
        destroyWord(target, true);
      }
    } else {
      resetCombo();
    }
    updateHUD();
  }

  function gameOver() {
    s.over = true;
    if (s.rafId) cancelAnimationFrame(s.rafId);
    document.body.classList.remove("typing-active");

    var elapsedSec = Math.max(1, Math.round((Date.now() - s.startTime - s.pausedTotalMs) / 1000));
    var wpm = Math.round((s.correctKeystrokes / 5) / (elapsedSec / 60));
    var acc = s.totalKeystrokes > 0
      ? Number(((s.correctKeystrokes / s.totalKeystrokes) * 100).toFixed(1))
      : 100;

    if (goScoreEl) goScoreEl.textContent = String(s.score);
    if (goWordsEl) goWordsEl.textContent = String(s.wordsDestroyed);
    if (goComboEl) goComboEl.textContent = String(s.longestCombo);
    if (goWaveEl) goWaveEl.textContent = String(s.wave);
    if (goWpmEl) goWpmEl.textContent = String(wpm);
    if (goAccEl) goAccEl.textContent = acc + "%";
    if (gameoverEl) gameoverEl.classList.remove("hidden");

    var scoreId = (crypto && crypto.randomUUID)
      ? crypto.randomUUID()
      : "surv-" + Date.now() + "-" + Math.random().toString(36).slice(2, 7);

    var payload = {
      level: s.level,
      score: s.score,
      wave: s.wave,
      wpm: wpm,
      accuracy: acc,
      words_destroyed: s.wordsDestroyed,
      longest_combo: s.longestCombo,
      duration_seconds: elapsedSec,
      client_date: window.KeyvoraGuestStore
        ? window.KeyvoraGuestStore.localDateStr()
        : new Date().toISOString().slice(0, 10),
      client_score_id: scoreId,
      created_at: new Date().toISOString(),
    };

    var isAuth = window.KeyvoraAuth && window.KeyvoraAuth.getState().authenticated;
    if (!isAuth && window.KeyvoraGuestStore) {
      var gRes = window.KeyvoraGuestStore.recordGuestSurvival(payload);
      if (goBestEl) goBestEl.textContent = String(getGuestBest(s.level));
      if (window.KeyvoraAuth) {
        window.KeyvoraAuth.refreshNavRPG();
        if (gRes.new_badges.indexOf("survivor") !== -1) {
          window.KeyvoraAuth.showToast("Badge unlocked: Survivor ★");
        }
      }
      return;
    }

    fetch("/api/survival/scores", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (resData) {
        if (resData && window.KeyvoraAuth) {
          window.KeyvoraAuth.refreshNavRPG();
          if (resData.new_badges && resData.new_badges.indexOf("survivor") !== -1) {
            window.KeyvoraAuth.showToast("Badge unlocked: Survivor ★");
          }
        }
        return fetch("/api/survival/best").then(function (r) { return r.json(); });
      })
      .then(function (bestData) {
        if (bestData && bestData.bests && bestData.bests[s.level] && goBestEl) {
          goBestEl.textContent = String(bestData.bests[s.level].score);
        } else if (goBestEl) {
          goBestEl.textContent = String(s.score);
        }
      })
      .catch(function () {});
  }

  function loop(ts) {
    if (!s.active || s.over) return;
    if (!s.paused) {
      var dt = s.lastFrame ? Math.min(0.08, (ts - s.lastFrame) / 1000) : 0.016;
      s.lastFrame = ts;

      var dangerY = (arenaEl.clientHeight || 360) - 34;
      var lostLife = false;
      for (var i = s.falling.length - 1; i >= 0; i--) {
        var w = s.falling[i];
        w.y += w.speed * dt;
        w.el.style.transform = "translate3d(" + w.x + "px, " + w.y.toFixed(1) + "px, 0)";
        if (w.y >= dangerY) {
          destroyWord(w, false);
          s.lives = Math.max(0, s.lives - 1);
          resetCombo();
          lostLife = true;
        }
      }
      if (lostLife) updateHUD();
      if (s.lives <= 0) {
        gameOver();
        return;
      }

      s.spawnTimerMs += dt * 1000;
      var spawnInterval = Math.max(680, 2100 - (s.wave - 1) * 145);
      if (s.spawnTimerMs >= spawnInterval) {
        s.spawnTimerMs = 0;
        spawnWord();
      }
    } else {
      s.lastFrame = ts;
    }
    s.rafId = requestAnimationFrame(loop);
  }

  function startSurvivalGame() {
    if (s.rafId) cancelAnimationFrame(s.rafId);
    s.falling.forEach(function (w) { w.el.remove(); });
    s.falling = [];
    s.lockedId = null;
    s.lives = 5;
    s.score = 0;
    s.comboStreak = 0;
    s.multiplier = 1;
    s.longestCombo = 0;
    s.wave = 1;
    s.wordsDestroyed = 0;
    s.correctKeystrokes = 0;
    s.totalKeystrokes = 0;
    s.paused = false;
    s.over = false;
    s.startTime = Date.now();
    s.pausedTotalMs = 0;
    s.lastFrame = 0;
    s.spawnTimerMs = 1500;

    if (pauseOverlay) pauseOverlay.classList.add("hidden");
    if (gameoverEl) gameoverEl.classList.add("hidden");
    updateHUD();

    fetchWordPool(s.level).then(function (words) {
      s.pool = words;
      s.poolIdx = 0;
      spawnWord();
      s.rafId = requestAnimationFrame(loop);
    });
  }

  function togglePause() {
    if (!s.active || s.over) return;
    s.paused = !s.paused;
    if (s.paused) {
      s.pausedAt = Date.now();
      if (pauseOverlay) pauseOverlay.classList.remove("hidden");
    } else {
      s.pausedTotalMs += Date.now() - s.pausedAt;
      if (pauseOverlay) pauseOverlay.classList.add("hidden");
    }
  }

  function enterSurvival() {
    s.active = true;
    survivalBtn.classList.add("is-active");
    levelBtns.forEach(function (b) { b.classList.remove("is-active"); });
    timerBtns.forEach(function (b) { b.classList.add("is-dimmed"); });
    if (typingStage) typingStage.classList.add("hidden");
    if (resultsPanel) resultsPanel.classList.add("hidden");
    if (customPanel) customPanel.classList.add("hidden");
    if (devLangBar) devLangBar.classList.add("hidden");
    survivalStage.classList.remove("hidden");
    startSurvivalGame();
  }

  function exitSurvival() {
    if (!s.active) return;
    s.active = false;
    if (s.rafId) cancelAnimationFrame(s.rafId);
    survivalBtn.classList.remove("is-active");
    timerBtns.forEach(function (b) { b.classList.remove("is-dimmed"); });
    survivalStage.classList.add("hidden");
  }

  survivalBtn.addEventListener("click", enterSurvival);
  levelBtns.forEach(function (btn) {
    btn.addEventListener("click", exitSurvival);
  });

  diffBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      s.level = btn.dataset.survLevel || "beginner";
      diffBtns.forEach(function (b) { b.classList.toggle("is-active", b === btn); });
      if (s.active) startSurvivalGame();
    });
  });

  if (restartBtn) restartBtn.addEventListener("click", startSurvivalGame);
  if (playAgainBtn) playAgainBtn.addEventListener("click", startSurvivalGame);
  if (pauseBtn) pauseBtn.addEventListener("click", togglePause);
  if (resumeBtn) resumeBtn.addEventListener("click", togglePause);

  if (arenaEl && mobileInput) {
    arenaEl.addEventListener("click", function () {
      mobileInput.focus({ preventScroll: true });
      if (tapHint) tapHint.classList.add("hidden");
    });
    mobileInput.addEventListener("input", function () {
      var val = mobileInput.value;
      mobileInput.value = "";
      for (var i = 0; i < val.length; i++) {
        handleTypingChar(val[i]);
      }
    });
  }

  // Capture keystrokes in capture phase when Survival is active so typing-engine doesn't intercept
  document.addEventListener(
    "keydown",
    function (e) {
      if (!s.active) return;
      var modalEl = document.getElementById("auth-modal");
      if (modalEl && !modalEl.classList.contains("hidden")) return;

      if (e.key === "Escape") {
        e.preventDefault();
        e.stopImmediatePropagation();
        togglePause();
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key.length === 1 && !s.paused && !s.over) {
        e.preventDefault();
        e.stopImmediatePropagation();
        handleTypingChar(e.key);
      }
    },
    true
  );
})();
