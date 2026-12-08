/* Página pública /p/<slug>: mapa de solo lectura, sin sesión. */
(function () {
  "use strict";

  const cfg = window.PUBLIC || {};
  const el = document.getElementById("public-map");

  function gradientOn(bar, legend) {
    if (!bar || !legend || !legend.length) return;
    const n = legend.length;
    const stops = legend.map(function (s, i) {
      return s.color + " " + (n === 1 ? 0 : Math.round((i / (n - 1)) * 100)) + "%";
    });
    bar.style.background = "linear-gradient(to right, " + stops.join(",") + ")";
  }

  function start() {
    const bar = document.getElementById("legend-bar");
    let legend = [];
    try { legend = JSON.parse(bar.dataset.legend || "[]"); } catch (e) { legend = []; }
    gradientOn(bar, legend);

    Maps.load().then(function () {
      const map = Maps.init(el, { zoom: 8 });
      const b = cfg.bounds;
      if (b) {
        map.fitBounds({ north: b.north, south: b.south, east: b.east, west: b.west });
      }
      Maps.addShapeLayer(map, cfg.geojson);
      const overlay = Maps.addOverlay(map, cfg.overlay, b, 0.8);
      const op = document.getElementById("opacity");
      op.addEventListener("input", function () { overlay.setOpacity(Number(op.value)); });
    }).catch(function (err) {
      el.innerHTML = '<div class="p-4 text-muted">' + err.message + "</div>";
    });
  }

  document.addEventListener("DOMContentLoaded", start);
})();
