// Ejecutar con: node --test tests/pos_pausar.test.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function iniciar(fallaStorage = false, cotizacion = null) {
  const solicitudes = [];
  const nodos = new Map();
  const eventos = [];
  const almacen = new Map();
  function nodo() {
    return {
      dataset: {}, value: '', children: [], hidden: false, open: false, style: {},
      options: [{textContent: 'Sin descuento general'}, {textContent: 'General · 10%'}], selectedIndex: 1,
      set textContent(valor) { this.texto = valor; this.children = []; },
      get textContent() { return this.texto || ''; },
      classList: { toggle() {}, add() {}, remove() {} },
      listeners: {},
      addEventListener(tipo, fn) { this.listeners[tipo] = fn; },
      appendChild(hijo) { this.children.push(hijo); },
      setAttribute() {}, focus() {},
      querySelector() { return nodo(); }, querySelectorAll() { return []; },
      showModal() { this.open = true; }, close() { this.open = false; },
    };
  }
  const document = {
    getElementById(id) {
      if (!nodos.has(id)) nodos.set(id, nodo());
      return nodos.get(id);
    },
    createElement: nodo, querySelectorAll() { return []; },
    addEventListener() {}, dispatchEvent(e) { eventos.push(e); },
  };
  const contexto = vm.createContext({
    document, window: {}, Intl, console,
    CustomEvent: class { constructor(type, datos) { this.type = type; this.detail = datos.detail; } },
    setTimeout() {}, clearTimeout() {},
    localStorage: {
      getItem(k) { return almacen.get(k) || null; },
      setItem(k, v) { if (fallaStorage) throw Error('Almacenamiento lleno'); almacen.set(k, v); },
    },
    fetch: async (url, opciones) => ({
      ok: true, headers: { get() { return 'application/json'; } },
      async json() {
        if (!opciones.body) return { resultados: [] };
        const cuerpo = JSON.parse(opciones.body);
        solicitudes.push(cuerpo);
        if (cotizacion) return cotizacion(cuerpo);
        const { items } = cuerpo;
        return {
          lineas: items.map(i => ({ ...i, nombre: 'Libro', stock: 10, precio_unitario: '1000', subtotal: '1000' })),
          subtotal: '1000', descuento: '0', iva: '160', total: '1000',
        };
      },
    }),
  });
  // Acceso al estado solo en esta copia de prueba, sin exponer APIs de producción.
  const fuente = readFileSync(resolve(__dirname, '../static/js/pos.js'), 'utf8')
    .replace('  window.PosCarrito = {', `
      window.prueba = {
        cargar: function () {
          lineas = [{producto_id: 1, cantidad: 2, nombre: "Libro", stock: 10}];
          notaVenta = "Conservar nota";
          descuentoPct = "10";
          dibujar();
        },
        esperar: function () { return cola; },
        recuperar: recuperarVenta,
        recalcular: function () { return aplicar(itemsActuales()); },
        agregarLibro: function () { return agregarProducto({id: 1, nombre: "Libro", stock: 10}); },
        agregar: function () { return agregarProducto({id: 2, nombre: "Otro libro", stock: 10}); }
      };
      window.PosCarrito = {`);
  vm.runInContext(fuente, contexto);
  return { contexto, nodos, eventos, almacen, solicitudes };
}

test('pausar guarda el ticket, vacía a $0, activa reposo y permite seguir vendiendo', { timeout: 2000 }, async () => {
  const { contexto: c, nodos, eventos, almacen } = iniciar();
  c.window.prueba.cargar();
  nodos.get('pos-btn-pausar').listeners.click();
  await c.window.prueba.esperar();
  const guardadas = JSON.parse(almacen.get('pos_ventas_en_espera'));
  assert.equal(guardadas.length, 1);
  assert.equal(guardadas[0].items[0].cantidad, 2);
  assert.equal(guardadas[0].nota, 'Conservar nota');
  assert.equal(guardadas[0].descuento_pct, '10');
  assert.equal(c.window.PosCarrito.obtener().totales.total, '0');
  assert.equal(c.window.PosCarrito.obtener().lineas.length, 0);
  assert.equal(nodos.get('pos-espera-n').textContent, '1');
  assert.equal(nodos.get('pos-btn-espera').hidden, false);
  assert.equal(eventos.at(-1).type, 'pos:carrito-actualizado');
  assert.equal(eventos.at(-1).detail.estado, 'inactiva');
  assert.ok([...nodos.values()].every(n => !n.open));
  await c.window.prueba.agregar();
  assert.equal(nodos.get('pos-cobrar').disabled, false);
  assert.equal(nodos.get('pos-btn-pausar').disabled, false);
  nodos.get('pos-btn-pausar').listeners.click();
  await c.window.prueba.esperar();
  assert.equal(JSON.parse(almacen.get('pos_ventas_en_espera')).length, 2);
});

test('fallo al guardar conserva el ticket y permite continuar', { timeout: 2000 }, async () => {
  const { contexto: c, nodos } = iniciar(true);
  c.window.prueba.cargar();
  nodos.get('pos-btn-pausar').listeners.click();
  await c.window.prueba.esperar();
  assert.equal(c.window.PosCarrito.obtener().lineas[0].cantidad, 2);
  assert.equal(c.window.PosCarrito.obtener().nota, 'Conservar nota');
  assert.match(nodos.get('pos-error').textContent, /No se pudo pausar/);
  assert.equal(nodos.get('pos-btn-pausar').disabled, false);
  await c.window.prueba.agregar();
  assert.equal(nodos.get('pos-cobrar').disabled, false);
});

