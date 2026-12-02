(function () {
  "use strict";

  var ALLOWED_DURATIONS = [15, 30, 45, 60, 90, 120, 150, 180, 210, 240, 270, 300];
  var MAX_DURATION = 300;
  var MAX_CUSTOM_CHARS = 10000;
  var MAX_EXTRA_CHARS = 15;
  var DURATION_STORAGE_KEY = "keyvora_duration";

  var appEl = document.getElementById("typing-app");
  if (!appEl) return;

  var defaultLevel = appEl.dataset.defaultLevel || "beginner";
  var defaultDuration = parseInt(appEl.dataset.defaultDuration || "60", 10);
  var defaultLanguage = appEl.dataset.defaultLanguage || "python";
  var isCustomRoute = appEl.dataset.customMode === "true";
  var isRouteLocked = appEl.dataset.routeLocked === "true";

  // DOM references
  var levelBtns = document.querySelectorAll(".level-btn");
  var timerBtns = document.querySelectorAll(".timer-btn");
  var devLangBar = document.getElementById("dev-lang-bar");
  var devLangBtns = document.querySelectorAll(".dev-lang-btn");
  var devMobileKeys = document.getElementById("dev-mobile-keys");
  var devTabBtn = document.getElementById("dev-tab-btn");
  var devEnterBtn = document.getElementById("dev-enter-btn");
  var customPanel = document.getElementById("custom-panel");
  var customTextarea = document.getElementById("custom-textarea");
  var customCharCount = document.getElementById("custom-char-count");
  var applyCustomBtn = document.getElementById("apply-custom-btn");

  var typingStage = document.getElementById("typing-stage");
  var wordsViewport = document.getElementById("words-viewport");
  var wordsTrack = document.getElementById("words-track");
  var wordsList = document.getElementById("words-list");
  var caretEl = document.getElementById("caret");
  var focusOverlay = document.getElementById("focus-overlay");
  var mobileInput = document.getElementById("mobile-input");

  var liveWpmEl = document.getElementById("live-wpm");
  var liveAccEl = document.getElementById("live-acc");
  var liveTimerEl = document.getElementById("live-timer");
  var livePbEl = document.getElementById("live-pb");
  var restartBtn = document.getElementById("restart-btn");

  var resultsPanel = document.getElementById("results-panel");
  var resultsMeta = document.getElementById("results-meta");
  var pbBadge = document.getElementById("pb-badge");
  var xpGainPill = document.getElementById("xp-gain-pill");
  var resWpmEl = document.getElementById("res-wpm");
  var resRawWpmEl = document.getElementById("res-raw-wpm");
  var resAccEl = document.getElementById("res-acc");
  var resConsistencyEl = document.getElementById("res-consistency");
  var resSymbolCard = document.getElementById("res-symbol-card");
  var resSymbolAccEl = document.getElementById("res-symbol-acc");
  var resCorrectEl = document.getElementById("res-correct");
  var resIncorrectEl = document.getElementById("res-incorrect");
  var resExtraEl = document.getElementById("res-extra");
  var resMissedEl = document.getElementById("res-missed");
  var wpmChartCanvas = document.getElementById("wpm-chart");
  var resultsHeatmapEl = document.getElementById("results-heatmap");
  var resultsHeatmapTipEl = document.getElementById("results-heatmap-tip");
  var guestSaveBanner = document.getElementById("guest-save-banner");
  var bannerSigninBtn = document.getElementById("banner-signin-btn");
  var resRestartBtn = document.getElementById("res-restart-btn");
  var resNextBtn = document.getElementById("res-next-btn");
  var resCopyBtn = document.getElementById("res-copy-btn");

  var state = {
    level: isCustomRoute ? "custom" : defaultLevel,
    devLanguage: defaultLanguage,
    duration: sanitizeDuration(defaultDuration),
    // Word mode state
    words: [],
    wordStates: [],
    wordIndex: 0,
    charIndex: 0,
    // Developer snippet mode state
    devChars: [], // { expected, el, typed }
    devIndex: 0,
    devRawText: "",
    // Shared test state
    started: false,
    finished: false,
    startTime: 0,
    remaining: 60,
    timerId: null,
    sampleId: null,
    isFetchingMore: false,
    correctKeystrokes: 0,
    totalKeystrokes: 0,
    symbolAttempts: 0,
    symbolCorrect: 0,
    keyStatsMap: {},
    lastKeystrokePerf: 0,
    wpmSamples: [],
    rawSamples: [],
    timeLabels: [],
    lastSampleCorrect: 0,
    lastSampleTyped: 0,
    tabPressed: false,
    lastResultPayload: null,
  };

  function sanitizeDuration(val) {
    var num = parseInt(val, 10);
    if (isNaN(num) || num > MAX_DURATION || ALLOWED_DURATIONS.indexOf(num) === -1) {
      return 60;
    }
    return num;
  }

  function loadSavedDuration() {
    if (isRouteLocked) return state.duration;
    try {
      var saved = localStorage.getItem(DURATION_STORAGE_KEY);
      if (saved) return sanitizeDuration(saved);
    } catch (e) {}
    return state.duration;
  }

  function saveDuration(dur) {
    try {
      localStorage.setItem(DURATION_STORAGE_KEY, String(dur));
    } catch (e) {}
  }

  function getPBKey(level, duration) {
    return "keyvora_pb_" + level + "_" + duration;
  }

  function getPersonalBest(level, duration) {
    try {
      var raw = localStorage.getItem(getPBKey(level, duration));
      return raw ? parseFloat(raw) : null;
    } catch (e) {
      return null;
    }
  }

  function setPersonalBest(level, duration, wpm) {
    try {
      localStorage.setItem(getPBKey(level, duration), String(wpm));
    } catch (e) {}
  }

  function updatePBDisplay() {
    var pb = getPersonalBest(state.level, state.duration);
    livePbEl.textContent = pb !== null ? Math.round(pb) + " wpm" : "—";
  }

  function syncCloudPersonalBests() {
    if (!window.KeyvoraAuth || !window.KeyvoraAuth.getState().authenticated) return;
    fetch("/api/progress")
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data || !data.authenticated || !data.bests) return;
        Object.keys(data.bests).forEach(function (k) {
          var item = data.bests[k];
          if (!item || typeof item.wpm !== "number") return;
          var cur = getPersonalBest(item.level, item.duration);
          if (cur === null || item.wpm > cur) {
            setPersonalBest(item.level, item.duration, item.wpm);
          }
        });
        updatePBDisplay();
      })
      .catch(function () {});
  }

  function sanitizeCustomText(raw) {
    return String(raw || "")
      .replace(/[\u0000-\u001F\u007F]/g, " ")
      .trim()
      .replace(/\s+/g, " ")
      .slice(0, MAX_CUSTOM_CHARS);
  }

  function isSymbolChar(ch) {
    return ch && /[^a-zA-Z0-9\s]/.test(ch);
  }

  function recordKeyPerf(expectedChar, isCorrect) {
    var now = performance.now();
    var delta = state.lastKeystrokePerf > 0 ? now - state.lastKeystrokePerf : 140;
    state.lastKeystrokePerf = now;
    var clampedMs = Math.max(20, Math.min(2000, delta));

    var key = String(expectedChar || "").toLowerCase();
    if (!key || key === "\n") return;
    if (key.length > 1) key = key.charAt(0);

    var entry = state.keyStatsMap[key];
    if (!entry) {
      state.keyStatsMap[key] = {
        key: key,
        attempts: 1,
        mistakes: isCorrect ? 0 : 1,
        totalMs: clampedMs,
      };
    } else {
      entry.attempts += 1;
      if (!isCorrect) entry.mistakes += 1;
      entry.totalMs += clampedMs;
    }
  }

  function getKeyStatsArray() {
    return Object.keys(state.keyStatsMap).map(function (k) {
      var e = state.keyStatsMap[k];
      return {
        key: e.key,
        attempts: e.attempts,
        mistakes: e.mistakes,
        avg_ms: Math.round((e.totalMs / Math.max(1, e.attempts)) * 10) / 10,
      };
    });
  }

  function syncActivePills() {
    levelBtns.forEach(function (btn) {
      btn.classList.toggle("is-active", btn.dataset.level === state.level);
    });
    timerBtns.forEach(function (btn) {
      btn.classList.toggle("is-active", parseInt(btn.dataset.duration, 10) === state.duration);
    });
    devLangBtns.forEach(function (btn) {
      btn.classList.toggle("is-active", btn.dataset.lang === state.devLanguage);
    });
    if (customPanel) customPanel.classList.toggle("hidden", state.level !== "custom");
    if (devLangBar) devLangBar.classList.toggle("hidden", state.level !== "developer");
    if (devMobileKeys) devMobileKeys.classList.toggle("hidden", state.level !== "developer");
    wordsViewport.classList.toggle("is-dev-mode", state.level === "developer");
    wordsList.classList.toggle("is-dev-list", state.level === "developer");
  }

  function fetchWords(level, count) {
    return fetch("/api/words?level=" + encodeURIComponent(level) + "&count=" + count)
      .then(function (res) {
        if (!res.ok) throw new Error("Failed to load words");
        return res.json();
      })
      .then(function (data) { return data.words || []; });
  }

  function fetchDevSnippets(language, count) {
    return fetch("/api/dev-snippets?language=" + encodeURIComponent(language) + "&count=" + count)
      .then(function (res) {
        if (!res.ok) throw new Error("Failed to load snippets");
        return res.json();
      })
      .then(function (data) { return data.snippets || []; });
  }

  function createWordEl(wordStr) {
    var wordEl = document.createElement("div");
    wordEl.className = "word";
    for (var i = 0; i < wordStr.length; i++) {
      var span = document.createElement("span");
      span.className = "letter";
      span.textContent = wordStr[i];
      wordEl.appendChild(span);
    }
    return wordEl;
  }

  function appendWords(newWords) {
    var frag = document.createDocumentFragment();
    newWords.forEach(function (w) {
      state.words.push(w);
      state.wordStates.push({ typed: "", extra: [] });
      frag.appendChild(createWordEl(w));
    });
    wordsList.appendChild(frag);
  }

  function appendDevSnippets(snippets) {
    var frag = document.createDocumentFragment();
    snippets.forEach(function (snippet) {
      if (state.devChars.length > 0) {
        // Add newline separator between snippets
        var sepLine = document.createElement("div");
        sepLine.className = "dev-line dev-spacer";
        var sepSpan = document.createElement("span");
        sepSpan.className = "letter dev-newline";
        sepSpan.textContent = "↵";
        sepLine.appendChild(sepSpan);
        frag.appendChild(sepLine);
        state.devChars.push({ expected: "\n", el: sepSpan, typed: null });
      }

      var lines = snippet.split("\n");
      lines.forEach(function (lineStr, lineIdx) {
        var lineEl = document.createElement("div");
        lineEl.className = "dev-line";
        for (var i = 0; i < lineStr.length; i++) {
          var ch = lineStr[i];
          var span = document.createElement("span");
          span.className = "letter";
          span.textContent = ch === " " ? "\u00A0" : ch;
          lineEl.appendChild(span);
          state.devChars.push({ expected: ch, el: span, typed: null });
        }
        if (lineIdx < lines.length - 1) {
          var nlSpan = document.createElement("span");
          nlSpan.className = "letter dev-newline";
          nlSpan.textContent = "↵";
          lineEl.appendChild(nlSpan);
          state.devChars.push({ expected: "\n", el: nlSpan, typed: null });
        }
        frag.appendChild(lineEl);
      });
    });
    wordsList.appendChild(frag);
  }

  function clearTimers() {
    if (state.timerId) {
      clearInterval(state.timerId);
      state.timerId = null;
    }
    if (state.sampleId) {
      clearInterval(state.sampleId);
      state.sampleId = null;
    }
  }

  function setTypingActive(active) {
    document.body.classList.toggle("typing-active", active);
  }

  function resetTest(keepCustomWords) {
    clearTimers();
    setTypingActive(false);

    state.wordIndex = 0;
    state.charIndex = 0;
    state.devChars = [];
    state.devIndex = 0;
    state.started = false;
    state.finished = false;
    state.startTime = 0;
    state.remaining = state.duration;
    state.correctKeystrokes = 0;
    state.totalKeystrokes = 0;
    state.symbolAttempts = 0;
    state.symbolCorrect = 0;
    state.keyStatsMap = {};
    state.lastKeystrokePerf = 0;
    state.wpmSamples = [];
    state.rawSamples = [];
    state.timeLabels = [];
    state.lastSampleCorrect = 0;
    state.lastSampleTyped = 0;
    state.isFetchingMore = false;

    liveWpmEl.textContent = "0";
    liveAccEl.textContent = "100%";
    liveTimerEl.textContent = state.duration + "s";
    updatePBDisplay();

    typingStage.classList.remove("hidden");
    resultsPanel.classList.add("hidden");
    pbBadge.classList.add("hidden");
    if (xpGainPill) xpGainPill.classList.add("hidden");
    if (resSymbolCard) resSymbolCard.classList.add("hidden");
    wordsTrack.style.transform = "translateY(0px)";

    if (state.level === "developer") {
      wordsList.innerHTML = "";
      fetchDevSnippets(state.devLanguage, 14).then(function (snippets) {
        appendDevSnippets(snippets);
        updateCaret();
        focusTest();
      });
      return;
    }

    if (state.level === "custom") {
      var text = sanitizeCustomText(customTextarea.value);
      if (!text && !keepCustomWords) {
        text = "Paste your custom text above and click Start Custom Test to begin practicing.";
      }
      var customWords = text.split(" ").filter(Boolean);
      state.words = [];
      state.wordStates = [];
      wordsList.innerHTML = "";
      appendWords(customWords);
      updateCaret();
      focusTest();
      return;
    }

    state.words = [];
    state.wordStates = [];
    wordsList.innerHTML = "";
    fetchWords(state.level, 160).then(function (words) {
      appendWords(words);
      updateCaret();
      focusTest();
    });
  }

  function focusTest() {
    if (state.finished) return;
    focusOverlay.classList.add("hidden");
    if (window.innerWidth <= 768 && mobileInput) {
      mobileInput.focus({ preventScroll: true });
    } else {
      wordsViewport.focus({ preventScroll: true });
    }
  }

  function updateCaret() {
    if (state.level === "developer") {
      var item = state.devChars[state.devIndex];
      if (!item || !item.el) return;
      var lineEl = item.el.parentElement;
      var left = lineEl.offsetLeft + item.el.offsetLeft;
      var top = lineEl.offsetTop + item.el.offsetTop;
      caretEl.style.transform = "translate3d(" + left + "px, " + top + "px, 0)";
      var lh = lineEl.offsetHeight || 28;
      if (top > lh * 2) {
        wordsTrack.style.transform = "translateY(-" + (top - lh) + "px)";
      } else {
        wordsTrack.style.transform = "translateY(0px)";
      }
      return;
    }

    var wordEl = wordsList.children[state.wordIndex];
    if (!wordEl) return;

    var letters = wordEl.children;
    var wLeft = 0;
    var wTop = wordEl.offsetTop;

    if (state.charIndex < letters.length) {
      var target = letters[state.charIndex];
      wLeft = wordEl.offsetLeft + target.offsetLeft;
      wTop = wordEl.offsetTop + target.offsetTop;
    } else if (letters.length > 0) {
      var last = letters[letters.length - 1];
      wLeft = wordEl.offsetLeft + last.offsetLeft + last.offsetWidth;
      wTop = wordEl.offsetTop + last.offsetTop;
    } else {
      wLeft = wordEl.offsetLeft;
    }

    caretEl.style.transform = "translate3d(" + wLeft + "px, " + wTop + "px, 0)";

    var lineHeight = wordEl.offsetHeight || 38;
    var maxVisibleTop = lineHeight + 6;
    if (wTop > maxVisibleTop) {
      wordsTrack.style.transform = "translateY(-" + (wTop - lineHeight) + "px)";
    } else {
      wordsTrack.style.transform = "translateY(0px)";
    }
  }

  function computeCharBreakdown() {
    if (state.level === "developer") {
      var dCorrect = 0;
      var dIncorrect = 0;
      for (var d = 0; d < state.devIndex && d < state.devChars.length; d++) {
        var entry = state.devChars[d];
        if (entry.typed === entry.expected) dCorrect++;
        else dIncorrect++;
      }
      return {
        correct: dCorrect,
        incorrect: dIncorrect,
        extra: 0,
        missed: 0,
        totalTyped: dCorrect + dIncorrect,
      };
    }

    var correct = 0;
    var incorrect = 0;
    var extra = 0;
    var missed = 0;
    var limit = Math.min(state.wordIndex + 1, state.words.length);

    for (var i = 0; i < limit; i++) {
      var target = state.words[i];
      var st = state.wordStates[i];
      if (!st) continue;
      var typed = st.typed;
      if (i > state.wordIndex && typed.length === 0) continue;

      for (var c = 0; c < target.length; c++) {
        if (c < typed.length) {
          if (typed[c] === target[c]) correct++;
          else incorrect++;
        } else if (i < state.wordIndex) {
          missed++;
        }
      }
      extra += st.extra.length;
    }

    return {
      correct: correct,
      incorrect: incorrect,
      extra: extra,
      missed: missed,
      totalTyped: correct + incorrect + extra,
    };
  }

  function calcWpm(correctChars, seconds) {
    if (seconds <= 0 || correctChars <= 0) return 0;
    return (correctChars / 5) / (seconds / 60);
  }

  function calcConsistency(samples) {
    if (samples.length < 2) return samples.length ? 100 : 0;
    var sum = samples.reduce(function (a, b) { return a + b; }, 0);
    var mean = sum / samples.length;
    if (mean <= 0) return 0;
    var variance = samples.reduce(function (acc, x) {
      return acc + Math.pow(x - mean, 2);
    }, 0) / samples.length;
    var cv = (Math.sqrt(variance) / mean) * 100;
    return Math.max(0, Math.min(100, 100 - cv));
  }

  function updateLiveStats() {
    var elapsed = state.started ? Math.max(0.5, (Date.now() - state.startTime) / 1000) : 0;
    var stats = computeCharBreakdown();
    var wpm = Math.round(calcWpm(stats.correct, elapsed));
    var acc = state.totalKeystrokes > 0
      ? Math.round((state.correctKeystrokes / state.totalKeystrokes) * 100)
      : 100;

    liveWpmEl.textContent = String(wpm);
    liveAccEl.textContent = acc + "%";
  }

  function recordIntervalSample() {
    var elapsedSec = Math.max(1, Math.round((Date.now() - state.startTime) / 1000));
    var stats = computeCharBreakdown();
    var deltaCorrect = Math.max(0, stats.correct - state.lastSampleCorrect);
    var deltaTyped = Math.max(0, stats.totalTyped - state.lastSampleTyped);

    state.lastSampleCorrect = stats.correct;
    state.lastSampleTyped = stats.totalTyped;

    state.wpmSamples.push(Math.round((deltaCorrect / 5) * 60));
    state.rawSamples.push(Math.round((deltaTyped / 5) * 60));
    state.timeLabels.push(elapsedSec);
  }

  function startTestIfNeeded() {
    if (state.started) return;
    state.started = true;
    state.startTime = Date.now();
    state.lastKeystrokePerf = performance.now();
    setTypingActive(true);

    state.timerId = setInterval(function () {
      var elapsed = Math.floor((Date.now() - state.startTime) / 1000);
      state.remaining = Math.max(0, state.duration - elapsed);
      liveTimerEl.textContent = state.remaining + "s";
      updateLiveStats();
      if (state.remaining <= 0) {
        finishTest();
      }
    }, 250);

    state.sampleId = setInterval(recordIntervalSample, 1000);
  }

  function maybeAppendMoreWords() {
    if (state.level === "custom" || state.isFetchingMore) return;
    if (state.level === "developer") {
      if (state.devIndex >= state.devChars.length - 180) {
        state.isFetchingMore = true;
        fetchDevSnippets(state.devLanguage, 8)
          .then(function (more) { appendDevSnippets(more); })
          .finally(function () { state.isFetchingMore = false; });
      }
      return;
    }
    if (state.wordIndex >= state.words.length - 45) {
      state.isFetchingMore = true;
      fetchWords(state.level, 100)
        .then(function (more) { appendWords(more); })
        .finally(function () { state.isFetchingMore = false; });
    }
  }

  function showXPAndBadges(xpGained, playerLevel, newBadges) {
    if (xpGainPill) {
      xpGainPill.textContent = "+" + xpGained + " XP · Lvl " + playerLevel;
      xpGainPill.classList.remove("hidden");
    }
    if (window.KeyvoraAuth) {
      window.KeyvoraAuth.refreshNavRPG();
      if (newBadges && newBadges.length && window.KeyvoraGuestStore) {
        newBadges.forEach(function (bid) {
          var found = window.KeyvoraGuestStore.BADGE_CATALOG.find(function (b) { return b.id === bid; });
          window.KeyvoraAuth.showToast("Badge unlocked: " + (found ? found.name : bid) + " ★");
        });
      }
    }
  }

  function finishTest() {
    if (state.finished) return;
    state.finished = true;
    clearTimers();
    setTypingActive(false);

    var elapsed = Math.max(1, (Date.now() - state.startTime) / 1000);
    if (state.wpmSamples.length === 0) {
      recordIntervalSample();
    }

    var stats = computeCharBreakdown();
    var finalWpm = Math.round(calcWpm(stats.correct, elapsed));
    var rawWpm = Math.round(calcWpm(stats.totalTyped, elapsed));
    var accuracy = state.totalKeystrokes > 0
      ? Number(((state.correctKeystrokes / state.totalKeystrokes) * 100).toFixed(1))
      : 100;
    var consistency = Number(calcConsistency(state.wpmSamples).toFixed(1));
    var symbolAcc = (state.level === "developer" && state.symbolAttempts > 0)
      ? Number(((state.symbolCorrect / state.symbolAttempts) * 100).toFixed(1))
      : null;

    var prevPB = getPersonalBest(state.level, state.duration);
    var isNewPB = finalWpm > 0 && (prevPB === null || finalWpm > prevPB);
    if (isNewPB) {
      setPersonalBest(state.level, state.duration, finalWpm);
      pbBadge.classList.remove("hidden");
    } else {
      pbBadge.classList.add("hidden");
    }
    updatePBDisplay();

    resultsMeta.textContent = state.level === "developer"
      ? "Developer (" + state.devLanguage + ") · " + state.duration + "s"
      : state.level + " · " + state.duration + "s";
    resWpmEl.textContent = String(finalWpm);
    resRawWpmEl.textContent = String(rawWpm);
    resAccEl.textContent = accuracy + "%";
    resConsistencyEl.textContent = consistency + "%";

    if (resSymbolCard && resSymbolAccEl) {
      if (symbolAcc !== null) {
        resSymbolAccEl.textContent = symbolAcc + "%";
        resSymbolCard.classList.remove("hidden");
      } else {
        resSymbolCard.classList.add("hidden");
      }
    }

    resCorrectEl.textContent = String(stats.correct);
    resIncorrectEl.textContent = String(stats.incorrect);
    resExtraEl.textContent = String(stats.extra);
    resMissedEl.textContent = String(stats.missed);

    typingStage.classList.add("hidden");
    resultsPanel.classList.remove("hidden");

    var keyStatsArr = getKeyStatsArray();
    if (window.KeyvoraHeatmap && resultsHeatmapEl) {
      window.KeyvoraHeatmap.render(resultsHeatmapEl, resultsHeatmapTipEl, keyStatsArr);
    }

    if (window.KeyvoraChart) {
      window.KeyvoraChart.draw(
        wpmChartCanvas,
        state.timeLabels,
        state.wpmSamples,
        state.rawSamples
      );
    }

    var testId = (crypto && crypto.randomUUID)
      ? crypto.randomUUID()
      : "t-" + Date.now() + "-" + Math.random().toString(36).slice(2, 8);
    var mode = state.level === "developer"
      ? "developer"
      : (state.level === "custom" ? "custom" : "standard");

    var payload = {
      level: state.level,
      mode: mode,
      language: state.level === "developer" ? state.devLanguage : null,
      duration: state.duration,
      wpm: finalWpm,
      raw_wpm: rawWpm,
      accuracy: accuracy,
      consistency: consistency,
      symbol_accuracy: symbolAcc,
      correct_chars: stats.correct,
      incorrect_chars: stats.incorrect,
      extra_chars: stats.extra,
      missed_chars: stats.missed,
      key_stats: keyStatsArr,
      client_date: window.KeyvoraGuestStore
        ? window.KeyvoraGuestStore.localDateStr()
        : new Date().toISOString().slice(0, 10),
      client_test_id: testId,
      created_at: new Date().toISOString(),
    };
    state.lastResultPayload = payload;

    var authState = window.KeyvoraAuth ? window.KeyvoraAuth.getState() : { authenticated: false };
    var isAuth = Boolean(authState && authState.authenticated);

    if (guestSaveBanner) {
      guestSaveBanner.classList.toggle("hidden", isAuth);
    }

    if (!isAuth && window.KeyvoraGuestStore) {
      var guestRes = window.KeyvoraGuestStore.recordGuestResult(payload);
      showXPAndBadges(guestRes.xp_gained, guestRes.player_level, guestRes.new_badges);
    }

    fetch("/api/results", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      keepalive: true,
    })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (resData) {
        if (isAuth && resData) {
          showXPAndBadges(resData.xp_gained, resData.player_level, resData.new_badges);
        }
      })
      .catch(function () {});
  }

  function handleDevChar(ch) {
    if (state.devIndex >= state.devChars.length) return;
    startTestIfNeeded();
    setTypingActive(true);

    var item = state.devChars[state.devIndex];
    var isCorrect = ch === item.expected;

    state.totalKeystrokes++;
    if (isSymbolChar(item.expected)) state.symbolAttempts++;

    if (isCorrect) {
      state.correctKeystrokes++;
      if (isSymbolChar(item.expected)) state.symbolCorrect++;
      item.el.classList.add("correct");
    } else {
      item.el.classList.add("incorrect");
    }
    item.typed = ch;
    recordKeyPerf(item.expected, isCorrect);

    state.devIndex++;
    maybeAppendMoreWords();
    updateCaret();
    updateLiveStats();

    if (state.devIndex >= state.devChars.length) {
      finishTest();
    }
  }

  function handleDevTab() {
    if (state.devIndex >= state.devChars.length) return;
    startTestIfNeeded();
    setTypingActive(true);

    // Consume up to 4 consecutive spaces for indentation, or 1 char if not spaces
    var consumed = 0;
    while (
      consumed < 4 &&
      state.devIndex < state.devChars.length &&
      state.devChars[state.devIndex].expected === " "
    ) {
      handleDevChar(" ");
      consumed++;
    }
    if (consumed === 0) {
      handleDevChar(" ");
    }
  }

  function handleDevBackspace() {
    if (state.devIndex <= 0) return;
    state.devIndex--;
    var item = state.devChars[state.devIndex];
    item.typed = null;
    item.el.classList.remove("correct", "incorrect");
    updateCaret();
    updateLiveStats();
  }

  function handleCharInput(ch) {
    if (state.finished) return;
    if (state.level === "developer") {
      handleDevChar(ch);
      return;
    }

    startTestIfNeeded();
    setTypingActive(true);

    var wordEl = wordsList.children[state.wordIndex];
    var target = state.words[state.wordIndex];
    var st = state.wordStates[state.wordIndex];
    if (!wordEl || !target || !st) return;

    if (ch === " ") {
      if (st.typed.length === 0 && st.extra.length === 0) return;

      var hasErr = st.typed.length < target.length || st.extra.length > 0;
      for (var i = 0; i < st.typed.length; i++) {
        if (st.typed[i] !== target[i]) {
          hasErr = true;
          break;
        }
      }
      if (hasErr) wordEl.classList.add("has-error");

      recordKeyPerf(" ", true);

      if (state.wordIndex + 1 >= state.words.length) {
        finishTest();
        return;
      }

      state.wordIndex++;
      state.charIndex = 0;
      state.correctKeystrokes++;
      state.totalKeystrokes++;
      maybeAppendMoreWords();
      updateCaret();
      updateLiveStats();
      return;
    }

    state.totalKeystrokes++;

    if (state.charIndex < target.length) {
      var expected = target[state.charIndex];
      var letterEl = wordEl.children[state.charIndex];
      var ok = ch === expected;
      st.typed += ch;
      if (ok) {
        letterEl.classList.add("correct");
        state.correctKeystrokes++;
      } else {
        letterEl.classList.add("incorrect");
      }
      recordKeyPerf(expected, ok);
      state.charIndex++;

      if (
        state.level === "custom" &&
        state.wordIndex === state.words.length - 1 &&
        state.charIndex === target.length
      ) {
        updateCaret();
        updateLiveStats();
        finishTest();
        return;
      }
    } else if (st.extra.length < MAX_EXTRA_CHARS) {
      st.extra.push(ch);
      var extraSpan = document.createElement("span");
      extraSpan.className = "letter extra";
      extraSpan.textContent = ch;
      wordEl.appendChild(extraSpan);
      recordKeyPerf(ch, false);
      state.charIndex++;
    }

    updateCaret();
    updateLiveStats();
  }

  function handleBackspace() {
    if (state.finished) return;
    if (state.level === "developer") {
      handleDevBackspace();
      return;
    }

    var wordEl = wordsList.children[state.wordIndex];
    var target = state.words[state.wordIndex];
    var st = state.wordStates[state.wordIndex];
    if (!wordEl || !st) return;

    if (st.extra.length > 0) {
      st.extra.pop();
      wordEl.removeChild(wordEl.lastElementChild);
      state.charIndex--;
    } else if (st.typed.length > 0) {
      st.typed = st.typed.slice(0, -1);
      state.charIndex--;
      var letterEl = wordEl.children[state.charIndex];
      if (letterEl) {
        letterEl.classList.remove("correct", "incorrect");
      }
    } else if (target) {
      return;
    }

    updateCaret();
    updateLiveStats();
  }

  // Event Listeners
  document.addEventListener("keydown", function (e) {
    var modalEl = document.getElementById("auth-modal");
    if (modalEl && !modalEl.classList.contains("hidden")) return;
    if (e.target === customTextarea) return;

    if (e.key === "Escape") {
      e.preventDefault();
      resetTest(true);
      return;
    }

    if (e.key === "Tab") {
      e.preventDefault();
      if (state.level === "developer" && !state.finished) {
        focusTest();
        handleDevTab();
        return;
      }
      state.tabPressed = true;
      setTimeout(function () { state.tabPressed = false; }, 1200);
      return;
    }

    if (e.key === "Enter") {
      if (state.tabPressed) {
        e.preventDefault();
        state.tabPressed = false;
        resetTest(true);
        return;
      }
      if (state.level === "developer" && !state.finished) {
        e.preventDefault();
        focusTest();
        handleDevChar("\n");
        return;
      }
    }

    if (state.finished) return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;

    if (e.key === "Backspace") {
      e.preventDefault();
      handleBackspace();
      return;
    }

    if (e.key.length === 1) {
      e.preventDefault();
      focusTest();
      handleCharInput(e.key);
    }
  });

  if (devTabBtn) {
    devTabBtn.addEventListener("click", function () {
      if (state.level === "developer" && !state.finished) {
        focusTest();
        handleDevTab();
      }
    });
  }

  if (devEnterBtn) {
    devEnterBtn.addEventListener("click", function () {
      if (state.level === "developer" && !state.finished) {
        focusTest();
        handleDevChar("\n");
      }
    });
  }

  if (mobileInput) {
    mobileInput.addEventListener("keydown", function (e) {
      if (state.level === "developer" && !state.finished && e.key === "Enter") {
        e.preventDefault();
        handleDevChar("\n");
      }
    });
    mobileInput.addEventListener("input", function () {
      var val = mobileInput.value;
      mobileInput.value = "";
      if (!val) return;
      for (var i = 0; i < val.length; i++) {
        handleCharInput(val[i]);
      }
    });
  }

  wordsViewport.addEventListener("click", focusTest);
  focusOverlay.addEventListener("click", focusTest);

  wordsViewport.addEventListener("blur", function () {
    if (!state.finished && document.activeElement !== mobileInput) {
      focusOverlay.classList.remove("hidden");
    }
  });

  if (mobileInput) {
    mobileInput.addEventListener("blur", function () {
      if (!state.finished && document.activeElement !== wordsViewport) {
        focusOverlay.classList.remove("hidden");
      }
    });
  }

  document.addEventListener("mousemove", function () {
    if (document.body.classList.contains("typing-active")) {
      setTypingActive(false);
    }
  });

  levelBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var lvl = btn.dataset.level;
      if (!lvl) return;
      state.level = lvl;
      syncActivePills();
      resetTest(false);
    });
  });

  devLangBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var lang = btn.dataset.lang;
      if (!lang) return;
      state.devLanguage = lang;
      syncActivePills();
      resetTest(false);
    });
  });

  timerBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var dur = sanitizeDuration(btn.dataset.duration);
      state.duration = dur;
      saveDuration(dur);
      syncActivePills();
      resetTest(true);
    });
  });

  if (customTextarea) {
    customTextarea.addEventListener("input", function () {
      customCharCount.textContent = customTextarea.value.length + " / 10,000 chars";
    });
  }

  if (applyCustomBtn) {
    applyCustomBtn.addEventListener("click", function () {
      resetTest(true);
    });
  }

  if (bannerSigninBtn && window.KeyvoraAuth) {
    bannerSigninBtn.addEventListener("click", function () {
      window.KeyvoraAuth.openModal();
    });
  }

  restartBtn.addEventListener("click", function () { resetTest(true); });
  resRestartBtn.addEventListener("click", function () { resetTest(true); });
  resNextBtn.addEventListener("click", function () { resetTest(false); });

  resCopyBtn.addEventListener("click", function () {
    if (!state.lastResultPayload) return;
    var p = state.lastResultPayload;
    var summary =
      "Keyvora (" + p.level + (p.language ? " · " + p.language : "") + " · " + p.duration + "s): " +
      p.wpm + " WPM | " + p.accuracy + "% acc | " + p.consistency + "% consistency";
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(summary).then(function () {
        resCopyBtn.textContent = "Copied!";
        setTimeout(function () { resCopyBtn.textContent = "Copy result"; }, 1800);
      });
    }
  });

  window.addEventListener("keyvora:themechange", function () {
    if (state.finished && window.KeyvoraChart) {
      window.KeyvoraChart.draw(
        wpmChartCanvas,
        state.timeLabels,
        state.wpmSamples,
        state.rawSamples
      );
    }
  });

  window.addEventListener("resize", function () {
    if (!state.finished) updateCaret();
  });

  window.addEventListener("keyvora:authchange", function (e) {
    if (e.detail && e.detail.authenticated) {
      syncCloudPersonalBests();
    }
  });

  state.duration = loadSavedDuration();
  syncActivePills();
  resetTest(false);
  syncCloudPersonalBests();
})();
