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
    var lineas = (evento.detail && evento.detail.lineas) || [];
    if (!lineas.length) {
      enviar({ tipo: "cancelar" });
      return;
    }
    enviar({
      tipo: "carrito",
      items: lineas.map(function (linea) {
        return { producto_id: linea.producto_id, cantidad: linea.cantidad };
      }),
    });
  });

  conectar();
})();
