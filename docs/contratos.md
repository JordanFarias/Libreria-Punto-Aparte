# Contratos de Integración entre Módulos

**Sistema POS — Librería Punto Aparte (Talca, Chile)**  
*Documento de referencia para Darek (Ventas/POS), Julio (Inventario/Reportes/Promociones) y Jordan (Usuarios/Pantalla/Auditoría).*

---

## 1. API de Inventario para el POS (Responsable: Jordan / Consumidor: Darek)

La API permite al frontend del POS buscar productos por texto (nombre, SKU o código de barras) y consultar un producto exacto mediante lector de código de barras.

### 1.1 Búsqueda de Productos
- **Método y URL:** `GET /inventario/api/buscar/?q=<texto>`
- **Nombre de URL Django:** `inventario:inventario_api:buscar`
- **Autenticación:** Requiere sesión activa (`admin` o `vendedor`). Si no hay sesión, responde `302 Redirect` a `/usuarios/login/`.
- **Headers de respuesta:** `Cache-Control: max-age=0, no-cache, no-store, must-revalidate, private`
- **Comportamiento:**
  - Retorna máximo 20 productos con `activo=True`.
  - Ordenados por relevancia: coincidencia exacta en SKU/código primero, luego inicio del nombre, luego coincidencia general.
  - Si `q` está vacío o no hay resultados, retorna `[]` (HTTP 200).
- **Formato de respuesta (JSON Array):**
  ```json
  [
    {
      "id": 1,
      "sku": "CUAD-001",
      "codigo_barras": "7801234567890",
      "nombre": "Cuaderno College 100 Hojas",
      "precio_venta": 1890,
      "stock_actual": 45,
      "imagen": "/media/productos/cuaderno.jpg"
    }
  ]
  ```

### 1.2 Obtener Producto por Código
- **Método y URL:** `GET /inventario/api/codigo/<codigo>/`
- **Nombre de URL Django:** `inventario:inventario_api:codigo`
- **Autenticación:** Requiere sesión activa (`admin` o `vendedor`).
- **Headers de respuesta:** `Cache-Control: no-store`
- **Comportamiento:**
  - Busca por `codigo_barras == codigo` o `sku == codigo` (solo productos con `activo=True`).
  - Si existe, retorna el objeto JSON (HTTP 200).
  - Si no existe o está inactivo, retorna HTTP 404:
    ```json
    {
      "error": "Producto con código '7801234567890' no encontrado"
    }
    ```

### Reglas de datos para Darek
- `precio_venta` es un número entero en pesos chilenos (sin decimales, IVA incluido).
- `imagen` es una URL relativa (string) o `null` si el producto no tiene foto cargada.

---

## 2. Pantalla Dual y WebSockets (Responsable: Jordan / Consumidor: Darek)

La pantalla del cliente corre en una ventana secundaria del navegador en el mismo equipo (127.0.0.1) orientada hacia el cliente.

### 2.1 Canales de WebSocket
- `/ws/pantalla/cajero/`
  - Requiere usuario autenticado (sesión del cajero).
  - Envía cambios en el carrito y cancelaciones.
- `/ws/pantalla/cliente/`
  - Solo lectura. Se autoriza únicamente desde `127.0.0.1` / `localhost`.
  - No depende de la sesión de Django ni expira por inactividad.

### 2.2 Mensajes desde el Cajero hacia el Servidor
```json
// Actualización del carrito
{
  "tipo": "carrito",
  "items": [
    { "producto_id": 1, "cantidad": 2 },
    { "producto_id": 4, "cantidad": 1 }
  ]
}

// Cancelar venta actual (vuelve a pantalla de reposo)
{
  "tipo": "cancelar"
}
```

### 2.3 Mensajes enviados hacia el Cliente (Servidor -> Cliente)
**REGLA ESTRICTA DE SEGURIDAD (CP-05):** El servidor consulta la BD por `producto_id` y construye los datos. La pantalla del cliente **NUNCA** recibe `precio_costo`, `stock_actual`, `stock_minimo`, `sku` interno ni datos de clientes.

```json
// Estado venta en curso
{
  "tipo": "carrito",
  "items": [
    {
      "nombre": "Cuaderno College 100 Hojas",
      "foto_url": "/media/productos/cuaderno.jpg",
      "cantidad": 2,
      "precio": 1890,
      "subtotal": 3780
    }
  ],
  "total": 3780
}

// Estado reposo (carrusel o logo)
{
  "tipo": "reposo"
}

// Estado venta finalizada
{
  "tipo": "gracias",
  "total": 3780
}
```

