// Reloj de la barra superior (fecha y hora del equipo)
(function () {
  var el = document.querySelector("[data-reloj]");
  if (!el) { return; }
  var formato = new Intl.DateTimeFormat("es-CL", {
    weekday: "short", day: "numeric", month: "short",
    hour: "2-digit", minute: "2-digit", hour12: false
  });
  function pintar() { el.textContent = formato.format(new Date()); }
  pintar();
  setInterval(pintar, 30000);
})();
