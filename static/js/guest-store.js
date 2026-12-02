(function () {
  "use strict";

  var KEYS = {
    GUEST_ID: "keyvora_guest_id",
    RESULTS: "keyvora_guest_results",
    KEY_STATS: "keyvora_guest_key_stats",
    SURVIVAL: "keyvora_guest_survival",
    RPG: "keyvora_guest_rpg",
    BADGES: "keyvora_guest_badges",
  };

  var LEVEL_MULT = {
    beginner: 1.0,
    learner: 1.25,
    master: 1.6,
    developer: 1.75,
    custom: 0.9,
  };

  var BADGE_CATALOG = [
    { id: "first_test", name: "First Test", desc: "Complete your first typing test" },
    { id: "ten_tests", name: "10 Tests", desc: "Complete 10 typing tests" },
    { id: "streak_7", name: "7-Day Streak", desc: "Practice 7 days in a row" },
    { id: "streak_30", name: "30-Day Streak", desc: "Practice 30 days in a row" },
    { id: "acc_95", name: "95% Accuracy", desc: "Finish a test with 95%+ accuracy" },
    { id: "wpm_40", name: "40 WPM", desc: "Reach 40+ WPM in a test" },
    { id: "wpm_60", name: "60 WPM", desc: "Reach 60+ WPM in a test" },
    { id: "wpm_80", name: "80 WPM", desc: "Reach 80+ WPM in a test" },
    { id: "wpm_100", name: "100 WPM", desc: "Reach 100+ WPM in a test" },
    { id: "master_cleared", name: "Master Level Cleared", desc: "Complete a Master level test" },
    { id: "marathon_300", name: "Marathon", desc: "Complete a 300-second (5-minute) test" },
    { id: "dev_debut", name: "Developer Mode Debut", desc: "Complete a Developer Mode test" },
    { id: "cert_master", name: "Certificate Master", desc: "Earn your first verified typing certificate" },
    { id: "survivor", name: "Survivor", desc: "Reach Wave 10 in Survival Mode" },
  ];

  function readJson(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (e) {
      return fallback;
    }
  }

  function writeJson(key, val) {
    try {
      localStorage.setItem(key, JSON.stringify(val));
    } catch (e) {}
  }

  function getGuestId() {
    try {
      var id = localStorage.getItem(KEYS.GUEST_ID);
      if (!id) {
        id = (crypto && crypto.randomUUID)
          ? crypto.randomUUID()
          : "guest-" + Date.now() + "-" + Math.random().toString(36).slice(2, 10);
        localStorage.setItem(KEYS.GUEST_ID, id);
      }
      return id;
    } catch (e) {
      return "guest-ephemeral";
    }
  }

  function localDateStr(dateObj) {
    var d = dateObj || new Date();
    var y = d.getFullYear();
    var m = String(d.getMonth() + 1).padStart(2, "0");
    var day = String(d.getDate()).padStart(2, "0");
    return y + "-" + m + "-" + day;
  }

  function xpThreshold(lvl) {
    if (lvl <= 1) return 0;
    return (100 * (lvl - 1) * lvl) / 2;
  }

  function levelFromXp(xp) {
    var lvl = 1;
    while (xp >= xpThreshold(lvl + 1)) {
      lvl++;
    }
    return {
      level: lvl,
      xp_floor: xpThreshold(lvl),
      xp_next: xpThreshold(lvl + 1),
    };
  }

  function calcXpAward(payload) {
    if ((payload.correct_chars || 0) < 20 || payload.wpm <= 0 || payload.duration <= 0) {
      return 0;
    }
    var effWpm = Math.min(payload.wpm, 220);
    var acc = Math.max(0.2, Math.min(1.0, payload.accuracy / 100));
    var dur = Math.max(0.25, payload.duration / 60);
    var mult = LEVEL_MULT[payload.level] || 1.0;
    var xp = Math.round(effWpm * acc * dur * 1.2 * mult);
    return Math.max(5, Math.min(600, xp));
  }

  function recordGuestResult(payload) {
    getGuestId();
    var results = readJson(KEYS.RESULTS, []);
    results.push(payload);
    if (results.length > 300) {
      results = results.slice(results.length - 300);
    }
    writeJson(KEYS.RESULTS, results);

    // Merge cumulative key stats
    var keyMap = readJson(KEYS.KEY_STATS, {});
    (payload.key_stats || []).forEach(function (item) {
      var prev = keyMap[item.key];
      if (!prev) {
        keyMap[item.key] = {
          key: item.key,
          attempts: item.attempts,
          mistakes: item.mistakes,
          avg_ms: Math.round(item.avg_ms * 10) / 10,
        };
      } else {
        var total = prev.attempts + item.attempts;
        var weighted = total > 0
          ? ((prev.avg_ms * prev.attempts) + (item.avg_ms * item.attempts)) / total
          : prev.avg_ms;
        prev.attempts = total;
        prev.mistakes += item.mistakes;
        prev.avg_ms = Math.round(weighted * 10) / 10;
      }
    });
    writeJson(KEYS.KEY_STATS, keyMap);

    // Update RPG profile
    var rpg = readJson(KEYS.RPG, { xp: 0, level: 1, streak: 0, last_active_date: null });
    var xpGained = calcXpAward(payload);
    var today = payload.client_date || localDateStr();
    if (payload.duration < 60 && xpGained > 0) {
      var shortXpToday = 0;
      for (var i = 0; i < results.length - 1; i++) {
        var r = results[i];
        var rDay = r.client_date || (r.created_at ? String(r.created_at).slice(0, 10) : "");
        if (rDay === today && r.duration < 60) {
          shortXpToday += calcXpAward(r);
        }
      }
      xpGained = Math.min(xpGained, Math.max(0, 150 - shortXpToday));
    }
    rpg.xp += xpGained;
    var lvlInfo = levelFromXp(rpg.xp);
    rpg.level = lvlInfo.level;
    if (!rpg.last_active_date) {
      rpg.streak = 1;
    } else if (rpg.last_active_date !== today) {
      var prevDate = new Date(rpg.last_active_date + "T00:00:00");
      var curDate = new Date(today + "T00:00:00");
      var diffDays = Math.round((curDate - prevDate) / 86400000);
      rpg.streak = diffDays === 1 ? Math.max(1, rpg.streak) + 1 : 1;
    }
    rpg.last_active_date = today;
    writeJson(KEYS.RPG, rpg);

    // Evaluate badges
    var unlocked = readJson(KEYS.BADGES, {});
    var candidates = [];
    if (results.length >= 1) candidates.push("first_test");
    if (results.length >= 10) candidates.push("ten_tests");
    if (rpg.streak >= 7) candidates.push("streak_7");
    if (rpg.streak >= 30) candidates.push("streak_30");
    if (payload.correct_chars >= 20) {
      if (payload.accuracy >= 95) candidates.push("acc_95");
      if (payload.wpm >= 40) candidates.push("wpm_40");
      if (payload.wpm >= 60) candidates.push("wpm_60");
      if (payload.wpm >= 80) candidates.push("wpm_80");
      if (payload.wpm >= 100) candidates.push("wpm_100");
      if (payload.level === "master") candidates.push("master_cleared");
      if (payload.duration >= 300) candidates.push("marathon_300");
      if (payload.mode === "developer") candidates.push("dev_debut");
    }

    var newBadges = [];
    var nowIso = new Date().toISOString();
    candidates.forEach(function (bid) {
      if (!unlocked[bid]) {
        unlocked[bid] = nowIso;
        newBadges.push(bid);
      }
    });
    writeJson(KEYS.BADGES, unlocked);

    return {
      xp_gained: xpGained,
      xp_total: rpg.xp,
      player_level: rpg.level,
      streak: rpg.streak,
      new_badges: newBadges,
    };
  }

  function getGuestProfile() {
    var rpg = readJson(KEYS.RPG, { xp: 0, level: 1, streak: 0, last_active_date: null });
    var lvlInfo = levelFromXp(rpg.xp || 0);
    var unlocked = readJson(KEYS.BADGES, {});
    return {
      authenticated: false,
      xp: rpg.xp || 0,
      level: lvlInfo.level,
      xp_floor: lvlInfo.xp_floor,
      xp_next: lvlInfo.xp_next,
      streak: rpg.streak || 0,
      last_active_date: rpg.last_active_date || null,
      badges: BADGE_CATALOG.map(function (b) {
        return {
          id: b.id,
          name: b.name,
          desc: b.desc,
          unlocked: Boolean(unlocked[b.id]),
          unlocked_at: unlocked[b.id] || null,
        };
      }),
    };
  }

  function getGuestHeatmap() {
    var keyMap = readJson(KEYS.KEY_STATS, {});
    return Object.keys(keyMap).map(function (k) { return keyMap[k]; });
  }

  function getGuestResults() {
    return readJson(KEYS.RESULTS, []);
  }

  function getGuestSurvivalScores() {
    return readJson(KEYS.SURVIVAL, []);
  }

  function getGuestSurvivalBests() {
    var rows = getGuestSurvivalScores();
    var bests = {};
    rows.forEach(function (r) {
      if (!bests[r.level] || r.score > bests[r.level].score) {
        bests[r.level] = r;
      }
    });
    return bests;
  }

  function recordGuestSurvival(payload) {
    getGuestId();
    var rows = getGuestSurvivalScores();
    rows.push(payload);
    if (rows.length > 150) rows = rows.slice(rows.length - 150);
    writeJson(KEYS.SURVIVAL, rows);

    var rpg = readJson(KEYS.RPG, { xp: 0, level: 1, streak: 0, last_active_date: null });
    var xpGained = 0;
    if (payload.words_destroyed >= 5 && payload.duration_seconds >= 10 && payload.score > 0) {
      var accFactor = Math.max(0.25, Math.min(1.0, payload.accuracy / 100));
      xpGained = Math.max(10, Math.min(500, Math.round((payload.score / 25) * accFactor)));
    }
    rpg.xp += xpGained;
    var lvlInfo = levelFromXp(rpg.xp);
    rpg.level = lvlInfo.level;

    var today = payload.client_date || localDateStr();
    if (!rpg.last_active_date) {
      rpg.streak = 1;
    } else if (rpg.last_active_date !== today) {
      var prevDate = new Date(rpg.last_active_date + "T00:00:00");
      var curDate = new Date(today + "T00:00:00");
      var diffDays = Math.round((curDate - prevDate) / 86400000);
      rpg.streak = diffDays === 1 ? Math.max(1, rpg.streak) + 1 : 1;
    }
    rpg.last_active_date = today;
    writeJson(KEYS.RPG, rpg);

    var unlocked = readJson(KEYS.BADGES, {});
    var newBadges = [];
    if (
      payload.wave >= 10 &&
      payload.duration_seconds >= 10 &&
      payload.words_destroyed >= 5 &&
      !unlocked.survivor
    ) {
      unlocked.survivor = new Date().toISOString();
      newBadges.push("survivor");
      writeJson(KEYS.BADGES, unlocked);
    }

    return {
      xp_gained: xpGained,
      xp_total: rpg.xp,
      player_level: rpg.level,
      streak: rpg.streak,
      new_badges: newBadges,
    };
  }

  function hasGuestData() {
    return (
      getGuestResults().length > 0 ||
      getGuestHeatmap().length > 0 ||
      getGuestSurvivalScores().length > 0
    );
  }

  function exportForMerge() {
    return {
      results: getGuestResults(),
      key_stats: getGuestHeatmap(),
      survival_scores: getGuestSurvivalScores(),
      client_date: localDateStr(),
    };
  }

  function clearAfterMerge() {
    try {
      localStorage.removeItem(KEYS.RESULTS);
      localStorage.removeItem(KEYS.KEY_STATS);
      localStorage.removeItem(KEYS.SURVIVAL);
      localStorage.removeItem(KEYS.RPG);
      localStorage.removeItem(KEYS.BADGES);
    } catch (e) {}
  }

  getGuestId();

  window.KeyvoraGuestStore = {
    BADGE_CATALOG: BADGE_CATALOG,
    localDateStr: localDateStr,
    levelFromXp: levelFromXp,
    recordGuestResult: recordGuestResult,
    recordGuestSurvival: recordGuestSurvival,
    getGuestProfile: getGuestProfile,
    getGuestHeatmap: getGuestHeatmap,
    getGuestResults: getGuestResults,
    getGuestSurvivalBests: getGuestSurvivalBests,
    hasGuestData: hasGuestData,
    exportForMerge: exportForMerge,
    clearAfterMerge: clearAfterMerge,
  };
})();
