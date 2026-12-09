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
  var map = L.map(element, { scrollWheelZoom: false }).setView([36.7213, -4.4214], 13);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(map);
  var bounds = [];
  var paths = document.getElementById("paths");
  (paths ? JSON.parse(paths.textContent) || [] : []).forEach(function (p) {
    L.polyline(p.points, { color: p.colour || "#c2410c", weight: 4, opacity: 0.8 }).addTo(map);
    p.points.forEach(function (point) { bounds.push(point); });
  });
  markers.forEach(function (m) {
    var marker;
    if (m.you) {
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
    bounds.push([m.lat, m.lon]);
  });
  if (bounds.length > 1) map.fitBounds(bounds, { padding: [24, 24], maxZoom: 16 });
  else if (bounds.length === 1) map.setView(bounds[0], 15);

  var pick = element.getAttribute("data-pick");
  if (pick) {
    map.on("click", function (event) {
      window.location.href = pick + "?lat=" + event.latlng.lat.toFixed(4) + "&lon=" + event.latlng.lng.toFixed(4);
    });
  }
})();
