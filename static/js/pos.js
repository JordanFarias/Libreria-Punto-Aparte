/* Punto de venta de supermercado — Librería Punto Aparte.
 *
 * Panel izquierdo: buscador (lector ISBN/código de barras) + grilla con
 * filtro por categoría + historial del día. Panel derecho: carrito con
 * desglose Neto / IVA / Total. Modal de cobro con boleta/factura (RUT
 * módulo 11 en vivo), efectivo con vuelto y terminal externo no integrado.
 * Al confirmar se muestra el ticket térmico 80mm imprimible.
 */
(function () {
  "use strict";

  var raiz = document.getElementById("pos");
  if (!raiz) return;

  var URL_BUSCAR = raiz.dataset.urlBuscar;
  var URL_CALCULAR = raiz.dataset.urlCalcular;
  var URL_COBRAR = raiz.dataset.urlCobrar;
  var URL_HISTORIAL = raiz.dataset.urlHistorial;
  var URL_BOLETA = raiz.dataset.urlBoleta || ""; // /ventas/0/boleta/ → se reemplaza el 0
  var URL_TICKET = raiz.dataset.urlTicket || ""; // .../__CODIGO__/ → se reemplaza el código

  var elBuscador = document.getElementById("pos-buscador");
  var elSugerencias = document.getElementById("pos-sugerencias");
  var elCategorias = document.getElementById("pos-categorias");
  var elGrilla = document.getElementById("pos-grilla");
  var elError = document.getElementById("pos-error");
  var elCarrito = document.getElementById("pos-carrito");
  var elCarritoN = document.getElementById("pos-carrito-n");
  var elSubtotal = document.getElementById("pos-subtotal");
  var elDescuento = document.getElementById("pos-descuento");
  var elNeto = document.getElementById("pos-neto");
  var elIva = document.getElementById("pos-iva");
  var elTotal = document.getElementById("pos-total");
  var elAvisoIva = document.getElementById("pos-aviso-iva");
  var elCobrar = document.getElementById("pos-cobrar");
  var elCancelarVenta = document.getElementById("pos-cancelar-venta");
  var elBtnHistorial = document.getElementById("pos-btn-historial");

  // Ticket del analizador: botón, modal y chip del carrito.
  var elBtnTicket = document.getElementById("pos-btn-ticket");
  var elModalTicketAnalizador = document.getElementById("pos-modal-ticket-analizador");
  var elTicketCodigo = document.getElementById("pos-ticket-codigo");
  var elTicketEstado = document.getElementById("pos-ticket-estado");
  var elTicketIncidencias = document.getElementById("pos-ticket-incidencias");
  var elTicketCargar = document.getElementById("pos-ticket-cargar");
  var elTicketAgregar = document.getElementById("pos-ticket-agregar");
  var elTicketCancelar = document.getElementById("pos-ticket-cancelar");
  var elTicketChip = document.getElementById("pos-ticket-chip");
  var elTicketChipTexto = document.getElementById("pos-ticket-chip-texto");
  var elTicketNotificacion = document.getElementById("pos-ticket-notificacion");
  var elBtnReintentar = document.getElementById("pos-ticket-reintentar");

  // Descuento (% o monto fijo), nota de venta y ventas en espera.
  var puedeDescontar = raiz.dataset.puedeDescontar === "1";
  var elGeneral = document.getElementById("pos-descuento-general");
  var elBtnDescuento = document.getElementById("pos-btn-descuento");
  var elChipDescuento = document.getElementById("pos-chip-descuento");
  var elChipDescuentoTexto = document.getElementById("pos-chip-descuento-texto");
  var elChipDescuentoX = document.getElementById("pos-chip-descuento-x");
  var elModalDescuento = document.getElementById("pos-modal-descuento");
  var elDescPctInput = document.getElementById("pos-desc-nuevo-pct");
  var elDescMontoInput = document.getElementById("pos-desc-nuevo-monto");
  var elDescError = document.getElementById("pos-desc-error");
  var elBtnPausar = document.getElementById("pos-btn-pausar");
  var elBtnEspera = document.getElementById("pos-btn-espera");
  var elEsperaN = document.getElementById("pos-espera-n");
  var elModalEspera = document.getElementById("pos-modal-espera");
  var elEsperaLista = document.getElementById("pos-espera-lista");

  var elModalCobro = document.getElementById("pos-modal-cobro");
  var elModalHistorial = document.getElementById("pos-modal-historial");
  var elModalTicket = document.getElementById("pos-modal-ticket");

  var elDocBoleta = elModalCobro.querySelector('input[value="boleta"]');
  var elDocFactura = elModalCobro.querySelector('input[value="factura"]');
  var elFacturaCampos = document.getElementById("pos-factura-campos");
  var elFacturaRut = document.getElementById("pos-factura-rut");
  var elFacturaRazon = document.getElementById("pos-factura-razon");
  var elFacturaGiro = document.getElementById("pos-factura-giro");
  var elFacturaDireccion = document.getElementById("pos-factura-direccion");
  var elRutEstado = document.getElementById("pos-rut-estado");

  var elPagos = document.getElementById("pos-pagos");
  var elModalTotal = document.getElementById("pos-modal-total");
  var elPagado = document.getElementById("pos-pagado");
  var elPendiente = document.getElementById("pos-pendiente");
  var elVuelto = document.getElementById("pos-vuelto");
  var elModalError = document.getElementById("pos-modal-error");
  var elConfirmar = document.getElementById("pos-modal-confirmar");
  var elAgregarPago = document.getElementById("pos-agregar-pago");

  var elHistorialLista = document.getElementById("pos-historial-lista");
  var elTicket = document.getElementById("pos-ticket");
  var elBtnImprimir = document.getElementById("pos-ticket-imprimir");
  var elBtnNuevaVenta = document.getElementById("pos-ticket-nueva");
  var elToast = document.getElementById("pos-toast");

  var formatoCLP = new Intl.NumberFormat("es-CL", {
    style: "currency",
    currency: "CLP",
    maximumFractionDigits: 0,
  });

  var MEDIOS = [
    ["efectivo", "Efectivo"],
    ["tarjeta", "Tarjeta (POS externo)"],
    ["transferencia", "Transferencia"],
  ];
  var TIPOS_TARJETA = [["debito", "Débito"], ["credito", "Crédito"], ["prepago", "Prepago"]];

  // ---------- estado ----------
  var lineas = []; // [{producto_id, sku, nombre, cantidad, precio_unitario, subtotal, stock}]
  var totales = { subtotal: "0", descuento: "0", iva: "0", total: "0", iva_pendiente: false };
  var descuentoPct = "0";
  var descuentoMonto = "0"; // monto fijo $ CLP (excluyente con el %)
  var descuentoGeneralId = null;
  var sinDescuentoIds = [];
  var descuentosConfirmados = { pct: "0", monto: "0", general: null, omitidos: [] };
  var notaVenta = "";
  var seleccionado = null;
  var cola = Promise.resolve(); // serializa operaciones (escáner rápido)
  var sugerencias = [];
  var sugerenciaActiva = -1;
  var categoriaActiva = "";
  var temporizadorBusqueda = null;
  var pagos = []; // [{medio, monto, tipo_tarjeta, codigo_autorizacion}]
  var cobrando = false;
  var LLAVE_ESPERA = "pos_ventas_en_espera";
  var LLAVE_CARRITO = "pos_carrito_actual"; // persistencia del carrito actual

  // Ticket del analizador asociado al carrito actual.
  var ticketActivo = null;
  var ticketPendiente = null; // líneas consultadas pendientes de confirmar
  var ticketPendienteCodigo = null;
  var ticketIncidencias = [];

  // --- persistencia localStorage ---
  function guardarCarrito() {
    try {
      var estado = {
        items: itemsActuales(),
        nombres: lineas.map(function (l) {
          return { producto_id: l.producto_id, nombre: l.nombre, cantidad: l.cantidad };
        }),
        descuento_pct: descuentoPct,
        descuento_general_id: descuentoGeneralId,
        sin_descuento_ids: sinDescuentoIds.slice(),
        descuento_monto: descuentoMonto,
        nota: notaVenta,
        ticket: ticketActivo,
        n: lineas.reduce(function (s, l) { return s + l.cantidad; }, 0),
        hora: new Date().toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" }),
        fecha: new Date().toLocaleDateString("es-CL"),
      };
      localStorage.setItem(LLAVE_CARRITO, JSON.stringify(estado));
    } catch (e) {
      // Si falla localStorage, no bloqueamos la UI
    }
  }

  function cargarCarritoGuardado() {
    try {
      var raw = localStorage.getItem(LLAVE_CARRITO);
      if (!raw) return null;
      var estado = JSON.parse(raw);
      // Validar estructura mínima
      if (!estado || !Array.isArray(estado.items)) return null;
      return estado;
    } catch (e) {
      return null;
    }
  }

  function limpiarCarritoGuardado() {
    try {
      localStorage.removeItem(LLAVE_CARRITO);
    } catch (e) { }
  }

  function restaurarCarrito(estado) {
    if (!estado) return;
    var opciones = {
      pct: estado.descuento_pct || "0",
      monto: estado.descuento_monto || "0",
      general: estado.descuento_general_id || null,
      omitidos: estado.sin_descuento_ids || []
    };
    return calcularEnServidor(estado.items, opciones.pct, opciones.monto, opciones.general, opciones.omitidos)
      .then(function (r) {
        restaurarOpciones(opciones);
        descuentosConfirmados = opcionesDescuento();
        lineas = r.lineas;
        totales = r;
        seleccionado = null;
        notaVenta = estado.nota || "";
        ticketActivo = estado.ticket || null;
        limpiarError();
        toast("Carrito restaurado (" + estado.n + " ítems).");
      }).catch(function (e) {
        mostrarError("No se pudo restaurar el carrito. " + e.message);
      }).finally(function () { dibujar(); enfocarBuscador(); });
  }

  // ---------- utilidades ----------

  function dinero(valor) {
    return valor === null || valor === undefined ? "—" : formatoCLP.format(Number(valor));
  }

  function el(tag, clase, texto) {
    var nodo = document.createElement(tag);
    if (clase) nodo.className = clase;
    if (texto !== undefined) nodo.textContent = texto;
    return nodo;
  }

  function tokenCsrf() {
    var elInput = raiz.querySelector("input[name=csrfmiddlewaretoken]");
    return elInput ? elInput.value : "";
  }

  var toastTimer = null;
  function toast(mensaje, esError) {
    elToast.textContent = mensaje;
    elToast.classList.toggle("error", Boolean(esError));
    elToast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { elToast.hidden = true; }, 3200);
  }

  function mostrarError(mensaje) {
    elError.textContent = mensaje;
    elError.hidden = false;
  }

  function limpiarError() {
    elError.hidden = true;
    elError.textContent = "";
  }

  function enfocarBuscador() {
    elBuscador.focus();
  }

  function urlBoleta(id) {
    return URL_BOLETA.replace("/0/boleta/", "/" + id + "/boleta/");
  }

  // ---------- servidor ----------

  function respuestaJson(respuesta) {
    var tipo = respuesta.headers.get("Content-Type") || "";
    if (respuesta.redirected || tipo.indexOf("application/json") === -1) {
      var e = new Error("Tu sesión expiró o no tienes permiso. Vuelve a iniciar sesión.");
      e.fatal = true;
      throw e;
    }
    return respuesta.json().then(function (datos) {
      if (!respuesta.ok) throw new Error(datos.error || "No se pudo completar la operación");
      return datos;
    });
  }

  function calcularEnServidor(items, pct, monto, general, omitidos) {
    var cuerpo = { items: items, descuento_pct: pct,
      descuento_general_id: general || null, sin_descuento_ids: omitidos || [] };
    if (monto && Number(monto) > 0) cuerpo.descuento_monto = monto;
    return fetch(URL_CALCULAR, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": tokenCsrf() },
      body: JSON.stringify(cuerpo),
    }).then(respuestaJson);
  }

  function buscarEnServidor(termino, categoria) {
    var qs = "?q=" + encodeURIComponent(termino);
    if (categoria) qs += "&categoria_id=" + encodeURIComponent(categoria);
    return fetch(URL_BUSCAR + qs, {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    }).then(respuestaJson);
  }

  // ---------- catálogo (grilla) ----------

  function dibujarGrilla(productos, mensajeVacio) {
    elGrilla.textContent = "";
    if (!productos.length) {
      elGrilla.appendChild(el("p", "pos-grilla-vacio", mensajeVacio ||
        "Escanea un código de barras o busca un producto."));
      return;
    }
    productos.forEach(function (p) {
      var sinStock = p.stock <= 0;
      var bajo = !sinStock && p.stock <= p.stock_minimo;
      var card = el("button", "pos-card" + (sinStock ? " pos-card-sin-stock" : ""));
      card.type = "button";
      card.dataset.id = String(p.id);

      card.appendChild(el("span", "pos-card-nombre", p.nombre));
      card.appendChild(el("span", "pos-card-meta", p.sku + (p.categoria ? " · " + p.categoria : "")));
      var pie = el("span", "pos-card-pie");
      pie.appendChild(el("span", "pos-card-precio", dinero(p.precio)));
      if (sinStock) pie.appendChild(el("span", "pos-badge pos-badge-agotado", "Sin stock"));
      else if (bajo) pie.appendChild(el("span", "pos-badge pos-badge-bajo", "Stock bajo: " + p.stock));
      else pie.appendChild(el("span", "pos-badge pos-badge-ok", "Stock: " + p.stock));
      card.appendChild(pie);

      card.addEventListener("click", function () {
        if (sinStock) {
          toast("«" + p.nombre + "» no tiene stock disponible.", true);
          return;
        }
        agregarProducto(p);
      });
      elGrilla.appendChild(card);
    });
  }

  function recargarGrilla(termino) {
    return buscarEnServidor(termino || "", categoriaActiva).then(function (r) {
      dibujarGrilla(r.resultados,
        termino ? "Sin resultados para «" + termino + "»." :
          "No hay productos en esta categoría.");
      return r;
    }).catch(function (e) { mostrarError(e.message); return null; });
  }

  elCategorias.addEventListener("click", function (ev) {
    var btn = ev.target.closest(".pos-cat");
    if (!btn) return;
    categoriaActiva = btn.dataset.categoria || "";
    Array.prototype.forEach.call(elCategorias.children, function (b) {
      b.classList.toggle("activa", b === btn);
    });
    recargarGrilla(elBuscador.value.trim());
    enfocarBuscador();
  });

  // ---------- carrito ----------

  function itemsActuales() {
    return lineas.map(function (l) {
      return { producto_id: l.producto_id, cantidad: l.cantidad };
    });
  }

  function opcionesDescuento() {
    return { pct: descuentoPct, monto: descuentoMonto,
      general: descuentoGeneralId, omitidos: sinDescuentoIds.slice() };
  }

  function restaurarOpciones(opciones) {
    descuentoPct = opciones.pct;
    descuentoMonto = opciones.monto;
    descuentoGeneralId = opciones.general;
    sinDescuentoIds = opciones.omitidos.slice();
  }

  function aplicarAhora(items, despues, opciones, alFallar) {
    opciones = opciones || opcionesDescuento();
    return calcularEnServidor(items, opciones.pct, opciones.monto, opciones.general, opciones.omitidos)
      .then(function (r) {
        var porId = {};
        r.lineas.forEach(function (l) { porId[l.producto_id] = l; });
        lineas = items.map(function (i) { return porId[i.producto_id]; }).filter(Boolean);
        totales = r;
        restaurarOpciones(opciones);
        sinDescuentoIds = sinDescuentoIds.filter(function (id) {
          return lineas.some(function (l) { return l.producto_id === id; });
        });
        descuentosConfirmados = opcionesDescuento();
        limpiarError();
        dibujar();
        if (lineas.length) {
          guardarCarrito();
        } else {
          limpiarCarritoGuardado();
        }
        if (despues) despues();
      }).catch(function (e) {
        restaurarOpciones(descuentosConfirmados);
        mostrarError(e.message);
        dibujar();
        if (alFallar) alFallar(e);
      });
  }

  function aplicar(items, despues, alFallar) {
    var opciones = opcionesDescuento();
    cola = cola.then(function () { return aplicarAhora(items, despues, opciones, alFallar); });
    return cola;
  }

  function agregarProducto(producto) {
    cola = cola.then(function () {
      var items = itemsActuales();
      var existente = items.filter(function (l) { return l.producto_id === producto.id; })[0];
      if ((existente ? existente.cantidad : 0) + 1 > producto.stock) {
        toast("Stock insuficiente: quedan " + producto.stock + " de «" + producto.nombre + "».", true);
        enfocarBuscador();
        return;
      }
      if (existente) existente.cantidad += 1;
      else items.push({ producto_id: producto.id, cantidad: 1 });
      seleccionado = producto.id;
      return aplicarAhora(items, function () { toast("Agregado: " + producto.nombre); enfocarBuscador(); });
    });
    return cola;
  }

  function cambiarCantidad(id, cantidad) {
    seleccionado = id;
    var items = itemsActuales();
    items.forEach(function (i) { if (i.producto_id === id) i.cantidad = cantidad; });
    return aplicar(items);
  }

  function marcarSeleccion() {
    var nodos = elCarrito.querySelectorAll(".pos-linea");
    Array.prototype.forEach.call(nodos, function (nodo) {
      nodo.classList.toggle("pos-linea-sel", Number(nodo.dataset.id) === seleccionado);
    });
  }

  function ajustarCantidadSeleccionada(delta) {
    if (!lineas.length) return;
    var linea = lineas.filter(function (l) { return l.producto_id === seleccionado; })[0];
    if (!linea) linea = lineas[lineas.length - 1];
    seleccionado = linea.producto_id;
    marcarSeleccion();
    var nueva = linea.cantidad + delta;
    if (nueva < 1) return;
    if (nueva > linea.stock) {
      if (linea.cantidad >= linea.stock) {
        toast("Stock insuficiente: quedan " + linea.stock + ".", true);
      }
      return;
    }
    cambiarCantidad(linea.producto_id, nueva);
  }

  function quitar(id) {
    var items = itemsActuales().filter(function (i) { return i.producto_id !== id; });
    if (seleccionado === id) seleccionado = null;
    return aplicar(items);
  }

  function limpiarDescuento() {
    descuentoPct = "0";
    descuentoMonto = "0";
    descuentoGeneralId = null;
  }

  function cancelarVenta() {
    if (!lineas.length) return;
    var modalConf = document.getElementById("pos-modal-cancelar-conf");
    if (modalConf) {
      var nTotal = lineas.reduce(function (s, l) { return s + l.cantidad; }, 0);
      var pTxt = document.getElementById("pos-cancelar-conf-txt");
      if (pTxt) {
        pTxt.textContent = "¿Estás seguro de cancelar la venta actual? Se perderán los " + nTotal + " producto(s) agregados al ticket.";
      }
      modalConf.showModal();
      return;
    }
    if (!confirm("¿Cancelar la venta en curso?")) return;
    ejecutarCancelacion();
  }

  function ejecutarCancelacion() {
    seleccionado = null;
    limpiarDescuento();
    notaVenta = "";
    ticketActivo = null;
    ticketPendiente = null;
    ticketPendienteCodigo = null;
    ticketIncidencias = [];
    sinDescuentoIds = [];
    descuentosConfirmados = opcionesDescuento();
    lineas = [];
    totales = { subtotal: "0", descuento: "0", iva: "0", total: "0", iva_pendiente: false };
    limpiarCarritoGuardado();
    dibujar();
      toast("Venta cancelada: el carrito quedó vacío.");
    enfocarBuscador();
  }

  function dibujar() {
    elCarrito.textContent = "";
    var nItems = 0;
    elTicketChip.hidden = !ticketActivo;
    if (ticketActivo) elTicketChipTexto.textContent = "Ticket " + ticketActivo;
    if (!lineas.length) {
      elCarrito.appendChild(el("p", "pos-carrito-vacio",
        "Sin productos. Escanea o busca para agregar."));
    }
    lineas.forEach(function (l) {
      nItems += l.cantidad;
      var fila = el("div", "pos-linea");
      fila.dataset.id = String(l.producto_id);
      if (seleccionado === l.producto_id) fila.classList.add("pos-linea-sel");
      fila.addEventListener("click", function () {
        seleccionado = l.producto_id;
        marcarSeleccion();
      });

      fila.appendChild(el("div", "pos-linea-nombre", l.nombre));

      var controles = el("div", "pos-linea-controles");
      var btnMenos = el("button", "pos-btn-cant", "−");
      btnMenos.type = "button";
      btnMenos.setAttribute("aria-label", "Restar una unidad de " + l.nombre);
      btnMenos.addEventListener("click", function () {
        if (l.cantidad > 1) cambiarCantidad(l.producto_id, l.cantidad - 1);
        else quitar(l.producto_id);
      });
      controles.appendChild(btnMenos);

      var inp = el("input", "pos-cantidad");
      inp.type = "number";
      inp.min = "1";
      inp.step = "1";
      inp.max = String(l.stock);
      inp.value = String(l.cantidad);
      inp.dataset.id = String(l.producto_id);
      inp.dataset.hecho = String(l.cantidad);
      inp.setAttribute("aria-label", "Cantidad de " + l.nombre);
      controles.appendChild(inp);

      var btnMas = el("button", "pos-btn-cant", "+");
      btnMas.type = "button";
      btnMas.setAttribute("aria-label", "Agregar una unidad de " + l.nombre);
      btnMas.addEventListener("click", function () {
        if (l.cantidad + 1 > l.stock) {
          toast("Stock insuficiente: quedan " + l.stock + ".", true);
          return;
        }
        cambiarCantidad(l.producto_id, l.cantidad + 1);
      });
      controles.appendChild(btnMas);

      var btnQuitar = el("button", "pos-quitar", "✕");
      btnQuitar.type = "button";
      btnQuitar.setAttribute("aria-label", "Quitar " + l.nombre);
      btnQuitar.addEventListener("click", function () { quitar(l.producto_id); });
      controles.appendChild(btnQuitar);

      fila.appendChild(controles);

      fila.appendChild(el("div", "pos-linea-precio", dinero(l.precio_unitario)));

      var desc = el("div", "pos-linea-desc");
      if (Number(l.descuento) > 0) {
        desc.appendChild(el("span", null, Number(l.descuento_porcentaje) + "%"));
        desc.appendChild(el("span", null, "−" + dinero(l.descuento)));
        desc.title = l.descuento_nombre || "";
        var quitarDesc = el("button", "pos-quitar-desc", "×");
        quitarDesc.type = "button";
        quitarDesc.setAttribute("aria-label", "Quitar descuento de " + l.nombre);
        quitarDesc.addEventListener("click", function () {
          if (sinDescuentoIds.indexOf(l.producto_id) === -1) sinDescuentoIds.push(l.producto_id);
          aplicar(itemsActuales());
        });
        desc.appendChild(quitarDesc);
      } else if (l.descuento_omitido) {
        var restaurar = el("button", "pos-quitar-desc", "Aplicar");
        restaurar.type = "button";
        restaurar.setAttribute("aria-label", "Restaurar descuento de " + l.nombre);
        restaurar.addEventListener("click", function () {
          sinDescuentoIds = sinDescuentoIds.filter(function (id) { return id !== l.producto_id; });
          aplicar(itemsActuales());
        });
        desc.appendChild(restaurar);
      } else desc.textContent = "—";
      fila.appendChild(desc);
      fila.appendChild(el("div", "pos-linea-sub", dinero(l.total === undefined ? l.subtotal : l.total)));
      elCarrito.appendChild(fila);
    });

    elCarritoN.textContent = nItems + (nItems === 1 ? " ítem" : " ítems");
    elSubtotal.textContent = dinero(totales.subtotal);
    elDescuento.textContent = "-" + dinero(totales.descuento);
    // Precios con IVA incluido: Neto = Total - IVA (cuadra exacto, en CLP).
    var totalNum = Number(totales.total);
    var netoNum = totales.total === null ? 0 : totalNum - Number(totales.iva);
    elNeto.textContent = dinero(netoNum);
    elIva.textContent = dinero(totales.iva);
    elTotal.textContent = dinero(totales.total);
    elAvisoIva.hidden = !totales.iva_pendiente;
    elCobrar.disabled = !(lineas.length && totales.total !== null);
    elCancelarVenta.disabled = !lineas.length;
    elBtnPausar.disabled = !lineas.length;
    elBtnDescuento.disabled = !puedeDescontar || !lineas.length;

    // Chip del descuento activo (% o monto fijo).
    var hayPct = Number(descuentoPct) > 0;
    var hayMonto = Number(descuentoMonto) > 0;
    var hayGeneral = descuentoGeneralId !== null;
    elGeneral.value = hayGeneral ? String(descuentoGeneralId) : "";
    elGeneral.disabled = !lineas.length;
    elChipDescuento.hidden = !(hayPct || hayMonto || hayGeneral);
    if (hayGeneral) {
      var opcion = elGeneral.options[elGeneral.selectedIndex];
      elChipDescuentoTexto.textContent = opcion ? opcion.textContent : "Descuento general";
    }
    if (!hayGeneral && hayPct) elChipDescuentoTexto.textContent = descuentoPct + "%";
    else if (!hayGeneral && hayMonto) elChipDescuentoTexto.textContent = dinero(descuentoMonto);

    actualizarEspera();

    document.dispatchEvent(
      new CustomEvent("pos:carrito-actualizado", {
        detail: {
          lineas: lineas.slice(),
          totales: Object.assign({}, totales),
          descuento_pct: descuentoPct,
          descuento_general_id: descuentoGeneralId,
          sin_descuento_ids: sinDescuentoIds.slice(),
          descuento_monto: descuentoMonto,
          nota: notaVenta,
          ticket: ticketActivo,
          estado: lineas.length ? "activa" : "inactiva",
        },
      })
    );
  }

  // ---------- búsqueda ----------

  function ocultarSugerencias() {
    sugerencias = [];
    sugerenciaActiva = -1;
    elSugerencias.hidden = true;
    elSugerencias.textContent = "";
  }

  function marcarSugerencia() {
    Array.prototype.forEach.call(elSugerencias.children, function (li, i) {
      li.classList.toggle("activa", i === sugerenciaActiva);
      li.setAttribute("aria-selected", i === sugerenciaActiva ? "true" : "false");
    });
  }

  function mostrarSugerencias(productos) {
    sugerencias = productos;
    sugerenciaActiva = 0;
    elSugerencias.textContent = "";
    productos.forEach(function (p) {
      var li = el("li");
      li.setAttribute("role", "option");
      li.appendChild(el("span", "pos-card-nombre", p.nombre));
      li.appendChild(el("small", "pos-card-meta",
        p.sku + " · " + dinero(p.precio) + " · stock " + p.stock));
      li.addEventListener("mousedown", function (ev) {
        ev.preventDefault(); // evita perder el foco del buscador
        elegirSugerencia(p);
      });
      elSugerencias.appendChild(li);
    });
    elSugerencias.hidden = false;
    marcarSugerencia();
  }

  function elegirSugerencia(producto) {
    ocultarSugerencias();
    elBuscador.value = "";
    agregarProducto(producto);
  }

  function buscar(termino) {
    return buscarEnServidor(termino, categoriaActiva).then(function (r) {
      if (!r.resultados.length) {
        mostrarError("No se encontró ningún producto para «" + termino + "».");
        elBuscador.select();
        dibujarGrilla([], "Sin resultados para «" + termino + "».");
        return;
      }
      limpiarError();
      if (r.exacto || r.resultados.length === 1) {
        elBuscador.value = "";
        ocultarSugerencias();
        return agregarProducto(r.resultados[0]);
      }
      // Varias coincidencias: se muestran en la grilla y como sugerencias.
      dibujarGrilla(r.resultados);
      mostrarSugerencias(r.resultados);
    }).catch(function (e) {
      mostrarError(e.message);
      elBuscador.select();
    });
  }

  elBuscador.addEventListener("keydown", function (ev) {
    var hayLista = !elSugerencias.hidden && sugerencias.length > 0;
    if (ev.key === "ArrowDown" && hayLista) {
      ev.preventDefault();
      sugerenciaActiva = (sugerenciaActiva + 1) % sugerencias.length;
      marcarSugerencia();
    } else if (ev.key === "ArrowUp" && hayLista) {
      ev.preventDefault();
      sugerenciaActiva = (sugerenciaActiva - 1 + sugerencias.length) % sugerencias.length;
      marcarSugerencia();
    } else if (ev.key === "Escape") {
      ocultarSugerencias();
    } else if (ev.key === "Enter") {
      ev.preventDefault();
      if (hayLista && sugerenciaActiva >= 0) {
        elegirSugerencia(sugerencias[sugerenciaActiva]);
        return;
      }
      var termino = elBuscador.value.trim();
      if (termino) buscar(termino);
    }
  });

  elBuscador.addEventListener("input", function () {
    ocultarSugerencias();
    clearTimeout(temporizadorBusqueda);
    temporizadorBusqueda = setTimeout(function () {
      recargarGrilla(elBuscador.value.trim());
    }, 250);
  });
  elBuscador.addEventListener("blur", function () {
    setTimeout(ocultarSugerencias, 150);
  });

  // ---------- cantidades (carrito) ----------

  function confirmarCantidad(inp) {
    var id = Number(inp.dataset.id);
    var actual = lineas.filter(function (l) { return l.producto_id === id; })[0];
    if (!actual) return;

    var texto = inp.value.trim();
    if (texto === "") texto = "1";
    if (inp.dataset.hecho === texto) return;

    var valor = Number(texto);
    if (!/^\d+$/.test(texto) || !Number.isInteger(valor) || valor < 1) {
      toast("La cantidad debe ser un número entero mayor o igual a 1.", true);
      inp.value = String(actual.cantidad);
      inp.dataset.hecho = inp.value;
      return;
    }

    if (valor > actual.stock) {
      inp.value = String(actual.stock);
      inp.dataset.hecho = inp.value;
      toast("Solo hay " + actual.stock + " en stock; cantidad ajustada.", false);
      if (actual.cantidad !== actual.stock) cambiarCantidad(id, actual.stock);
      return;
    }

    inp.dataset.hecho = texto;
    cambiarCantidad(id, valor);
  }

  elCarrito.addEventListener("keydown", function (ev) {
    var inp = ev.target.closest(".pos-cantidad");
    if (!inp) return;
    if (ev.key === "Enter") {
      ev.preventDefault();
      confirmarCantidad(inp);
      enfocarBuscador();
      return;
    }
    if (ev.key === "Escape") {
      ev.preventDefault();
      inp.value = inp.dataset.hecho; // descarta lo escrito
      enfocarBuscador();
      return;
    }
    // Solo dígitos y teclas de edición/navegación dentro del input.
    var permitidas = [
      "Backspace", "Delete", "Tab", "ArrowLeft", "ArrowRight",
      "ArrowUp", "ArrowDown", "Home", "End",
    ];
    if (permitidas.indexOf(ev.key) !== -1 || ev.ctrlKey || ev.metaKey) return;
    if (!/^\d$/.test(ev.key)) ev.preventDefault();
  });

  elCarrito.addEventListener("paste", function (ev) {
    var inp = ev.target.closest && ev.target.closest(".pos-cantidad");
    if (!inp) return;
    ev.preventDefault();
    var pegado = (ev.clipboardData || window.clipboardData).getData("text") || "";
    var limpio = pegado.replace(/\D/g, "").replace(/^0+/, "");
    if (!limpio) return;
    inp.value = limpio;
    confirmarCantidad(inp);
  });

  elCarrito.addEventListener("focusout", function (ev) {
    if (ev.target.classList && ev.target.classList.contains("pos-cantidad")) {
      confirmarCantidad(ev.target);
    }
  });

  // ---------- descuento (% o monto fijo) ----------

  function abrirDescuento() {
    if (!puedeDescontar || !lineas.length || elModalDescuento.open) return;
    elDescPctInput.value = Number(descuentoPct) > 0 ? descuentoPct : "";
    elDescMontoInput.value = Number(descuentoMonto) > 0 ? descuentoMonto : "";
    elDescError.hidden = true;
    elModalDescuento.showModal();
    elDescPctInput.focus();
  }

  function aplicarDescuentoDialogo() {
    var pct = elDescPctInput.value.trim();
    var monto = elDescMontoInput.value.trim();
    if (pct && monto && Number(pct) > 0 && Number(monto) > 0) {
      elDescError.textContent = "Usa solo un tipo de descuento: % o monto fijo.";
      elDescError.hidden = false;
      return;
    }
    if (monto && (!/^\d+(\.\d+)?$/.test(monto) || Number(monto) <= 0)) {
      elDescError.textContent = "El monto debe ser un número mayor que cero.";
      elDescError.hidden = false;
      return;
    }
    descuentoGeneralId = null;
    descuentoPct = pct && Number(pct) > 0 ? pct : "0";
    descuentoMonto = monto && Number(monto) > 0 ? monto : "0";
    elModalDescuento.close();
    aplicar(itemsActuales(), function () {
      toast(descuentoPct !== "0" ? "Descuento " + descuentoPct + "% aplicado."
        : descuentoMonto !== "0" ? "Descuento " + dinero(descuentoMonto) + " aplicado."
        : "Descuento quitado.");
      enfocarBuscador();
    });
  }

  elGeneral.addEventListener("change", function () {
    limpiarDescuento();
    descuentoGeneralId = elGeneral.value ? Number(elGeneral.value) : null;
    aplicar(itemsActuales(), enfocarBuscador);
  });
  elBtnDescuento.addEventListener("click", abrirDescuento);
  elChipDescuentoX.addEventListener("click", function () {
    limpiarDescuento();
    aplicar(itemsActuales(), function () { toast("Descuento quitado."); });
  });
  document.getElementById("pos-desc-cancelar").addEventListener("click", function () {
    elModalDescuento.close();
    enfocarBuscador();
  });
  document.getElementById("pos-desc-quitar").addEventListener("click", function () {
    limpiarDescuento();
    elModalDescuento.close();
    aplicar(itemsActuales(), function () { toast("Descuento quitado."); enfocarBuscador(); });
  });
  document.getElementById("pos-desc-aplicar").addEventListener("click", aplicarDescuentoDialogo);
  elModalDescuento.addEventListener("keydown", function (ev) {
    if (ev.key === "Enter") { ev.preventDefault(); aplicarDescuentoDialogo(); }
  });

  // ---------- ventas en espera (localStorage) ----------

  function ventasEspera() {
    try {
      var lista = JSON.parse(localStorage.getItem(LLAVE_ESPERA) || "[]");
      return Array.isArray(lista) ? lista : [];
    } catch (e) {
      return [];
    }
  }

  function guardarEspera(lista) {
    localStorage.setItem(LLAVE_ESPERA, JSON.stringify(lista));
    actualizarEspera();
  }

  function actualizarEspera() {
    var n = ventasEspera().length;
    elBtnEspera.hidden = n === 0;
    elEsperaN.textContent = String(n);
  }

  function pausarVenta() {
    if (!lineas.length) return;
    try {
      var venta = {
        items: itemsActuales(),
        nombres: lineas.map(function (l) {
          return { producto_id: l.producto_id, nombre: l.nombre, cantidad: l.cantidad };
        }),
        descuento_pct: descuentoPct,
        descuento_general_id: descuentoGeneralId,
        sin_descuento_ids: sinDescuentoIds.slice(),
        descuento_monto: descuentoMonto,
        nota: notaVenta,
        ticket: ticketActivo,
        n: lineas.reduce(function (s, l) { return s + l.cantidad; }, 0),
        hora: new Date().toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" }),
        fecha: new Date().toLocaleDateString("es-CL"),
      };
      var lista = ventasEspera();
      lista.push(venta);
      // Guardar antes de vaciar: si falla el almacenamiento, conservar el ticket.
      guardarEspera(lista);
      seleccionado = null;
      limpiarDescuento();
      notaVenta = "";
      // El carrito vive en el cliente. No encolar aplicar() desde la propia cola:
      // esa promesa esperaría a sí misma y bloquearía todas las operaciones.
      lineas = [];
      ticketActivo = null;
      sinDescuentoIds = [];
      descuentosConfirmados = opcionesDescuento();
      totales = { subtotal: "0", descuento: "0", iva: "0", total: "0", iva_pendiente: false };
      limpiarError();
      toast("Venta pausada (" + venta.n + " ítems) · " + venta.hora);
    } catch (e) {
      mostrarError("No se pudo pausar la venta. " + e.message);
    } finally {
      // dibujar actualiza botones, contador y emite el carrito vacío: reposo.
      dibujar();
      enfocarBuscador();
    }
  }

  function recuperarVenta(indice) {
    cola = cola.then(function () {
      var lista = ventasEspera();
      var venta = lista[indice];
      if (!venta) return;
      var opciones = {
        pct: venta.descuento_pct || "0", monto: venta.descuento_monto || "0",
        general: venta.descuento_general_id || null, omitidos: venta.sin_descuento_ids || []
      };
      return calcularEnServidor(venta.items, opciones.pct, opciones.monto, opciones.general, opciones.omitidos)
        .then(function (r) {
          // No retirar la venta en espera hasta validar y guardar el intercambio.
          if (lineas.length) {
            lista.push({
              items: itemsActuales(),
              nombres: lineas.map(function (l) { return {producto_id: l.producto_id, nombre: l.nombre, cantidad: l.cantidad}; }),
              descuento_pct: descuentoPct, descuento_monto: descuentoMonto,
              descuento_general_id: descuentoGeneralId, sin_descuento_ids: sinDescuentoIds.slice(),
              nota: notaVenta, ticket: ticketActivo,
              n: lineas.reduce(function (s, l) { return s + l.cantidad; }, 0),
              hora: new Date().toLocaleTimeString("es-CL", {hour: "2-digit", minute: "2-digit"}),
              fecha: new Date().toLocaleDateString("es-CL")
            });
          }
          lista.splice(indice, 1);
          guardarEspera(lista);
          restaurarOpciones(opciones);
          descuentosConfirmados = opcionesDescuento();
          lineas = r.lineas;
          totales = r;
          seleccionado = null;
          notaVenta = venta.nota || "";
          ticketActivo = venta.ticket || null;
          limpiarError();
          toast("Venta recuperada (" + venta.n + " ítems).");
        }).catch(function (e) {
          mostrarError("No se pudo recuperar la venta. " + e.message);
        }).finally(function () { dibujar(); enfocarBuscador(); });
    });
  }

  function abrirEspera() {
    var lista = ventasEspera();
    if (!lista.length) { toast("No hay ventas en espera."); return; }
    elEsperaLista.textContent = "";
    lista.forEach(function (v, i) {
      var fila = el("div", "pos-espera-item");
      fila.appendChild(el("span", "pos-espera-n-i", "#" + (i + 1)));
      fila.appendChild(el("span", "pos-espera-info",
        v.n + " ítems · " + v.hora + " · " + v.fecha));
      var nombres = (v.nombres || []).slice(0, 2).map(function (n) { return n.nombre; });
      if (v.nombres && v.nombres.length > 2) nombres.push("…");
      fila.appendChild(el("span", "pos-espera-nombres", nombres.join(", ")));
      var botones = el("span", "pos-espera-acciones");
      var bRecuperar = el("button", "pos-btn-cobrar pos-btn-recuperar", "Recuperar");
      bRecuperar.type = "button";
      bRecuperar.addEventListener("click", function () {
        elModalEspera.close();
        recuperarVenta(i);
      });
      botones.appendChild(bRecuperar);
      var bDescartar = el("button", "pos-btn-peligro", "Descartar");
      bDescartar.type = "button";
      bDescartar.addEventListener("click", function () {
        lista.splice(i, 1);
        guardarEspera(lista);
        abrirEspera(); // redibuja la lista
      });
      botones.appendChild(bDescartar);
      fila.appendChild(botones);
      elEsperaLista.appendChild(fila);
    });
    elModalEspera.showModal();
  }

  elBtnPausar.addEventListener("click", function () {
    cola = cola.then(pausarVenta).catch(function (e) { mostrarError(e.message); });
  });
  elBtnEspera.addEventListener("click", abrirEspera);
  document.getElementById("pos-espera-cerrar").addEventListener("click", function () {
    elModalEspera.close();
    enfocarBuscador();
  });

  // ---------- ticket del analizador ----------

  function urlTicket(codigo) {
    return URL_TICKET.replace("__CODIGO__", encodeURIComponent(codigo));
  }

  function textoIncidencias(incidencias) {
    return incidencias.map(function (i) {
      var referencia = i.sku || i.codigo_barras || "ítem";
      return referencia + " · " + i.detalle;
    });
  }

  function estadoTicket(texto, esError) {
    elTicketEstado.textContent = texto || "";
    elTicketEstado.classList.toggle("pos-error", Boolean(esError));
    elTicketEstado.classList.toggle("pos-modal-sub", !esError);
  }

  function pintarIncidencias(incidencias) {
    elTicketIncidencias.textContent = "";
    if (!incidencias.length) {
      elTicketIncidencias.hidden = true;
      return;
    }
    elTicketIncidencias.appendChild(
      el("strong", null, incidencias.length + " incidencia(s) del ticket:")
    );
    var lista = el("ul");
    incidencias.slice(0, 8).forEach(function (i) {
      var referencia = i.sku || i.codigo_barras || "ítem";
      lista.appendChild(el("li", null, referencia + " · " + i.detalle));
    });
    if (incidencias.length > 8) {
      lista.appendChild(el("li", null, "… y " + (incidencias.length - 8) + " más."));
    }
    elTicketIncidencias.appendChild(lista);
    elTicketIncidencias.hidden = false;
  }

  function abrirTicketAnalizador() {
    if (elModalTicketAnalizador.open) return;
    ticketPendiente = null;
    ticketPendienteCodigo = null;
    ticketIncidencias = [];
    elTicketCodigo.value = "";
    estadoTicket("", false);
    elTicketIncidencias.hidden = true;
    elTicketIncidencias.textContent = "";
    elTicketAgregar.hidden = true;
    elTicketAgregar.disabled = false;
    elTicketCargar.textContent = "Cargar";
    elTicketCargar.disabled = false;
    elModalTicketAnalizador.showModal();
    elTicketCodigo.focus();
  }

  function cerrarTicketAnalizador() {
    if (elModalTicketAnalizador.open) elModalTicketAnalizador.close();
    ticketPendiente = null;
    ticketPendienteCodigo = null;
    enfocarBuscador();
  }

  function combinarItems(base, extra) {
    var porId = {};
    var orden = [];
    base.forEach(function (i) {
      if (!porId[i.producto_id]) {
        porId[i.producto_id] = { producto_id: i.producto_id, cantidad: 0 };
        orden.push(i.producto_id);
      }
      porId[i.producto_id].cantidad += i.cantidad;
    });
    extra.forEach(function (i) {
      if (!porId[i.producto_id]) {
        porId[i.producto_id] = { producto_id: i.producto_id, cantidad: 0 };
        orden.push(i.producto_id);
      }
      porId[i.producto_id].cantidad += i.cantidad;
    });
    return orden.map(function (id) { return porId[id]; });
  }

  function aplicarTicket(modo) {
    if (!ticketPendiente || !ticketPendiente.length) return;
    var items = modo === "agregar"
      ? combinarItems(itemsActuales(), ticketPendiente)
      : ticketPendiente.slice();
    var codigo = ticketPendienteCodigo;
    var incidencias = ticketIncidencias.slice();

    if (modo === "reemplazar") {
      // Un ticket nuevo no arrastra el descuento manual del carrito anterior.
      descuentoPct = "0";
      descuentoMonto = "0";
    }

    elTicketCargar.disabled = true;
    elTicketAgregar.disabled = true;
    estadoTicket("Cargando productos al carrito…", false);
    aplicar(items, function () {
      ticketActivo = codigo;
      guardarCarrito();
      dibujar();
      ticketPendiente = null;
      ticketPendienteCodigo = null;
      cerrarTicketAnalizador();
      if (incidencias.length) {
        toast("Ticket " + codigo + " cargado con " + incidencias.length + " incidencia(s).", true);
        mostrarError("Ticket " + codigo + " · " + textoIncidencias(incidencias).join(" · "));
      } else {
        limpiarError();
        toast("Ticket " + codigo + " cargado (" + items.length + " productos).");
      }
      enfocarBuscador();
    }, function (e) {
      estadoTicket((e && e.message) || "No se pudo cargar el ticket.", true);
      elTicketCargar.disabled = false;
      elTicketAgregar.disabled = false;
    });
  }

  function prepararTicket(datos) {
    var items = (datos.items || []).map(function (i) {
      return { producto_id: i.producto_id, cantidad: i.cantidad };
    });
    var incidencias = datos.incidencias || [];
    pintarIncidencias(incidencias);

    if (!items.length) {
      ticketPendiente = null;
      ticketPendienteCodigo = null;
      estadoTicket(
        "No hay productos disponibles para este ticket. Revisa las incidencias.",
        true
      );
      return;
    }

    ticketPendiente = items;
    ticketPendienteCodigo = datos.numero_ticket;
    ticketIncidencias = incidencias;

    var resumen = "Ticket " + datos.numero_ticket + ": " + items.length +
      " producto(s) disponibles.";
    if (incidencias.length) {
      resumen += " Se cargarán solo los disponibles (" + incidencias.length +
        " incidencia(s)).";
    }
    estadoTicket(resumen, false);

    if (!lineas.length) {
      // Carrito vacío: se carga directo, como al escanear un producto.
      aplicarTicket("reemplazar");
      return;
    }

    // Ya hay productos: el cajero elige reemplazar (principal) o agregar.
    elTicketCargar.textContent = "Reemplazar carrito";
    elTicketAgregar.hidden = false;
  }

  function consultarTicket() {
    var codigo = elTicketCodigo.value.trim().toUpperCase();
    if (!codigo) {
      estadoTicket("Escribe el código del ticket.", true);
      elTicketCodigo.focus();
      return;
    }
    elTicketCodigo.value = codigo;
    elTicketCargar.disabled = true;
    elTicketAgregar.disabled = true;
    estadoTicket("Consultando ticket y stock del POS…", false);
    fetch(urlTicket(codigo), {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    })
      .then(respuestaJson)
      .then(function (datos) { prepararTicket(datos); })
      .catch(function (e) { estadoTicket(e.message, true); })
      .finally(function () {
        elTicketCargar.disabled = false;
        elTicketAgregar.disabled = false;
      });
  }

  elBtnTicket.addEventListener("click", function () {
    cola = cola.then(abrirTicketAnalizador);
  });
  elTicketCancelar.addEventListener("click", cerrarTicketAnalizador);
  elTicketCargar.addEventListener("click", function () {
    if (ticketPendiente) aplicarTicket("reemplazar");
    else consultarTicket();
  });
  elTicketAgregar.addEventListener("click", function () {
    aplicarTicket("agregar");
  });
  elTicketCodigo.addEventListener("input", function () {
    var inicio = elTicketCodigo.selectionStart;
    var fin = elTicketCodigo.selectionEnd;
    var mayusculas = elTicketCodigo.value.toUpperCase();
    if (mayusculas !== elTicketCodigo.value) {
      elTicketCodigo.value = mayusculas;
      elTicketCodigo.setSelectionRange(inicio, fin);
    }
  });
  elTicketCodigo.addEventListener("keydown", function (ev) {
    if (ev.key === "Enter") {
      ev.preventDefault();
      if (ticketPendiente) aplicarTicket("reemplazar");
      else consultarTicket();
    }
  });
  elModalTicketAnalizador.addEventListener("close", function () {
    ticketPendiente = null;
    ticketPendienteCodigo = null;
    enfocarBuscador();
  });

  // ---------- documento (boleta / factura) ----------

  // RUT módulo 11 en vivo (igual que el servidor).
  function dvRut(cuerpo) {
    var suma = 0, factor = 2;
    for (var i = cuerpo.length - 1; i >= 0; i--) {
      suma += Number(cuerpo[i]) * factor;
      factor = factor === 7 ? 2 : factor + 1;
    }
    var resto = 11 - (suma % 11);
    return resto === 11 ? "0" : resto === 10 ? "K" : String(resto);
  }

  function validarRutFront(valor) {
    var limpio = (valor || "").toUpperCase().replace(/\./g, "").replace(/\s/g, "");
    var partes = limpio.split("-");
    var cuerpo = partes.length > 1 ? partes[0] : limpio.slice(0, -1);
    var dv = partes.length > 1 ? partes[1] : limpio.slice(-1);
    cuerpo = cuerpo.replace(/^0+/, "");
    if (!/^\d{7,8}$/.test(cuerpo)) return false;
    return dvRut(cuerpo) === dv.toUpperCase();
  }

  function marcarRut() {
    var valor = elFacturaRut.value.trim();
    elRutEstado.hidden = !valor;
    if (!valor) return;
    var ok = validarRutFront(valor);
    elRutEstado.textContent = ok ? "✓" : "✗ DV inválido";
    elRutEstado.classList.toggle("pos-rut-ok", ok);
    elRutEstado.classList.toggle("pos-rut-malo", !ok);
  }

  function tipoDocumentoActual() {
    return elDocFactura.checked ? "factura" : "boleta";
  }

  function documentoActual() {
    return {
      tipo_documento: tipoDocumentoActual(),
      rut_receptor: elFacturaRut.value.trim(),
      razon_social: elFacturaRazon.value.trim(),
      giro: elFacturaGiro.value.trim(),
      direccion_receptor: elFacturaDireccion.value.trim(),
    };
  }

  function facturaCompleta() {
    if (tipoDocumentoActual() === "boleta") return true;
    return validarRutFront(elFacturaRut.value) &&
      elFacturaRazon.value.trim() !== "" &&
      elFacturaGiro.value.trim() !== "" &&
      elFacturaDireccion.value.trim() !== "";
  }

  elModalCobro.addEventListener("change", function (ev) {
    if (ev.target.name === "pos-tipo-doc") {
      var esFactura = tipoDocumentoActual() === "factura";
      elFacturaCampos.style.display = esFactura ? "grid" : "none";
      elFacturaCampos.hidden = !esFactura;
      if (esFactura) {
        elFacturaRut.focus();
      }
      recalcularPagos();
    } else if (ev.target.name === "pos-medio-principal") {
      var medioSeleccionado = ev.target.value;
      if (pagos.length === 1) {
        pagos[0].medio = medioSeleccionado;
        if (medioSeleccionado === "tarjeta") pagos[0].tipo_tarjeta = "debito";
        else pagos[0].tipo_tarjeta = "";
        dibujarPagos(false);
        recalcularPagos();
      }
    }
  });

  elFacturaRut.addEventListener("input", marcarRut);

  // ---------- cobro ----------

  function entero(texto) {
    var t = String(texto).trim().replace(/[.\s]/g, "");
    return /^\d+$/.test(t) && Number(t) > 0 ? Number(t) : null;
  }

  // Misma regla que el servidor (resolver_pagos), solo para orientar al cajero:
  // el servidor vuelve a validar todo.
  function evaluarPagos() {
    var total = Number(totales.total);
    var efectivo = 0, otros = 0, suma = 0, hayInvalido = false;
    pagos.forEach(function (p) {
      var m = entero(p.monto);
      if (m === null) { hayInvalido = true; return; }
      suma += m;
      if (p.medio === "efectivo") efectivo += m; else otros += m;
    });
    var r = { total: total, suma: suma, pendiente: Math.max(0, total - suma),
              vuelto: 0, valido: false, mensaje: "" };
    if (total === 0) {
      r.valido = facturaCompleta();
      r.mensaje = r.valido ? "" : "Completa los datos de la factura.";
    } else if (!pagos.length || hayInvalido) {
      r.mensaje = "Ingresa montos enteros mayores que cero.";
    } else if (otros > total) {
      r.mensaje = "Tarjeta y transferencia no pueden superar el total.";
    } else if (efectivo === 0) {
      r.valido = otros === total && facturaCompleta();
      if (otros !== total) r.mensaje = "Pago insuficiente.";
      else if (!facturaCompleta()) r.mensaje = "Completa los datos de la factura (RUT válido, razón social, giro y dirección).";
    } else if (otros === total) {
      r.mensaje = "El efectivo no es necesario: el total ya está cubierto.";
    } else if (efectivo < total - otros) {
      r.mensaje = "Pago insuficiente.";
    } else if (!facturaCompleta()) {
      r.mensaje = "Completa los datos de la factura (RUT válido, razón social, giro y dirección).";
    } else {
      r.valido = true;
      r.vuelto = efectivo - (total - otros);
    }
    if (r.valido) r.pendiente = 0;
    return r;
  }

  function recalcularPagos() {
    var r = evaluarPagos();
    elPagado.textContent = dinero(r.suma);
    elPendiente.textContent = dinero(r.pendiente);
    elVuelto.textContent = dinero(r.vuelto);
    elConfirmar.disabled = !r.valido || cobrando;
    if (!cobrando) {
      if (r.mensaje && r.suma > 0) { elModalError.textContent = r.mensaje; elModalError.hidden = false; }
      else { elModalError.hidden = true; elModalError.textContent = ""; }
    }
    return r;
  }

  // Panel por medio de pago: efectivo (rápidos + vuelto) / terminal externo.
  function panelPago(pago) {
    var total = Number(totales.total);
    if (pago.medio === "efectivo") {
      var panel = el("div", "pos-efectivo-panel");
      [["exacto", "Monto exacto"], ["5000", "$5.000"], ["10000", "$10.000"], ["20000", "$20.000"]]
        .forEach(function (q) {
          var b = el("button", "pos-quick", q[1]);
          b.type = "button";
          b.addEventListener("click", function () {
            pago.monto = q[0] === "exacto" ? String(total) : q[0];
            dibujarPagos(false);
            recalcularPagos();
          });
          panel.appendChild(b);
        });
      var vuelto = el("div", "pos-quick-vuelto");
      vuelto.appendChild(el("span", null, "Vuelto"));
      vuelto.appendChild(el("strong", null, dinero(Math.max(0, Number(pago.monto) - total))));
      panel.appendChild(vuelto);
      return panel;
    }
    if (pago.medio === "tarjeta" || pago.medio === "transferencia") {
      var caja = el("div", "pos-efectivo-panel");
      if (pago.medio === "tarjeta") {
        var aviso = el("p", "pos-terminal-aviso");
        aviso.appendChild(document.createTextNode(
          "Digite en el terminal externo (Transbank / SumUp / Klap): "));
        aviso.appendChild(el("strong", null, dinero(total)));
        caja.appendChild(aviso);

        var campos = el("div", "pos-pago-tarjeta");
        var lTipo = el("label", null, "Tipo de tarjeta");
        var sel = el("select");
        TIPOS_TARJETA.forEach(function (t) {
          var op = el("option", null, t[1]);
          op.value = t[0];
          if (t[0] === pago.tipo_tarjeta) op.selected = true;
          sel.appendChild(op);
        });
        sel.addEventListener("change", function () { pago.tipo_tarjeta = sel.value; recalcularPagos(); });
        lTipo.appendChild(sel);
        campos.appendChild(lTipo);

        var lCod = el("label", null, "N° de operación / Código de autorización");
        var inpCod = el("input");
        inpCod.type = "text";
        inpCod.value = pago.codigo_autorizacion || "";
        inpCod.placeholder = "Voucher";
        inpCod.addEventListener("input", function () { pago.codigo_autorizacion = inpCod.value; });
        lCod.appendChild(inpCod);
        campos.appendChild(lCod);
        caja.appendChild(campos);
      } else {
        var avisoT = el("p", "pos-terminal-aviso");
        avisoT.textContent = "Confirma la transferencia recibida por " + dinero(total) + ".";
        caja.appendChild(avisoT);
      }
      return caja;
    }
    return null;
  }

  function dibujarPagos(enfocarUltimo) {
    elPagos.textContent = "";
    pagos.forEach(function (p, i) {
      var fila = el("div", "pos-pago");
      var sel = el("select");
      sel.setAttribute("aria-label", "Medio de pago");
      MEDIOS.forEach(function (m) {
        var op = el("option", null, m[1]);
        op.value = m[0];
        if (m[0] === p.medio) op.selected = true;
        sel.appendChild(op);
      });
      sel.addEventListener("change", function () {
        p.medio = sel.value;
        if (p.medio !== "tarjeta") p.tipo_tarjeta = "";
        dibujarPagos(false);
        recalcularPagos();
      });

      var inp = el("input");
      inp.type = "text";
      inp.inputMode = "numeric";
      inp.value = p.monto;
      inp.setAttribute("aria-label", "Monto");
      inp.addEventListener("input", function () {
        p.monto = inp.value;
        var r = recalcularPagos();
        // Actualiza solo el texto del vuelto sin redibujar todo.
        if (p.medio === "efectivo" && inp.closest(".pos-pago").nextElementSibling &&
            inp.closest(".pos-pago").nextElementSibling.querySelector(".pos-quick-vuelto strong")) {
          inp.closest(".pos-pago").nextElementSibling.querySelector(".pos-quick-vuelto strong")
            .textContent = dinero(Math.max(0, Number(inp.value) - r.total));
        }
      });
      fila.appendChild(sel);
      fila.appendChild(inp);
      if (pagos.length > 1) {
        var q = el("button", "pos-quitar", "✕");
        q.type = "button";
        q.setAttribute("aria-label", "Quitar este pago");
        q.addEventListener("click", function () { pagos.splice(i, 1); dibujarPagos(); recalcularPagos(); });
        fila.appendChild(q);
      }
      elPagos.appendChild(fila);

      var panel = panelPago(p);
      if (panel) elPagos.appendChild(panel);
    });
    if (enfocarUltimo) {
      var campos = elPagos.querySelectorAll("input");
      if (campos.length) { campos[campos.length - 1].focus(); campos[campos.length - 1].select(); }
    }
  }

  function abrirCobro() {
    if (!lineas.length || totales.total === null || elModalCobro.open) return;
    pagos = [{ medio: "efectivo", monto: String(totales.total), tipo_tarjeta: "", codigo_autorizacion: "" }];
    elModalTotal.textContent = dinero(totales.total);
    elModalError.hidden = true;
    elDocBoleta.checked = true;
    elFacturaCampos.style.display = "none";
    elFacturaCampos.hidden = true;
    elFacturaRut.value = "";
    elFacturaRazon.value = "";
    elFacturaGiro.value = "";
    elFacturaDireccion.value = "";
    elRutEstado.hidden = true;

    var radioEfectivo = document.querySelector('input[name="pos-medio-principal"][value="efectivo"]');
    if (radioEfectivo) radioEfectivo.checked = true;

    dibujarPagos(false);
    recalcularPagos();
    elModalCobro.showModal();
    var campo = elPagos.querySelector("input");
    if (campo) { campo.focus(); campo.select(); }
  }

  function cerrarCobro() {
    if (elModalCobro.open) elModalCobro.close();
    enfocarBuscador();
  }

  // ---------- ticket térmico 80mm ----------

  function linea(fila, izq, der, clase) {
    var d = el("div", "t-fila " + (clase || ""));
    d.appendChild(el("span", null, izq));
    d.appendChild(el("span", "t-num", der));
    fila.appendChild(d);
  }

  function renderTicket(doc) {
    var t = el("div");
    t.appendChild(el("div", "t-centro t-titulo", "LIBRERÍA PUNTO APARTE"));

    t.appendChild(el("div", "t-sep"));
    t.appendChild(el("div", "t-centro t-doc", doc.tipo_documento_display.toUpperCase()));
    t.appendChild(el("div", "t-centro t-gris", "N° " + String(doc.folio).padStart(6, "0")));

    if (doc.tipo_documento === "factura") {
      t.appendChild(el("div", "t-sep"));
      t.appendChild(el("div", null, "RUT: " + doc.receptor.rut));
      t.appendChild(el("div", null, "Señor(es): " + doc.receptor.razon_social));
      t.appendChild(el("div", null, "Giro: " + doc.receptor.giro));
      t.appendChild(el("div", null, "Dirección: " + doc.receptor.direccion));
    }

    t.appendChild(el("div", "t-sep"));
    t.appendChild(el("div", "t-gris", "Fecha: " + doc.fecha + "  Hora: " + doc.hora));
    t.appendChild(el("div", "t-gris", "Vendedor: " + doc.vendedor));

    t.appendChild(el("div", "t-sep"));
    doc.items.forEach(function (i) {
      var item = el("div", "t-item");
      item.appendChild(el("span", "t-item-nombre", i.cantidad + "x " + i.nombre));
      item.appendChild(el("span", "t-num", "$" + Number(i.subtotal).toLocaleString("es-CL")));
      t.appendChild(item);
      if (Number(i.descuento) > 0) {
        linea(t, "Descuento " + Number(i.descuento_porcentaje) + "%", "−" + dinero(i.descuento), "t-gris");
      }
    });

    t.appendChild(el("div", "t-sep"));
    if (Number(doc.descuento) > 0) {
      linea(t, "SUBTOTAL", "$" + Number(doc.subtotal).toLocaleString("es-CL"));
      linea(t, "DESCUENTO", "-$" + Number(doc.descuento).toLocaleString("es-CL"));
    }
    linea(t, "NETO", "$" + Number(doc.neto).toLocaleString("es-CL"));
    linea(t, "IVA 19%", "$" + Number(doc.iva).toLocaleString("es-CL"));
    var total = el("div", "t-fila t-total");
    total.appendChild(el("span", null, "TOTAL"));
    total.appendChild(el("span", "t-num", "$" + Number(doc.total).toLocaleString("es-CL")));
    t.appendChild(total);

    doc.pagos.forEach(function (p) {
      var etiqueta = p.medio_display;
      if (p.tipo_tarjeta) etiqueta += " (" + p.tipo_tarjeta + ")";
      linea(t, etiqueta, "$" + Number(p.monto).toLocaleString("es-CL"), "t-gris");
      if (p.codigo_autorizacion) {
        t.appendChild(el("div", "t-gris", "  Autorización N°: " + p.codigo_autorizacion));
      }
      if (p.medio === "efectivo" && p.monto_entregado) {
        linea(t, "  Entregado", "$" + Number(p.monto_entregado).toLocaleString("es-CL"), "t-gris");
      }
    });
    if (Number(doc.vuelto) > 0) {
      linea(t, "VUELTO", "$" + Number(doc.vuelto).toLocaleString("es-CL"), "t-gris");
    }

    t.appendChild(el("div", "t-sep"));
    t.appendChild(el("div", "t-centro t-gris",
      doc.tipo_documento === "boleta"
        ? "Boleta electrónica · SII Chile"
        : "Factura electrónica · SII Chile"));
    if (doc.nota) {
      t.appendChild(el("div", "t-gris", "Nota: " + doc.nota));
    }
    t.appendChild(el("div", "t-centro t-gris", "¡Gracias por su compra!"));
    return t;
  }

  function abrirTicket(doc) {
    elTicket.textContent = "";
    elTicket.appendChild(renderTicket(doc));
    elTicketNotificacion.textContent = "";
    elTicketNotificacion.hidden = true;
    elTicketNotificacion.classList.remove("pos-ticket-incidencias");
    elBtnReintentar.hidden = true;
    elBtnReintentar.disabled = false;
    elBtnReintentar.dataset.url = "";
    if (doc.codigo_ticket) {
      elTicketNotificacion.hidden = false;
      if (doc.ticket_notificacion === "pendiente") {
        elTicketNotificacion.classList.add("pos-ticket-incidencias");
        elTicketNotificacion.textContent =
          "Venta registrada. El aviso al analizador quedó pendiente; puedes reintentarlo.";
        elBtnReintentar.hidden = false;
        elBtnReintentar.dataset.url = doc.ticket_reintento_url || "";
      } else {
        elTicketNotificacion.textContent =
          "Ticket " + doc.codigo_ticket + " notificado al cotizador.";
      }
    }
    elModalTicket.showModal();
  }

  function nuevaVenta() {
    if (elModalTicket.open) elModalTicket.close();
    elTicketNotificacion.hidden = true;
    elTicketNotificacion.textContent = "";
    elBtnReintentar.hidden = true;
    elBtnReintentar.dataset.url = "";
    enfocarBuscador();
  }

  function reintentarAvisoTicket() {
    var url = elBtnReintentar.dataset.url;
    if (!url) return;
    elBtnReintentar.disabled = true;
    elTicketNotificacion.hidden = false;
    elTicketNotificacion.classList.add("pos-ticket-incidencias");
    elTicketNotificacion.textContent = "Reintentando aviso al analizador…";
    fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRFToken": tokenCsrf(), Accept: "application/json" },
    })
      .then(function (respuesta) {
        return respuesta.json().then(function (datos) {
          return { ok: respuesta.ok, datos: datos };
        });
      })
      .then(function (resultado) {
        if (resultado.datos.estado === "confirmada") {
          elBtnReintentar.hidden = true;
          elTicketNotificacion.classList.remove("pos-ticket-incidencias");
          elTicketNotificacion.textContent =
            "Ticket notificado al analizador correctamente.";
          toast("Aviso al analizador confirmado.");
        } else {
          elTicketNotificacion.textContent = resultado.datos.error ||
            "El aviso sigue pendiente. Intenta nuevamente.";
          toast("El aviso al analizador sigue pendiente.", true);
        }
      })
      .catch(function (e) {
        elTicketNotificacion.textContent = e.message;
        toast("No se pudo reintentar el aviso.", true);
      })
      .finally(function () { elBtnReintentar.disabled = false; });
  }

  elBtnImprimir.addEventListener("click", function () { window.print(); });
  elBtnNuevaVenta.addEventListener("click", nuevaVenta);
  elBtnReintentar.addEventListener("click", reintentarAvisoTicket);

  // ---------- historial del día ----------

  function abrirHistorial() {
    elHistorialLista.textContent = "";
    elHistorialLista.appendChild(el("p", "pos-hist-vacio", "Cargando…"));
    elModalHistorial.showModal();
    fetch(URL_HISTORIAL, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(respuestaJson)
      .then(function (datos) {
        elHistorialLista.textContent = "";
        if (!datos.ventas.length) {
          elHistorialLista.appendChild(el("p", "pos-hist-vacio",
            "Aún no hay ventas registradas hoy."));
          return;
        }
        datos.ventas.forEach(function (v) {
          var item = el("button",
            "pos-hist-item" + (v.estado === "anulada" ? " anulada" : ""));
          item.type = "button";
          item.appendChild(el("span", "pos-hist-folio", "#" + v.folio));
          item.appendChild(el("span", "pos-hist-hora", v.hora));
          item.appendChild(el("span", "pos-hist-doc",
            v.tipo_documento_display + " · " + v.vendedor));
          var estado = el("span", "pos-hist-estado " + v.estado,
            v.estado === "anulada" ? "ANULADA" : "OK");
          item.appendChild(estado);
          item.appendChild(el("span", "pos-hist-total", dinero(v.total)));
          item.addEventListener("click", function () {
            if (v.estado === "anulada") {
              toast("La venta #" + v.folio + " está anulada; no se puede reimprimir.", true);
              return;
            }
            fetch(urlBoleta(v.folio), {
              credentials: "same-origin",
              headers: { Accept: "application/json" },
            }).then(respuestaJson).then(function (doc) {
              elModalHistorial.close();
              abrirTicket(doc);
            }).catch(function (e) { toast(e.message, true); });
          });
          elHistorialLista.appendChild(item);
        });
      })
      .catch(function (e) {
        elHistorialLista.textContent = "";
        elHistorialLista.appendChild(el("p", "pos-hist-vacio", e.message));
      });
  }

  elBtnHistorial.addEventListener("click", abrirHistorial);
  document.getElementById("pos-hist-cerrar").addEventListener("click", function () {
    elModalHistorial.close();
    enfocarBuscador();
  });

  // ---------- confirmar cobro ----------

  function confirmarCobro() {
    var r = evaluarPagos();
    if (!r.valido || cobrando) return;
    cobrando = true; // evita doble envío
    elConfirmar.disabled = true;
    elModalError.hidden = true;

    cola = cola.then(function () {
      return fetch(URL_COBRAR, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": tokenCsrf() },
        body: JSON.stringify({
          items: itemsActuales(),
          descuento_pct: descuentoPct,
          descuento_general_id: descuentoGeneralId,
          sin_descuento_ids: sinDescuentoIds.slice(),
          descuento_monto: Number(descuentoMonto) > 0 ? descuentoMonto : null,
          nota: notaVenta,
          ticket_codigo: ticketActivo,
          documento: documentoActual(),
          pagos: (Number(totales.total) === 0 ? [] : pagos).map(function (p) {
            var pago = { medio: p.medio, monto: Number(p.monto) };
            if (p.medio === "tarjeta") {
              pago.tipo_tarjeta = p.tipo_tarjeta || "";
              pago.codigo_autorizacion = p.codigo_autorizacion || "";
            }
            return pago;
          }),
        }),
      })
        .then(respuestaJson)
        .then(function (doc) {
          cobrando = false;
          elModalCobro.close();
          limpiarError();
          limpiarDescuento();
          sinDescuentoIds = [];
          descuentosConfirmados = opcionesDescuento();
          notaVenta = "";
          ticketActivo = null;
          ticketPendiente = null;
          ticketPendienteCodigo = null;
          ticketIncidencias = [];
          lineas = [];
          seleccionado = null;
          limpiarCarritoGuardado();
          return calcularEnServidor([], "0", null).then(function (vacio) {
            totales = vacio;
            dibujar();
            abrirTicket(doc);
            document.dispatchEvent(new CustomEvent("pos:venta-finalizada", { detail: doc }));
            if (doc.ticket_notificacion === "pendiente") {
              toast("Venta #" + doc.folio + " emitida · aviso al analizador pendiente", true);
            } else {
              toast("Venta #" + doc.folio + " emitida · " + dinero(doc.total));
            }
            // El modal del ticket ya devuelve el foco con "Nueva venta".
          });
        })
        .catch(function (e) {
          cobrando = false;
          recalcularPagos();
          elModalError.textContent = e.message;
          elModalError.hidden = false;
          if (e.fatal) elConfirmar.disabled = true;
        });
    });
  }

  // ---------- eventos globales ----------

  elCobrar.addEventListener("click", function () { cola = cola.then(abrirCobro); });
  elCancelarVenta.addEventListener("click", function () { cola = cola.then(cancelarVenta); });

  var btnCancNo = document.getElementById("pos-canc-no");
  var btnCancSi = document.getElementById("pos-canc-si");
  var modalCanc = document.getElementById("pos-modal-cancelar-conf");
  if (btnCancNo && modalCanc) {
    btnCancNo.addEventListener("click", function () {
      modalCanc.close();
      enfocarBuscador();
    });
  }
  if (btnCancSi && modalCanc) {
    btnCancSi.addEventListener("click", function () {
      modalCanc.close();
      cola = cola.then(ejecutarCancelacion);
    });
  }
  elAgregarPago.addEventListener("click", function () {
    var r = evaluarPagos();
    pagos.push({ medio: "tarjeta", monto: r.pendiente > 0 ? String(r.pendiente) : "",
                 tipo_tarjeta: "debito", codigo_autorizacion: "" });
    dibujarPagos(true);
    recalcularPagos();
  });
  document.getElementById("pos-modal-cancelar").addEventListener("click", cerrarCobro);
  elConfirmar.addEventListener("click", confirmarCobro);
  elModalCobro.addEventListener("close", function () { if (!cobrando) enfocarBuscador(); });

  // Enter en cualquier parte del modal confirma el cobro si el monto ya está cubierto
  // (se excluyen botones y selects para no interferir con su comportamiento nativo).
  elModalCobro.addEventListener("keydown", function (ev) {
    if (ev.key !== "Enter" || ev.defaultPrevented || cobrando) return;
    var destino = ev.target;
    if (destino && destino.tagName === "SELECT") return;
    if (destino && destino.tagName === "BUTTON" && destino !== elConfirmar) return;
    if (elConfirmar.disabled) return;
    var r = evaluarPagos();
    if (!r.valido || r.pendiente !== 0) return;
    ev.preventDefault();
    confirmarCobro();
  });

  document.addEventListener("keydown", function (ev) {
    var destino = ev.target;
    var escribiendo = destino && (
      destino.tagName === "INPUT" ||
      destino.tagName === "TEXTAREA" ||
      destino.tagName === "SELECT" ||
      destino.isContentEditable
    );
    var dialogoAbierto = document.querySelector("dialog[open]");
    if (!escribiendo && !dialogoAbierto &&
        (ev.key === "+" || ev.key === "=" || ev.key === "-")) {
      ev.preventDefault();
      ajustarCantidadSeleccionada(ev.key === "-" ? -1 : 1);
      return;
    }

    var ctrlK = (ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "k";
    if (ev.key === "F2" || ctrlK) {
      ev.preventDefault();
      enfocarBuscador();
      elBuscador.select();
    } else if (ev.key === "F3") {
      ev.preventDefault();
      cola = cola.then(abrirTicketAnalizador);
    } else if (ev.key === "F4") {
      ev.preventDefault();
      cola = cola.then(abrirCobro);
    } else if (ev.key === "Escape") {
      // El <dialog> ya maneja Esc; aquí devolvemos el foco al buscador.
      setTimeout(enfocarBuscador, 0);
    }
  });

  window.PosCarrito = {
    obtener: function () {
      return {
        lineas: lineas.slice(),
        totales: Object.assign({}, totales),
        descuento_pct: descuentoPct,
        descuento_general_id: descuentoGeneralId,
        sin_descuento_ids: sinDescuentoIds.slice(),
        descuento_monto: descuentoMonto,
        nota: notaVenta,
        ticket: ticketActivo,
        estado: lineas.length ? "activa" : "inactiva",
      };
    },
  };


  // Restaurar carrito guardado
  var estadoGuardado = cargarCarritoGuardado();
  if (estadoGuardado) {
    cola = cola.then(function () { return restaurarCarrito(estadoGuardado); });
  }
  dibujar();
  recargarGrilla("");
  enfocarBuscador();
})();
