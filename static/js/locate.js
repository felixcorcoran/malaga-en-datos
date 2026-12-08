// "Usar mi ubicación": asks the browser for the position and searches around it.
(function () {
  var button = document.getElementById("locate");
  var status = document.getElementById("locate-status");
  if (!button || !("geolocation" in navigator)) return;
  button.hidden = false;
  button.addEventListener("click", function () {
    status.textContent = "Buscando tu ubicación…";
    navigator.geolocation.getCurrentPosition(
      function (position) {
        var c = position.coords;
        window.location.href = "?lat=" + c.latitude.toFixed(4) + "&lon=" + c.longitude.toFixed(4);
      },
      function () {
        status.textContent = "No se ha podido obtener tu ubicación. Elige un barrio o toca el mapa.";
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
    );
  });
})();
