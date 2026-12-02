(function () {
  "use strict";

  var certWrap = document.getElementById("cert-actions-wrap");
  var lastResultId = null;
  var lastDuration = 0;

  // Non-invasively capture result_id from typing-engine's POST /api/results
  var origFetch = window.fetch;
  if (origFetch) {
    window.fetch = function (input, init) {
      var url = typeof input === "string" ? input : (input && input.url) || "";
      var method = (init && init.method) || "GET";
      var promise = origFetch.apply(this, arguments);
      if (url.indexOf("/api/results") !== -1 && method.toUpperCase() === "POST") {
        promise.then(function (res) {
          if (!res || !res.ok) return;
          res.clone().json().then(function (data) {
            if (data) {
              lastResultId = data.id || null;
              lastDuration = data.duration || 0;
              renderResultsCertControls();
            }
          }).catch(function () {});
        }).catch(function () {});
      }
      return promise;
    };
  }

  function requestCertificate(resultId, onDone) {
    return origFetch("/api/certificates", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ result_id: resultId }),
    })
      .then(function (r) {
        return r.json().then(function (b) { return { ok: r.ok, data: b }; });
      })
      .then(function (res) {
        if (!res.ok) {
          if (window.KeyvoraAuth) {
            window.KeyvoraAuth.showToast(res.data.detail || "Could not create certificate.");
          }
          return null;
        }
        if (res.data.new_badges && res.data.new_badges.length && window.KeyvoraAuth) {
          window.KeyvoraAuth.refreshNavRPG();
          window.KeyvoraAuth.showToast("Badge unlocked: Certificate Master ★");
        }
        if (onDone) onDone(res.data);
        return res.data;
      });
  }

  function renderIssuedButtons(container, certData) {
    container.innerHTML = "";

    var dlLink = document.createElement("a");
    dlLink.href = certData.image_url;
    dlLink.download = "keyvora-certificate-" + certData.verification_id + ".png";
    dlLink.className = "primary-btn cert-btn";
    dlLink.textContent = "Download PNG";

    var copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "secondary-btn cert-btn";
    copyBtn.textContent = "Copy verification link";
    copyBtn.addEventListener("click", function () {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(certData.verify_url).then(function () {
          copyBtn.textContent = "Copied link!";
          setTimeout(function () { copyBtn.textContent = "Copy verification link"; }, 1800);
        });
      }
    });

    var viewLink = document.createElement("a");
    viewLink.href = certData.verify_url;
    viewLink.target = "_blank";
    viewLink.rel = "noopener";
    viewLink.className = "secondary-btn cert-btn";
    viewLink.textContent = "View certificate";

    container.appendChild(dlLink);
    container.appendChild(copyBtn);
    container.appendChild(viewLink);
  }

  function renderResultsCertControls() {
    if (!certWrap) return;
    certWrap.innerHTML = "";
    certWrap.classList.remove("hidden");

    var isAuth = window.KeyvoraAuth && window.KeyvoraAuth.getState().authenticated;
    if (!isAuth) {
      var msg = document.createElement("span");
      msg.className = "cert-guest-msg";
      msg.textContent = "Sign in to get a verified certificate";
      certWrap.appendChild(msg);
      return;
    }

    if (!lastResultId || lastDuration < 60) {
      var disabledBtn = document.createElement("button");
      disabledBtn.type = "button";
      disabledBtn.className = "secondary-btn cert-btn";
      disabledBtn.disabled = true;
      disabledBtn.title = "Certificates are available for tests of 60 seconds or longer.";
      disabledBtn.textContent = "Get certificate";

      var note = document.createElement("span");
      note.className = "cert-guest-msg";
      note.textContent = "Certificates are available for tests of 60 seconds or longer.";

      certWrap.appendChild(disabledBtn);
      certWrap.appendChild(note);
      return;
    }

    var btn = document.createElement("button");
    btn.type = "button";
    btn.id = "get-certificate-btn";
    btn.className = "secondary-btn cert-btn";
    btn.textContent = "Get certificate";
    btn.addEventListener("click", function () {
      btn.disabled = true;
      btn.textContent = "Issuing...";
      requestCertificate(lastResultId, function (certData) {
        renderIssuedButtons(certWrap, certData);
      }).then(function (ok) {
        if (!ok) {
          btn.disabled = false;
          btn.textContent = "Get certificate";
        }
      });
    });
    certWrap.appendChild(btn);
  }

  window.addEventListener("keyvora:authchange", renderResultsCertControls);

  window.KeyvoraCerts = {
    requestCertificate: requestCertificate,
    renderIssuedButtons: renderIssuedButtons,
  };
})();
