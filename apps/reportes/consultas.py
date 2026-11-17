"""Consulta y armado de los datos del reporte de ventas."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import models
from django.db.models import Count, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.inventario.models import Categoria, Producto
from apps.ventas.models import DetalleVenta, Pago, Venta

CERO = Decimal("0")
TOP_PRODUCTOS = 10

# Estados del filtro de inventario.
ESTADOS_INVENTARIO = ("todos", "bajo", "agotado")


@dataclass
class ReporteInventario:
    categoria: object
    estado: str
    skus_activos: int
    unidades: int
    valor_costo: Decimal
    valor_venta: Decimal
    stock_critico: int
    agotados: int
    productos: list
    filas: list
    categorias: list


@dataclass
class ReporteVentas:
    desde: date
    hasta: date
    vendedor: object
    ventas: object
    detalles: object
    cantidad_ventas: int
    total_vendido: Decimal
    subtotal_vendido: Decimal
    descuento_total: Decimal
    iva_total: Decimal
    ticket_promedio: Decimal
    unidades_vendidas: int
    cantidad_anuladas: int
    total_anulado: Decimal
    por_dia: list
    por_vendedor: list
    por_medio: list
    top_productos: list
    productos: list
    stock_bajo: list


@dataclass
class CierreCaja:
    dia: date
    cantidad_ventas: int
    total_vendido: Decimal
    ticket_promedio: Decimal
    unidades_vendidas: int
    cantidad_anuladas: int
    total_anulado: Decimal
    por_medio: list
    por_vendedor: list


def _decimal(valor):
    return Decimal(str(valor or 0))


def _nombre_usuario(fila):
    nombre = " ".join(
        parte
        for parte in (
            fila.get("vendedor__first_name"),
            fila.get("vendedor__last_name"),
        )
        if parte
    ).strip()
    return nombre or fila.get("vendedor__username") or "Sin nombre"


def _productos_stock_bajo():
    productos = (
        Producto.objects.filter(activo=True, stock_actual__lte=F("stock_minimo"))
        .select_related("categoria")
        .annotate(faltante=F("stock_minimo") - F("stock_actual"))
        .order_by("-faltante", "nombre")
    )
    return [
        {
            "sku": producto.sku,
            "nombre": producto.nombre,
            "categoria": producto.categoria.nombre,
            "stock_actual": producto.stock_actual,
            "stock_minimo": producto.stock_minimo,
            "faltante": producto.faltante,
        }
        for producto in productos
    ]


def _resumen_ventas(base):
    totales = base.aggregate(
        total=Sum("total"),
        cantidad=Count("pk"),
    )
    cantidad = totales["cantidad"] or 0
    total = _decimal(totales["total"])
    ticket = CERO
    if cantidad:
        ticket = (total / cantidad).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return cantidad, total, ticket


def resumen_dia(dia=None):
    """Totales de las ventas completadas de un dia calendario."""
    dia = dia or timezone.localdate()
    base = Venta.objects.filter(
        creada__date=dia, estado=Venta.Estado.COMPLETADA
    )
    cantidad, total, ticket = _resumen_ventas(base)
    return {"dia": dia, "cantidad": cantidad, "total": total, "ticket": ticket}


def construir_cierre(dia):
    """Resumen diario de caja para registrar el cierre del turno."""
    completadas = Venta.objects.filter(
        creada__date=dia, estado=Venta.Estado.COMPLETADA
    )
    anuladas = Venta.objects.filter(
        creada__date=dia, estado=Venta.Estado.ANULADA
    )
    cantidad, total, ticket = _resumen_ventas(completadas)
    total_anulado = anuladas.aggregate(total=Sum("total"), cantidad=Count("pk"))

    unidades = (
        DetalleVenta.objects.filter(venta__in=completadas).aggregate(
            total=Sum("cantidad")
        )["total"]
        or 0
    )

    nombres_medio = dict(Pago.Medio.choices)
    por_medio = [
        {
            "nombre": nombres_medio.get(fila["medio"], fila["medio"]),
            "total": _decimal(fila["total"]),
            "cantidad": fila["cantidad"],
        }
        for fila in Pago.objects.filter(venta__in=completadas)
        .values("medio")
        .annotate(total=Sum("monto"), cantidad=Count("pk"))
        .order_by("-total")
    ]

    por_vendedor = [
        {
            "nombre": _nombre_usuario(fila),
            "total": _decimal(fila["total"]),
            "cantidad": fila["cantidad"],
        }
        for fila in completadas.values(
            "vendedor_id",
            "vendedor__username",
            "vendedor__first_name",
            "vendedor__last_name",
        )
        .annotate(total=Sum("total"), cantidad=Count("pk"))
        .order_by("-total", "vendedor__username")
    ]

    return CierreCaja(
        dia=dia,
        cantidad_ventas=cantidad,
        total_vendido=total,
        ticket_promedio=ticket,
        unidades_vendidas=unidades,
        cantidad_anuladas=total_anulado["cantidad"] or 0,
        total_anulado=_decimal(total_anulado["total"]),
        por_medio=por_medio,
        por_vendedor=por_vendedor,
    )


def construir_reporte(desde, hasta, vendedor=None):
    """Devuelve todas las series y totales del período solicitado.

    Los totales solo consideran ventas completadas. Las ventas anuladas se
    informan por separado, pero se mantienen en el listado y en las
    exportaciones para conservar la trazabilidad.
    """
    base = Venta.objects.filter(creada__date__gte=desde, creada__date__lte=hasta)
    if vendedor is not None:
        base = base.filter(vendedor=vendedor)

    completadas = base.filter(estado=Venta.Estado.COMPLETADA)
    anuladas = base.filter(estado=Venta.Estado.ANULADA)

    totales = completadas.aggregate(
        total=Sum("total"),
        subtotal=Sum("subtotal"),
        descuento=Sum("descuento"),
        iva=Sum("iva"),
        cantidad=Count("pk"),
    )
    total_anulado = anuladas.aggregate(total=Sum("total"), cantidad=Count("pk"))

    cantidad_ventas = totales["cantidad"] or 0
    total_vendido = _decimal(totales["total"])
    ticket_promedio = CERO
    if cantidad_ventas:
        ticket_promedio = (total_vendido / cantidad_ventas).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )

    unidades = (
        DetalleVenta.objects.filter(venta__in=completadas).aggregate(
            total=Sum("cantidad")
        )["total"]
        or 0
    )

    filas_dia = {
        fila["dia"]: fila
        for fila in completadas.annotate(dia=TruncDate("creada"))
        .values("dia")
        .annotate(total=Sum("total"), cantidad=Count("pk"))
        .order_by("dia")
    }
    maximo_dia = max(
        (_decimal(fila["total"]) for fila in filas_dia.values()), default=CERO
    )

    por_dia = []
    actual = desde
    while actual <= hasta:
        fila = filas_dia.get(actual, {})
        total = _decimal(fila.get("total"))
        porcentaje = 0
        if maximo_dia and total:
            porcentaje = max(
                2,
                int(
                    (total / maximo_dia * 100).to_integral_value(
                        rounding=ROUND_HALF_UP
                    )
                ),
            )
        por_dia.append(
            {
                "fecha": actual,
                "total": total,
                "cantidad": fila.get("cantidad", 0),
                "porcentaje": porcentaje,
            }
        )
        actual += timedelta(days=1)

    por_vendedor = [
        {
            "nombre": _nombre_usuario(fila),
            "total": _decimal(fila["total"]),
            "cantidad": fila["cantidad"],
        }
        for fila in completadas.values(
            "vendedor_id",
            "vendedor__username",
            "vendedor__first_name",
            "vendedor__last_name",
        )
        .annotate(total=Sum("total"), cantidad=Count("pk"))
        .order_by("-total", "vendedor__username")
    ]

    nombres_medio = dict(Pago.Medio.choices)
    por_medio = [
        {
            "nombre": nombres_medio.get(fila["medio"], fila["medio"]),
            "total": _decimal(fila["total"]),
            "cantidad": fila["cantidad"],
        }
        for fila in Pago.objects.filter(venta__in=completadas)
        .values("medio")
        .annotate(total=Sum("monto"), cantidad=Count("pk"))
        .order_by("-total")
    ]

    productos = [
        {
            "sku": fila["producto__sku"],
            "nombre": fila["producto__nombre"],
            "cantidad": fila["cantidad"],
            "total": _decimal(fila["total"]),
        }
        for fila in DetalleVenta.objects.filter(venta__in=completadas)
        .values("producto__sku", "producto__nombre")
        .annotate(cantidad=Sum("cantidad"), total=Sum("subtotal"))
        .order_by("-cantidad", "-total", "producto__nombre")
    ]

    return ReporteVentas(
        desde=desde,
        hasta=hasta,
        vendedor=vendedor,
        ventas=base.select_related("vendedor")
        .prefetch_related("pagos")
        .order_by("-creada", "-id"),
        detalles=DetalleVenta.objects.filter(venta__in=base)
        .select_related("venta", "producto")
        .order_by("venta_id", "id"),
        cantidad_ventas=cantidad_ventas,
        total_vendido=total_vendido,
        subtotal_vendido=_decimal(totales["subtotal"]),
        descuento_total=_decimal(totales["descuento"]),
        iva_total=_decimal(totales["iva"]),
        ticket_promedio=ticket_promedio,
        unidades_vendidas=unidades,
        cantidad_anuladas=total_anulado["cantidad"] or 0,
        total_anulado=_decimal(total_anulado["total"]),
        por_dia=por_dia,
        por_vendedor=por_vendedor,
        por_medio=por_medio,
        top_productos=productos[:TOP_PRODUCTOS],
        productos=productos,
        stock_bajo=_productos_stock_bajo(),
    )


def construir_inventario(categoria_id=None, estado=""):
    """KPIs y tabla de valorización del inventario activo.

    Los KPIs siempre consideran todo el inventario activo; los filtros de
    categoría y estado se aplican solo a la tabla del reporte.
    """
    activos = Producto.objects.filter(activo=True)

    kpis = activos.aggregate(
        skus=Count("pk"),
        unidades=Sum("stock_actual"),
        valor_costo=Sum(
            F("stock_actual") * F("precio_costo"),
            output_field=models.DecimalField(max_digits=14, decimal_places=0),
        ),
        valor_venta=Sum(
            F("stock_actual") * F("precio_venta"),
            output_field=models.DecimalField(max_digits=14, decimal_places=0),
        ),
    )
    stock_critico = activos.filter(
        stock_actual__gt=0, stock_actual__lte=F("stock_minimo")
    ).count()
    agotados = activos.filter(stock_actual=0).count()

    tabla = activos.select_related("categoria", "marca").order_by("nombre")
    categoria = None
    if categoria_id and str(categoria_id).isdigit():
        categoria = Categoria.objects.filter(pk=int(categoria_id)).first()
        if categoria:
            tabla = tabla.filter(categoria=categoria)

    if estado == "bajo":
        tabla = tabla.filter(stock_actual__gt=0, stock_actual__lte=F("stock_minimo"))
    elif estado == "agotado":
        tabla = tabla.filter(stock_actual=0)

    filas = [
        {
            "sku": p.sku,
            "nombre": p.nombre,
            "categoria": p.categoria.nombre if p.categoria_id else "",
            "marca": p.marca.nombre if p.marca else "",
            "stock_actual": p.stock_actual,
            "stock_minimo": p.stock_minimo,
            "precio_costo": p.precio_costo,
            "precio_venta": p.precio_venta,
            "valor_costo": _decimal(p.stock_actual * p.precio_costo),
            "valor_venta": _decimal(p.stock_actual * p.precio_venta),
        }
        for p in tabla
    ]

    return ReporteInventario(
        categoria=categoria,
        estado=estado if estado in ESTADOS_INVENTARIO else "todos",
        skus_activos=kpis["skus"] or 0,
        unidades=kpis["unidades"] or 0,
        valor_costo=_decimal(kpis["valor_costo"]),
        valor_venta=_decimal(kpis["valor_venta"]),
        stock_critico=stock_critico,
        agotados=agotados,
        productos=tabla,
        filas=filas,
        categorias=Categoria.objects.filter(activo=True).order_by("nombre"),
    )
