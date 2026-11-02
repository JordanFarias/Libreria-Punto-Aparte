# Guía de Diseño y Componentes UI

**Sistema de Punto de Venta — Librería Punto Aparte (Talca, Chile)**  
*Guía de referencia visual y técnica para Julio, Darek y Jordan.*

---

## 1. Identidad Visual y Tokens de Diseño

La interfaz sigue un estilo SaaS moderno, limpio y de alto contraste, diseñado para funcionar fluidamente en una pantalla táctil All-in-One de 1366×768 o monitores de 1920×1080 sin conexión a internet ni librerías externas (sin Bootstrap, sin Tailwind, sin CDN).

### 1.1 Paleta de Colores
| Variable CSS | Hex / Valor | Uso |
|---|---|---|
| `--azul` | `#0B3A75` | Color dominante de marca: sidebars, topbars, botones primarios, fondos de login/error. |
| `--azul-oscuro`| `#082B58` | Hover y estados activos de botones primarios. |
| `--azul-suave` | `#E7EEF8` | Fondos de badges informativos, tarjetas KPI secundarias y filas seleccionadas. |
| `--rojo` | `#D32F2F` | Color de acento de marca (el "punto" rojo), botones de peligro, alertas críticas. |
| `--rojo-suave` | `#FDECEC` | Fondos de badges de alerta, advertencias y stock bajo. |
| `--fondo` | `#F0F4F9` | Color de fondo general de trabajo. |
| `--superficie` | `#FFFFFF` | Fondo de tarjetas, tablas, modales y formularios. |
| `--texto` | `#1E293B` | Color principal para títulos y textos (alto contraste). |
| `--texto-suave`| `#64748B` | Subtítulos, etiquetas secundarias, metadatos y placeholders. |
| `--borde` | `#E2E8F0` | Líneas divisorias, bordes sutiles de inputs y tablas. |
| `--campo` | `#F0F4F9` | Fondo por defecto de inputs y campos de formulario. |
| `--ok` | `#15803D` | Verde para transacciones exitosas y stock en orden. |
| `--ok-suave` | `#E3F4EA` | Fondo de badges de estado normal y mensajes de éxito. |
| `--aviso` | `#92400E` | Ámbar para advertencias y pagos pendientes. |
| `--aviso-suave`| `#FEF3C7` | Fondo para advertencias y avisos de inactividad. |

### 1.2 Tipografía
- **Fuente:** **Poppins** (400 Regular, 500 Medium, 600 SemiBold, 700 Bold) servida 100% localmente desde `static/fonts/*.woff2`.
- **Escala de fuentes:**
  - Títulos principales (h1 / login): `clamp(1.5rem, 2.5vw, 2rem)`
  - Encabezados de módulo (h2): `1.5rem` (`24px`), peso 700.
  - Subtítulos de sección (h3): `1.15rem` (`18px`), peso 600.
  - Texto base / inputs: `0.9rem` - `0.95rem` (`15px`), peso 400.
  - Metadatos / Badges: `0.75rem` - `0.85rem` (`12px` - `13px`), peso 600.

### 1.3 Radios y Sombras
- `--radio`: `12px` (botones, inputs, cajas).
- `--radio-grande`: `16px` a `20px` (tarjetas, modales, dashboards).
- `--sombra`: `0 4px 16px rgba(0, 0, 0, 0.06)`.
- Foco accesible visible: `outline: 3px solid rgba(11, 58, 117, 0.35); outline-offset: 2px;`

---

## 2. Estructura de Plantillas (`templates/base.html`)

Todas las pantallas deben extender `base.html` y mantener intactos los siguientes bloques:

```html
{% extends "base.html" %}
{% load static %}

{% block titulo %}Mi Módulo · Punto Aparte{% endblock %}
{% block titulo_pagina %}Nombre del Módulo{% endblock %}

{% block extra_css %}
<!-- CSS específico del módulo (ej: static/css/inventario.css o pos.css) -->
{% endblock %}

{% block contenido %}
<!-- Contenido principal aquí -->
{% endblock %}

{% block extra_js %}
<!-- JS específico (sin librerías pesadas) -->
{% endblock %}
```

### Layouts automáticos por rol:
- Si el usuario es **Administrador** (`request.user.es_admin`), `base.html` aplica automáticamente la clase `layout-admin`, renderiza la sidebar fija izquierda y la barra superior (`topbar`).
- Si el usuario es **Vendedor / Cajero**, aplica `layout-vendedor` y renderiza la barra horizontal (`navbar-vendedor`).

---

## 3. Catálogo de Componentes Reutilizables

