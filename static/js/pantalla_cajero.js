(function () {
  "use strict";

  var socket = null;
  var ultimoMensaje = null;
  var reintento = 1000;
  var reintentoMax = 30000;
  var temporizador = null;

  function url() {
    var protocolo = window.location.protocol === "https:" ? "wss://" : "ws://";
    return protocolo + window.location.host + "/ws/pantalla/cajero/";
  }

  function enviar(mensaje) {
    ultimoMensaje = mensaje;
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify(mensaje));
    }
  }

  function programarReconexion() {
    clearTimeout(temporizador);
    temporizador = setTimeout(conectar, reintento);
    reintento = Math.min(reintento * 2, reintentoMax);
  }

  function conectar() {
    clearTimeout(temporizador);
    try {
      socket = new WebSocket(url());
    } catch (e) {
      programarReconexion();
      return;
    }

    socket.addEventListener("open", function () {
      reintento = 1000;
      if (ultimoMensaje) socket.send(JSON.stringify(ultimoMensaje));
      else socket.send(JSON.stringify({ tipo: "cancelar" }));
    });
    socket.addEventListener("error", function () {
      try {
        socket.close();
      } catch (e) {
        /* se reintenta en onclose */
      }
    });
    socket.addEventListener("close", function () {
      socket = null;
      programarReconexion();
    });
  }

  document.addEventListener("pos:carrito-actualizado", function (evento) {
    var detalle = evento.detail || {};
    var lineas = detalle.lineas || [];
    if (!lineas.length) {
      enviar({ tipo: "cancelar" });
      return;
    }
    var mensaje = {
      tipo: "carrito",
      items: lineas.map(function (linea) {
        return { producto_id: linea.producto_id, cantidad: linea.cantidad };
      }),
      descuento_pct: detalle.descuento_pct || "0",
      descuento_general_id: detalle.descuento_general_id || null,
      sin_descuento_ids: detalle.sin_descuento_ids || [],
    };
    if (detalle.descuento_monto && Number(detalle.descuento_monto) > 0) {
      mensaje.descuento_monto = detalle.descuento_monto;
    }
    enviar(mensaje);
  });

  document.addEventListener("pos:venta-pausada", function (evento) {
    var detalle = evento.detail || {};
    enviar({
      tipo: "pausada",
      n_items: detalle.n_items || 0,
      hora: detalle.hora || "",
    });
  });

  conectar();
})();
