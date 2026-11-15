(function () {
  "use strict";
  var tipo = document.getElementById("id_tipo_aplicacion");
  function actualizar() {
    ["categoria", "marca"].forEach(function (nombre) {
      var campo = document.querySelector('[data-campo="' + nombre + '"]');
      var selector = document.getElementById("id_" + nombre);
      var visible = tipo.value === nombre.toUpperCase();
      campo.hidden = !visible;
      selector.disabled = !visible;
      selector.required = visible;
    });
  }
  if (tipo) { tipo.addEventListener("change", actualizar); actualizar(); }
  document.querySelectorAll("[data-confirmar-eliminar]").forEach(function (form) {
    form.addEventListener("submit", function (ev) {
      if (!window.confirm("¿Eliminar este descuento? Las ventas anteriores se conservarán.")) ev.preventDefault();
    });
  });
})();