test('el ticket pausado se puede recuperar sin bloquear la cola', { timeout: 2000 }, async () => {
  const { contexto: c, nodos } = iniciar();
  c.window.prueba.cargar();
  nodos.get('pos-btn-pausar').listeners.click();
  await c.window.prueba.esperar();
  c.window.prueba.recuperar(0);
  await c.window.prueba.esperar();
  assert.equal(c.window.PosCarrito.obtener().lineas[0].cantidad, 2);
  assert.equal(c.window.PosCarrito.obtener().nota, 'Conservar nota');
  assert.equal(nodos.get('pos-espera-n').textContent, '0');
  assert.equal(nodos.get('pos-cobrar').disabled, false);
});


// Importes de respuesta controlados: estos casos verifican la interacción del
// cajero y los datos enviados, el cálculo real se prueba con PostgreSQL.
function cotizacionDescuentos(cuerpo) {
  const lineas = cuerpo.items.map(i => {
    const omitido = cuerpo.sin_descuento_ids.includes(i.producto_id);
    const monto = omitido ? 0 : (cuerpo.descuento_general_id ? 740 : 600);
    return { ...i, nombre: 'Libro', stock: 10, precio_unitario: '1000',
      subtotal: '2000', total: String(2000 - monto), descuento: String(monto),
      descuento_porcentaje: cuerpo.descuento_general_id ? '37.00' : '30.00',
      descuento_nombre: 'Oferta', descuento_omitido: omitido };
  });
  return { lineas, subtotal: '2000', descuento: lineas[0]?.descuento || '0',
    iva: '200', total: lineas[0]?.total || '0' };
}

test('seleccionar general, quitar por fila y restaurar envía los datos correctos', { timeout: 2000 }, async () => {
  const { contexto: c, nodos, solicitudes, eventos, almacen } = iniciar(false, cotizacionDescuentos);
  c.window.prueba.cargar();
  const selector = nodos.get('pos-descuento-general');
  selector.value = '7';
  selector.listeners.change();
  await c.window.prueba.esperar();
  assert.equal(solicitudes.at(-1).descuento_general_id, 7);
  assert.equal(solicitudes.at(-1).descuento_pct, '0');
  assert.equal(nodos.get('pos-chip-descuento').hidden, false);
  assert.equal(nodos.get('pos-chip-descuento-texto').textContent, 'General · 10%');
  function botonFila() {
    const fila = nodos.get('pos-carrito').children[0];
    return fila.children.find(n => n.className === 'pos-linea-desc').children.at(-1);
  }
  botonFila().listeners.click();
  await c.window.prueba.esperar();
  assert.deepEqual(solicitudes.at(-1).sin_descuento_ids, [1]);
  assert.equal(c.window.PosCarrito.obtener().lineas[0].descuento, '0');
  assert.equal(eventos.at(-1).detail.descuento_general_id, 7);
  botonFila().listeners.click();
  await c.window.prueba.esperar();
  assert.deepEqual(solicitudes.at(-1).sin_descuento_ids, []);
  assert.equal(c.window.PosCarrito.obtener().lineas[0].descuento, '740');
  nodos.get('pos-btn-pausar').listeners.click();
  await c.window.prueba.esperar();
  assert.equal(JSON.parse(almacen.get('pos_ventas_en_espera'))[0].descuento_general_id, 7);
  c.window.prueba.recuperar(0);
  await c.window.prueba.esperar();
  assert.equal(c.window.PosCarrito.obtener().descuento_general_id, 7);
  nodos.get('pos-chip-descuento-x').listeners.click();
  await c.window.prueba.esperar();
  assert.equal(solicitudes.at(-1).descuento_general_id, null);
  assert.equal(c.window.PosCarrito.obtener().lineas[0].descuento, '600');
});

test('una regla rechazada no queda seleccionada ni bloquea la caja', { timeout: 2000 }, async () => {
  const { contexto: c, nodos } = iniciar(false, cuerpo => {
    if (cuerpo.descuento_general_id) throw Error('Regla inactiva');
    return cotizacionDescuentos(cuerpo);
  });
  c.window.prueba.cargar();
  await c.window.prueba.recalcular();
  const selector = nodos.get('pos-descuento-general');
  selector.value = '7';
  selector.listeners.change();
  await c.window.prueba.esperar();
  assert.equal(c.window.PosCarrito.obtener().descuento_general_id, null);
  assert.equal(selector.value, '');
  assert.match(nodos.get('pos-error').textContent, /Regla inactiva/);
  assert.equal(nodos.get('pos-cobrar').disabled, false);
});

test('escanear repetidamente aumenta cantidades sin perder operaciones', { timeout: 2000 }, async () => {
  const { contexto: c } = iniciar();
  c.window.prueba.agregarLibro();
  c.window.prueba.agregarLibro();
  c.window.prueba.agregarLibro();
  await c.window.prueba.esperar();
  assert.equal(c.window.PosCarrito.obtener().lineas.length, 1);
  assert.equal(c.window.PosCarrito.obtener().lineas[0].cantidad, 3);
});
