(function () {
  "use strict";

  var authState = {
    authenticated: false,
    user: null,
    csrf_token: "",
    google_oauth_enabled: false,
  };
  var authMode = "login";

  var openSignInBtn = document.getElementById("open-signin-btn");
  var accountMenu = document.getElementById("account-menu");
  var accountTrigger = document.getElementById("account-trigger");
  var accountDropdown = document.getElementById("account-dropdown");
  var accountAvatar = document.getElementById("account-avatar");
  var accountName = document.getElementById("account-name");
  var logoutBtn = document.getElementById("logout-btn");

  var navLvlEl = document.getElementById("nav-player-level");
  var navXpFill = document.getElementById("nav-xp-fill");
  var navStreakEl = document.getElementById("nav-streak");

  var modal = document.getElementById("auth-modal");
  var modalClose = document.getElementById("auth-modal-close");
  var continueGuestBtn = document.getElementById("continue-guest-btn");
  var tabLogin = document.getElementById("tab-login");
  var tabSignup = document.getElementById("tab-signup");
  var authForm = document.getElementById("auth-form");
  var authUsername = document.getElementById("auth-username");
  var authPassword = document.getElementById("auth-password");
  var togglePwBtn = document.getElementById("toggle-pw-btn");
  var authFormError = document.getElementById("auth-form-error");
  var authSubmitBtn = document.getElementById("auth-submit-btn");
  var openForgotBtn = document.getElementById("open-forgot-btn");
  var forgotForm = document.getElementById("forgot-form");
  var forgotIdentifier = document.getElementById("forgot-identifier");
  var forgotFormMsg = document.getElementById("forgot-form-msg");
  var backToLoginBtn = document.getElementById("back-to-login-btn");
  var resetForm = document.getElementById("reset-form");
  var resetNewPw = document.getElementById("reset-new-pw");
  var resetFormMsg = document.getElementById("reset-form-msg");
  var resetTokenVal = "";
  var toastContainer = document.getElementById("toast-container");

  function showToast(message) {
    if (!toastContainer || !message) return;
    var el = document.createElement("div");
    el.className = "toast-item";
    el.textContent = message;
    toastContainer.appendChild(el);
    setTimeout(function () {
      el.classList.add("is-fading");
      setTimeout(function () { el.remove(); }, 300);
    }, 3600);
  }

  function openModal() {
    if (!modal) return;
    modal.classList.remove("hidden");
    if (authFormError) authFormError.classList.add("hidden");
    if (authUsername) authUsername.focus();
  }

  function closeModal() {
    if (!modal) return;
    modal.classList.add("hidden");
  }

  function setAuthMode(mode) {
    authMode = mode === "signup" ? "signup" : "login";
    if (authForm) authForm.classList.remove("hidden");
    if (forgotForm) forgotForm.classList.add("hidden");
    if (resetForm) resetForm.classList.add("hidden");
    if (openForgotBtn) openForgotBtn.classList.toggle("hidden", authMode !== "login");
    if (tabLogin) tabLogin.classList.toggle("is-active", authMode === "login");
    if (tabSignup) tabSignup.classList.toggle("is-active", authMode === "signup");
    if (authSubmitBtn) {
      authSubmitBtn.textContent = authMode === "signup" ? "Create account" : "Log in";
    }
    if (authPassword) {
      authPassword.setAttribute(
        "autocomplete",
        authMode === "signup" ? "new-password" : "current-password"
      );
    }
    if (authFormError) authFormError.classList.add("hidden");
  }

  function renderAccountNav() {
    if (!openSignInBtn || !accountMenu) return;
    if (authState.authenticated && authState.user) {
      openSignInBtn.classList.add("hidden");
      accountMenu.classList.remove("hidden");
      var name = authState.user.display_name || authState.user.username || "User";
      if (accountName) accountName.textContent = name;
      if (accountAvatar) accountAvatar.textContent = name.charAt(0).toUpperCase();
    } else {
      openSignInBtn.classList.remove("hidden");
      accountMenu.classList.add("hidden");
      if (accountDropdown) accountDropdown.classList.add("hidden");
    }
  }

  function updateNavRPG(profileData) {
    if (!profileData) return;
    if (navLvlEl) navLvlEl.textContent = "Lvl " + (profileData.level || 1);
    if (navStreakEl) navStreakEl.textContent = "🔥 " + (profileData.streak || 0);
    if (navXpFill) {
      var span = Math.max(1, (profileData.xp_next || 100) - (profileData.xp_floor || 0));
      var pct = Math.min(100, Math.max(0, ((profileData.xp - (profileData.xp_floor || 0)) / span) * 100));
      navXpFill.style.width = pct.toFixed(1) + "%";
    }
  }

  function refreshNavRPG() {
    if (authState.authenticated) {
      return fetch("/api/profile")
        .then(function (r) { return r.json(); })
        .then(function (p) { updateNavRPG(p); return p; })
        .catch(function () {});
    }
    if (window.KeyvoraGuestStore) {
      var gp = window.KeyvoraGuestStore.getGuestProfile();
      updateNavRPG(gp);
      return Promise.resolve(gp);
    }
    return Promise.resolve(null);
  }

  function mergeGuestIfAny() {
    if (!authState.authenticated || !window.KeyvoraGuestStore) {
      return Promise.resolve(false);
    }
    if (!window.KeyvoraGuestStore.hasGuestData()) {
      return Promise.resolve(false);
    }
    var payload = window.KeyvoraGuestStore.exportForMerge();
    return fetch("/api/auth/merge-guest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
      .then(function (res) {
        if (!res.ok) return null;
        return res.json();
      })
      .then(function (data) {
        if (data) {
          window.KeyvoraGuestStore.clearAfterMerge();
          showToast(data.message || "Your guest progress was saved to your account.");
          return true;
        }
        return false;
      })
      .catch(function () { return false; });
  }

  function loadMe() {
    return fetch("/api/me")
      .then(function (r) { return r.json(); })
      .then(function (data) {
        authState = data;
        renderAccountNav();
        return refreshNavRPG().then(function () {
          window.dispatchEvent(new CustomEvent("keyvora:authchange", { detail: authState }));
          return authState;
        });
      })
      .catch(function () { return authState; });
  }

  // Event bindings
  if (openSignInBtn) openSignInBtn.addEventListener("click", openModal);
  if (modalClose) modalClose.addEventListener("click", closeModal);
  if (continueGuestBtn) continueGuestBtn.addEventListener("click", closeModal);
  if (modal) {
    modal.addEventListener("click", function (e) {
      if (e.target === modal) closeModal();
    });
  }

  if (tabLogin) tabLogin.addEventListener("click", function () { setAuthMode("login"); });
  if (tabSignup) tabSignup.addEventListener("click", function () { setAuthMode("signup"); });

  if (togglePwBtn && authPassword) {
    togglePwBtn.addEventListener("click", function () {
      var isHidden = authPassword.type === "password";
      authPassword.type = isHidden ? "text" : "password";
      togglePwBtn.textContent = isHidden ? "Hide" : "Show";
    });
  }

  if (accountTrigger && accountDropdown) {
    accountTrigger.addEventListener("click", function () {
      var expanded = accountTrigger.getAttribute("aria-expanded") === "true";
      accountTrigger.setAttribute("aria-expanded", String(!expanded));
      accountDropdown.classList.toggle("hidden", expanded);
    });
    document.addEventListener("click", function (e) {
      if (accountMenu && !accountMenu.contains(e.target)) {
        accountDropdown.classList.add("hidden");
        accountTrigger.setAttribute("aria-expanded", "false");
      }
    });
  }

  if (logoutBtn) {
    logoutBtn.addEventListener("click", function () {
      fetch("/auth/logout", { method: "POST" })
        .then(function () { return loadMe(); })
        .then(function () { showToast("Signed out."); });
    });
  }

  if (authForm) {
    authForm.addEventListener("submit", function (e) {
      e.preventDefault();
      if (authFormError) authFormError.classList.add("hidden");

      var username = authUsername ? authUsername.value.trim() : "";
      var password = authPassword ? authPassword.value : "";
      if (username.length < 3) {
        authFormError.textContent = "Username must be at least 3 characters.";
        authFormError.classList.remove("hidden");
        return;
      }
      if (password.length < 6) {
        authFormError.textContent = "Password must be at least 6 characters.";
        authFormError.classList.remove("hidden");
        return;
      }

      var endpoint = authMode === "signup" ? "/auth/signup" : "/auth/login";
      fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: username,
          password: password,
          csrf_token: authState.csrf_token,
        }),
      })
        .then(function (res) {
          return res.json().then(function (body) {
            return { ok: res.ok, body: body };
          });
        })
        .then(function (result) {
          if (!result.ok) {
            authFormError.textContent = result.body.detail || "Authentication failed.";
            authFormError.classList.remove("hidden");
            return;
          }
          closeModal();
          return loadMe().then(function () {
            return mergeGuestIfAny().then(function (merged) {
              if (!merged) {
                showToast(authMode === "signup" ? "Account created! Welcome to Keyvora." : "Welcome back!");
              }
              refreshNavRPG();
              window.dispatchEvent(new CustomEvent("keyvora:authchange", { detail: authState }));
            });
          });
        })
        .catch(function () {
          authFormError.textContent = "Network error. Please try again.";
          authFormError.classList.remove("hidden");
        });
    });
  }

  if (openForgotBtn && forgotForm && authForm) {
    openForgotBtn.addEventListener("click", function () {
      authForm.classList.add("hidden");
      if (resetForm) resetForm.classList.add("hidden");
      forgotForm.classList.remove("hidden");
      if (forgotFormMsg) forgotFormMsg.classList.add("hidden");
      if (forgotIdentifier) forgotIdentifier.focus();
    });
  }

  if (backToLoginBtn) {
    backToLoginBtn.addEventListener("click", function () {
      setAuthMode("login");
    });
  }

  if (forgotForm) {
    forgotForm.addEventListener("submit", function (e) {
      e.preventDefault();
      var ident = forgotIdentifier ? forgotIdentifier.value.trim() : "";
      if (ident.length < 3) return;
      fetch("/auth/forgot-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ identifier: ident, csrf_token: authState.csrf_token }),
      })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (forgotFormMsg) {
            forgotFormMsg.textContent = data.message || "Check your recovery email.";
            forgotFormMsg.classList.remove("hidden");
          }
        })
        .catch(function () {});
    });
  }

  if (resetForm) {
    resetForm.addEventListener("submit", function (e) {
      e.preventDefault();
      var pw = resetNewPw ? resetNewPw.value : "";
      if (pw.length < 6) {
        if (resetFormMsg) {
          resetFormMsg.textContent = "Password must be at least 6 characters.";
          resetFormMsg.classList.remove("hidden");
        }
        return;
      }
      fetch("/auth/reset-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token: resetTokenVal,
          new_password: pw,
          csrf_token: authState.csrf_token,
        }),
      })
        .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, b: b }; }); })
        .then(function (res) {
          if (!res.ok) {
            if (resetFormMsg) {
              resetFormMsg.textContent = res.b.detail || "Reset failed.";
              resetFormMsg.classList.remove("hidden");
            }
            return;
          }
          closeModal();
          loadMe().then(function () {
            showToast(res.b.message || "Password updated.");
          });
        });
    });
  }

  // Handle OAuth redirect & password reset query params
  loadMe().then(function () {
    var params = new URLSearchParams(window.location.search);
    if (params.get("reset_token")) {
      resetTokenVal = params.get("reset_token");
      openModal();
      if (authForm) authForm.classList.add("hidden");
      if (forgotForm) forgotForm.classList.add("hidden");
      if (resetForm) resetForm.classList.remove("hidden");
      window.history.replaceState({}, "", window.location.pathname);
    } else if (params.get("just_signed_in") === "1" && authState.authenticated) {
      mergeGuestIfAny().then(function () {
        refreshNavRPG();
        window.dispatchEvent(new CustomEvent("keyvora:authchange", { detail: authState }));
      });
      window.history.replaceState({}, "", window.location.pathname);
    } else if (params.get("auth_error") === "google_not_configured") {
      showToast("Google sign-in is not configured yet.");
      window.history.replaceState({}, "", window.location.pathname);
    } else if (params.get("auth_error") === "google_failed") {
      showToast("Google sign-in failed. Please try again or use a username.");
      window.history.replaceState({}, "", window.location.pathname);
    }
  });

  window.KeyvoraAuth = {
    getState: function () { return authState; },
    openModal: openModal,
    refreshNavRPG: refreshNavRPG,
    updateNavRPG: updateNavRPG,
    showToast: showToast,
  };
})();
