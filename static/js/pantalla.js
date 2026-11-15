(function () {
  "use strict";

  var raiz = document.getElementById("pantalla-cliente");
  if (!raiz) return;

  var URL_PROMOS = raiz.dataset.urlPromociones;
  var URL_LOGO = raiz.dataset.logo || "/static/img/logo.svg";

  var estados = {
    reposo: document.getElementById("estado-reposo"),
    venta: document.getElementById("estado-venta"),
    pausada: document.getElementById("estado-pausada"),
    gracias: document.getElementById("estado-gracias"),
  };
  var reconectando = document.getElementById("pantalla-reconectando");
  var carrusel = document.getElementById("carrusel");
  var lista = document.getElementById("lista-carrito");
  var estadoTexto = document.getElementById("pv-estado-texto");
  var totalVenta = document.getElementById("total-venta");
  var pvNeto = document.getElementById("pv-neto");
  var pvSubtotal = document.getElementById("pv-subtotal");
  var pvDescuento = document.getElementById("pv-descuento");
  var pvIva = document.getElementById("pv-iva");
  var pvPromo = document.getElementById("pv-promo");
  var pvPromoImg = document.getElementById("pv-promo-img");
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

  var promociones = null;
  var promocionesEnCurso = null;
  var carruselActivo = false;
  var promoVentaActiva = false;
  var promoVentaIndice = 0;
  var temporizadorPromo = null;
  var temporizadorPromoVenta = null;
  var videoActual = null;

  function dinero(valor) {
    return formatoCLP.format(Number(valor) || 0);
  }

  function mostrar(nombre) {
    Object.keys(estados).forEach(function (clave) {
      if (estados[clave]) estados[clave].hidden = clave !== nombre;
    });
    if (nombre === "reposo") iniciarCarrusel();
    else detenerCarrusel();
    promoVentaActiva = nombre === "venta";
    if (promoVentaActiva) rotarPromoVenta();
    else {
      clearTimeout(temporizadorPromoVenta);
      if (pvPromo) pvPromo.hidden = true;
    }
  }

  /* ---------------- promociones (reposo + panel lateral) ---------------- */

  function cargarPromociones() {
    if (promociones) return Promise.resolve(promociones);
    if (promocionesEnCurso) return promocionesEnCurso;

    promocionesEnCurso = fetch(URL_PROMOS, {
      cache: "no-store",
      headers: { Accept: "application/json" },
    })
      .then(function (respuesta) {
        if (!respuesta.ok) throw new Error("No se pudieron cargar las promociones");
        return respuesta.json();
      })
      .then(function (datos) {
        var listaPromos = datos && Array.isArray(datos.promociones) ? datos.promociones : [];
        if (listaPromos.length) promociones = listaPromos;
        return listaPromos;
      })
      .catch(function () {
        return [];
      })
      .then(function (listaPromos) {
        promocionesEnCurso = null;
        return listaPromos;
      });

    return promocionesEnCurso;
  }

  function detenerVideo() {
    if (!videoActual) return;
    try {
      videoActual.pause();
      videoActual.removeAttribute("src");
      videoActual.load();
    } catch (e) {
      /* el video pudo haber sido retirado del DOM */
    }
    videoActual = null;
  }

  function siguientePromo() {
    if (!carruselActivo || !promociones || !promociones.length) return;
    indicePromo = (indicePromo + 1) % promociones.length;
    mostrarPromo();
  }

  function mostrarPromo() {
    if (!carruselActivo || !promociones || !promociones.length) return;

    clearTimeout(temporizadorPromo);
    temporizadorPromo = null;
    detenerVideo();

    var promo = promociones[indicePromo % promociones.length];
    var nodo;
    if (promo.tipo_archivo === "video") {
      nodo = document.createElement("video");
      nodo.src = promo.ruta_archivo;
      nodo.autoplay = true;
      nodo.muted = true;
      nodo.playsInline = true;
      nodo.setAttribute("muted", "");
      nodo.setAttribute("playsinline", "");
      nodo.addEventListener("ended", siguientePromo);
      videoActual = nodo;
    } else {
      nodo = document.createElement("img");
      nodo.src = promo.ruta_archivo;
      nodo.alt = promo.titulo || "Promoción";
      nodo.addEventListener("error", function () {
        mostrarLogo();
      });
    }

    carrusel.textContent = "";
    carrusel.appendChild(nodo);

    var segundos = Math.max(2, Number(promo.duracion_segundos) || 10);
    var espera = promo.tipo_archivo === "video" ? Math.max(segundos, 30) * 1000 : segundos * 1000;
    temporizadorPromo = setTimeout(siguientePromo, espera);
  }

  function iniciarCarrusel() {
    if (carruselActivo) return;
    carruselActivo = true;
    cargarPromociones().then(function (listaPromos) {
      if (!carruselActivo) return;
      if (!listaPromos.length) {
        mostrarLogo();
        return;
      }
      indicePromo = 0;
      mostrarPromo();
    });
  }

  function detenerCarrusel() {
    carruselActivo = false;
    clearTimeout(temporizadorPromo);
    temporizadorPromo = null;
    detenerVideo();
  }

  // Promoción giratoria en el panel derecho durante la venta (banners de texto o imagen).
  function rotarPromoVenta() {
    clearTimeout(temporizadorPromoVenta);
    cargarPromociones().then(function (listaPromos) {
      if (!promoVentaActiva) return;
      if (!listaPromos.length || !pvPromo) {
        if (pvPromo) pvPromo.hidden = true;
        return;
      }
      var promo = listaPromos[promoVentaIndice % listaPromos.length];
      promoVentaIndice += 1;

      pvPromo.textContent = "";
      if (promo.ruta_archivo && promo.tipo_archivo !== "video") {
        var img = document.createElement("img");
        img.src = promo.ruta_archivo;
        img.alt = promo.titulo || "Promoción";
        pvPromo.appendChild(img);
      } else {
        var caja = document.createElement("div");
        caja.style.padding = "1rem";
        caja.style.textAlign = "center";
        caja.style.background = "#EFF6FF";
        caja.style.borderRadius = "12px";
        caja.style.border = "1px solid #BFDBFE";
        caja.style.width = "100%";
        caja.style.boxSizing = "border-box";

        var tit = document.createElement("p");
        tit.style.margin = "0";
        tit.style.fontWeight = "700";
        tit.style.color = "#0B3B73";
        tit.style.fontSize = "1.1rem";
        tit.textContent = (promo.titulo || "");
        caja.appendChild(tit);

        if (promo.subtitulo) {
          var sub = document.createElement("p");
          sub.style.margin = "0.25rem 0 0";
          sub.style.fontWeight = "600";
          sub.style.color = "#D32F2F";
          sub.style.fontSize = "0.95rem";
          sub.textContent = promo.subtitulo;
          caja.appendChild(sub);
        }
        if (promo.vigencia) {
          var vig = document.createElement("p");
          vig.style.margin = "0.25rem 0 0";
          vig.style.color = "#64748B";
          vig.style.fontSize = "0.8rem";
          vig.textContent = promo.vigencia;
          caja.appendChild(vig);
        }
        pvPromo.appendChild(caja);
      }
      pvPromo.hidden = false;
      var segundos = Math.max(4, Number(promo.duracion_segundos) || 10);
      temporizadorPromoVenta = setTimeout(rotarPromoVenta, segundos * 1000);
    });
  }

  function mostrarLogo() {
    carrusel.textContent = "";
    var logo = document.createElement("img");
    logo.className = "pantalla-logo";
    logo.src = URL_LOGO;
    logo.alt = "Librería Punto Aparte";
    carrusel.appendChild(logo);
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
      cantidad.textContent = "×" + (item.cantidad || 0);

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