### 3.1 Botones
```html
<!-- Primario (Azul dominante) -->
<button class="btn btn-primario">Guardar cambios</button>

<!-- Secundario (Borde azul sobre fondo blanco) -->
<button class="btn btn-secundario">Cancelar</button>

<!-- Peligro / Acción destructiva (Rojo) -->
<button class="btn btn-peligro">Eliminar producto</button>

<!-- Acento de marca (Rojo sólido) -->
<button class="btn btn-acento">Confirmar venta</button>

<!-- Botón compacto para tablas o barras de filtro -->
<button class="btn btn-primario btn-chico">+ Agregar</button>

<!-- Botón píldora redondeado (Login, finalización de venta) -->
<a href="#" class="btn-pildora">Volver al inicio</a>
```

### 3.2 Etiquetas de Estado (Badges)
```html
<span class="badge badge-ok">Activo</span>
<span class="badge badge-alerta">Stock Bajo (mín. 5)</span>
<span class="badge badge-inactivo">Desactivado</span>
<span class="badge badge-info">Pendiente</span>
<span class="badge badge-admin">Administrador</span>
<span class="badge badge-vendedor">Cajero</span>

<!-- Badge con punto indicador -->
<span class="badge badge-ok badge-punto">En línea</span>
<span class="badge badge-alerta badge-punto">Crítico</span>
```

### 3.3 Formularios y Tarjeta de Edición
Usa `.tarjeta-formulario` con `.formulario-grid` para crear o editar registros con diseño simétrico:

```html
<div class="tarjeta-formulario">
  <div class="formulario-cabecera">
    <div>
      <h2>Nuevo Producto</h2>
      <p class="texto-suave">Ingresa los datos para registrar un producto en inventario.</p>
    </div>
    <a href="/inventario/" class="btn btn-secundario btn-chico">Volver</a>
  </div>

  <form method="post">
    {% csrf_token %}
    <div class="formulario-grid">
      <!-- Columna 1 -->
      <div class="campo">
        <label for="id_sku">SKU *</label>
        <input type="text" id="id_sku" name="sku" required placeholder="Ej: CUAD-001">
      </div>

      <!-- Columna 2 -->
      <div class="campo">
        <label for="id_codigo_barras">Código de barras</label>
        <input type="text" id="id_codigo_barras" name="codigo_barras" placeholder="780...">
      </div>

      <!-- Ancho completo -->
      <div class="campo col-completa">
        <label for="id_nombre">Nombre del producto *</label>
        <input type="text" id="id_nombre" name="nombre" required>
        <!-- Mensaje de error de Django si aplica -->
        {% if form.nombre.errors %}
          <p class="error">{{ form.nombre.errors.0 }}</p>
        {% endif %}
      </div>
    </div>

    <!-- Acciones del formulario -->
    <div class="formulario-acciones">
      <a href="/inventario/" class="btn btn-secundario">Cancelar</a>
      <button type="submit" class="btn btn-primario">Guardar Producto</button>
    </div>
  </form>
</div>
```

### 3.4 Tablas de Datos Responsivas
Para listas de productos, usuarios, auditoría o reportes:

```html
<div class="tabla-responsive">
  <table class="tabla-hover">
    <thead>
      <tr>
        <th>SKU</th>
        <th>Nombre</th>
        <th>Categoría</th>
        <th style="text-align: right;">Precio Venta</th>
        <th style="text-align: center;">Stock</th>
        <th>Estado</th>
        <th class="acciones">Acciones</th>
      </tr>
    </thead>
    <tbody>
      {% for item in items %}
      <tr>
        <td><strong>{{ item.sku }}</strong></td>
        <td>{{ item.nombre }}</td>
        <td>{{ item.categoria.nombre|default:"—" }}</td>
        <td style="text-align: right; font-weight: 600;">${{ item.precio_venta }}</td>
        <td style="text-align: center;">{{ item.stock_actual }}</td>
        <td>
          {% if item.stock_bajo %}
            <span class="badge badge-alerta">Bajo</span>
          {% else %}
            <span class="badge badge-ok">Normal</span>
          {% endif %}
        </td>
        <td class="acciones">
          <a href="#" class="btn btn-secundario btn-chico">Editar</a>
        </td>
      </tr>
      {% empty %}
      <tr>
        <td colspan="7">
          {% include "componentes/estado_vacio.html" with titulo="Sin productos" mensaje="No se encontraron registros en la búsqueda." %}
        </td>
      </tr>
      {% endfor %}
    </tbody>
  </table>
</div>
```

### 3.5 Barra de Búsqueda y Filtros Responsiva
La clase `.barra-filtros` organiza los controles en una sola fila fluida (`flex` con `align-items: flex-end`) donde inputs, selects y botones de acción quedan alineados en la parte inferior. En pantallas de 900px o menos, pasa automáticamente a una columna:

