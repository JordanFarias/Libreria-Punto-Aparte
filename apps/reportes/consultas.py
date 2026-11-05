"""Consulta y armado de los datos del reporte de ventas."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate

from apps.ventas.models import DetalleVenta, Pago, Venta

CERO = Decimal("0")
TOP_PRODUCTOS = 10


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
    )
