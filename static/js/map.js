// Draws the markers a page gives in <script id="markers" type="application/json">.
(function () {
  var element = document.getElementById("map");
  var data = document.getElementById("markers");
  if (!element || !data || !window.L) return;
  var markers = JSON.parse(data.textContent);
  var map = L.map(element, { scrollWheelZoom: false }).setView([36.7213, -4.4214], 13);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(map);
  var bounds = [];
  markers.forEach(function (m) {
    var marker = m.small
      ? L.circleMarker([m.lat, m.lon], { radius: 5, weight: 1, color: "#fff", fillColor: "#c2410c", fillOpacity: 0.9 })
      : L.marker([m.lat, m.lon], { title: m.label, alt: m.label });
    var label = document.createElement(m.url ? "a" : "span");
    label.textContent = m.label;
    if (m.url) label.href = m.url;
    marker.bindPopup(label).addTo(map);
    bounds.push([m.lat, m.lon]);
  });
  if (bounds.length > 1) map.fitBounds(bounds, { padding: [24, 24], maxZoom: 15 });
  else if (bounds.length === 1) map.setView(bounds[0], 15);
})();
