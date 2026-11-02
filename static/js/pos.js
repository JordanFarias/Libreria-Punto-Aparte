<<<<<<< HEAD
(function () {
  "use strict";

  var raiz = document.getElementById("pos");
  if (!raiz) return;

  var URL_BUSCAR = raiz.dataset.urlBuscar;
  var URL_CALCULAR = raiz.dataset.urlCalcular;
  var URL_COBRAR = raiz.dataset.urlCobrar;

  var elBuscador = document.getElementById("pos-buscador");
  var elSugerencias = document.getElementById("pos-sugerencias");
  var elError = document.getElementById("pos-error");
  var elCuerpo = document.getElementById("pos-carrito");
  var elDescuentoPct = document.getElementById("pos-descuento-pct");
  var elSubtotal = document.getElementById("pos-subtotal");
  var elDescuento = document.getElementById("pos-descuento");
  var elIva = document.getElementById("pos-iva");
  var elTotal = document.getElementById("pos-total");
  var elAvisoIva = document.getElementById("pos-aviso-iva");
  var elCobrar = document.getElementById("pos-cobrar");
  var elModal = document.getElementById("pos-modal");
  var elPagos = document.getElementById("pos-pagos");
  var elModalTotal = document.getElementById("pos-modal-total");
  var elPagado = document.getElementById("pos-pagado");
  var elPendiente = document.getElementById("pos-pendiente");
  var elVuelto = document.getElementById("pos-vuelto");
  var elModalError = document.getElementById("pos-modal-error");
  var elConfirmar = document.getElementById("pos-modal-confirmar");

  var formatoCLP = new Intl.NumberFormat("es-CL", {
    style: "currency",
    currency: "CLP",
    maximumFractionDigits: 0,
  });

  // Estado
  var lineas = []; // [{producto_id, sku, nombre, cantidad, precio_unitario, subtotal, stock}]
  var totales = { subtotal: "0", descuento: "0", iva: "0", total: "0", iva_pendiente: false };
  var descuentoPct = "0";
  var seleccionado = null; // producto_id de la línea seleccionada
  var cola = Promise.resolve(); // serializa las operaciones (escáner rápido)
  var sugerencias = [];
  var sugerenciaActiva = -1;
  var pagos = []; // [{medio, monto}] del modal de cobro (monto como texto)
  var cobrando = false;

  // ---------- utilidades ----------

  function dinero(valor) {
    return valor === null || valor === undefined ? "—" : formatoCLP.format(Number(valor));
  }

  function tokenCsrf() {
    var el = raiz.querySelector("input[name=csrfmiddlewaretoken]");
    return el ? el.value : "";
  }

  function mostrarError(mensaje) {
    elError.textContent = mensaje;
    elError.hidden = false;
  }

  function limpiarError() {
    elError.hidden = true;
    elError.textContent = "";
    var exito = document.getElementById("pos-exito");
    if (exito) exito.hidden = true;
  }

  function enfocarBuscador() {
    elBuscador.focus();
  }

  function el(tag, clase, texto) {
    var nodo = document.createElement(tag);
    if (clase) nodo.className = clase;
    if (texto !== undefined) nodo.textContent = texto;
    return nodo;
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

  function calcularEnServidor(items, pct) {
    return fetch(URL_CALCULAR, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": tokenCsrf() },
      body: JSON.stringify({ items: items, descuento_pct: pct }),
    }).then(respuestaJson);
  }

  function buscarEnServidor(termino) {
    return fetch(URL_BUSCAR + "?q=" + encodeURIComponent(termino), {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    }).then(respuestaJson);
  }

  // ---------- operaciones sobre el carrito ----------

  function itemsActuales() {
    return lineas.map(function (l) {
      return { producto_id: l.producto_id, cantidad: l.cantidad };
    });
  }

  // Aplica un cambio candidato: si el servidor lo rechaza, el carrito queda igual.
  function aplicar(items, pct, despues) {
    cola = cola.then(function () {
      return calcularEnServidor(items, pct)
        .then(function (r) {
          // Conserva el orden en que el vendedor agregó los productos.
          var porId = {};
          r.lineas.forEach(function (l) { porId[l.producto_id] = l; });
          lineas = items
            .map(function (i) { return porId[i.producto_id]; })
            .filter(Boolean);
          totales = r;
          descuentoPct = String(pct);
          limpiarError();
          dibujar();
          if (despues) despues();
        })
        .catch(function (e) {
          mostrarError(e.message);
          // Restaura lo que el usuario veía (p. ej. el % o la cantidad rechazada).
          elDescuentoPct.value = descuentoPct;
          dibujar();
        })
        .then(enfocarBuscador);
    });
    return cola;
  }

  function agregarProducto(producto) {
    var items = itemsActuales();
    var existente = items.filter(function (i) { return i.producto_id === producto.id; })[0];
    if (existente) existente.cantidad += 1;
    else items.push({ producto_id: producto.id, cantidad: 1 });
    seleccionado = producto.id;
    return aplicar(items, descuentoPct);
  }

  function cambiarCantidad(id, cantidad) {
    var items = itemsActuales();
    items.forEach(function (i) { if (i.producto_id === id) i.cantidad = cantidad; });
    return aplicar(items, descuentoPct);
  }

  function quitar(id) {
    var items = itemsActuales().filter(function (i) { return i.producto_id !== id; });
    if (seleccionado === id) seleccionado = null;
    return aplicar(items, descuentoPct);
  }

  function cambiarDescuento(valor) {
    return aplicar(itemsActuales(), valor === "" ? "0" : valor);
  }

  // ---------- dibujo ----------

  function dibujar() {
    elCuerpo.textContent = "";
    if (!lineas.length) {
      var vacio = el("tr", "pos-vacio");
      var celda = el("td", null, "El carrito está vacío.");
      celda.colSpan = 5;
      vacio.appendChild(celda);
      elCuerpo.appendChild(vacio);
    }
    lineas.forEach(function (l) {
      var fila = el("tr", l.producto_id === seleccionado ? "pos-seleccionada" : "");
      fila.dataset.id = String(l.producto_id);

      var tdNombre = el("td");
      tdNombre.appendChild(el("span", "pos-nombre", l.nombre));
      tdNombre.appendChild(el("small", "pos-sku", l.sku));
      fila.appendChild(tdNombre);

      fila.appendChild(el("td", "pos-num", dinero(l.precio_unitario)));

      var tdCant = el("td", "pos-num");
      var inp = el("input", "pos-cantidad");
      inp.type = "number";
      inp.min = "1";
      inp.step = "1";
      inp.max = String(l.stock);
      inp.value = String(l.cantidad);
      inp.setAttribute("aria-label", "Cantidad de " + l.nombre);
      inp.dataset.id = String(l.producto_id);
      inp.dataset.hecho = String(l.cantidad);
      tdCant.appendChild(inp);
      fila.appendChild(tdCant);

      fila.appendChild(el("td", "pos-num", dinero(l.subtotal)));

      var tdQuitar = el("td");
      var btn = el("button", "pos-quitar", "✕");
      btn.type = "button";
      btn.dataset.id = String(l.producto_id);
      btn.setAttribute("aria-label", "Quitar " + l.nombre);
      tdQuitar.appendChild(btn);
      fila.appendChild(tdQuitar);

      elCuerpo.appendChild(fila);
    });

    elSubtotal.textContent = dinero(totales.subtotal);
    elDescuento.textContent = dinero(totales.descuento);
    elIva.textContent = dinero(totales.iva);
    elTotal.textContent = dinero(totales.total);
    elAvisoIva.hidden = !totales.iva_pendiente;
    elCobrar.disabled = !(lineas.length && totales.total !== null);
    elDescuentoPct.value = descuentoPct;

    document.dispatchEvent(
      new CustomEvent("pos:carrito-actualizado", {
        detail: {
          lineas: lineas.slice(),
          totales: Object.assign({}, totales),
          descuento_pct: descuentoPct,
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
      li.appendChild(el("span", "pos-nombre", p.nombre));
      li.appendChild(el("small", "pos-sku", p.sku + " · " + dinero(p.precio) + " · stock " + p.stock));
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
    return buscarEnServidor(termino)
      .then(function (r) {
        if (!r.resultados.length) {
          mostrarError("No se encontró ningún producto para «" + termino + "».");
          elBuscador.select();
          return;
        }
        limpiarError();
        if (r.exacto || r.resultados.length === 1) {
          elBuscador.value = "";
          ocultarSugerencias();
          return agregarProducto(r.resultados[0]);
        }
        mostrarSugerencias(r.resultados);
      })
      .catch(function (e) {
        mostrarError(e.message);
        elBuscador.select();
      });
  }

  // ---------- cobro ----------

  var MEDIOS = [
    ["efectivo", "Efectivo"],
    ["tarjeta", "Tarjeta"],
    ["transferencia", "Transferencia"],
  ];

  function entero(texto) {
    var t = String(texto).trim();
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
    if (!pagos.length || hayInvalido) {
      r.mensaje = "Ingresa montos enteros mayores que cero.";
    } else if (otros > total) {
      r.mensaje = "Tarjeta y transferencia no pueden superar el total.";
    } else if (efectivo === 0) {
      r.valido = otros === total;
      if (!r.valido) r.mensaje = "Pago insuficiente.";
    } else if (otros === total) {
      r.mensaje = "El efectivo no es necesario: el total ya está cubierto.";
    } else if (efectivo < total - otros) {
      r.mensaje = "Pago insuficiente.";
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
      sel.addEventListener("change", function () { p.medio = sel.value; recalcularPagos(); });

      var inp = el("input");
      inp.type = "text";
      inp.inputMode = "numeric";
      inp.value = p.monto;
      inp.setAttribute("aria-label", "Monto");
      inp.addEventListener("input", function () { p.monto = inp.value; recalcularPagos(); });
      inp.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter") { ev.preventDefault(); if (!elConfirmar.disabled) confirmarCobro(); }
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
    });
    if (enfocarUltimo) {
      var campos = elPagos.querySelectorAll("input");
      if (campos.length) { campos[campos.length - 1].focus(); campos[campos.length - 1].select(); }
    }
  }

  function abrirCobro() {
    if (!lineas.length || totales.total === null || elModal.open) return;
    pagos = [{ medio: "efectivo", monto: String(totales.total) }];
    elModalTotal.textContent = dinero(totales.total);
    elModalError.hidden = true;
    dibujarPagos(false);
    recalcularPagos();
    elModal.showModal();
    var campo = elPagos.querySelector("input");
    if (campo) { campo.focus(); campo.select(); }
  }

  function cerrarCobro() {
    if (elModal.open) elModal.close();
    enfocarBuscador();
  }

  function mostrarExito(mensaje) {
    var caja = document.getElementById("pos-exito");
    if (!caja) {
      caja = el("div", "pos-exito");
      caja.id = "pos-exito";
      caja.setAttribute("role", "status");
      elError.parentNode.insertBefore(caja, elError);
    }
    caja.textContent = mensaje;
    caja.hidden = false;
  }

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
          pagos: pagos.map(function (p) { return { medio: p.medio, monto: Number(p.monto) }; }),
        }),
      })
        .then(respuestaJson)
        .then(function (venta) {
          cobrando = false;
          elModal.close();
          limpiarError();
          descuentoPct = "0";
          lineas = [];
          seleccionado = null;
          return calcularEnServidor([], "0").then(function (vacio) {
            totales = vacio;
            dibujar();
            mostrarExito("Venta #" + venta.venta_id + " registrada · Total " + dinero(venta.total) +
              (Number(venta.vuelto) > 0 ? " · Vuelto " + dinero(venta.vuelto) : ""));
            document.dispatchEvent(new CustomEvent("pos:venta-finalizada", { detail: venta }));
            if (venta.boleta_url) window.open(venta.boleta_url, "_blank");
            enfocarBuscador();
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

  // ---------- eventos ----------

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

  // Si el vendedor edita el texto, la lista anterior ya no corresponde.
  elBuscador.addEventListener("input", ocultarSugerencias);
  elBuscador.addEventListener("blur", function () {
    setTimeout(ocultarSugerencias, 150);
  });

  elCuerpo.addEventListener("click", function (ev) {
    var btn = ev.target.closest(".pos-quitar");
    if (btn) {
      quitar(Number(btn.dataset.id));
      return;
    }
    var fila = ev.target.closest("tr[data-id]");
    if (fila) {
      seleccionado = Number(fila.dataset.id);
      Array.prototype.forEach.call(elCuerpo.querySelectorAll("tr"), function (tr) {
        tr.classList.toggle("pos-seleccionada", tr === fila);
      });
    }
  });

  // Cantidad: Enter confirma, Escape cancela, salir del campo confirma.
  function confirmarCantidad(inp) {
    var id = Number(inp.dataset.id);
    var actual = lineas.filter(function (l) { return l.producto_id === id; })[0];
    if (!actual) return;
    var texto = inp.value.trim();
    // Enter y la pérdida de foco disparan esto dos veces: se ignora la repetición.
    if (inp.dataset.hecho === texto) return;
    var valor = Number(texto);
    if (!/^\d+$/.test(texto) || !Number.isInteger(valor) || valor < 1) {
      mostrarError("La cantidad debe ser un número entero mayor que cero.");
      inp.value = String(actual.cantidad);
      inp.dataset.hecho = inp.value;
      return;
    }
    inp.dataset.hecho = texto;
    cambiarCantidad(id, valor);
  }

  elCuerpo.addEventListener("keydown", function (ev) {
    var inp = ev.target.closest(".pos-cantidad");
    if (!inp) return;
    if (ev.key === "Enter") {
      ev.preventDefault();
      confirmarCantidad(inp);
      enfocarBuscador();
    } else if (ev.key === "Escape") {
      ev.preventDefault();
      inp.value = inp.dataset.hecho; // descarta lo escrito
      enfocarBuscador();
    }
  });

  elCuerpo.addEventListener("focusout", function (ev) {
    if (ev.target.classList && ev.target.classList.contains("pos-cantidad")) {
      confirmarCantidad(ev.target);
    }
  });

  elDescuentoPct.addEventListener("keydown", function (ev) {
    if (ev.key === "Enter") {
      ev.preventDefault();
      cambiarDescuento(elDescuentoPct.value.trim());
    }
  });
  elDescuentoPct.addEventListener("change", function () {
    cambiarDescuento(elDescuentoPct.value.trim());
  });

  document.addEventListener("keydown", function (ev) {
    if (ev.key === "F4") {
      ev.preventDefault();
      cola = cola.then(abrirCobro);
    } else if (ev.key === "F2") {
      ev.preventDefault();
      if (!lineas.length) return;
      var id = seleccionado !== null ? seleccionado : lineas[lineas.length - 1].producto_id;
      var inp = elCuerpo.querySelector('.pos-cantidad[data-id="' + id + '"]');
      if (inp) {
        seleccionado = id;
        inp.focus();
        inp.select();
      }
    } else if (ev.key === "Delete" && document.activeElement === elBuscador &&
               elBuscador.value === "" && seleccionado !== null) {
      ev.preventDefault();
      quitar(seleccionado);
    }
  });

  elCobrar.addEventListener("click", function () { cola = cola.then(abrirCobro); });
  document.getElementById("pos-agregar-pago").addEventListener("click", function () {
    var r = evaluarPagos();
    pagos.push({ medio: "tarjeta", monto: r.pendiente > 0 ? String(r.pendiente) : "" });
    dibujarPagos(true);
    recalcularPagos();
  });
  document.getElementById("pos-modal-cancelar").addEventListener("click", cerrarCobro);
  elConfirmar.addEventListener("click", confirmarCobro);
  elModal.addEventListener("close", function () { if (!cobrando) enfocarBuscador(); });

  window.PosCarrito = {
    obtener: function () {
      return { lineas: lineas.slice(), totales: Object.assign({}, totales), descuento_pct: descuentoPct };
    },
  };

  dibujar();
  enfocarBuscador();
=======
/**
 * Maqueta visual del POS — Librería Punto Aparte.
 * Datos 100% simulados en el navegador: no usa base de datos ni APIs.
 * La lógica real de cobro corresponde al módulo de ventas (Darek).
 */
(function () {
  "use strict";

  // ---------- Catálogo simulado ----------
  var CATALOGO = [
    { id: 1, sku: "CUAD-001", codigo: "7801234567890", nombre: "Cuaderno College 100 Hojas", precio: 1890, stock: 45 },
    { id: 2, sku: "LAPI-002", codigo: "7801234567906", nombre: "Lápiz Grafito HB", precio: 450, stock: 180 },
    { id: 3, sku: "LAPZ-003", codigo: "7801234567913", nombre: "Lapicera Azul Trilux", precio: 390, stock: 240 },
    { id: 4, sku: "TIJE-004", codigo: "7801234567920", nombre: "Tijeras 15 cm Punta Redonda", precio: 2290, stock: 18 },
    { id: 5, sku: "BLOC-005", codigo: "7801234567937", nombre: "Block Rhodes 50 Hojas", precio: 1490, stock: 62 },
    { id: 6, sku: "CINT-006", codigo: "7801234567944", nombre: "Cinta Adhesiva 19mm x 20m", precio: 890, stock: 75 },
    { id: 7, sku: "ARCH-007", codigo: "7801234567951", nombre: "Archivador Oficio Azul", precio: 2790, stock: 21 },
    { id: 8, sku: "CALC-008", codigo: "7801234567968", nombre: "Calculadora Científica FX-82", precio: 18990, stock: 9 },
    { id: 9, sku: "MARC-009", codigo: "7801234567975", nombre: "Marcador Permanente Negro", precio: 690, stock: 120 },
    { id: 10, sku: "CARP-010", codigo: "7801234567982", nombre: "Carpeta 3 Argollas Naranja", precio: 2290, stock: 33 },
    { id: 11, sku: "COLO-011", codigo: "7801234567999", nombre: "Box Colores Lujan 24", precio: 3290, stock: 27 },
    { id: 12, sku: "RESM-012", codigo: "7801234568004", nombre: "Caja Resmas A4 x 10", precio: 24990, stock: 6 }
  ];

  // ---------- Utilidades ----------
  function $ (sel) { return document.querySelector(sel); }

  var buscar = $("[data-pos-buscar]");
  var contResultados = $("[data-pos-resultados]");
  var contLineas = $("[data-pos-lineas]");
  var contador = $("[data-pos-contador]");
  var totalEl = $("[data-pos-total]");
  var btnCobrar = $("[data-pos-cobrar]");
  var btnCancelar = $("[data-pos-cancelar]");
  var modalCobro = $("#pos-modal-cobro");
  var cobroTotalEl = $("[data-pos-cobro-total]");
  var cobroRecibido = $("[data-pos-recibido]");
  var cobroVuelto = $("[data-pos-vuelto]");
  var gracias = $("[data-pos-gracias]");
  var graciasTotal = $("[data-pos-gracias-total]");
  var btnGraciasListo = $("[data-pos-gracias-listo]");

  var estado = { filtro: "", items: [], seleccionada: -1 };

  function formato(v) { return "$" + v.toLocaleString("es-CL"); }
  function total(){ return estado.items.reduce(function (s, it) { return s + it.precio * it.cantidad; }, 0); }
  function unidades(){ return estado.items.reduce(function (s, it) { return s + it.cantidad; }, 0); }

  // ---------- Busqueda ----------
  function filtrar() {
    var q = estado.filtro.trim().toLowerCase();
    if (!q) { return []; }
    var coincidir = function (p) {
      return p.nombre.toLowerCase().indexOf(q) !== -1
        || p.sku.toLowerCase().indexOf(q) !== -1
        || p.codigo.indexOf(q) !== -1;
    };
    return CATALOGO.filter(coincidir).slice(0, 20);
  }

  function renderCatalogo() {
    var resultados = filtrar();
    var html = "";

    if (!estado.filtro.trim()) {
      html += '<h4 class="pos-resultado-titulo">Productos destacados</h4>';
      resultados = CATALOGO.slice(0, 9);
    }

    resultados.forEach(function (p) {
      var iniciales = p.nombre.slice(0, 2).toUpperCase();
      html += '<button type="button" class="pos-producto" data-agregar="' + p.id + '" title="Agregar (' + formatPrecio(p.precio) + ')">';
      html += '<span class="pos-producto-imagen" aria-hidden="true">' + iniciales + '</span>';
      html += '<h4>' + p.nombre + '</h4>';
      html += '<span class="pos-producto-meta"><span class="pos-precio">' + formatPrecio(p.precio) + '</span><span class="pos-stock">Stock ' + p.stock + '</span></span>';
      html += '</button>';
    });

    if (estado.filtro.trim() && resultados.length === 0) {
      html = '<p class="pos-sin-resultados">Sin resultados para "' + escapar(estado.filtro) + '". Prueba con otro término.</p>';
    }

    contResultados.innerHTML = html;
  }

  function formatPrecio(v) { return "$" + v.toLocaleString("es-CL"); }
  function escapar(text) {
    return String(text).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  // ---------- Cart ----------
  function agregar(id) {
    var producto = CATALOGO.find(function (p) { return p.id === id; });
    if (!producto) { return; }
    var linea = estado.items.find(function (it) { return it.id === id; });
    if (linea) { linea.cantidad += 1; }
    else { estado.items.push({ id: producto.id, nombre: producto.nombre, precio: producto.precio, cantidad: 1 }); }
    estado.seleccionada = estado.items.length - 1;
    renderCarrito();
  }

  function cambiarCantidad(idx, delta) {
    var it = estado.items[idx];
    if (!it) { return; }
    it.cantidad += delta;
    if (it.cantidad <= 0) { estado.items.splice(idx, 1); estado.seleccionada = -1; }
    renderCarrito();
  }

  function fijarCantidad(idx, valor) {
    var it = estado.items[idx];
    if (!it) { return; }
    var n = parseInt(valor, 10);
    if (isNaN(n) || n <= 0) { estado.items.splice(idx, 1); estado.seleccionada = -1; }
    else { it.cantidad = n; }
    renderCarrito();
  }

  function renderCarrito() {
    if (!estado.items.length) {
      contLineas.innerHTML = '<div class="pos-ticket-vacia"><strong>Carro vacío</strong>Escanea o busca un producto para empezar la venta.</div>';
    } else {
      var html = "";
      estado.items.forEach(function (it, idx) {
        var sel = idx === estado.seleccionada ? " seleccionada" : "";
        html += '<div class="pos-linea' + sel + '">';
        html += '<p class="pos-linea-nombre">' + escapar(it.nombre) + '</p>';
        html += '<span class="pos-cantidad">';
        html += '<button type="button" data-cantidad="' + idx + '" data-delta="-1" aria-label="Restar una unidad">−</button>';
        html += '<input type="number" min="1" value="' + it.cantidad + '" data-fijar="' + idx + '" aria-label="Cantidad">';
        html += '<button type="button" data-cantidad="' + idx + '" data-delta="1" aria-label="Sumar una unidad">+</button>';
        html += '</span>';
        html += '<span class="pos-linea-subtotal">' + formatPrecio(it.precio * it.cantidad) + '</span>';
        html += '<p class="pos-linea-precio">' + formatPrecio(it.precio) + ' c/u</p>';
        html += '</div>';
      });
      contLineas.innerHTML = html;
    }

    contador.textContent = unidades() + (unidades() === 1 ? " producto" : " productos");
    totalEl.textContent = formato(total());
    btnCobrar.disabled = estado.items.length === 0;
  }

  /**
   * Limpieza completa del POS: oculta las capas de cobro/gracias,
   * vacía el carro, restablece totales a $0 y devuelve el foco al buscador.
   * `omitirFoco` evita robar el foco durante la inicialización.
   */
  function reiniciarVenta(omitirFoco) {
    gracias.setAttribute("hidden", "");
    modalCobro.setAttribute("hidden", "");

    estado.items = [];
    estado.seleccionada = -1;
    estado.filtro = "";
    buscar.value = "";

    cobroRecibido.value = "";
    cobroVuelto.textContent = "";
    cobroVuelto.classList.remove("falta");

    renderCarrito();
    renderCatalogo();

    if (!omitirFoco) {
      buscar.focus();
      moverCursorAlFinal();
    }
  }

  // Cursor al final del texto sin seleccionarlo: evita ciclos de
  // seleccionar/des-seleccionar por focus + select() encadenados.
  function moverCursorAlFinal() {
    var fin = buscar.value.length;
    if (fin) { buscar.setSelectionRange(fin, fin); }
  }

  function estaOculto(el) { return el.hasAttribute("hidden"); }

  // ---------- Cobro y estados finales ----------
  function calcularVuelto() {
    var recibido = parseInt(cobroRecibido.value, 10) || 0;
    var t = total();
    if (!t) { cobroVuelto.textContent = ""; cobroVuelto.classList.remove("falta"); return; }
    var diff = recibido - t;
    if (diff >= 0) { cobroVuelto.textContent = "Vuelto: " + formato(diff); cobroVuelto.classList.remove("falta"); }
    else { cobroVuelto.textContent = "Falta: " + formato(Math.abs(diff)); cobroVuelto.classList.add("falta"); }
  }

  function cobrar() {
    if (!estado.items.length) { return; }
    cobroRecibido.value = "";
    cobroVuelto.textContent = "";
    cobroVuelto.classList.remove("falta");
    modalCobro.setAttribute("hidden", "");
    graciasTotal.textContent = formato(total());
    gracias.removeAttribute("hidden");
    buscar.value = "";
    estado.filtro = "";
    renderCatalogo();
  }

  // ---------- Eventos ----------
  buscar.addEventListener("input", function () {
    estado.filtro = this.value;
    renderCatalogo();
  });

  buscar.addEventListener("keydown", function (e) {
    if (e.key === "Enter") {
      var resultados = filtrar();
      if (resultados.length) {
        e.preventDefault();
        agregar(resultados[0].id);
        buscar.value = "";
        estado.filtro = "";
        renderCatalogo();
      }
    }
  });

  contResultados.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-agregar]");
    if (btn) { agregar(parseInt(btn.dataset.agregar, 10)); }
  });

  contLineas.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-cantidad]");
    if (btn) { cambiarCantidad(parseInt(btn.dataset.cantidad, 10), parseInt(btn.dataset.delta, 10)); return; }
    var linea = e.target.closest(".pos-linea");
    if (linea) {
      estado.seleccionada = Array.prototype.indexOf.call(contLineas.children, linea);
      contLineas.querySelectorAll(".pos-linea").forEach(function (el, i) {
        el.classList.toggle("seleccionada", i === estado.seleccionada);
      });
    }
  });

  contLineas.addEventListener("change", function (e) {
    var input = e.target.closest("[data-fijar]");
    if (input) { fijarCantidad(parseInt(input.dataset.fijar, 10), input.value); }
  });

  btnCancelar.addEventListener("click", function () { reiniciarVenta(); });
  cobroRecibido.addEventListener("input", calcularVuelto);
  modalCobro.querySelectorAll("[data-pos-medio]").forEach(function (b) { b.addEventListener("click", cobrar); });
  document.querySelectorAll("[data-pos-monto]").forEach(function (b) {
    b.addEventListener("click", function () {
      cobroRecibido.value = b.dataset.monto === "exacto" ? String(total()) : b.dataset.monto;
      calcularVuelto();
    });
  });
  btnGraciasListo.addEventListener("click", function () { reiniciarVenta(); });

  // ---------- Atajos de teclado ----------
  document.addEventListener("keydown", function (e) {
    if (e.key === "F1") {
      e.preventDefault();
      buscar.focus();
      moverCursorAlFinal();
    } else if (e.key === "F2") {
      e.preventDefault();
      if (estado.items.length) {
        var idx = estado.seleccionada >= 0 ? estado.seleccionada : 0;
        var input = contLineas.querySelector('[data-fijar="' + idx + '"]');
        if (input) { input.focus(); input.select(); }
      }
    } else if (e.key === "F12") {
      e.preventDefault();
      if (estado.items.length && estaOculto(gracias) && estaOculto(modalCobro)) {
        cobroTotalEl.textContent = formato(total());
        modalCobro.removeAttribute("hidden");
        cobroRecibido.focus();
        calcularVuelto();
      }
    } else if (e.key === "Escape") {
      e.preventDefault();
      if (!estaOculto(gracias)) {
        reiniciarVenta();
      } else if (!estaOculto(modalCobro)) {
        modalCobro.setAttribute("hidden", "");
        buscar.focus();
        moverCursorAlFinal();
      } else if (buscar.value) {
        buscar.value = "";
        estado.filtro = "";
        renderCatalogo();
      }
    }
  });

  // ---------- Estados de demostración (?estado=...) ----------
  function cargarDemo(nombre) {
    if (nombre === "resultados") {
      estado.filtro = "cuaderno";
      buscar.value = estado.filtro;
      renderCatalogo();
    } else if (nombre === "carrito" || nombre === "cobro" || nombre === "gracias") {
      agregar(1); agregar(3); agregar(3); agregar(6);
      renderCarrito();
      if (nombre === "cobro") {
        cobroTotalEl.textContent = formato(total());
        modalCobro.removeAttribute("hidden");
        cobroRecibido.value = "10000";
        calcularVuelto();
      }
      if (nombre === "gracias") {
        modalCobro.setAttribute("hidden", "");
        graciasTotal.textContent = formato(total());
        gracias.removeAttribute("hidden");
      }
    }
  }

  // Arranque: el POS siempre parte en reposo/venta vacía; el estado "gracias"
  // solo aparece al cobrar o con ?estado=gracias explícito en la URL.
  reiniciarVenta(true);
  cargarDemo(window.__POS_ESTADO_INICIAL || "");
>>>>>>> develop
})();
