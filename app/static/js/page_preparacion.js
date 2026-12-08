/* Fase 3 Preparación: crear versiones y activar una existente. */
const PagePreparacion = (function () {
  "use strict";

  function init() {
    const pid = window.APP.pid;
    const form = document.getElementById("form-prep");

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      const body = {
        feature_cols: Array.from(form.querySelectorAll("input[name=feature_cols]:checked")).map((c) => c.value),
        null_strategy: form.null_strategy.value,
        outlier_strategy: form.outlier_strategy.value,
        scaler_name: form.scaler_name.value,
        test_size: Number(form.test_size.value),
        random_state: Number(form.random_state.value),
      };
      if (!body.feature_cols.length) { toast("Seleccione al menos una variable predictora", "error"); return; }
      const btn = form.querySelector("button[type=submit]");
      btn.disabled = true;
      apiFetch("/projects/" + pid + "/preparacion", { json: body }).then(function (r) {
        const box = document.getElementById("prep-result");
        box.innerHTML =
          '<div class="alert alert-success mb-0">Versión v' + r.version + ": " + r.n_before + " → " + r.n_after +
          " filas · train " + r.n_train + " / test " + r.n_test +
          " · nulos eliminados " + r.n_null_removed + " · outliers eliminados " + r.n_outliers_removed + "</div>";
        toast("Preparación v" + r.version + " creada");
        setTimeout(function () { location.reload(); }, 1200);
      }).catch(function (err) {
        toast(err.message, "error");
        btn.disabled = false;
      });
    });

    document.querySelectorAll("[data-activate]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        apiFetch("/projects/" + pid + "/preparacion/" + btn.dataset.activate + "/activate", { json: {} })
          .then(function () { location.reload(); })
          .catch(function (err) { toast(err.message, "error"); });
      });
    });
  }

  return { init: init };
})();
