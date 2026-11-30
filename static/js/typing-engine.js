(function () {
  "use strict";

  var ALLOWED_DURATIONS = [60, 90, 120, 150, 180, 210, 240, 270, 300];
  var MAX_DURATION = 300;
  var MAX_CUSTOM_CHARS = 10000;
  var MAX_EXTRA_CHARS = 15;
  var DURATION_STORAGE_KEY = "keyvora_duration";

  var appEl = document.getElementById("typing-app");
  if (!appEl) return;

  var defaultLevel = appEl.dataset.defaultLevel || "beginner";
  var defaultDuration = parseInt(appEl.dataset.defaultDuration || "60", 10);
  var isCustomRoute = appEl.dataset.customMode === "true";
  var isRouteLocked = appEl.dataset.routeLocked === "true";

  // DOM references
  var levelBtns = document.querySelectorAll(".level-btn");
  var timerBtns = document.querySelectorAll(".timer-btn");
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
  var resWpmEl = document.getElementById("res-wpm");
  var resRawWpmEl = document.getElementById("res-raw-wpm");
  var resAccEl = document.getElementById("res-acc");
  var resConsistencyEl = document.getElementById("res-consistency");
  var resCorrectEl = document.getElementById("res-correct");
  var resIncorrectEl = document.getElementById("res-incorrect");
  var resExtraEl = document.getElementById("res-extra");
  var resMissedEl = document.getElementById("res-missed");
  var wpmChartCanvas = document.getElementById("wpm-chart");
  var resRestartBtn = document.getElementById("res-restart-btn");
  var resNextBtn = document.getElementById("res-next-btn");
  var resCopyBtn = document.getElementById("res-copy-btn");

  var state = {
    level: isCustomRoute ? "custom" : defaultLevel,
    duration: sanitizeDuration(defaultDuration),
    words: [],
    wordStates: [],
    wordIndex: 0,
    charIndex: 0,
    started: false,
    finished: false,
    startTime: 0,
    remaining: 60,
    timerId: null,
    sampleId: null,
    isFetchingMore: false,
    correctKeystrokes: 0,
    totalKeystrokes: 0,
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

  function sanitizeCustomText(raw) {
    return String(raw || "")
      .replace(/[\u0000-\u001F\u007F]/g, " ")
      .trim()
      .replace(/\s+/g, " ")
      .slice(0, MAX_CUSTOM_CHARS);
  }

  function syncActivePills() {
    levelBtns.forEach(function (btn) {
      btn.classList.toggle("is-active", btn.dataset.level === state.level);
    });
    timerBtns.forEach(function (btn) {
      btn.classList.toggle("is-active", parseInt(btn.dataset.duration, 10) === state.duration);
    });
    customPanel.classList.toggle("hidden", state.level !== "custom");
  }

  function fetchWords(level, count) {
    return fetch("/api/words?level=" + encodeURIComponent(level) + "&count=" + count)
      .then(function (res) {
        if (!res.ok) throw new Error("Failed to load words");
        return res.json();
      })
      .then(function (data) {
        return data.words || [];
      });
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
    state.started = false;
    state.finished = false;
    state.startTime = 0;
    state.remaining = state.duration;
    state.correctKeystrokes = 0;
    state.totalKeystrokes = 0;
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
    wordsTrack.style.transform = "translateY(0px)";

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
    var wordEl = wordsList.children[state.wordIndex];
    if (!wordEl) return;

    var letters = wordEl.children;
    var left = 0;
    var top = wordEl.offsetTop;

    if (state.charIndex < letters.length) {
      var target = letters[state.charIndex];
      left = wordEl.offsetLeft + target.offsetLeft;
      top = wordEl.offsetTop + target.offsetTop;
    } else if (letters.length > 0) {
      var last = letters[letters.length - 1];
      left = wordEl.offsetLeft + last.offsetLeft + last.offsetWidth;
      top = wordEl.offsetTop + last.offsetTop;
    } else {
      left = wordEl.offsetLeft;
    }

    caretEl.style.transform = "translate3d(" + left + "px, " + top + "px, 0)";

    // Scroll track so active line stays in view without layout shift
    var lineHeight = wordEl.offsetHeight || 38;
    var maxVisibleTop = lineHeight + 6;
    if (top > maxVisibleTop) {
      var shift = top - lineHeight;
      wordsTrack.style.transform = "translateY(-" + shift + "px)";
    } else {
      wordsTrack.style.transform = "translateY(0px)";
    }
  }

  function computeCharBreakdown() {
    var correct = 0;
    var incorrect = 0;
    var extra = 0;
    var missed = 0;

    var limit = state.finished ? state.wordIndex + 1 : state.wordIndex + 1;
    limit = Math.min(limit, state.words.length);

    for (var i = 0; i < limit; i++) {
      var target = state.words[i];
      var st = state.wordStates[i];
      if (!st) continue;
      var typed = st.typed;

      // Only count words the user actually started or passed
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

    // Instantaneous 1s WPM
    state.wpmSamples.push(Math.round((deltaCorrect / 5) * 60));
    state.rawSamples.push(Math.round((deltaTyped / 5) * 60));
    state.timeLabels.push(elapsedSec);
  }

  function startTestIfNeeded() {
    if (state.started) return;
    state.started = true;
    state.startTime = Date.now();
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
    if (state.wordIndex >= state.words.length - 45) {
      state.isFetchingMore = true;
      fetchWords(state.level, 100)
        .then(function (more) {
          appendWords(more);
        })
        .finally(function () {
          state.isFetchingMore = false;
        });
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

    var prevPB = getPersonalBest(state.level, state.duration);
    var isNewPB = finalWpm > 0 && (prevPB === null || finalWpm > prevPB);
    if (isNewPB) {
      setPersonalBest(state.level, state.duration, finalWpm);
      pbBadge.classList.remove("hidden");
    } else {
      pbBadge.classList.add("hidden");
    }
    updatePBDisplay();

    resultsMeta.textContent = state.level + " · " + state.duration + "s";
    resWpmEl.textContent = String(finalWpm);
    resRawWpmEl.textContent = String(rawWpm);
    resAccEl.textContent = accuracy + "%";
    resConsistencyEl.textContent = consistency + "%";
    resCorrectEl.textContent = String(stats.correct);
    resIncorrectEl.textContent = String(stats.incorrect);
    resExtraEl.textContent = String(stats.extra);
    resMissedEl.textContent = String(stats.missed);

    typingStage.classList.add("hidden");
    resultsPanel.classList.remove("hidden");

    state.lastResultPayload = {
      level: state.level,
      duration: state.duration,
      wpm: finalWpm,
      raw_wpm: rawWpm,
      accuracy: accuracy,
      consistency: consistency,
      correct_chars: stats.correct,
      incorrect_chars: stats.incorrect,
      extra_chars: stats.extra,
      missed_chars: stats.missed,
    };

    if (window.KeyvoraChart) {
      window.KeyvoraChart.draw(
        wpmChartCanvas,
        state.timeLabels,
        state.wpmSamples,
        state.rawSamples
      );
    }

    // Optional anonymous save; never blocks UI
    fetch("/api/results", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state.lastResultPayload),
      keepalive: true,
    }).catch(function () {});
  }

  function handleCharInput(ch) {
    if (state.finished) return;
    startTestIfNeeded();
    setTypingActive(true);

    var wordEl = wordsList.children[state.wordIndex];
    var target = state.words[state.wordIndex];
    var st = state.wordStates[state.wordIndex];
    if (!wordEl || !target || !st) return;

    if (ch === " ") {
      if (st.typed.length === 0 && st.extra.length === 0) return;

      // Mark word error underline if incomplete or any mismatch
      var hasErr = st.typed.length < target.length || st.extra.length > 0;
      for (var i = 0; i < st.typed.length; i++) {
        if (st.typed[i] !== target[i]) {
          hasErr = true;
          break;
        }
      }
      if (hasErr) wordEl.classList.add("has-error");

      // Advance or finish custom text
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
      st.typed += ch;
      if (ch === expected) {
        letterEl.classList.add("correct");
        state.correctKeystrokes++;
      } else {
        letterEl.classList.add("incorrect");
      }
      state.charIndex++;

      // End custom test immediately upon finishing the last character of last word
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
      state.charIndex++;
    }

    updateCaret();
    updateLiveStats();
  }

  function handleBackspace() {
    if (state.finished) return;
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
    if (e.target === customTextarea) return;

    if (e.key === "Escape") {
      e.preventDefault();
      resetTest(true);
      return;
    }

    if (e.key === "Tab") {
      e.preventDefault();
      state.tabPressed = true;
      setTimeout(function () { state.tabPressed = false; }, 1200);
      return;
    }

    if (e.key === "Enter" && state.tabPressed) {
      e.preventDefault();
      state.tabPressed = false;
      resetTest(true);
      return;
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

  // Mobile virtual keyboard input fallback
  if (mobileInput) {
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

  // Bring back nav/options when mouse moves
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

  restartBtn.addEventListener("click", function () {
    resetTest(true);
  });

  resRestartBtn.addEventListener("click", function () {
    resetTest(true);
  });

  resNextBtn.addEventListener("click", function () {
    resetTest(false);
  });

  resCopyBtn.addEventListener("click", function () {
    if (!state.lastResultPayload) return;
    var p = state.lastResultPayload;
    var summary =
      "Keyvora (" + p.level + " · " + p.duration + "s): " +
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

  // Initialize
  state.duration = loadSavedDuration();
  syncActivePills();
  resetTest(false);
})();
