"""
Vistas de la app auditoría.
Acceso exclusivo para el rol administrador.
"""
import math
from datetime import datetime, timezone
from datetime import time as dtime

from django.shortcuts import render

from apps.auditoria.mongo import get_db
from apps.usuarios.permisos import rol_requerido


class PaginaAuditoria:
    """Estructura compatible con el componente paginacion.html."""

    def __init__(self, items, page, total_items, por_pagina=25):
        self.object_list = items
        self.number = page
        self.num_pages = max(1, math.ceil(total_items / por_pagina))
        self.has_previous = page > 1
        self.has_next = page < self.num_pages
        self.previous_page_number = page - 1
        self.next_page_number = page + 1
        self.has_other_pages = self.num_pages > 1

        class PaginatorStub:
            def __init__(self, num_pages, count):
                self.num_pages = num_pages
                self.count = count
                self.page_range = range(1, num_pages + 1)

        self.paginator = PaginatorStub(self.num_pages, total_items)

    def __iter__(self):
        return iter(self.object_list)

    def __len__(self):
        return len(self.object_list)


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
def auditoria_lista(request):
    """
    Lista de eventos de auditoría almacenados en MongoDB.
    Permite filtrar por tipo de evento, nombre de usuario y rango de fechas.
    """
    filtro_tipo = request.GET.get("tipo", "").strip()
    filtro_usuario = request.GET.get("usuario", "").strip()
    fecha_desde_str = request.GET.get("fecha_desde", "").strip()
    fecha_hasta_str = request.GET.get("fecha_hasta", "").strip()

    try:
        page = int(request.GET.get("page", 1))
        if page < 1:
            page = 1
    except (ValueError, TypeError):
        page = 1

    por_pagina = 25
    mongo_disponible = True
    eventos = []
    total_eventos = 0
    tipos_disponibles = []

    db = get_db()
    if db is None:
        mongo_disponible = False
    else:
        try:
            col = db.auditoria

            # Obtener lista de tipos distintos para el select del filtro
            tipos_disponibles = sorted(col.distinct("tipo"))

            # Construir filtro
            query = {}
            if filtro_tipo:
                query["tipo"] = filtro_tipo

            if filtro_usuario:
                query["usuario.username"] = {"$regex": filtro_usuario, "$options": "i"}

            filtro_fecha = {}
            if fecha_desde_str:
                try:
                    f_desde = datetime.strptime(fecha_desde_str, "%Y-%m-%d")
                    filtro_fecha["$gte"] = datetime.combine(
                        f_desde.date(), dtime.min, tzinfo=timezone.utc
                    )
                except ValueError:
                    pass

            if fecha_hasta_str:
                try:
                    f_hasta = datetime.strptime(fecha_hasta_str, "%Y-%m-%d")
                    filtro_fecha["$lte"] = datetime.combine(
                        f_hasta.date(), dtime.max, tzinfo=timezone.utc
                    )
                except ValueError:
                    pass

            if filtro_fecha:
                query["fecha"] = filtro_fecha

            total_eventos = col.count_documents(query)
            skip = (page - 1) * por_pagina

            cursor = (
                col.find(query)
                .sort("fecha", -1)
                .skip(skip)
                .limit(por_pagina)
            )
            eventos = list(cursor)

        except Exception:
            mongo_disponible = False

    page_obj = PaginaAuditoria(eventos, page, total_eventos, por_pagina)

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
        "mongo_disponible": mongo_disponible,
        "eventos": page_obj,
        "tipos_disponibles": tipos_disponibles,
        "filtro_tipo": filtro_tipo,
        "filtro_usuario": filtro_usuario,
        "fecha_desde": fecha_desde_str,
        "fecha_hasta": fecha_hasta_str,
        "query_extra": query_extra,
    }
    return render(request, "auditoria/lista.html", context)
