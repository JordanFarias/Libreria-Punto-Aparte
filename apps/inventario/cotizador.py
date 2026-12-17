"""Lista de artículos del cotizador para el campo "Artículo" del producto.

El cotizador es dueño de los artículos (tipos de producto con los que reconoce
las listas escolares). El POS solo los ofrece como sugerencias en el formulario:
si el cotizador no responde, el campo sigue funcionando como texto libre.
"""
import logging
from urllib import parse

from django.core.cache import cache

logger = logging.getLogger(__name__)

CLAVE_CACHE = "cotizador:articulos"
DURACION_OK = 600  # 10 minutos
DURACION_ERROR = 60


def _url_articulos():
    from apps.ventas.integracion_analizador import _configuracion

    partes, _ = _configuracion()
    ruta = partes.path.rstrip("/") + "/api/integracion/articulos"
    return parse.urlunsplit((partes.scheme, partes.netloc, ruta, "", ""))


def listar_articulos():
    """Nombres de los artículos del cotizador (lista vacía si no está disponible)."""
    articulos = cache.get(CLAVE_CACHE)
    if articulos is not None:
        return articulos
    from apps.ventas import integracion_analizador as analizador

    try:
        status, data = analizador._solicitar("GET", _url_articulos())
        nombres = data.get("articulos") if 200 <= status < 300 else None
        if not isinstance(nombres, list):
            raise ValueError(f"respuesta HTTP {status} sin articulos")
        articulos = sorted(
            {str(n).strip()[:120] for n in nombres if isinstance(n, str) and n.strip()},
            key=str.lower,
        )
        cache.set(CLAVE_CACHE, articulos, DURACION_OK)
    except Exception as exc:  # noqa: BLE001 - el formulario nunca debe caerse por esto
        logger.warning("No se pudo leer los artículos del cotizador: %s", exc)
        articulos = []
        cache.set(CLAVE_CACHE, articulos, DURACION_ERROR)
    return articulos
