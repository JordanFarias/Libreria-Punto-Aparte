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
})();
