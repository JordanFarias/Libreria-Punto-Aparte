"""Vistas HTTP de la pantalla dual."""
import logging

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from apps.auditoria.mongo import get_db

logger = logging.getLogger(__name__)


def _ruta_archivo(valor):
    ruta = str(valor or "").strip()
    if ruta and not ruta.startswith(("/", "http://", "https://")):
        ruta = "/" + ruta
    return ruta


def _promocion(doc):
    tipo = str(doc.get("tipo_archivo") or "imagen").lower()
    if tipo not in ("imagen", "video"):
        tipo = "imagen"
    try:
        duracion = int(doc.get("duracion_segundos") or 10)
    except (TypeError, ValueError):
        duracion = 10
    try:
        orden = int(doc.get("orden") or 0)
    except (TypeError, ValueError):
        orden = 0
    res = {
        "titulo": str(doc.get("titulo") or ""),
        "tipo_archivo": tipo,
        "ruta_archivo": _ruta_archivo(doc.get("ruta_archivo")),
        "duracion_segundos": max(1, duracion),
        "activo": bool(doc.get("activo", True)),
        "orden": orden,
    }
    if "subtitulo" in doc:
        res["subtitulo"] = str(doc.get("subtitulo") or "")
    if "vigencia" in doc:
        res["vigencia"] = str(doc.get("vigencia") or "")
    return res


@require_GET
@never_cache
def cliente(request):
    """Pantalla publica que se orienta hacia el cliente."""
    return render(request, "pantalla/cliente.html")


@require_GET
@never_cache
def promociones_api(request):
    """Promociones activas para el carrusel de reposo."""
    promociones = []
    try:
        db = get_db()
        if db is not None:
            cursor = (
                db.promociones_pantalla.find({"activo": True}, {"_id": 0})
                .sort("orden", 1)
            )
            for doc in cursor:
                promo = _promocion(doc)
                promociones.append(promo)
    except Exception:  # noqa: BLE001 - la pantalla cae al logo si Mongo falla
        logger.exception("No se pudieron leer las promociones de la pantalla")

    return JsonResponse({"promociones": promociones})
