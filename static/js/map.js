// Draws the markers a page gives in <script id="markers" type="application/json">,
// and the lines in <script id="paths">: [{"points": [[lat, lon], ...], "colour": "#c2410c"}].
// A small marker can bring its own "colour".
// With data-pick on the map, a tap on the map searches around that point.
(function () {
  var element = document.getElementById("map");
  var data = document.getElementById("markers");
  if (!element || !window.L) return;
  var markers = data ? JSON.parse(data.textContent) || [] : [];
  // Leaflet guesses its icon folder from its CSS, which fails once the static
  // files carry a hash in their names; point it at the folder next to leaflet.js.
  var script = document.querySelector('script[src*="vendor/leaflet/leaflet"]');
  if (script) L.Icon.Default.imagePath = script.src.replace(/[^/]*$/, "images/");
  var colours = ["#c2410c", "#be123c", "#15803d", "#a16207", "#6d28d9"];
  var map = L.map(element, { scrollWheelZoom: false, zoomSnap: 0.25 }).setView([36.7213, -4.4214], 13);
  // OpenFreeMap's vector base map (no key, no limits), sharp on any screen and
  // with a dark style. Without WebGL or the MapLibre bridge, OpenStreetMap's tiles.
  var dark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  var osm = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
  var vector = false;
  var canvas = document.createElement("canvas");
  var webgl = !!(canvas.getContext("webgl2") || canvas.getContext("webgl"));
  if (L.maplibreGL && window.maplibregl && webgl) {
    try {
      L.maplibreGL({
        style: "https://tiles.openfreemap.org/styles/" + (dark ? "dark" : "positron"),
        attribution: '<a href="https://openfreemap.org">OpenFreeMap</a> &copy; <a href="https://www.openmaptiles.org/">OpenMapTiles</a> ' + osm,
      }).addTo(map);
      vector = true;
    } catch (error) {
      vector = false;
    }
  }
  if (!vector) {
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: osm }).addTo(map);
  }
  var bounds = [];
  var counted = [];
  var paths = document.getElementById("paths");
  (paths ? JSON.parse(paths.textContent) || [] : []).forEach(function (p) {
    L.polyline(p.points, { color: p.colour || "#c2410c", weight: 4, opacity: 0.8 }).addTo(map);
    p.points.forEach(function (point) { bounds.push(point); });
  });
  markers.forEach(function (m) {
    var marker;
    if (m.count !== undefined) {
      // A label with the figure itself, coloured by m.level (ok, few, full, none).
      var icon = L.divIcon({
        className: "count-marker",
        html: '<span class="count-leg"></span><span class="count-dot ' + (m.level || "none") + '"></span><span class="count-pin ' + (m.level || "none") + '"></span>',
        iconSize: null,
      });
      marker = L.marker([m.lat, m.lon], { icon: icon, title: m.label, alt: m.label, riseOnHover: true });
      marker.on("add", function () {
        var pin = marker.getElement().querySelector(".count-pin");
        pin.textContent = m.count;
      });
      counted.push(marker);
    } else if (m.you) {
      marker = L.circleMarker([m.lat, m.lon], { radius: 9, weight: 3, color: "#fff", fillColor: "#0e7490", fillOpacity: 1 });
    } else if (m.small) {
      var colour = m.colour || colours[(m.layer || 0) % colours.length];
      marker = L.circleMarker([m.lat, m.lon], { radius: 6, weight: 1.5, color: "#fff", fillColor: colour, fillOpacity: 0.95 });
    } else {
      marker = L.marker([m.lat, m.lon], { title: m.label, alt: m.label });
    }
    var label = document.createElement(m.url ? "a" : "span");
    label.textContent = m.label;
    if (m.url) label.href = m.url;
    marker.bindPopup(label).addTo(map);
    if (m.id) {
      // Hovering a row of the list (data-marker) lifts its marker, and the other way round.
      var row = document.querySelector('[data-marker="' + m.id + '"]');
      if (row) {
        var on = function () { row.classList.add("active"); var el = marker.getElement(); if (el) { el.classList.add("active"); marker.setZIndexOffset(1000); } };
        var off = function () { row.classList.remove("active"); var el = marker.getElement(); if (el) { el.classList.remove("active"); marker.setZIndexOffset(0); } };
        row.addEventListener("mouseenter", on);
        row.addEventListener("mouseleave", off);
        row.addEventListener("focusin", on);
        row.addEventListener("focusout", off);
        marker.on("mouseover", on);
        marker.on("mouseout", off);
      }
    }
    bounds.push([m.lat, m.lon]);
  });
  // Labels of nearby markers would cover each other: nudge them apart, each one
  // tied by a thin line to a dot on its real place.
  function spread() {
    var items = counted.map(function (marker) {
      var el = marker.getElement();
      var pin = el && el.querySelector(".count-pin");
      if (!pin) return null;
      var at = map.latLngToLayerPoint(marker.getLatLng());
      return { el: el, x: at.x, y: at.y, dx: 0, dy: 0, w: pin.offsetWidth + 4, h: pin.offsetHeight + 4 };
    }).filter(Boolean);
    for (var round = 0; round < 80; round++) {
      var moved = false;
      for (var i = 0; i < items.length; i++) {
        for (var j = i + 1; j < items.length; j++) {
          var a = items[i], b = items[j];
          var vx = b.x + b.dx - (a.x + a.dx), vy = b.y + b.dy - (a.y + a.dy);
          var ox = (a.w + b.w) / 2 - Math.abs(vx), oy = (a.h + b.h) / 2 - Math.abs(vy);
          if (ox <= 0 || oy <= 0) continue;
          moved = true;
          // Push along the axis that needs less movement.
          if (ox < oy) { var sx = (vx >= 0 ? 1 : -1) * ox / 2; a.dx -= sx; b.dx += sx; }
          else { var sy = (vy >= 0 ? 1 : -1) * oy / 2; a.dy -= sy; b.dy += sy; }
        }
      }
      if (!moved) break;
    }
    items.forEach(function (it) {
      var far = Math.abs(it.dx) + Math.abs(it.dy) > 1;
      it.el.style.setProperty("--dx", it.dx + "px");
      it.el.style.setProperty("--dy", it.dy + "px");
      it.el.style.setProperty("--leg", Math.sqrt(it.dx * it.dx + it.dy * it.dy) + "px");
      it.el.style.setProperty("--angle", Math.atan2(it.dy, it.dx) + "rad");
      it.el.classList.toggle("moved", far);
    });
  }
  if (counted.length) map.on("zoomend viewreset", spread);

  if (bounds.length > 1) map.fitBounds(bounds, { padding: [28, 28], maxZoom: 16 });
  else if (bounds.length === 1) map.setView(bounds[0], 15);
  if (counted.length) spread();

  var pick = element.getAttribute("data-pick");
  if (pick) {
    map.on("click", function (event) {
      window.location.href = pick + "?lat=" + event.latlng.lat.toFixed(4) + "&lon=" + event.latlng.lng.toFixed(4);
    });
  }
})();
