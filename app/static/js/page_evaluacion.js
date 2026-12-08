/* Fase 5 Evaluación: tabla ordenable, selección de modelo, gráficos y mapa de predicción. */
const PageEvaluacion = (function () {
  "use strict";

  let map = null;
  let circles = [];

  function $(id) { return document.getElementById(id); }

  function sortTable(th) {
    const table = $("eval-table");
    const key = th.dataset.sort;
    const tbody = table.querySelector("tbody");
    const rows = Array.from(tbody.querySelectorAll("tr"));
    const asc = th.dataset.dir !== "asc";
    th.dataset.dir = asc ? "asc" : "desc";
    rows.sort(function (a, b) {
      const va = a.dataset[key], vb = b.dataset[key];
      const na = Number(va), nb = Number(vb);
      const cmp = (!Number.isNaN(na) && !Number.isNaN(nb)) ? na - nb : String(va).localeCompare(String(vb));
      return asc ? cmp : -cmp;
    });
    rows.forEach((r) => tbody.appendChild(r));
  }

  function loadCompare() {
    const pid = window.APP.pid;
    apiFetch("/api/projects/" + pid + "/models/compare", { method: "GET" }).then(function (d) {
      if (d.chart && $("chart-bars")) Charts.bars($("chart-bars"), d.chart);
    }).catch(function () {});
  }

  function loadModel(mid) {
    apiFetch("/api/models/" + mid + "/real-vs-pred", { method: "GET" }).then(function (d) {
      Highcharts.chart("chart-rvp", {
        chart: { type: "scatter", zooming: { type: "xy" } },
        title: { text: null },
        xAxis: { title: { text: "Real" } },
        yAxis: { title: { text: "Predicho" } },
        series: [
          { name: "Entrenamiento", data: d.train, color: "#B6A760", marker: { radius: 2.5 } },
          { name: "Prueba", data: d.test, color: "#0098CD", marker: { radius: 3 } },
          { name: "y = x", type: "line", data: d.line, color: "#121212", marker: { enabled: false }, dashStyle: "ShortDash" },
        ],
      });
    }).catch(function () {});

    apiFetch("/api/models/" + mid + "/residuals", { method: "GET" }).then(function (d) {
      Charts.residuals($("chart-resid"), d);
      Charts.hist($("chart-rhist"), { col: "residuo", categories: d.hist.categories, counts: d.hist.counts }, "#48B283");
    }).catch(function () {});

    drawPredMap(mid);
  }

  function drawPredMap(mid) {
    const pid = window.APP.pid;
    Maps.load().then(function () {
      if (!map) {
        map = Maps.init("map-eval", { zoom: 8 });
        Maps.addShapeLayer(map, "/api/projects/" + pid + "/geo/shape.geojson");
        fetch("/api/projects/" + pid + "/geo/bounds", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (b) {
          const box = b.shape || b.dataset;
          if (box) Maps.fit(map, box);
        });
      }
      return apiFetch("/api/projects/" + pid + "/geo/points?source=pred&model_id=" + mid + "&max=5000", { method: "GET" });
    }).then(function (d) {
      if (!d) return;
      circles.forEach((c) => c.setMap(null));
      const info = function (p) {
        return "<strong>Real:</strong> " + fmt(p.real, 3) + "<br><strong>Predicho:</strong> " + fmt(p.pred, 3) + "<br><strong>Residuo:</strong> " + fmt(p.res, 3);
      };
      circles = Maps.addPointCircles(map, d.points, d.legend, 600, info);
      Maps.renderLegend("map-legend", d.legend, d.units, d.vmin, d.vmax);
    }).catch(function (err) {
      const el = $("map-eval");
      if (el) el.innerHTML = '<div class="p-3 text-muted small">' + err.message + "</div>";
    });
  }

  function selectModel(mid) {
    apiFetch("/projects/" + window.APP.pid + "/evaluacion/select", { json: { model_id: Number(mid) } }).then(function () {
      toast("Modelo #" + mid + " seleccionado para el despliegue");
      setTimeout(function () { location.reload(); }, 800);
    }).catch(function (err) { toast(err.message, "error"); });
  }

  function init() {
    document.querySelectorAll("#eval-table th[data-sort]").forEach(function (th) {
      th.style.cursor = "pointer";
      th.addEventListener("click", function () { sortTable(th); });
    });
    document.querySelectorAll("[data-select]").forEach(function (btn) {
      btn.addEventListener("click", function () { selectModel(btn.dataset.select); });
    });
    const sel = $("eval-model");
    if (!sel) return;
    sel.addEventListener("change", function () { loadModel(sel.value); });
    loadCompare();
    loadModel(sel.value);
  }

  return { init: init };
})();
