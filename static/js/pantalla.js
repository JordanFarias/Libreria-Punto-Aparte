(function () {
  "use strict";

  var raiz = document.getElementById("pantalla-cliente");
  if (!raiz) return;

  var URL_PROMOS = raiz.dataset.urlPromociones;
  var URL_LOGO = raiz.dataset.logo || "/static/img/logo.svg";

  var estados = {
    reposo: document.getElementById("estado-reposo"),
    venta: document.getElementById("estado-venta"),
    gracias: document.getElementById("estado-gracias"),
  };
  var reconectando = document.getElementById("pantalla-reconectando");
  var carrusel = document.getElementById("carrusel");
  var lista = document.getElementById("lista-carrito");
  var totalVenta = document.getElementById("total-venta");
  var totalGracias = document.getElementById("total-gracias");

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
  var indicePromo = 0;
  var temporizadorPromo = null;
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
  }

  /* ---------------- carrusel ---------------- */

  function mostrarLogo() {
    carrusel.textContent = "";
    var logo = document.createElement("img");
    logo.className = "pantalla-logo";
    logo.src = URL_LOGO;
    logo.alt = "Librería Punto Aparte";
    carrusel.appendChild(logo);
  }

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

  /* ---------------- estados ---------------- */

  function mostrarVenta(payload) {
    clearTimeout(temporizadorGracias);
    clearTimeout(temporizadorReposo);
    bloqueoReposoHasta = 0;

    lista.textContent = "";
    (payload.items || []).forEach(function (item) {
      var fila = document.createElement("li");
      fila.className = "pantalla-item";

      var nombre = document.createElement("span");
      nombre.className = "pantalla-item-nombre";
      nombre.textContent = item.nombre || "";

      var cantidad = document.createElement("span");
      cantidad.className = "pantalla-item-cantidad";
      cantidad.textContent = "x" + (item.cantidad || 0);

      var subtotal = document.createElement("span");
      subtotal.className = "pantalla-item-subtotal";
      subtotal.textContent = dinero(item.subtotal);

      fila.appendChild(nombre);
      fila.appendChild(cantidad);
      fila.appendChild(subtotal);
      lista.appendChild(fila);
    });

    totalVenta.textContent = dinero(payload.total);
    mostrar("venta");
  }

  function mostrarGracias(total) {
    totalGracias.textContent = dinero(total);
    mostrar("gracias");
    bloqueoReposoHasta = Date.now() + 8000;
    clearTimeout(temporizadorGracias);
    clearTimeout(temporizadorReposo);
    temporizadorGracias = setTimeout(function () {
      bloqueoReposoHasta = 0;
      mostrar("reposo");
    }, 8000);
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
    } else if (mensaje.tipo === "gracias") {
      mostrarGracias(mensaje.total);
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
