/**
 * JavaScript base del sistema Punto Aparte.
 * Funcionalidades transversales y soporte de componentes UI.
 */

// 1. Reloj de la barra superior (fecha y hora local del equipo)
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

// 2. Cierre y auto-desvanecimiento de mensajes de alerta
document.addEventListener("DOMContentLoaded", function () {
  var mensajes = document.querySelectorAll(".mensaje");
  mensajes.forEach(function (msg) {
    // Si tiene botón de cerrar manual
    var btnCerrar = msg.querySelector(".mensaje-cerrar");
    if (btnCerrar) {
      btnCerrar.addEventListener("click", function () {
        msg.style.opacity = "0";
        setTimeout(function () { msg.remove(); }, 200);
      });
    }

    // Auto-cierre progresivo a los 7 segundos
    setTimeout(function () {
      msg.style.transition = "opacity 0.3s ease, transform 0.3s ease";
      msg.style.opacity = "0";
      msg.style.transform = "translateY(-6px)";
      setTimeout(function () { msg.remove(); }, 300);
    }, 7000);
  });
});

// 3. Manejo accesible de modales
(function () {
  function abrirModal(id) {
    var modal = document.getElementById(id);
    if (!modal) { return; }
    modal.removeAttribute("hidden");
    var foco = modal.querySelector("button:not(.modal-cerrar), input, a, .btn");
    if (foco) { foco.focus(); }
  }

  function cerrarModal(modalEl) {
    if (!modalEl) { return; }
    modalEl.setAttribute("hidden", "");
  }

  document.addEventListener("click", function (e) {
    // Botón para abrir modal
    var triggerAbrir = e.target.closest("[data-abrir-modal]");
    if (triggerAbrir) {
      e.preventDefault();
      var modalId = triggerAbrir.getAttribute("data-abrir-modal");
      abrirModal(modalId);
      return;
    }

    // Botón para cerrar modal
    var triggerCerrar = e.target.closest("[data-cerrar-modal]");
    if (triggerCerrar) {
      e.preventDefault();
      var telon = triggerCerrar.closest(".modal-telon");
      cerrarModal(telon);
      return;
    }

    // Clic fuera del modal (en el telón)
    if (e.target.classList.contains("modal-telon")) {
      cerrarModal(e.target);
    }
  });

  // Cerrar con tecla Escape
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      var modalesAbiertos = document.querySelectorAll(".modal-telon:not([hidden])");
      modalesAbiertos.forEach(function (m) { cerrarModal(m); });
    }
  });
})();
