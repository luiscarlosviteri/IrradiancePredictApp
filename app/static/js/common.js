window.ES_ESTADOS = {"done": "terminado", "error": "error", "running": "en ejecución", "queued": "en cola", "pending": "pendiente", "cancelled": "cancelado", "ok": "correcto", "predicted": "predicho", "original": "original"};
window.esEstado = function (v) { return window.ES_ESTADOS[v] || v; };
/* Utilidades comunes: fetch con CSRF, avisos, polling de trabajos y formato. */
(function () {
  "use strict";

  function apiFetch(url, opts) {
    opts = opts || {};
    const headers = { "X-CSRF-Token": (window.APP && window.APP.csrf) || "" };
    const init = { method: opts.method || "POST", headers: headers, credentials: "same-origin" };
    if (opts.formData) {
      init.body = opts.formData;
    } else if (opts.json !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(opts.json);
    }
    return fetch(url, init).then(async function (res) {
      let data = null;
      try { data = await res.json(); } catch (e) { data = null; }
      if (!res.ok || (data && data.ok === false)) {
        const msg = (data && data.error) || ("Error " + res.status + " al comunicarse con el servidor");
        throw new Error(msg);
      }
      return data || {};
    });
  }

  function toast(msg, type) {
    let host = document.querySelector(".toast-host");
    if (!host) {
      host = document.createElement("div");
      host.className = "toast-host";
      document.body.appendChild(host);
    }
    const el = document.createElement("div");
    el.className = "toast-msg" + (type === "error" ? " error" : "");
    el.textContent = msg;
    host.appendChild(el);
    setTimeout(function () { el.remove(); }, 4500);
  }

  function fmt(n, d) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "–";
    return Number(n).toLocaleString("es-CO", { maximumFractionDigits: d === undefined ? 3 : d });
  }

  function showPanel(panel, jobId) {
    if (!panel) return;
    panel.dataset.jobId = String(jobId);
    panel.hidden = false;
    const bar = panel.querySelector("[data-job-bar]");
    if (bar) { bar.style.width = "0%"; bar.textContent = "0%"; }
    const log = panel.querySelector("[data-job-log]");
    if (log) log.textContent = "";
  }

  function updatePanel(panel, job) {
    if (!panel) return;
    const bar = panel.querySelector("[data-job-bar]");
    if (bar) {
      const p = Math.round(job.progress || 0);
      bar.style.width = p + "%";
      bar.textContent = p + "%";
    }
    const msg = panel.querySelector("[data-job-msg]");
    if (msg) msg.textContent = job.message || esEstado(job.status);
    const log = panel.querySelector("[data-job-log]");
    if (log) log.textContent = (job.log_tail || []).join("\n");
  }

  /* Consulta /api/jobs/<id> hasta un estado final. Resuelve con el trabajo. */
  function pollJob(jobId, panel, intervalMs) {
    const every = intervalMs || 1500;
    return new Promise(function (resolve, reject) {
      function tick() {
        apiFetch("/api/jobs/" + jobId, { method: "GET" }).then(function (job) {
          updatePanel(panel, job);
          if (["done", "error", "cancelled"].indexOf(job.status) >= 0) {
            resolve(job);
          } else {
            setTimeout(tick, every);
          }
        }).catch(reject);
      }
      tick();
    });
  }

  /* Enlaza el botón Cancelar de un panel de trabajo. */
  function bindCancel(panel) {
    const btn = panel && panel.querySelector("[data-job-cancel]");
    if (!btn) return;
    btn.addEventListener("click", function () {
      const jid = panel.dataset.jobId;
      if (!jid || jid === "0") return;
      apiFetch("/api/jobs/" + jid + "/cancel").then(function () {
        toast("Cancelación solicitada");
      }).catch(function (e) { toast(e.message, "error"); });
    });
  }

  /* Lanza un trabajo y sigue su progreso en el panel indicado. */
  function runJob(panel, startPromise) {
    return startPromise.then(function (res) {
      showPanel(panel, res.job_id);
      bindCancel(panel);
      return pollJob(res.job_id, panel);
    });
  }

  window.apiFetch = apiFetch;
  window.toast = toast;
  window.fmt = fmt;
  window.pollJob = pollJob;
  window.bindCancel = bindCancel;
  window.runJob = runJob;
  window.showPanel = showPanel;
})();
