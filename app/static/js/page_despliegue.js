/* Fase 6 Despliegue: kriging con job, capas en el mapa, variograma, comparación y publicación. */
const PageDespliegue = (function () {
  "use strict";

  let map = null;
  let overlay = null;
  let currentBounds = null;

  function $(id) { return document.getElementById(id); }

  function startKriging(e) {
    e.preventDefault();
    const pid = window.APP.pid;
    const form = $("form-kriging");
    const body = {
      sources: Array.from(form.querySelectorAll("input[name=sources]:checked")).map((c) => c.value),
      variogram_model: $("k-var").value,
      nlags: Number($("k-nlags").value),
      block_size: Number($("k-block").value),
    };
    if (!body.sources.length) { toast("Seleccione al menos una capa", "error"); return; }
    const panel = form.parentElement.querySelector("[data-job-panel]");
    runJob(panel, apiFetch("/projects/" + pid + "/despliegue/kriging", { json: body })).then(function (job) {
      if (job.status === "done") {
        toast("Kriging terminado");
        setTimeout(function () { location.reload(); }, 1000);
      } else {
        toast("Kriging " + esEstado(job.status) + (job.message ? ": " + job.message : ""), "error");
      }
    }).catch(function (err) { toast(err.message, "error"); });
  }

  function showLayer(did) {
    apiFetch("/api/deployments/" + did + "/meta", { method: "GET" }).then(function (m) {
      currentBounds = m.bounds_4326;
      if (!map) return;
      if (overlay) overlay.setMap(null);
      overlay = Maps.addOverlay(map, m.overlay_url, m.bounds_4326, Number($("layer-opacity").value));
      Maps.fit(map, m.bounds_4326);
      Maps.renderLegend("map-legend", m.legend, m.units, m.vmin, m.vmax);
    }).catch(function (err) { toast(err.message, "error"); });
  }

  function initMap() {
    const pid = window.APP.pid;
    const sel = $("layer-select");
    Maps.load().then(function () {
      map = Maps.init("map-deploy", { zoom: 8 });
      Maps.addShapeLayer(map, "/api/projects/" + pid + "/geo/shape.geojson");
      if (sel && sel.value) showLayer(sel.value);
    }).catch(function (err) {
      $("map-deploy").innerHTML = '<div class="p-3 text-muted small">' + err.message + "</div>";
    });
  }

  function loadVariogram(did) {
    apiFetch("/api/deployments/" + did + "/variogram", { method: "GET" }).then(function (v) {
      if ($("chart-variogram")) Charts.variogram($("chart-variogram"), v);
    }).catch(function () {});
  }

  function loadCompare() {
    const box = $("compare-box");
    if (!box) return;
    apiFetch("/api/projects/" + window.APP.pid + "/deployments/compare", { method: "GET" }).then(function (c) {
      if (c.mean_abs_diff === null || c.mean_abs_diff === undefined) return;
      box.innerHTML =
        '<div class="small">Diferencia media absoluta entre el mapa original y el predicho: <strong>' +
        fmt(c.mean_abs_diff, 3) + "</strong> (en " + (c.predicted && c.predicted.units ? c.predicted.units : "unidades del objetivo") + ").</div>";
    }).catch(function () {});
  }

  function publish(form) {
    const did = form.dataset.dep;
    const body = { title: form.title.value, description: form.description.value };
    apiFetch("/projects/" + window.APP.pid + "/despliegue/" + did + "/publish", { json: body }).then(function (r) {
      toast("Publicado en " + r.url);
      setTimeout(function () { location.reload(); }, 800);
    }).catch(function (err) { toast(err.message, "error"); });
  }

  function init() {
    const pid = window.APP.pid;
    const form = $("form-kriging");
    if (form) form.addEventListener("submit", startKriging);

    const sel = $("layer-select");
    if (sel) {
      sel.addEventListener("change", function () { showLayer(sel.value); loadVariogram(sel.value); });
      if (sel.value) loadVariogram(sel.value);
    }
    const op = $("layer-opacity");
    if (op) op.addEventListener("input", function () { if (overlay) overlay.setOpacity(Number(op.value)); });

    document.querySelectorAll(".publish-form").forEach(function (f) {
      f.addEventListener("submit", function (e) { e.preventDefault(); publish(f); });
    });
    document.querySelectorAll("[data-unpublish]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        apiFetch("/projects/" + pid + "/despliegue/" + btn.dataset.unpublish + "/unpublish", { json: {} })
          .then(function () { location.reload(); }).catch(function (err) { toast(err.message, "error"); });
      });
    });
    document.querySelectorAll("tr[data-dep] [data-delete]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (!confirm("¿Eliminar este mapa y sus archivos?")) return;
        apiFetch("/projects/" + pid + "/despliegue/" + btn.dataset.delete + "/delete", { json: {} })
          .then(function () { location.reload(); }).catch(function (err) { toast(err.message, "error"); });
      });
    });

    if (sel) initMap();
    loadCompare();
  }

  return { init: init };
})();
