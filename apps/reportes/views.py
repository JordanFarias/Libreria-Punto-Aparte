"""Vistas del módulo de reportes (solo administradores)."""
import csv
from io import StringIO

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_GET, require_POST

from apps.auditoria.servicio import registrar_evento
from apps.usuarios.permisos import ADMIN, rol_requerido

from .consultas import construir_cierre, construir_inventario, construir_reporte
from .exportadores import construir_excel, construir_pdf


def _ip(request):
    reenviada = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return reenviada.split(",")[0].strip() or request.META.get("REMOTE_ADDR")


def _parametros(request):
    """Lee fechas y vendedor de la URL, con valores por defecto seguros."""
    hoy = timezone.localdate()
    desde = parse_date(request.GET.get("desde", "")) or hoy.replace(day=1)
    hasta = parse_date(request.GET.get("hasta", "")) or hoy
    if desde > hasta:
        desde, hasta = hasta, desde

    vendedor_id = request.GET.get("vendedor", "").strip()
    vendedor = None
    if vendedor_id.isdigit():
        vendedor = (
            get_user_model()
            .objects.filter(pk=int(vendedor_id), is_active=True)
            .first()
        )
        if vendedor is None:
            vendedor_id = ""

    return desde, hasta, vendedor, vendedor_id


def _vendedores():
    return get_user_model().objects.filter(is_active=True).order_by(
        "first_name", "last_name", "username"
    )


@rol_requerido(ADMIN)
@require_GET
def inicio(request):
    desde, hasta, vendedor, vendedor_id = _parametros(request)
    reporte = construir_reporte(desde, hasta, vendedor)
    pagina = Paginator(reporte.ventas, 25).get_page(request.GET.get("page"))

    consulta = request.GET.copy()
    consulta.pop("page", None)

    contexto = {
        "reporte": reporte,
        "pagina": pagina,
        "vendedores": _vendedores(),
        "vendedor_id": vendedor_id,
        "consulta": consulta.urlencode(),
    }
    return render(request, "reportes/inicio.html", contexto)


@rol_requerido(ADMIN)
@require_POST
def cierre_caja(request):
    dia = parse_date(request.POST.get("dia", "")) or timezone.localdate()
    cierre = construir_cierre(dia)
    registrar_evento(
        tipo="cierre_caja",
        usuario=request.user,
        detalle={
            "dia": dia.isoformat(),
            "cantidad_ventas": cierre.cantidad_ventas,
            "total_vendido": int(cierre.total_vendido),
            "cantidad_anuladas": cierre.cantidad_anuladas,
            "total_anulado": int(cierre.total_anulado),
            "por_medio": [
                {
                    "medio": fila["nombre"],
                    "cantidad": fila["cantidad"],
                    "total": int(fila["total"]),
                }
                for fila in cierre.por_medio
            ],
            "por_vendedor": [
                {
                    "vendedor": fila["nombre"],
                    "cantidad": fila["cantidad"],
                    "total": int(fila["total"]),
                }
                for fila in cierre.por_vendedor
            ],
        },
        ip=_ip(request),
    )
    messages.success(request, f"Cierre de caja del {dia:%d/%m/%Y} registrado.")
    return render(request, "reportes/cierre_caja.html", {"cierre": cierre})


def _respuesta(contenido, content_type, nombre):
    respuesta = HttpResponse(contenido, content_type=content_type)
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


@rol_requerido(ADMIN)
@require_GET
def exportar_excel(request):
    desde, hasta, vendedor, _ = _parametros(request)
    reporte = construir_reporte(desde, hasta, vendedor)
    nombre = f"reporte_ventas_{desde:%Y%m%d}_{hasta:%Y%m%d}.xlsx"
    return _respuesta(
        construir_excel(reporte),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        nombre,
    )


@rol_requerido(ADMIN)
@require_GET
def exportar_pdf(request):
    desde, hasta, vendedor, _ = _parametros(request)
    reporte = construir_reporte(desde, hasta, vendedor)
    nombre = f"reporte_ventas_{desde:%Y%m%d}_{hasta:%Y%m%d}.pdf"
    return _respuesta(construir_pdf(reporte), "application/pdf", nombre)


# ==========================================================
# Reporte de inventario
# ==========================================================

@rol_requerido(ADMIN)
@require_GET
def inventario_vista(request):
    categoria_id = request.GET.get("categoria", "").strip()
    estado = request.GET.get("estado", "todos")
    reporte = construir_inventario(categoria_id, estado)
    consulta = request.GET.copy()
    consulta.pop("page", None)
    contexto = {
        "reporte": reporte,
        "estado": estado,
        "categoria_id": categoria_id,
        "estados_inventario": [
            ("todos", "Todos"),
            ("bajo", "Stock bajo"),
            ("agotado", "Agotados"),
        ],
        "consulta": consulta.urlencode(),
    }
    return render(request, "reportes/inventario.html", contexto)


@rol_requerido(ADMIN)
@require_GET
def exportar_inventario_csv(request):
    categoria_id = request.GET.get("categoria", "").strip()
    estado = request.GET.get("estado", "todos")
    reporte = construir_inventario(categoria_id, estado)

    buffer = StringIO()
    escritor = csv.writer(buffer, delimiter=";")
    escritor.writerow(
        [
            "SKU",
            "Producto",
            "Categoria",
            "Marca",
            "Stock actual",
            "Stock minimo",
            "Precio costo",
            "Precio venta",
            "Valor costo",
            "Valor venta",
        ]
    )
    for fila in reporte.filas:
        escritor.writerow(
            [
                fila["sku"],
                fila["nombre"],
                fila["categoria"],
                fila["marca"],
                fila["stock_actual"],
                fila["stock_minimo"],
                fila["precio_costo"],
                fila["precio_venta"],
                fila["valor_costo"],
                fila["valor_venta"],
            ]
        )
    escritor.writerow([])
    escritor.writerow(
        [
            "TOTAL",
            "",
            "",
            "",
            reporte.unidades,
            "",
            "",
            "",
            reporte.valor_costo,
            reporte.valor_venta,
        ]
    )

    respuesta = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
    respuesta["Content-Disposition"] = 'attachment; filename="reporte_inventario.csv"'
    return respuesta
