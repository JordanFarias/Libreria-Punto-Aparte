"""Vistas del módulo de reportes (solo administradores)."""
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_GET

from apps.usuarios.permisos import ADMIN, rol_requerido

from .consultas import construir_reporte
from .exportadores import construir_excel, construir_pdf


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
