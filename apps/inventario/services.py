"""Servicios de inventario: lógica de negocio que no depende de las vistas."""
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Producto

TIPOS_AJUSTE = [
    ("entrada", "Entrada (sumar al stock)"),
    ("salida", "Salida (restar del stock)"),
    ("fijar", "Fijar stock (conteo físico)"),
]

MOTIVOS_AJUSTE = [
    ("reposicion", "Reposición / compra a proveedor"),
    ("conteo", "Conteo físico de inventario"),
    ("merma", "Merma, pérdida o producto dañado"),
    ("devolucion", "Devolución"),
    ("correccion", "Corrección de error de ingreso"),
    ("otro", "Otro (explicar en el comentario)"),
]


def calcular_stock_nuevo(stock_actual, tipo, cantidad):
    """Devuelve el stock resultante o levanta ValidationError si quedaría negativo."""
    if tipo == "entrada":
        nuevo = stock_actual + cantidad
    elif tipo == "salida":
        nuevo = stock_actual - cantidad
    elif tipo == "fijar":
        nuevo = cantidad
    else:
        raise ValueError(f"Tipo de ajuste desconocido: {tipo!r}")
    if nuevo < 0:
        raise ValidationError(
            f"El stock no puede quedar negativo (stock actual: {stock_actual})."
        )
    return nuevo


@transaction.atomic
def ajustar_stock(producto_id, tipo, cantidad):
    """Aplica un ajuste manual de stock y devuelve (stock_anterior, stock_nuevo).

    Bloquea la fila del producto (select_for_update) para no pisarse con una
    venta que se esté cobrando al mismo tiempo, y vuelve a validar con el stock
    real de ese instante.
    """
    producto = Producto.objects.select_for_update().get(pk=producto_id)
    anterior = producto.stock_actual
    nuevo = calcular_stock_nuevo(anterior, tipo, cantidad)
    producto.stock_actual = nuevo
    producto.save(update_fields=["stock_actual", "actualizado"])
    return anterior, nuevo
