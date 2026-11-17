const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function elemento() {
  return {
    dataset: {}, style: {}, children: [], listeners: {},
    set textContent(valor) { this.texto = valor; this.children = []; },
    get textContent() { return this.texto || ''; },
    appendChild(nodo) { this.children.push(nodo); },
    hasChildNodes() { return this.children.length > 0; },
    addEventListener(tipo, fn) { this.listeners[tipo] = fn; },
  };
}

test('el formulario muestra y exige solamente el selector correspondiente', () => {
  const tipo = { ...elemento(), value: 'GENERAL' };
  const categoria = elemento(), marca = elemento();
  const campos = { categoria: elemento(), marca: elemento() };
  const contexto = vm.createContext({
    document: {
      getElementById(id) { return { id_tipo_aplicacion: tipo, id_categoria: categoria, id_marca: marca }[id]; },
      querySelector(selector) { return campos[selector.includes('categoria') ? 'categoria' : 'marca']; },
      querySelectorAll() { return []; },
    },
  });
  vm.runInContext(readFileSync(resolve(__dirname, '../static/js/descuentos.js'), 'utf8'), contexto);
  assert.equal(campos.categoria.hidden, true);
  assert.equal(campos.marca.hidden, true);
  tipo.value = 'CATEGORIA'; tipo.listeners.change();
  assert.equal(campos.categoria.hidden, false);
  assert.equal(categoria.required, true);
  assert.equal(marca.disabled, true);
  tipo.value = 'MARCA'; tipo.listeners.change();
  assert.equal(campos.marca.hidden, false);
  assert.equal(marca.required, true);
  assert.equal(categoria.disabled, true);
  tipo.value = 'GENERAL'; tipo.listeners.change();
  assert.equal(categoria.required, false);
  assert.equal(marca.required, false);
});

test('la pantalla muestra porcentaje y monto por fila, más los totales del servidor', () => {
  const nodos = new Map();
  let socket;
  const contexto = vm.createContext({
    document: {
      getElementById(id) {
        if (!nodos.has(id)) nodos.set(id, elemento());
        return nodos.get(id);
      },
      createElement: elemento,
    },
    window: { location: { protocol: 'http:', host: 'localhost' }, addEventListener() {} },
    WebSocket: class { constructor() { socket = elemento(); return socket; } },
    fetch: async () => ({ ok: true, json: async () => ({ promociones: [] }) }),
    Intl, setTimeout() {}, clearTimeout() {},
  });
  vm.runInContext(readFileSync(resolve(__dirname, '../static/js/pantalla.js'), 'utf8'), contexto);
  socket.listeners.message({ data: JSON.stringify({
    tipo: 'carrito', subtotal: 3004, descuento: 601, neto: 2019, iva: 384, total: 2403,
    items: [{ nombre: 'Libro', cantidad: 2, precio: 1001, descuento: 601,
      descuento_porcentaje: '30.00', descuento_nombre: 'Editorial', subtotal: 1401 },
    { nombre: 'Lápiz', cantidad: 2, precio: 501, descuento: 0, subtotal: 1002 }],
  }) });
  const filas = nodos.get('lista-carrito').children;
  assert.equal(filas[0].children[3].textContent, '30%\n−$601');
  assert.equal(filas[1].children[3].textContent, '—');
  assert.equal(nodos.get('pv-subtotal').textContent, '$3.004');
  assert.equal(nodos.get('pv-descuento').textContent, '−$601');
  assert.equal(nodos.get('total-venta').textContent, '$2.403');
  assert.equal(nodos.get('estado-venta').hidden, false);
});
