/* Google Maps: carga única, capas del polígono, muestras, overlays y leyenda. */
(function () {
  "use strict";

  let loading = null;

  function loadGoogleMaps() {
    if (window.google && window.google.maps) return Promise.resolve(window.google.maps);
    if (loading) return loading;
    const key = (window.APP && window.APP.mapsKey) || (window.PUBLIC && window.PUBLIC.mapsKey) || "";
    loading = new Promise(function (resolve, reject) {
      if (!key) {
        reject(new Error("Configure GOOGLE_MAPS_API_KEY en el archivo .env para ver el mapa."));
        return;
      }
      window.__gmapsReady = function () { resolve(window.google.maps); };
      const s = document.createElement("script");
      s.src = "https://maps.googleapis.com/maps/api/js?key=" + encodeURIComponent(key) + "&callback=__gmapsReady&loading=async&v=weekly";
      s.async = true;
      s.onerror = function () { reject(new Error("No se pudo cargar Google Maps")); };
      document.head.appendChild(s);
    });
    return loading;
  }

  function initMap(el, opts) {
    const o = opts || {};
    return new google.maps.Map(typeof el === "string" ? document.getElementById(el) : el, {
      center: o.center || { lat: 1.5, lng: -77.9 },
      zoom: o.zoom || 8,
      mapTypeId: "roadmap",
      streetViewControl: false,
      mapTypeControl: true,
    });
  }

  /* Bounds: acepta {west,south,east,north} y devuelve LatLngBoundsLiteral. */
  function fitTo(map, b) {
    if (!b) return;
    map.fitBounds({ north: b.north, south: b.south, east: b.east, west: b.west });
  }

  function addShapeLayer(map, geojsonUrl) {
    map.data.loadGeoJson(geojsonUrl);
    map.data.setStyle({ strokeColor: "#0098CD", strokeWeight: 2, fillColor: "#0098CD", fillOpacity: 0.08 });
    return map.data;
  }

  /* Color del punto: stop con el mayor valor <= v (la leyenda viene ordenada). */
  function colorFor(legend, v) {
    if (!legend || !legend.length) return "#0098CD";
    let lo = 0, hi = legend.length - 1, best = 0;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (legend[mid].value <= v) { best = mid; lo = mid + 1; } else { hi = mid - 1; }
    }
    return legend[best].color;
  }

  /* Pinta puntos con círculos (máximo 5 000). Devuelve la lista de círculos para limpiar. */
  function addPointCircles(map, points, legend, radius, infoFn) {
    const info = new google.maps.InfoWindow();
    const circles = points.map(function (p) {
      const c = new google.maps.Circle({
        map: map,
        center: { lat: p.lat, lng: p.lng },
        radius: radius || 600,
        strokeWeight: 0,
        fillColor: colorFor(legend, p.v),
        fillOpacity: 0.85,
      });
      if (infoFn) {
        c.addListener("click", function () {
          info.setContent(infoFn(p));
          info.setPosition({ lat: p.lat, lng: p.lng });
          info.open(map);
        });
      }
      return c;
    });
    return circles;
  }

  function clearCircles(circles) {
    (circles || []).forEach(function (c) { c.setMap(null); });
  }

  function addOverlay(map, url, bounds, opacity) {
    const overlay = new google.maps.GroundOverlay(url, {
      north: bounds.north, south: bounds.south, east: bounds.east, west: bounds.west,
    }, { opacity: opacity === undefined ? 0.8 : opacity });
    overlay.setMap(map);
    return overlay;
  }

  /* Barra de leyenda con gradiente CSS y valores extremos. */
  function renderLegend(el, legend, units, vmin, vmax) {
    const node = typeof el === "string" ? document.getElementById(el) : el;
    if (!node) return;
    if (!legend || !legend.length) { node.innerHTML = ""; return; }
    const stops = legend.map(function (s, i) {
      const pct = legend.length === 1 ? 0 : Math.round((i / (legend.length - 1)) * 100);
      return s.color + " " + pct + "%";
    });
    node.innerHTML =
      '<div class="legend-bar" style="background: linear-gradient(to right, ' + stops.join(",") + ');"></div>' +
      '<div class="d-flex justify-content-between small"><span>' + (vmin !== undefined && vmin !== null ? fmtNum(vmin) : "") +
      '</span><span>' + (units || "") + '</span><span>' + (vmax !== undefined && vmax !== null ? fmtNum(vmax) : "") + "</span></div>";
  }

  function fmtNum(v) {
    return Number(v).toLocaleString("es-CO", { maximumFractionDigits: 3 });
  }

  window.Maps = {
    load: loadGoogleMaps,
    init: initMap,
    fit: fitTo,
    addShapeLayer: addShapeLayer,
    addPointCircles: addPointCircles,
    clearCircles: clearCircles,
    addOverlay: addOverlay,
    renderLegend: renderLegend,
    colorFor: colorFor,
  };
})();
