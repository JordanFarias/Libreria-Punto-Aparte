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
})();
