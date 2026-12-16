(function () {
  "use strict";

  var raiz = document.getElementById("pantalla-cliente");
  if (!raiz) return;

  var estados = {
    reposo: document.getElementById("estado-reposo"),
    venta: document.getElementById("estado-venta"),
    pausada: document.getElementById("estado-pausada"),
    gracias: document.getElementById("estado-gracias"),
  };
  var reconectando = document.getElementById("pantalla-reconectando");
  var lista = document.getElementById("lista-carrito");
  var estadoTexto = document.getElementById("pv-estado-texto");
  var totalVenta = document.getElementById("total-venta");
  var pvNeto = document.getElementById("pv-neto");
  var pvSubtotal = document.getElementById("pv-subtotal");
  var pvDescuento = document.getElementById("pv-descuento");
  var pvIva = document.getElementById("pv-iva");
  var totalGracias = document.getElementById("total-gracias");
  var pvPagos = document.getElementById("pv-pagos");
  var pvVuelto = document.getElementById("pv-vuelto");
  var pausadaDetalle = document.getElementById("pausada-detalle");

  var formatoCLP = new Intl.NumberFormat("es-CL", {
    style: "currency",
    currency: "CLP",
    maximumFractionDigits: 0,
  });

  var ws = null;
  var reintento = 1000;
  var reintentoMax = 30000;
  var temporizadorReconexion = null;
  var temporizadorGracias = null;
  var temporizadorReposo = null;
  var bloqueoReposoHasta = 0;

  function dinero(valor) {
    return formatoCLP.format(Number(valor) || 0);
  }

  function mostrar(nombre) {
    Object.keys(estados).forEach(function (clave) {
      if (estados[clave]) estados[clave].hidden = clave !== nombre;
    });
  }

  /* ---------------- estados ---------------- */

  function mostrarVenta(payload) {
    clearTimeout(temporizadorGracias);
    clearTimeout(temporizadorReposo);
    bloqueoReposoHasta = 0;
    if (estadoTexto) estadoTexto.textContent = "Atendiendo su compra…";

    lista.textContent = "";
    (payload.items || []).forEach(function (item) {
      var fila = document.createElement("li");
      fila.className = "pantalla-item";

      var nombre = document.createElement("span");
      nombre.className = "pantalla-item-nombre";
      nombre.textContent = item.nombre || "";

      var cantidad = document.createElement("span");
      cantidad.className = "pantalla-item-cantidad";
      var nCantidad = Number(item.cantidad) || 0;
      cantidad.textContent = nCantidad === 1 ? "1 unid." : nCantidad + " unids.";

      var precio = document.createElement("span");
      precio.className = "pantalla-item-precio";
      precio.textContent = dinero(item.precio);

      var descuento = document.createElement("span");
      descuento.className = "pantalla-item-descuento";
      var d = Number(item.descuento) || 0;
      descuento.textContent = d > 0 ? Number(item.descuento_porcentaje) + "%\n−" + dinero(d) : "—";
      descuento.title = item.descuento_nombre || "";

      var subtotal = document.createElement("span");
      subtotal.className = "pantalla-item-subtotal";
      subtotal.textContent = dinero(item.subtotal);

      fila.appendChild(nombre);
      fila.appendChild(cantidad);
      fila.appendChild(precio);
      fila.appendChild(descuento);
      fila.appendChild(subtotal);
      lista.appendChild(fila);
    });
    if (!lista.hasChildNodes()) {
      var vacio = document.createElement("li");
      vacio.className = "pantalla-item pantalla-item-vacio";
      vacio.textContent = "Esperando el primer producto…";
      lista.appendChild(vacio);
    }

    pvNeto.textContent = dinero(payload.neto);
    pvSubtotal.textContent = dinero(payload.subtotal);
    pvDescuento.textContent = "−" + dinero(payload.descuento);
    pvIva.textContent = dinero(payload.iva);
    totalVenta.textContent = dinero(payload.total);
    mostrar("venta");
  }

  function mostrarPausada(payload) {
    clearTimeout(temporizadorGracias);
    if (pausadaDetalle) {
      var partes = [];
      if (payload.n_items) partes.push(payload.n_items + (payload.n_items === 1 ? " ítem" : " ítems"));
      if (payload.hora) partes.push("desde las " + payload.hora);
      pausadaDetalle.textContent = partes.join(" · ");
    }
    mostrar("pausada");
  }

  function mostrarGracias(payload) {
    totalGracias.textContent = dinero(payload.total);

    if (pvPagos) {
      pvPagos.textContent = "";
      var pagos = payload.pagos || [];
      if (pagos.length) {
        pvPagos.hidden = false;
        pagos.forEach(function (p) {
          var dt = document.createElement("dt");
          dt.textContent = p.medio_display || p.medio || "Pago";
          var dd = document.createElement("dd");
          dd.textContent = dinero(p.monto);
          pvPagos.appendChild(dt);
          pvPagos.appendChild(dd);
          if (p.monto_entregado !== null && p.monto_entregado !== undefined) {
            var dtE = document.createElement("dt");
            dtE.className = "pv-pagos-entregado";
            dtE.textContent = "Efectivo entregado";
            var ddE = document.createElement("dd");
            ddE.className = "pv-pagos-entregado";
            ddE.textContent = dinero(p.monto_entregado);
            pvPagos.appendChild(dtE);
            pvPagos.appendChild(ddE);
          }
        });
      } else {
        pvPagos.hidden = true;
      }
    }

    if (pvVuelto) {
      var vuelto = Number(payload.vuelto) || 0;
      pvVuelto.hidden = vuelto <= 0;
      pvVuelto.textContent = vuelto > 0 ? "Su vuelto es: " + dinero(vuelto) : "";
    }

    mostrar("gracias");
    bloqueoReposoHasta = Date.now() + 10000;
    clearTimeout(temporizadorGracias);
    clearTimeout(temporizadorReposo);
    temporizadorGracias = setTimeout(function () {
      bloqueoReposoHasta = 0;
      mostrar("reposo");
    }, 10000);
  }

  function solicitarReposo() {
    clearTimeout(temporizadorReposo);
    var restante = bloqueoReposoHasta - Date.now();
    if (restante > 0) {
      temporizadorReposo = setTimeout(solicitarReposo, restante);
      return;
    }
    mostrar("reposo");
  }

  function manejarMensaje(evento) {
    var mensaje;
    try {
      mensaje = JSON.parse(evento.data);
    } catch (e) {
      return;
    }
    if (!mensaje || typeof mensaje !== "object") return;

    if (mensaje.tipo === "carrito") {
      mostrarVenta(mensaje);
    } else if (mensaje.tipo === "reposo") {
      solicitarReposo();
    } else if (mensaje.tipo === "pausada") {
      mostrarPausada(mensaje);
    } else if (mensaje.tipo === "gracias") {
      mostrarGracias(mensaje);
    }
  }

  /* ---------------- conexion ---------------- */

  function programarReconexion() {
    if (reconectando) reconectando.hidden = false;
    clearTimeout(temporizadorReconexion);
    temporizadorReconexion = setTimeout(conectar, reintento);
    reintento = Math.min(reintento * 2, reintentoMax);
  }

  function conectar() {
    clearTimeout(temporizadorReconexion);
    var protocolo = window.location.protocol === "https:" ? "wss://" : "ws://";
    try {
      ws = new WebSocket(protocolo + window.location.host + "/ws/pantalla/cliente/");
    } catch (e) {
      programarReconexion();
      return;
    }

    ws.addEventListener("open", function () {
      reintento = 1000;
      if (reconectando) reconectando.hidden = true;
    });
    ws.addEventListener("message", manejarMensaje);
    ws.addEventListener("error", function () {
      try {
        ws.close();
      } catch (e) {
        /* se reintenta en onclose */
      }
    });
    ws.addEventListener("close", function () {
      ws = null;
      programarReconexion();
    });
  }

  window.addEventListener("online", function () {
    if (!ws) conectar();
  });

  mostrar("reposo");
  conectar();
})();