### 2.4 Función para Notificar Venta Finalizada
Darek debe llamar esta función en su servicio de cobro inmediatamente después de que el commit de base de datos se ejecute exitosamente:

```python
# apps/pantalla/servicios.py
from apps.pantalla.servicios import notificar_venta_finalizada

# En apps/ventas/servicios.py (dentro o justo tras transaction.atomic()):
notificar_venta_finalizada(total=3780)
```

---

## 3. Servicio de Auditoría (MongoDB) (Responsable: Jordan / Consumidores: Todos)

Permite registrar eventos de negocio y de seguridad en la colección `auditoria` de MongoDB.

### 3.1 Función `registrar_evento`
- **Módulo:** `apps.auditoria.servicio`
- **Firma:**
  ```python
  from apps.auditoria.servicio import registrar_evento

  registrar_evento(
      tipo="venta_cobrada",         # str: login, logout, login_fallido, venta_cobrada, anulacion, stock_ajustado, usuario_creado, etc.
      usuario=request.user,          # Usuario o None si no autenticado
      detalle={                      # dict con datos de contexto (sin contraseñas)
          "venta_id": venta.id,
          "total": venta.total,
          "metodo_pago": "efectivo",
      },
      ip=request.META.get("REMOTE_ADDR") # str opcional
  )
  ```
- **Garantías:**
  - **No bloqueante ni crítico:** Si MongoDB no responde, registra un warning en el logger de Python y devuelve `False`. Nunca lanza excepciones a la vista que interrumpe la venta o el login.
  - **Corte de circuito:** Si hay fallo de conexión, espera 30 segundos antes de volver a intentar conectar a Mongo.
  - **Seguridad:** Nunca registrar contraseñas, PINs ni datos de tarjetas.

---

## 4. Colección MongoDB `promociones_pantalla` (Responsable: Julio / Consumidor: Jordan)

Para el carrusel de la pantalla cliente en reposo, Julio gestiona los documentos en MongoDB con esta estructura:

```json
{
  "_id": "ObjectId(...)",
  "titulo": "Promoción Vuelta a Clases",
  "tipo_archivo": "imagen",          // "imagen" o "video"
  "ruta_archivo": "/media/promociones/promo1.jpg",
  "duracion_segundos": 10,           // tiempo en pantalla antes de cambiar
  "activo": true,                    // solo las activas se muestran
  "orden": 1                         // orden de rotación ascendente
}
```

Endpoint de lectura pública implementado por Jordan:
- `GET /pantalla/api/promociones/` (retorna solo documentos con `activo: true` ordenados por `orden`).
- Si Mongo está caído o la colección está vacía, la pantalla cliente muestra automáticamente `static/img/logo.svg`.

---

## 5. Nombres de URL, Rutas y Permisos

| Módulo | Nombre de URL Django | Ruta | Roles Permitidos |
|---|---|---|---|
| Usuarios | `usuarios:login` | `/usuarios/login/` | Público |
| Usuarios | `usuarios:logout` | `/usuarios/logout/` | Autenticado |
| Usuarios | `usuarios:inicio` | `/usuarios/` o `/` | Autenticado (Admin o Vendedor) |
| Inventario | `inventario:inicio` | `/inventario/` | Autenticado (Admin o Vendedor) |
| Inventario API | `inventario:inventario_api:buscar` | `/inventario/api/buscar/` | Autenticado (Admin o Vendedor) |
| Inventario API | `inventario:inventario_api:codigo` | `/inventario/api/codigo/<codigo>/` | Autenticado (Admin o Vendedor) |
| Ventas (POS) | `ventas:pos` | `/ventas/` | Autenticado (Admin o Vendedor) |
| Pantalla Cliente | `pantalla:cliente` | `/pantalla/cliente/` | Público (Localhost 127.0.0.1) |
| Auditoría | `auditoria:inicio` | `/auditoria/` | Solo `admin` |
| Gestión Usuarios| `usuarios:gestion` | `/usuarios/gestion/` | Solo `admin` |

---

## 6. Manejo de Roles en Vistas
- Para vistas basadas en funciones:
  ```python
  from apps.usuarios.permisos import rol_requerido

  @rol_requerido("admin")
  def vista_solo_admin(request):
      ...
  ```
- Para vistas basadas en clases:
  ```python
  from apps.usuarios.permisos import RolRequeridoMixin

  class VistaSoloAdmin(RolRequeridoMixin, View):
      roles_permitidos = ("admin",)
  ```
