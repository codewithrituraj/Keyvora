(function () {
  "use strict";

  var pageEl = document.getElementById("battle-page");
  if (!pageEl) return;

  // DOM references
  var connPill = document.getElementById("battle-conn-pill");
  var connDot = document.getElementById("battle-conn-dot");
  var connText = document.getElementById("battle-conn-text");
  var alertBox = document.getElementById("battle-alert");

  var landingEl = document.getElementById("battle-landing");
  var nameBarEl = document.getElementById("battle-name-bar");
  var displayNameInput = document.getElementById("battle-display-name");
  var nameHintEl = document.getElementById("battle-name-hint");

  var levelBtns = document.querySelectorAll("#battle-level-group .pill-btn");
  var devLangGroup = document.getElementById("battle-dev-lang-group");
  var langBtns = document.querySelectorAll("#battle-lang-group .pill-btn");
  var modeBtns = document.querySelectorAll("#battle-mode-group .pill-btn");
  var createRoomBtn = document.getElementById("create-room-btn");

  var joinForm = document.getElementById("join-room-form");
  var joinCodeInput = document.getElementById("join-room-code");
  var joinRoomBtn = document.getElementById("join-room-btn");

  var lobbyEl = document.getElementById("battle-lobby");
  var lobbyCodeEl = document.getElementById("lobby-room-code");
  var copyCodeBtn = document.getElementById("copy-code-btn");
  var copyLinkBtn = document.getElementById("copy-link-btn");
  var lobbySettingsEl = document.getElementById("lobby-settings-label");
  var lobbyLeaveBtn = document.getElementById("lobby-leave-btn");
  var lobbyYouName = document.getElementById("lobby-you-name");
  var lobbyYouReady = document.getElementById("lobby-you-ready");
  var lobbyOppName = document.getElementById("lobby-opp-name");
  var lobbyOppReady = document.getElementById("lobby-opp-ready");
  var readyToggleBtn = document.getElementById("ready-toggle-btn");
  var lobbyStatusHint = document.getElementById("lobby-status-hint");

  var countdownEl = document.getElementById("battle-countdown");
  var countdownNumEl = document.getElementById("countdown-num");

  var arenaEl = document.getElementById("battle-arena");
  var raceYouName = document.getElementById("race-you-name");
  var raceYouWpm = document.getElementById("race-you-wpm");
  var raceYouPct = document.getElementById("race-you-pct");
  var raceYouFill = document.getElementById("race-you-fill");
  var raceOppName = document.getElementById("race-opp-name");
  var raceOppWpm = document.getElementById("race-opp-wpm");
  var raceOppPct = document.getElementById("race-opp-pct");
  var raceOppFill = document.getElementById("race-opp-fill");
  var raceModePill = document.getElementById("race-mode-pill");
  var raceTimerEl = document.getElementById("race-timer");
  var raceLeaveBtn = document.getElementById("race-leave-btn");
  var raceHintEl = document.getElementById("battle-race-hint");

  var viewportEl = document.getElementById("battle-viewport");
  var wordsTrackEl = document.getElementById("battle-words-track");
  var wordsListEl = document.getElementById("battle-words-list");
  var caretEl = document.getElementById("battle-caret");
  var mobileInputEl = document.getElementById("battle-mobile-input");
  var focusOverlayEl = document.getElementById("battle-focus-overlay");

  var resultsEl = document.getElementById("battle-results");
  var resultReasonEl = document.getElementById("battle-result-reason");
  var winnerBannerEl = document.getElementById("battle-winner-banner");
  var xpPillEl = document.getElementById("battle-xp-pill");
  var resultsCardsEl = document.getElementById("battle-results-cards");
  var guestBannerEl = document.getElementById("battle-guest-banner");
  var battleSigninBtn = document.getElementById("battle-signin-btn");
  var rematchBtn = document.getElementById("rematch-btn");
  var resultsLeaveBtn = document.getElementById("results-leave-btn");
  var rematchStatusEl = document.getElementById("rematch-status-text");

  // State
  var selectedLevel = "beginner";
  var selectedLang = "python";
  var selectedMode = "race";
  var selectedDuration = null;

  var ws = null;
  var currentRoomCode = null;
  var mySlotId = null;
  var myReady = false;
  var intentionalClose = false;
  var reconnectAttempts = 0;
  var reconnectTimer = null;

  var raceActive = false;
  var raceText = "";
  var letterEls = [];
  var cursor = 0;
  var errorChars = 0;
  var raceStartPerf = 0;
  var raceMode = "race";
  var raceDuration = null;
  var timerInterval = null;
  var lastProgressSentAt = 0;
  var progressThrottleTimer = null;

  var GUEST_NAME_KEY = "keyvora_battle_guest_name";

  function showAlert(msg, isError) {
    if (!alertBox) return;
    if (!msg) {
      alertBox.classList.add("hidden");
      alertBox.textContent = "";
      return;
    }
    alertBox.textContent = msg;
    alertBox.classList.remove("hidden");
    alertBox.classList.toggle("is-error", Boolean(isError));
  }

  function setConnStatus(statusKey, label) {
    if (!connPill || !connDot || !connText) return;
    connPill.dataset.status = statusKey;
    connText.textContent = label;
  }

  function showView(viewName) {
    landingEl.classList.toggle("hidden", viewName !== "landing");
    lobbyEl.classList.toggle("hidden", viewName !== "lobby");
    arenaEl.classList.toggle("hidden", viewName !== "arena");
    resultsEl.classList.toggle("hidden", viewName !== "results");
    if (viewName !== "countdown") {
      countdownEl.classList.add("hidden");
    }
  }

  function getStoredGuestName() {
    try {
      var saved = localStorage.getItem(GUEST_NAME_KEY);
      if (saved && saved.trim()) return saved.trim().slice(0, 24);
    } catch (e) {}
    var generated = "Guest-" + (Math.floor(Math.random() * 9000) + 1000);
    try {
      localStorage.setItem(GUEST_NAME_KEY, generated);
    } catch (e) {}
    return generated;
  }

  function syncNameInputWithAuth() {
    var auth = window.KeyvoraAuth ? window.KeyvoraAuth.getState() : { authenticated: false };
    if (auth && auth.authenticated && auth.user) {
      var uname = auth.user.display_name || auth.user.username || "Player";
      displayNameInput.value = uname;
      displayNameInput.disabled = true;
      nameHintEl.textContent = "Signed in as " + uname + ". Battle history & XP will be saved.";
    } else {
      displayNameInput.disabled = false;
      if (!displayNameInput.value.trim()) {
        displayNameInput.value = getStoredGuestName();
      }
      nameHintEl.textContent = "Guests get an editable name; sign in to save battle history & XP.";
    }
  }

  function getActiveDisplayName() {
    var raw = (displayNameInput.value || "").trim().slice(0, 24);
    if (!displayNameInput.disabled && raw) {
      try {
        localStorage.setItem(GUEST_NAME_KEY, raw);
      } catch (e) {}
    }
    return raw || getStoredGuestName();
  }

  function reconnectStorageKey(code) {
    return "keyvora_battle_reconnect_" + code;
  }

  function getReconnectToken(code) {
    try {
      return sessionStorage.getItem(reconnectStorageKey(code)) || "";
    } catch (e) {
      return "";
    }
  }

  function setReconnectToken(code, token) {
    if (!code || !token) return;
    try {
      sessionStorage.setItem(reconnectStorageKey(code), token);
    } catch (e) {}
  }

  function clearReconnectToken(code) {
    if (!code) return;
    try {
      sessionStorage.removeItem(reconnectStorageKey(code));
    } catch (e) {}
  }

  // Selector bindings
  levelBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      selectedLevel = btn.dataset.level || "beginner";
      levelBtns.forEach(function (b) { b.classList.toggle("is-active", b === btn); });
      devLangGroup.classList.toggle("hidden", selectedLevel !== "developer");
    });
  });

  langBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      selectedLang = btn.dataset.lang || "python";
      langBtns.forEach(function (b) { b.classList.toggle("is-active", b === btn); });
    });
  });

  modeBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      selectedMode = btn.dataset.mode || "race";
      selectedDuration = btn.dataset.duration ? parseInt(btn.dataset.duration, 10) : null;
      modeBtns.forEach(function (b) { b.classList.toggle("is-active", b === btn); });
    });
  });

  // WebSocket Connection
  function buildWsUrl(roomCode) {
    var proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    var params = new URLSearchParams();
    var name = getActiveDisplayName();
    if (name) params.set("name", name);
    var tok = getReconnectToken(roomCode);
    if (tok) params.set("reconnect_token", tok);
    return proto + "//" + window.location.host + "/ws/battle/" + encodeURIComponent(roomCode) + "?" + params.toString();
  }

  function connectRoom(roomCode) {
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    if (ws) {
      intentionalClose = true;
      try { ws.close(); } catch (e) {}
    }

    currentRoomCode = roomCode.toUpperCase();
    intentionalClose = false;
    setConnStatus("connecting", "Connecting…");
    showAlert("", false);

    var everOpened = false;

    ws = new WebSocket(buildWsUrl(currentRoomCode));

    ws.onopen = function () {
      everOpened = true;
      reconnectAttempts = 0;
      setConnStatus("connected", "Connected");
    };

    ws.onmessage = function (ev) {
      var data;
      try {
        data = JSON.parse(ev.data);
      } catch (e) {
        return;
      }
      handleServerMessage(data);
    };

    ws.onclose = function () {
      if (intentionalClose) {
        setConnStatus("offline", "Offline");
        return;
      }
      if (!everOpened && reconnectAttempts >= 2) {
        setConnStatus("disconnected", "Disconnected");
        showAlert(
          "Could not establish a real-time WebSocket connection. If you are on serverless hosting (like Vercel), note that 1v1 Battle requires a persistent WebSocket server (--workers 1).",
          true
        );
        return;
      }
      if (currentRoomCode && reconnectAttempts < 5) {
        reconnectAttempts += 1;
        setConnStatus("reconnecting", "Reconnecting (" + reconnectAttempts + "/5)…");
        var delay = Math.min(4000, 600 * reconnectAttempts);
        reconnectTimer = setTimeout(function () {
          connectRoom(currentRoomCode);
        }, delay);
      } else {
        setConnStatus("disconnected", "Disconnected");
        showAlert("Connection lost. Please rejoin or create a new room.", true);
      }
    };

    ws.onerror = function () {
      // Handled by onclose
    };
  }

  function sendWS(payload) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(payload));
    }
  }

  function leaveRoom() {
    intentionalClose = true;
    raceActive = false;
    stopRaceTimer();
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    if (currentRoomCode) {
      clearReconnectToken(currentRoomCode);
    }
    sendWS({ type: "leave" });
    if (ws) {
      try { ws.close(); } catch (e) {}
      ws = null;
    }
    currentRoomCode = null;
    mySlotId = null;
    myReady = false;
    setConnStatus("offline", "Offline");
    showView("landing");
    showAlert("", false);
  }

  // Server Message Dispatch
  function handleServerMessage(msg) {
    if (!msg || !msg.type) return;

    if (msg.type === "ping") {
      sendWS({ type: "pong", ts: msg.ts });
      return;
    }

    if (msg.type === "error") {
      showAlert(msg.message || "Battle error.", true);
      if (msg.code === "room_not_found" || msg.code === "room_full" || msg.code === "already_started") {
        intentionalClose = true;
        if (currentRoomCode) clearReconnectToken(currentRoomCode);
        showView("landing");
      }
      return;
    }

    if (msg.type === "info") {
      showAlert(msg.message || "", false);
      return;
    }

    if (msg.type === "room_state") {
      if (msg.you) mySlotId = msg.you;
      if (msg.reconnect_token && msg.room_code) {
        setReconnectToken(msg.room_code, msg.reconnect_token);
      }
      raceMode = msg.mode || "race";
      raceDuration = msg.duration || null;

      if (msg.state === "lobby") {
        raceActive = false;
        stopRaceTimer();
        renderLobby(msg);
        showView("lobby");
      } else if (msg.state === "racing") {
        // Reconnected mid-race
        if (msg.text) {
          startRaceUI(msg.text, msg.mode, msg.level, msg.language, msg.duration, msg.elapsed_seconds || 0, msg.players || []);
        }
      }
      return;
    }

    if (msg.type === "countdown") {
      showView("lobby");
      countdownEl.classList.remove("hidden");
      countdownNumEl.textContent = String(msg.seconds);
      raceActive = false;
      return;
    }

    if (msg.type === "race_start") {
      countdownEl.classList.add("hidden");
      showAlert("", false);
      startRaceUI(msg.text, msg.mode, msg.level, msg.language, msg.duration, 0, []);
      return;
    }

    if (msg.type === "progress_update") {
      updateRaceBars(msg.players || []);
      return;
    }

    if (msg.type === "opponent_disconnected") {
      showAlert(
        (msg.display_name || "Opponent") +
          " disconnected. Waiting " +
          (msg.grace_seconds || 15) +
          "s for reconnection…",
        false
      );
      return;
    }

    if (msg.type === "opponent_reconnected") {
      showAlert((msg.display_name || "Opponent") + " reconnected!", false);
      updateRaceBars(msg.players || []);
      return;
    }

    if (msg.type === "opponent_left") {
      showAlert((msg.display_name || "Opponent") + " left the room.", false);
      if (!resultsEl.classList.contains("hidden")) {
        rematchBtn.disabled = true;
        rematchStatusEl.textContent = "Opponent left the room.";
      }
      return;
    }

    if (msg.type === "battle_finished") {
      renderResults(msg);
      return;
    }

    if (msg.type === "rematch_status") {
      renderRematchStatus(msg.players || []);
    }
  }

  function renderLobby(state) {
    lobbyCodeEl.textContent = state.room_code || currentRoomCode;
    var modeText = state.mode === "timed" ? ("Timed " + state.duration + "s") : "Race to finish";
    var lvlText = state.level === "developer" && state.language
      ? ("Developer (" + state.language + ")")
      : (state.level.charAt(0).toUpperCase() + state.level.slice(1));
    lobbySettingsEl.textContent = lvlText + " · " + modeText;

    var players = state.players || [];
    var you = players.find(function (p) { return p.slot_id === mySlotId; }) || players[0];
    var opp = players.find(function (p) { return p.slot_id !== (you ? you.slot_id : ""); });

    if (you) {
      myReady = Boolean(you.ready);
      lobbyYouName.textContent = you.display_name;
      lobbyYouReady.textContent = you.ready ? "Ready" : "Not Ready";
      lobbyYouReady.classList.toggle("is-ready", Boolean(you.ready));
      readyToggleBtn.textContent = you.ready ? "Cancel Ready" : "Ready Up";
    }

    if (opp) {
      lobbyOppName.textContent = opp.display_name;
      lobbyOppReady.textContent = opp.ready ? "Ready" : "Not Ready";
      lobbyOppReady.classList.toggle("is-ready", Boolean(opp.ready));
      lobbyStatusHint.textContent = (you && you.ready && opp.ready)
        ? "Starting countdown…"
        : "Both players must click Ready Up to start.";
    } else {
      lobbyOppName.textContent = "Waiting for opponent…";
      lobbyOppReady.textContent = "Waiting";
      lobbyOppReady.classList.remove("is-ready");
      lobbyStatusHint.textContent = "Share the room code or invite link with a friend.";
    }
  }

  // Race UI & Typing Engine (separate from solo typing-engine.js)
  function startRaceUI(text, mode, level, language, duration, elapsedSoFar, players) {
    raceText = text || "";
    raceMode = mode || "race";
    raceDuration = duration || null;
    cursor = 0;
    errorChars = 0;
    raceActive = true;
    raceStartPerf = performance.now() - (elapsedSoFar || 0) * 1000;

    // Restore progress if reconnected mid-race
    if (players && players.length && mySlotId) {
      var me = players.find(function (p) { return p.slot_id === mySlotId; });
      if (me && me.progress > 0 && raceText.length > 0) {
        cursor = Math.min(raceText.length, Math.round((me.progress / 100) * raceText.length));
      }
    }

    renderPassage(raceText);
    if (cursor > 0) {
      for (var i = 0; i < cursor; i++) {
        if (letterEls[i]) letterEls[i].classList.add("correct");
      }
    }
    updateCaret();

    raceModePill.textContent = raceMode === "timed" ? ("Timed · " + raceDuration + "s") : "Race to finish";
    raceHintEl.textContent = raceMode === "timed"
      ? "Highest WPM × accuracy score when time ends wins!"
      : "First to finish with 90%+ accuracy wins!";

    showView("arena");
    updateRaceBars(players);
    startRaceTimer();

    if (mobileInputEl) {
      mobileInputEl.value = "";
      mobileInputEl.focus({ preventScroll: true });
    } else if (viewportEl) {
      viewportEl.focus({ preventScroll: true });
    }
    if (focusOverlayEl) focusOverlayEl.classList.add("hidden");
  }

  function renderPassage(text) {
    wordsListEl.innerHTML = "";
    wordsListEl.style.transform = "translateY(0px)";
    if (wordsTrackEl) wordsTrackEl.style.transform = "translateY(0px)";
    letterEls = [];

    var words = text.split(" ");
    words.forEach(function (wordStr, wIdx) {
      var wordSpan = document.createElement("span");
      wordSpan.className = "word";
      for (var cIdx = 0; cIdx < wordStr.length; cIdx++) {
        var chSpan = document.createElement("span");
        chSpan.className = "letter";
        chSpan.textContent = wordStr[cIdx];
        wordSpan.appendChild(chSpan);
        letterEls.push(chSpan);
      }
      if (wIdx < words.length - 1) {
        var spaceSpan = document.createElement("span");
        spaceSpan.className = "letter battle-space-char";
        spaceSpan.textContent = " ";
        wordSpan.appendChild(spaceSpan);
        letterEls.push(spaceSpan);
      }
      wordsListEl.appendChild(wordSpan);
    });
  }

  function updateCaret() {
    if (!caretEl || !wordsTrackEl) return;
    var atEnd = cursor >= letterEls.length;
    var target = atEnd ? letterEls[letterEls.length - 1] : letterEls[cursor];
    if (!target) return;

    var inWord = target.parentElement && target.parentElement !== wordsListEl;
    var left = inWord ? (target.parentElement.offsetLeft + target.offsetLeft) : target.offsetLeft;
    var top = inWord ? (target.parentElement.offsetTop + target.offsetTop) : target.offsetTop;
    if (atEnd) {
      left += target.offsetWidth;
    }

    caretEl.style.transform = "translate3d(" + left + "px, " + top + "px, 0)";

    // Keep active line centered in the 3-line viewport by shifting wordsTrack
    var vpHeight = viewportEl ? viewportEl.clientHeight : 146;
    var shift = Math.max(0, Math.round(top - vpHeight * 0.32));
    wordsTrackEl.style.transform = "translateY(-" + shift + "px)";
  }

  function updateRaceBars(players) {
    if (!players || !players.length) return;
    var you = players.find(function (p) { return p.slot_id === mySlotId; }) || players[0];
    var opp = players.find(function (p) { return p.slot_id !== (you ? you.slot_id : ""); });

    if (you) {
      raceYouName.textContent = you.display_name + " (You)";
      raceYouWpm.textContent = String(Math.round(you.wpm || 0));
      raceYouPct.textContent = Math.round(you.progress || 0) + "%";
      raceYouFill.style.width = Math.min(100, Math.max(0, you.progress || 0)) + "%";
    }
    if (opp) {
      raceOppName.textContent = opp.display_name;
      raceOppWpm.textContent = String(Math.round(opp.wpm || 0));
      raceOppPct.textContent = Math.round(opp.progress || 0) + "%";
      raceOppFill.style.width = Math.min(100, Math.max(0, opp.progress || 0)) + "%";
    }
  }

  function stopRaceTimer() {
    if (timerInterval) {
      clearInterval(timerInterval);
      timerInterval = null;
    }
  }

  function startRaceTimer() {
    stopRaceTimer();
    timerInterval = setInterval(function () {
      if (!raceActive) return;
      var elapsed = Math.max(0, (performance.now() - raceStartPerf) / 1000);
      if (raceMode === "timed" && raceDuration) {
        var left = Math.max(0, Math.ceil(raceDuration - elapsed));
        raceTimerEl.textContent = left + "s";
      } else {
        raceTimerEl.textContent = Math.floor(elapsed) + "s";
      }
    }, 200);
  }

  function sendProgressNow(force) {
    var now = performance.now();
    if (!force && now - lastProgressSentAt < 100) {
      if (!progressThrottleTimer) {
        progressThrottleTimer = setTimeout(function () {
          progressThrottleTimer = null;
          sendProgressNow(true);
        }, 100);
      }
      return;
    }
    lastProgressSentAt = now;
    sendWS({
      type: "progress",
      typed_chars: cursor,
      correct_chars: cursor,
      error_chars: errorChars,
    });
  }

  function handleTypedChar(ch) {
    if (!raceActive || cursor >= raceText.length) return;
    var expected = raceText[cursor];
    var el = letterEls[cursor];
    if (ch === expected) {
      if (el) {
        el.classList.remove("incorrect");
        el.classList.add("correct");
      }
      cursor += 1;
      updateCaret();
      sendProgressNow(cursor >= raceText.length);
    } else {
      errorChars += 1;
      if (el) {
        el.classList.add("incorrect");
        setTimeout(function () {
          if (el && !el.classList.contains("correct")) {
            el.classList.remove("incorrect");
          }
        }, 180);
      }
      sendProgressNow(false);
    }
  }

  // Keyboard & mobile input handling
  document.addEventListener("keydown", function (e) {
    if (!raceActive || arenaEl.classList.contains("hidden")) return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === " " || e.key.length === 1) {
      if (document.activeElement === mobileInputEl) {
        return; // Let mobile input event handle it cleanly
      }
      e.preventDefault();
      handleTypedChar(e.key);
    }
  });

  if (mobileInputEl) {
    mobileInputEl.addEventListener("input", function () {
      if (!raceActive) {
        mobileInputEl.value = "";
        return;
      }
      var val = mobileInputEl.value;
      mobileInputEl.value = "";
      for (var i = 0; i < val.length; i++) {
        handleTypedChar(val[i]);
      }
    });
  }

  if (viewportEl) {
    viewportEl.addEventListener("click", function () {
      if (mobileInputEl) mobileInputEl.focus({ preventScroll: true });
      if (focusOverlayEl) focusOverlayEl.classList.add("hidden");
    });
  }

  // Results & Rematch
  function renderResults(msg) {
    raceActive = false;
    stopRaceTimer();
    showAlert("", false);
    showView("results");

    var players = msg.players || [];
    var you = players.find(function (p) { return p.slot_id === mySlotId; }) || players[0];

    var reasonLabels = {
      completed: "PASSAGE COMPLETED",
      timed: "TIME EXPIRED",
      draw: "DRAW",
      forfeit: "FORFEIT",
      timeout: "3-MINUTE LIMIT",
      disqualified: "DISQUALIFIED",
    };
    resultReasonEl.textContent = reasonLabels[msg.reason] || "BATTLE COMPLETE";

    if (msg.winner_slot_id === null) {
      winnerBannerEl.textContent = "It's a Draw!";
    } else if (you && msg.winner_slot_id === you.slot_id) {
      winnerBannerEl.textContent = "You Won!";
    } else {
      var winnerObj = players.find(function (p) { return p.slot_id === msg.winner_slot_id; });
      winnerBannerEl.textContent = (winnerObj ? winnerObj.display_name : "Opponent") + " Won";
    }

    if (msg.rewards && msg.rewards.xp_gained > 0) {
      xpPillEl.textContent = "+" + msg.rewards.xp_gained + " XP";
      xpPillEl.classList.remove("hidden");
      if (window.KeyvoraAuth && window.KeyvoraAuth.refreshNavRPG) {
        window.KeyvoraAuth.refreshNavRPG();
      }
      if (msg.rewards.new_badges && msg.rewards.new_badges.length && window.KeyvoraAuth && window.KeyvoraAuth.showToast) {
        window.KeyvoraAuth.showToast("New badge unlocked: " + msg.rewards.new_badges.join(", "));
      }
    } else {
      xpPillEl.classList.add("hidden");
    }

    var auth = window.KeyvoraAuth ? window.KeyvoraAuth.getState() : { authenticated: false };
    guestBannerEl.classList.toggle("hidden", Boolean(auth && auth.authenticated));

    resultsCardsEl.innerHTML = "";
    players.forEach(function (p) {
      var isYou = you && p.slot_id === you.slot_id;
      var card = document.createElement("div");
      card.className = "battle-res-card" + (p.result === "win" ? " is-winner" : "");
      var badgeLabel = p.result.toUpperCase();
      card.innerHTML =
        '<div class="battle-res-top">' +
          '<strong>' + escapeHtml(p.display_name) + (isYou ? " (You)" : "") + "</strong>" +
          '<span class="battle-res-badge is-' + escapeHtml(p.result) + '">' + escapeHtml(badgeLabel) + "</span>" +
        "</div>" +
        '<div class="battle-res-metrics">' +
          "<div><span>WPM</span><strong>" + Math.round(p.wpm) + "</strong></div>" +
          "<div><span>Accuracy</span><strong>" + Math.round(p.accuracy) + "%</strong></div>" +
          "<div><span>Progress</span><strong>" + Math.round(p.progress) + "%</strong></div>" +
          "<div><span>Time</span><strong>" + Math.round(msg.elapsed_seconds || 0) + "s</strong></div>" +
        "</div>";
      resultsCardsEl.appendChild(card);
    });

    rematchBtn.disabled = false;
    rematchBtn.textContent = "Rematch";
    rematchStatusEl.textContent = "";
  }

  function renderRematchStatus(players) {
    var acceptedCount = players.filter(function (p) { return p.rematch_accepted; }).length;
    var you = players.find(function (p) { return p.slot_id === mySlotId; });
    if (you && you.rematch_accepted) {
      rematchBtn.disabled = true;
      rematchBtn.textContent = "Rematch Requested";
      rematchStatusEl.textContent = "Waiting for opponent to accept (" + acceptedCount + "/2)…";
    } else if (acceptedCount > 0) {
      rematchStatusEl.textContent = "Opponent wants a rematch! Click Rematch to accept.";
    }
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // Button handlers
  createRoomBtn.addEventListener("click", function () {
    createRoomBtn.disabled = true;
    showAlert("", false);
    fetch("/api/battle/rooms", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode: selectedMode,
        level: selectedLevel,
        language: selectedLevel === "developer" ? selectedLang : null,
        duration: selectedMode === "timed" ? (selectedDuration || 60) : null,
        display_name: getActiveDisplayName(),
      }),
    })
      .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, b: b }; }); })
      .then(function (res) {
        createRoomBtn.disabled = false;
        if (!res.ok) {
          showAlert(res.b.detail || "Could not create room.", true);
          return;
        }
        connectRoom(res.b.room_code);
      })
      .catch(function () {
        createRoomBtn.disabled = false;
        showAlert("Network error creating room.", true);
      });
  });

  function attemptJoinCode(codeRaw) {
    var code = (codeRaw || "").trim().toUpperCase();
    if (!code) return;
    joinRoomBtn.disabled = true;
    showAlert("", false);
    var tok = getReconnectToken(code);
    var checkUrl = "/api/battle/rooms/" + encodeURIComponent(code) + (tok ? ("?reconnect_token=" + encodeURIComponent(tok)) : "");
    fetch(checkUrl)
      .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, b: b }; }); })
      .then(function (res) {
        joinRoomBtn.disabled = false;
        if (!res.ok) {
          showAlert(res.b.detail || "Unable to join room.", true);
          return;
        }
        connectRoom(res.b.room_code);
      })
      .catch(function () {
        joinRoomBtn.disabled = false;
        showAlert("Network error checking room.", true);
      });
  }

  joinForm.addEventListener("submit", function (e) {
    e.preventDefault();
    attemptJoinCode(joinCodeInput.value);
  });

  readyToggleBtn.addEventListener("click", function () {
    sendWS({ type: "ready", ready: !myReady });
  });

  copyCodeBtn.addEventListener("click", function () {
    if (!currentRoomCode || !navigator.clipboard) return;
    navigator.clipboard.writeText(currentRoomCode).then(function () {
      copyCodeBtn.textContent = "Copied!";
      setTimeout(function () { copyCodeBtn.textContent = "Copy code"; }, 1500);
    });
  });

  copyLinkBtn.addEventListener("click", function () {
    if (!currentRoomCode || !navigator.clipboard) return;
    var url = window.location.origin + "/battle/join/" + currentRoomCode;
    navigator.clipboard.writeText(url).then(function () {
      copyLinkBtn.textContent = "Copied!";
      setTimeout(function () { copyLinkBtn.textContent = "Copy invite link"; }, 1500);
    });
  });

  lobbyLeaveBtn.addEventListener("click", leaveRoom);
  raceLeaveBtn.addEventListener("click", leaveRoom);
  resultsLeaveBtn.addEventListener("click", leaveRoom);

  rematchBtn.addEventListener("click", function () {
    sendWS({ type: "rematch", accept: true });
  });

  if (battleSigninBtn && window.KeyvoraAuth) {
    battleSigninBtn.addEventListener("click", function () {
      window.KeyvoraAuth.openModal();
    });
  }

  window.addEventListener("keyvora:authchange", syncNameInputWithAuth);
  if (displayNameInput) {
    displayNameInput.addEventListener("input", function () {
      if (!displayNameInput.disabled && displayNameInput.value.trim()) {
        try {
          localStorage.setItem(GUEST_NAME_KEY, displayNameInput.value.trim().slice(0, 24));
        } catch (e) {}
      }
    });
  }
  syncNameInputWithAuth();

  // Handle /battle/join/{code} invite link
  var initialRoom = (pageEl.dataset.initialRoom || "").trim().toUpperCase();
  if (initialRoom) {
    joinCodeInput.value = initialRoom;
    attemptJoinCode(initialRoom);
  }
})();
