/* Fase 4 Modelado: entrenamiento manual, búsqueda con job, importación y acciones sobre modelos. */
const PageModelado = (function () {
  "use strict";

  function $(id) { return document.getElementById(id); }

  function usageText(kernel) {
    const u = (window.PARAM_USAGE || {})[kernel];
    if (!u) return "";
    if (typeof u === "string") return u;
    return Object.keys(u).map((k) => k + ": " + u[k]).join(" · ");
  }

  function numOrRaw(v) {
    const n = Number(v);
    return v.trim() !== "" && !Number.isNaN(n) ? n : v;
  }

  function submitManual(e) {
    e.preventDefault();
    const pid = window.APP.pid;
    const body = {
      preparation_id: Number($("model-page").dataset.prep),
      scaler_name: $("mm-scaler").value,
      kernel: $("mm-kernel").value,
      C: numOrRaw($("mm-C").value),
      gamma: numOrRaw($("mm-gamma").value),
      coef0: numOrRaw($("mm-coef0").value),
      degree: numOrRaw($("mm-degree").value),
      epsilon: numOrRaw($("mm-eps").value),
    };
    apiFetch("/projects/" + pid + "/modelado/manual", { json: body }).then(function (m) {
      $("manual-result").innerHTML =
        '<div class="alert alert-success mb-0">Modelo #' + m.id + " entrenado · R² test " + fmt(m.r2, 4) +
        " · MAE " + fmt(m.mae, 3) + " · RMSE " + fmt(m.rmse, 3) + " · MedAE " + fmt(m.medae, 3) + "</div>";
      toast("Modelo #" + m.id + " entrenado");
      setTimeout(function () { location.reload(); }, 1200);
    }).catch(function (err) { toast(err.message, "error"); });
  }

  function submitSearch(e) {
    e.preventDefault();
    const pid = window.APP.pid;
    const form = $("form-search");
    const body = {
      preparation_id: Number($("model-page").dataset.prep),
      scalers: Array.from(form.querySelectorAll("input[name=scalers]:checked")).map((c) => c.value),
      kernels: Array.from(form.querySelectorAll("input[name=kernels]:checked")).map((c) => c.value),
      n_iter: Number($("ms-iter").value),
      cv: Number($("ms-cv").value),
    };
    if (!body.scalers.length || !body.kernels.length) { toast("Seleccione escaladores y kernels", "error"); return; }
    const panel = form.parentElement.querySelector("[data-job-panel]");
    runJob(panel, apiFetch("/projects/" + pid + "/modelado/search", { json: body })).then(function (job) {
      toast(job.status === "done" ? "Búsqueda terminada" : "Búsqueda " + esEstado(job.status), job.status === "error" ? "error" : undefined);
      if (job.status === "done") setTimeout(function () { location.reload(); }, 1000);
    }).catch(function (err) { toast(err.message, "error"); });
  }

  function submitImport(e) {
    e.preventDefault();
    const pid = window.APP.pid;
    const fd = new FormData(e.target);
    apiFetch("/projects/" + pid + "/modelado/import", { formData: fd }).then(function (r) {
      toast("Importados " + (r.rows ? r.rows.length : 0) + " resultados");
      setTimeout(function () { location.reload(); }, 800);
    }).catch(function (err) { toast(err.message, "error"); });
  }

  function init() {
    const pid = window.APP.pid;
    const kernelSel = $("mm-kernel");
    const showUsage = function () { $("mm-usage").textContent = usageText(kernelSel.value); };
    if (kernelSel) { kernelSel.addEventListener("change", showUsage); showUsage(); }

    const manual = $("form-manual");
    if (manual) manual.addEventListener("submit", submitManual);
    const search = $("form-search");
    if (search) search.addEventListener("submit", submitSearch);
    const imp = $("form-import");
    if (imp) imp.addEventListener("submit", submitImport);

    document.querySelectorAll("[data-retrain]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        apiFetch("/projects/" + pid + "/modelado/" + btn.dataset.retrain + "/retrain", { json: {} })
          .then(function () { toast("Modelo reentrenado"); setTimeout(function () { location.reload(); }, 800); })
          .catch(function (err) { toast(err.message, "error"); });
      });
    });
    document.querySelectorAll("[data-delete]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (!confirm("¿Eliminar este modelo y sus archivos?")) return;
        apiFetch("/projects/" + pid + "/modelado/" + btn.dataset.delete + "/delete", { json: {} })
          .then(function () { location.reload(); })
          .catch(function (err) { toast(err.message, "error"); });
      });
    });
  }

  return { init: init };
})();
