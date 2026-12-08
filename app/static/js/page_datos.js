/* Fase 2 Datos: CSV, mapeo, shape, malla, EDA y mapa. */
const PageDatos = (function () {
  "use strict";
  const PROPOSAL_KEY = "unir-proposal";
  let pid = null;
  let map = null;
  let shapeLayer = null;
  let sampleCircles = [];
  let gridCircles = [];
  let legendData = null;

  const dUrl = (p) => "/projects/" + pid + "/datos" + p;
  const aUrl = (p) => "/api/projects/" + pid + p;

  function $(id) { return document.getElementById(id); }

  function setSelect(id, value) {
    const sel = $(id);
    if (!sel || value === undefined || value === null) return;
    const opt = Array.from(sel.options).find((o) => o.value === String(value));
    if (opt) sel.value = String(value);
  }

  /* Rellena el mapeo con la propuesta de autodetección. */
  function applyProposal(p) {
    if (!p) return;
    setSelect("m-x", p.x_col);
    setSelect("m-y", p.y_col);
    setSelect("m-epsg", p.epsg);
    setSelect("m-target", p.target_col || "");
    const feats = p.feature_cols || [];
    document.querySelectorAll("#m-features input[type=checkbox]").forEach((cb) => {
      cb.checked = feats.indexOf(cb.value) >= 0;
    });
    (p.warnings || []).forEach((w) => toast(w));
  }

  function renderPreview(data) {
    const host = $("form-csv").parentElement;
    let box = $("csv-preview");
    if (!box) {
      box = document.createElement("div");
      box.id = "csv-preview";
      box.className = "table-responsive mt-3";
      host.appendChild(box);
    }
    const cols = data.columns || [];
    const rows = data.preview || [];
    let html = '<div class="small text-muted mb-1">' + data.n_rows + " filas · " + data.n_cols + " columnas (vista previa de 20 filas)</div>";
    html += '<table class="table table-sm table-striped"><thead><tr>' + cols.map((c) => "<th>" + c + "</th>").join("") + "</tr></thead><tbody>";
    html += rows.map((r) => "<tr>" + cols.map((c) => "<td>" + (r[c] === null || r[c] === undefined ? "" : r[c]) + "</td>").join("") + "</tr>").join("");
    html += "</tbody></table>";
    box.innerHTML = html;
  }

  function uploadCsv(e) {
    e.preventDefault();
    const fd = new FormData(e.target);
    apiFetch(dUrl("/csv"), { formData: fd }).then((data) => {
      sessionStorage.setItem(PROPOSAL_KEY, JSON.stringify({ proposal: data.proposal, columns: data.columns, preview: data.preview, n_rows: data.n_rows, n_cols: data.n_cols }));
      toast("CSV cargado: " + data.n_rows + " filas. Revise el mapeo.");
      location.reload();
    }).catch((err) => toast(err.message, "error"));
  }

  function confirmMapping(e) {
    e.preventDefault();
    const btn = e.target.querySelector("button[type=submit]");
    const feats = Array.from(document.querySelectorAll("#m-features input[type=checkbox]:checked")).map((c) => c.value);
    const body = {
      x_col: $("m-x").value,
      y_col: $("m-y").value,
      epsg: Number($("m-epsg").value),
      target_col: $("m-target").value || null,
      feature_cols: feats,
    };
    if (btn && btn.dataset.datasetId) body.dataset_id = Number(btn.dataset.datasetId);
    if (btn && btn.dataset.gridId) body.grid_id = Number(btn.dataset.gridId);
    apiFetch(dUrl("/mapping"), { json: body }).then((res) => {
      const pct = res.pct_inside;
      toast("Mapeo confirmado" + (pct !== undefined && pct !== null ? " · " + Math.round(pct * 100) + " % de puntos dentro del shape" : ""));
      setTimeout(() => location.reload(), 800);
    }).catch((err) => toast(err.message, "error"));
  }

  function uploadShape(e) {
    e.preventDefault();
    const fd = new FormData();
    Array.from($("shape-files").files).forEach((f) => fd.append("files", f));
    const epsg = $("shape-epsg").value;
    if (epsg) fd.append("epsg", epsg);
    apiFetch(dUrl("/shape"), { formData: fd }).then((res) => {
      toast("Shape cargado · " + Number(res.area_km2).toLocaleString("es-CO", { maximumFractionDigits: 1 }) + " km²");
      setTimeout(() => location.reload(), 800);
    }).catch((err) => toast(err.message, "error"));
  }

  /* Malla subida: la mapeamos con la autodetección y se confirma sin pasos extra. */
  function uploadGrid(e) {
    e.preventDefault();
    const fd = new FormData(e.target);
    apiFetch(dUrl("/grid/upload"), { formData: fd }).then((res) => {
      const p = res.proposal || {};
      const body = {
        grid_id: res.grid_id,
        x_col: p.x_col,
        y_col: p.y_col,
        epsg: p.epsg || 3857,
        target_col: null,
        feature_cols: [],
      };
      return apiFetch(dUrl("/mapping"), { json: body }).then(() => {
        toast("Malla: " + res.n_points + " puntos · dx " + fmt(res.dx, 1) + " m · dy " + fmt(res.dy, 1) + " m");
        setTimeout(() => location.reload(), 800);
      });
    }).catch((err) => toast(err.message, "error"));
  }

  function generateGrid(e) {
    e.preventDefault();
    apiFetch(dUrl("/grid/generate"), { json: { resolution_m: Number($("gen-res").value) } }).then((res) => {
      toast("Malla generada: " + res.n_points + " puntos" + (res.warning ? " · " + res.warning : ""));
      setTimeout(() => location.reload(), 800);
    }).catch((err) => toast(err.message, "error"));
  }

  function renderStats(rows) {
    const box = $("eda-stats");
    if (!rows || !rows.rows || !rows.rows.length) { box.textContent = "Sin datos numéricos."; return; }
    const keys = ["count", "mean", "std", "min", "q25", "q50", "q75", "max", "nulls"];
    let html = '<table class="table table-sm"><thead><tr><th>Variable</th>' + keys.map((k) => "<th>" + k + "</th>").join("") + "</tr></thead><tbody>";
    rows.rows.forEach((r) => {
      html += "<tr><td><strong>" + r.col + "</strong></td>" + keys.map((k) => "<td>" + fmt(r[k], 3) + "</td>").join("") + "</tr>";
    });
    box.innerHTML = html + "</tbody></table>";
    const cols = rows.rows.map((r) => r.col);
    ["eda-hist-col", "eda-scatter-col"].forEach((id) => {
      const sel = $(id);
      sel.innerHTML = cols.map((c) => "<option>" + c + "</option>").join("");
    });
    loadHist();
    loadScatter();
  }

  function loadStats() {
    apiFetch(aUrl("/eda/stats"), { method: "GET" }).then(renderStats).catch((err) => { $("eda-stats").textContent = err.message; });
    apiFetch(aUrl("/eda/box"), { method: "GET" }).then((d) => Charts.boxplot($("chart-box"), d)).catch(() => {});
    apiFetch(aUrl("/eda/corr"), { method: "GET" }).then((d) => Charts.heatmap($("chart-corr"), d)).catch(() => {});
  }

  function loadHist() {
    const col = $("eda-hist-col").value;
    if (!col) return;
    apiFetch(aUrl("/eda/hist?col=" + encodeURIComponent(col) + "&bins=20"), { method: "GET" }).then((d) => Charts.hist($("chart-hist"), d)).catch(() => {});
  }

  function loadScatter() {
    const col = $("eda-scatter-col").value;
    if (!col) return;
    apiFetch(aUrl("/eda/scatter?col=" + encodeURIComponent(col)), { method: "GET" }).then((d) => {
      Charts.scatter($("chart-scatter"), d.col, d.col, d.target, d.points);
    }).catch(() => {});
  }

  function clearLayer(list) {
    list.forEach((c) => c.setMap(null));
    return [];
  }

  function drawPoints(data, target) {
    if (!map) return [];
    legendData = data.legend;
    const infoFn = (p) => "<strong>" + fmt(p.v, 3) + "</strong><br>" + (p.lat).toFixed(5) + ", " + (p.lng).toFixed(5);
    return Maps.addPointCircles(map, data.points, data.legend, 600, infoFn);
  }

  function initMap() {
    Maps.load().then(() => {
      map = Maps.init("map-data", { center: { lat: 1.5, lng: -77.9 }, zoom: 8 });
      shapeLayer = Maps.addShapeLayer(map, aUrl("/geo/shape.geojson"));
      fetch(aUrl("/geo/bounds"), { credentials: "same-origin" }).then((r) => r.json()).then((b) => {
        const box = (b.shape || b.dataset || b.grid);
        if (box) Maps.fit(map, box);
      });
      loadSamples();
    }).catch((err) => {
      $("map-data").innerHTML = '<div class="p-3 text-muted small">' + err.message + "</div>";
    });
  }

  function loadSamples() {
    if (!map) return;
    if ($("map-samples").checked) {
      apiFetch(aUrl("/geo/points?source=dataset&max=5000"), { method: "GET" }).then((d) => {
        sampleCircles = clearLayer(sampleCircles);
        sampleCircles = drawPoints(d);
        Maps.renderLegend("map-legend", d.legend, d.units, d.vmin, d.vmax);
      }).catch(() => {});
    } else {
      sampleCircles = clearLayer(sampleCircles);
    }
    loadGridPoints();
  }

  function loadGridPoints() {
    if (!map) return;
    gridCircles = clearLayer(gridCircles);
    if (!$("map-grid").checked) return;
    apiFetch(aUrl("/geo/points?source=grid&max=5000"), { method: "GET" }).then((d) => {
      gridCircles = drawPoints(d);
    }).catch(() => {});
  }

  function bindMap() {
    $("map-shape").addEventListener("change", (e) => {
      if (!map) return;
      map.data.setStyle({ visible: e.target.checked, strokeColor: "#0098CD", strokeWeight: 2, fillColor: "#0098CD", fillOpacity: 0.08 });
    });
    $("map-samples").addEventListener("change", loadSamples);
    $("map-grid").addEventListener("change", loadGridPoints);
  }

  function init() {
    const root = $("data-page");
    pid = root.dataset.pid;

    const stored = sessionStorage.getItem(PROPOSAL_KEY);
    if (stored) {
      sessionStorage.removeItem(PROPOSAL_KEY);
      const st = JSON.parse(stored);
      renderPreview(st);
      applyProposal(st.proposal);
      document.querySelector('[data-bs-target="#t-map"]').click();
    }

    $("form-csv").addEventListener("submit", uploadCsv);
    $("form-map").addEventListener("submit", confirmMapping);
    $("form-shape").addEventListener("submit", uploadShape);
    $("form-grid").addEventListener("submit", uploadGrid);
    $("form-gen").addEventListener("submit", generateGrid);
    $("eda-hist-col").addEventListener("change", loadHist);
    $("eda-scatter-col").addEventListener("change", loadScatter);

    document.getElementById("tab-eda").addEventListener("shown.bs.tab", loadStats);
    document.getElementById("tab-mapa").addEventListener("shown.bs.tab", () => {
      if (!map) initMap(); else loadSamples();
    });
    bindMap();
  }

  return { init: init };
})();
