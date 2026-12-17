"""
Vistas de la app auditoría.
Acceso exclusivo para el rol administrador.
"""
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils.dateparse import parse_date

from apps.auditoria.models import EventoAuditoria
from apps.usuarios.permisos import rol_requerido

POR_PAGINA = 25


@rol_requerido("admin")
def historial_merma(request):
    """
    Historial de merma / stock dañado: reutiliza el registro de eventos
    de auditoría filtrando por el tipo 'merma_stock'.
    """
    data = request.GET.copy()
    data["tipo"] = "merma_stock"
    request.GET = data
    return auditoria_lista(request)


@rol_requerido("admin")
def historial_ventas(request):
    """
    Historial de ventas dentro de la sección de Auditoría: reutiliza la
    misma lógica y tabla del historial de Punto de Venta.
    """
    from apps.ventas.views import _contexto_historial

    contexto = _contexto_historial(request)
    return render(request, "auditoria/historial_ventas.html", contexto)


@rol_requerido("admin")
def auditoria_lista(request):
    """
    Lista de eventos de auditoría guardados en PostgreSQL.
    Permite filtrar por tipo de evento, nombre de usuario y rango de fechas.
    """
    filtro_tipo = request.GET.get("tipo", "").strip()
    filtro_usuario = request.GET.get("usuario", "").strip()
    fecha_desde_str = request.GET.get("fecha_desde", "").strip()
    fecha_hasta_str = request.GET.get("fecha_hasta", "").strip()

    eventos = EventoAuditoria.objects.all()

    if filtro_tipo:
        eventos = eventos.filter(tipo=filtro_tipo)
    if filtro_usuario:
        eventos = eventos.filter(usuario_nombre__icontains=filtro_usuario)

    fecha_desde = parse_date(fecha_desde_str)
    if fecha_desde:
        eventos = eventos.filter(fecha__date__gte=fecha_desde)

    fecha_hasta = parse_date(fecha_hasta_str)
    if fecha_hasta:
        eventos = eventos.filter(fecha__date__lte=fecha_hasta)

    tipos_disponibles = list(
        EventoAuditoria.objects.values_list("tipo", flat=True)
        .order_by("tipo")
        .distinct()
    )

    paginador = Paginator(eventos, POR_PAGINA)
    page_obj = paginador.get_page(request.GET.get("page"))

    # Parámetros adicionales para mantener los filtros en la paginación
    params = []
    if filtro_tipo:
        params.append(f"tipo={filtro_tipo}")
    if filtro_usuario:
        params.append(f"usuario={filtro_usuario}")
    if fecha_desde_str:
        params.append(f"fecha_desde={fecha_desde_str}")
    if fecha_hasta_str:
        params.append(f"fecha_hasta={fecha_hasta_str}")
    query_extra = "&".join(params)

    context = {
        "eventos": page_obj,
        "tipos_disponibles": tipos_disponibles,
        "filtro_tipo": filtro_tipo,
        "filtro_usuario": filtro_usuario,
        "fecha_desde": fecha_desde_str,
        "fecha_hasta": fecha_hasta_str,
        "query_extra": query_extra,
    }
    return render(request, "auditoria/lista.html", context)
