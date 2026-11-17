"""Paquetes reutilizables; no reservan stock ni se marcan como cobrados."""
from collections import Counter
from django.db import transaction
from apps.ventas.carrito import normalizar_items, validar_items, MAX_CANTIDAD
from .models import TicketRapido, ItemTicketRapido

@transaction.atomic
def guardar_ticket(lista, usuario, nombre):
    nombre = nombre.strip()
    if not nombre or len(nombre) > 160:
        raise ValueError('Indica un nombre de hasta 160 caracteres para el ticket.')
    cantidades = Counter()
    for item in lista.items.select_related('producto'):
        if not item.producto_id:
            raise ValueError('Asigna un producto a cada ítem antes de guardar el ticket.')
        cantidades[item.producto_id] += item.cantidad
    if not cantidades or any(n < 1 or n > MAX_CANTIDAD for n in cantidades.values()):
        raise ValueError('El ticket debe tener productos con cantidades entre 1 y 9999.')
    ticket = TicketRapido.objects.create(nombre=nombre, creador=usuario, origen=lista)
    ItemTicketRapido.objects.bulk_create([ItemTicketRapido(ticket=ticket, producto_id=pk, cantidad=n) for pk,n in cantidades.items()])
    return ticket

def combinar(items_actuales, detalles):
    """Suma lo disponible respetando lo que ya existe en el carrito."""
    actuales = normalizar_items(items_actuales)
    validar_items(items_actuales)
    pedidos = Counter()
    productos = {}
    avisos = []
    for item in detalles:
        producto = item.producto
        if producto is None:
            avisos.append(f'{item.texto}: sin producto asignado; no se añadió.')
            continue
        productos[producto.pk] = producto
        pedidos[producto.pk] += item.cantidad
    agregados = 0
    for pk, pedido in pedidos.items():
        producto = productos[pk]
        disponible = max(0, min(producto.stock_actual, MAX_CANTIDAD) - actuales.get(pk, 0)) if producto.activo else 0
        agregar = min(pedido, disponible)
        if agregar:
            actuales[pk] = actuales.get(pk, 0) + agregar
            agregados += agregar
        if agregar < pedido:
            avisos.append(f'{producto.nombre}: solicitadas {pedido}, añadidas {agregar}, faltantes {pedido - agregar}.' + (' Producto inactivo.' if not producto.activo else ''))
    return {'items': [{'producto_id': pk, 'cantidad': n} for pk,n in actuales.items()], 'avisos': avisos, 'agregados': agregados}
