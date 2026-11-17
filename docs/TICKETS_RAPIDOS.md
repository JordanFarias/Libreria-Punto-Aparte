# Tickets / Listas Rápidas

En Listas IA, procesa un archivo o pega una lista manual. Revisa las coincidencias,
indica el nombre del paquete y pulsa **Guardar Ticket / Lista Rápida**.
Se crea una copia independiente de productos y cantidades con código TK-001, TK-002, etc.
Los precios siempre corresponden al inventario vigente; no se reserva ni descuenta stock al guardar.

En **Tickets / Listas Rápidas**, el creador o un administrador puede editar nombre,
productos, cantidades y estado. Los tickets activos se comparten con todos los cajeros.
Un ticket inactivo no aparece ni se puede cargar desde una URL directa.

En POS, **Cargar Lista / Ticket** permite buscar por nombre o código y añadir el paquete.
Las cantidades se suman al carrito actual hasta el stock disponible, con avisos por faltantes.
El carrito se recalcula con los descuentos vigentes y emite el evento normal de pantalla del cliente.
El stock se verifica nuevamente bajo bloqueo al confirmar el cobro existente del POS.
Un paquete es reutilizable y no se vincula a la venta única de la lista original.

En el historial, **Enviar a Caja (Ticket)** abre `/ventas/pos/?lista_id=<id>`;
solo permite leer listas propias al vendedor y todas al administrador.
Este acceso usa productos guardados en la lista, sin modificarla ni marcarla cobrada.
Las listas cobradas también pueden utilizarse como origen de un paquete nuevo.

El total del buscador es estimado antes de descuentos y antes del ajuste por disponibilidad.
Las cargas se serializan junto con las demás operaciones del carrito.
Los cambios concurrentes de stock pueden requerir repetir la carga; la venta no sobrevende.

Migración: `python manage.py migrate`.
Pruebas: `python manage.py test apps.listas --noinput`.
