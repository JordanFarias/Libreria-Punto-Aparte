"""Búsqueda de productos y validación de carritos contra el servidor.

Se lee el modelo ``Producto`` real de inventario (solo lectura). El modelo se
resuelve de forma diferida con ``apps.get_model`` para que este módulo cargue
aunque inventario todavía no esté integrado en la rama.
"""
from dataclasses import dataclass
from decimal import Decimal

from django.apps import apps
from django.db.models import Q

from .excepciones import CarritoInvalido, StockInsuficiente

MAX_RESULTADOS = 10
MAX_CANTIDAD = 9999


def modelo_producto():
    return apps.get_model("inventario", "Producto")


@dataclass(frozen=True)
class LineaCarrito:
    producto: object
    cantidad: int
    precio_unitario: Decimal
    descuento: Decimal = Decimal("0")
    descuento_porcentaje: Decimal = Decimal("0")
    descuento_nombre: str = ""
    descuento_omitido: bool = False

    @property
    def subtotal(self) -> Decimal:
        return self.precio_unitario * self.cantidad

    @property
    def total(self) -> Decimal:
        return self.subtotal - self.descuento


def buscar_productos(termino):
    """Devuelve ``(productos, exacto)``.

    Primero busca coincidencia exacta por código de barras o SKU (escáner);
    si no hay, busca por nombre (contiene, sin distinguir mayúsculas).
    Solo considera productos activos.
    """
    termino = (termino or "").strip()
    if not termino:
        return [], False
    Producto = modelo_producto()
    activos = Producto.objects.filter(activo=True)

    exactos = list(activos.filter(Q(codigo_barras=termino) | Q(sku=termino))[:2])
    if exactos:
        return exactos[:1], True
    return list(activos.filter(nombre__icontains=termino)[:MAX_RESULTADOS]), False


def listar_catalogo(categoria_id=None, limite=60):
    """Listado para la grilla del POS: activos, por categoría (opcional).

    Devuelve ``(productos, exacto=False)`` con la misma forma de
    ``buscar_productos`` para que la vista los trate igual.
    """
    Producto = modelo_producto()
    qs = Producto.objects.filter(activo=True)
    if categoria_id:
        qs = qs.filter(categoria_id=categoria_id)
    return list(qs.order_by("nombre")[:limite]), False


def _entero_positivo(valor):
    # bool es subclase de int; un float como 1.5 o "2" no son cantidades válidas.
    if isinstance(valor, bool) or not isinstance(valor, int):
        return None
    if valor < 1 or valor > MAX_CANTIDAD:
        return None
    return valor


def normalizar_items(items):
    """Valida la forma de ``[{"producto_id": int, "cantidad": int}, ...]``.

    Devuelve ``{producto_id: cantidad}`` sumando los productos repetidos.
    No consulta la base de datos.
    """
    if not isinstance(items, list):
        raise CarritoInvalido("Carrito inválido")

    cantidades = {}
    for item in items:
        if not isinstance(item, dict):
            raise CarritoInvalido("Carrito inválido")
        pid = item.get("producto_id")
        if isinstance(pid, bool) or not isinstance(pid, int) or pid < 1:
            raise CarritoInvalido("Producto inválido")
        cantidad = _entero_positivo(item.get("cantidad"))
        if cantidad is None:
            raise CarritoInvalido("Cantidad inválida")
        cantidades[pid] = cantidades.get(pid, 0) + cantidad
        if cantidades[pid] > MAX_CANTIDAD:
            raise CarritoInvalido("Cantidad inválida")
    return cantidades


def armar_lineas(cantidades, productos):
    """Construye las líneas a partir de productos ya cargados (con o sin bloqueo).

    Verifica existencia, estado activo y stock, en orden ascendente de ID.
    """
    lineas = []
    for pid in sorted(cantidades):
        producto = productos.get(pid)
        if producto is None:
            raise CarritoInvalido("El producto no existe")
        if not producto.activo:
            raise CarritoInvalido(f"El producto «{producto.nombre}» no está disponible")
        if cantidades[pid] > producto.stock_actual:
            raise StockInsuficiente(producto_id=pid)
        lineas.append(LineaCarrito(producto, cantidades[pid], producto.precio_venta))
    return lineas


def validar_items(items):
    """Validación previa (sin bloqueo) para el carrito del POS.

    ``crear_venta`` repite la validación bajo ``select_for_update()``.
    """
    cantidades = normalizar_items(items)
    if not cantidades:
        return []
    Producto = modelo_producto()
    productos = {p.pk: p for p in Producto.objects.filter(pk__in=cantidades)}
    return armar_lineas(cantidades, productos)
