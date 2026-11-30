(function () {
  "use strict";

  function cssVar(name, fallback) {
    var val = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return val || fallback;
  }

  function draw(canvas, labels, wpmSeries, rawSeries) {
    if (!canvas || !canvas.getContext) return;
    var ctx = canvas.getContext("2d");
    var dpr = window.devicePixelRatio || 1;
    var width = canvas.clientWidth || 760;
    var height = canvas.clientHeight || 220;

    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, width, height);

    var accent = cssVar("--accent", "#e2b714");
    var subtext = cssVar("--subtext", "#8b8e94");
    var border = cssVar("--border", "#3a3f47");
    var textCol = cssVar("--text", "#e2e2dc");

    var pad = { top: 26, right: 20, bottom: 30, left: 42 };
    var plotW = Math.max(10, width - pad.left - pad.right);
    var plotH = Math.max(10, height - pad.top - pad.bottom);

    var maxVal = Math.max(40, ...wpmSeries, ...rawSeries);
    maxVal = Math.ceil(maxVal / 10) * 10;

    // Gridlines & Y labels
    ctx.font = "11px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    var steps = 4;
    for (var i = 0; i <= steps; i++) {
      var val = Math.round((maxVal / steps) * i);
      var y = pad.top + plotH - (val / maxVal) * plotH;
      ctx.strokeStyle = border;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(pad.left + plotW, y);
      ctx.stroke();

      ctx.fillStyle = subtext;
      ctx.fillText(String(val), pad.left - 8, y);
    }

    if (!wpmSeries.length) {
      ctx.fillStyle = subtext;
      ctx.textAlign = "center";
      ctx.fillText("Not enough data to plot", pad.left + plotW / 2, pad.top + plotH / 2);
      return;
    }

    function xAt(idx) {
      if (wpmSeries.length === 1) return pad.left + plotW / 2;
      return pad.left + (idx / (wpmSeries.length - 1)) * plotW;
    }

    function yAt(v) {
      return pad.top + plotH - (Math.min(maxVal, Math.max(0, v)) / maxVal) * plotH;
    }

    // X-axis labels (up to 6 ticks)
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.fillStyle = subtext;
    var tickCount = Math.min(6, labels.length);
    for (var t = 0; t < tickCount; t++) {
      var idx = tickCount === 1 ? 0 : Math.round((t / (tickCount - 1)) * (labels.length - 1));
      ctx.fillText(labels[idx] + "s", xAt(idx), pad.top + plotH + 8);
    }

    // Raw WPM dashed line
    if (rawSeries.length) {
      ctx.save();
      ctx.strokeStyle = subtext;
      ctx.lineWidth = 1.75;
      ctx.setLineDash([5, 4]);
      ctx.beginPath();
      rawSeries.forEach(function (v, idx) {
        var px = xAt(idx);
        var py = yAt(v);
        if (idx === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();
      ctx.restore();
    }

    // Net WPM area + solid line
    ctx.save();
    ctx.beginPath();
    wpmSeries.forEach(function (v, idx) {
      var px = xAt(idx);
      var py = yAt(v);
      if (idx === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    });
    ctx.strokeStyle = accent;
    ctx.lineWidth = 2.5;
    ctx.stroke();

    // Subtle fill under Net WPM
    ctx.lineTo(xAt(wpmSeries.length - 1), pad.top + plotH);
    ctx.lineTo(xAt(0), pad.top + plotH);
    ctx.closePath();
    ctx.globalAlpha = 0.12;
    ctx.fillStyle = accent;
    ctx.fill();
    ctx.restore();

    // Legend
    ctx.font = "11px system-ui, -apple-system, sans-serif";
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillStyle = accent;
    ctx.fillRect(pad.left, 8, 12, 3);
    ctx.fillStyle = textCol;
    ctx.fillText("WPM", pad.left + 16, 10);

    ctx.fillStyle = subtext;
    ctx.fillRect(pad.left + 64, 8, 12, 2);
    ctx.fillText("Raw WPM", pad.left + 80, 10);
  }

  window.KeyvoraChart = { draw: draw };
})();