```html
<div class="tarjeta" style="margin-bottom: 1.5rem;">
  <form method="get" class="barra-filtros">
    <!-- Select con etiqueta arriba -->
    <div class="campo">
      <label for="filtro-tipo" class="campo-etiqueta">Tipo de evento</label>
      <select id="filtro-tipo" name="tipo">
        <option value="">Todos los eventos</option>
        <option value="login">Login</option>
        <option value="venta">Venta</option>
      </select>
    </div>

    <!-- Input de búsqueda con etiqueta -->
    <div class="campo barra-filtros-buscar">
      <label for="filtro-q" class="campo-etiqueta">Búsqueda rápida</label>
      <input id="filtro-q" type="text" name="q" value="{{ query }}" placeholder="Buscar por usuario o SKU...">
    </div>

    <!-- Campos de fecha -->
    <div class="campo">
      <label for="filtro-desde" class="campo-etiqueta">Desde</label>
      <input id="filtro-desde" type="date" name="fecha_desde" value="{{ fecha_desde }}">
    </div>

    <div class="campo">
      <label for="filtro-hasta" class="campo-etiqueta">Hasta</label>
      <input id="filtro-hasta" type="date" name="fecha_hasta" value="{{ fecha_hasta }}">
    </div>

    <!-- Botones de Acción alineados en la base -->
    <div class="barra-filtros-acciones">
      <button type="submit" class="btn btn-primario btn-chico">Filtrar</button>
      {% if query or fecha_desde or fecha_hasta %}
        <a href="?" class="btn btn-secundario btn-chico">Limpiar</a>
      {% endif %}
    </div>
  </form>
</div>
```

### 3.6 Paginación Reutilizable (`templates/componentes/paginacion.html`)
Se incluye directamente debajo de cualquier tabla paginada (siempre en una sola línea):

```html
{% include "componentes/paginacion.html" with page_obj=page_obj query=query %}
```

### 3.7 Estado Vacío (`templates/componentes/estado_vacio.html`)
Ideal para tablas sin resultados o búsquedas vacías (siempre en una sola línea):

```html
{% include "componentes/estado_vacio.html" with titulo="No se encontraron ventas" mensaje="Aún no se han registrado transacciones en este turno." icono="caja" accion_url="/ventas/" accion_texto="Abrir Punto de Venta" %}
```

### 3.8 Modal de Confirmación Accesible (`templates/componentes/modal_confirmacion.html`)
Funciona con JavaScript nativo sin dependencias ni jQuery:

```html
<!-- 1. Botón que abre el modal -->
<button type="button" class="btn btn-peligro btn-chico" data-abrir-modal="modal-anular-{{ venta.id }}">
  Anular venta
</button>

<!-- 2. Modal de confirmación (siempre en una sola línea) -->
{% include "componentes/modal_confirmacion.html" with modal_id="modal-anular-"|add:venta.id titulo="¿Confirmar anulación?" mensaje="Esta operación no se puede revertir." form_action="/ventas/anular/" btn_confirmar_texto="Sí, anular" btn_confirmar_clase="btn-peligro" %}
```

```html
<!-- 1. Botón que abre el modal -->
<button type="button" class="btn btn-peligro btn-chico" data-abrir-modal="modal-anular-{{ venta.id }}">
  Anular venta
</button>

<!-- 2. Modal de confirmación -->
{% include "componentes/modal_confirmacion.html" with
    modal_id="modal-anular-"|add:venta.id
    titulo="¿Confirmar anulación de venta?"
    mensaje="Esta operación reversará el inventario vendido y marcará la boleta como anulada."
    form_action="/ventas/anular/"
    btn_confirmar_texto="Sí, anular venta"
    btn_confirmar_clase="btn-peligro"
%}
```

---

## 4. Reglas Especiales para Operación en la Caja (POS)

1. **Botones de Gran Tamaño:** Todo botón táctil operativo en la caja debe tener `min-height: 48px` y tipografía legible a 50 cm de distancia.
2. **Atajos de Teclado Consistentes:**
   - `F1`: Buscar producto / Enfocar buscador.
   - `F2`: Cambiar cantidad del item seleccionado.
   - `F12`: Abrir modal de cobro.
   - `Esc`: Cancelar modal o limpiar búsqueda.
3. **Alto Contraste y Sin Distracciones:** No usar animaciones largas, transiciones lentas ni efectos decorativos en la pantalla del cajero o del cliente. La pantalla cliente solo muestra información esencial en tipografía grande (números de total mínimo `3rem` / `48px`).
