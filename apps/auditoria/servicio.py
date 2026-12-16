"""Servicio de registro de auditoría en PostgreSQL.

La escritura nunca interrumpe el flujo que la origina: si falla, el error se
registra en el log y se devuelve ``False``.
"""
import logging
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from .models import EventoAuditoria

logger = logging.getLogger(__name__)

_CLAVES_SENSIBLES = (
    "password",
    "clave",
    "contrasena",
    "contraseña",
    "secret",
    "token",
    "autorizacion",
)


def _valor_json(valor):
    """Convierte valores no serializables a tipos aceptados por JSONField."""
    if isinstance(valor, (str, int, float, bool)) or valor is None:
        return valor
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, UUID):
        return str(valor)
    if isinstance(valor, dict):
        return limpiar_detalle(valor)
    if isinstance(valor, (list, tuple, set)):
        return [_valor_json(item) for item in valor]
    return str(valor)


def limpiar_detalle(detalle):
    """Quita claves sensibles y normaliza el detalle para JSONField."""
    limpio = {}
    for clave, valor in (detalle or {}).items():
        clave_lower = str(clave).lower()
        if any(secreta in clave_lower for secreta in _CLAVES_SENSIBLES):
            continue
        limpio[str(clave)] = _valor_json(valor)
    return limpio


def _datos_usuario(usuario):
    """Devuelve (id, nombre, rol) del usuario que originó el evento."""
    if usuario is None:
        return None, "", ""
    if isinstance(usuario, dict):
        return (
            usuario.get("id"),
            str(usuario.get("username") or usuario.get("nombre") or ""),
            str(usuario.get("rol") or ""),
        )
    if getattr(usuario, "is_authenticated", False):
        return (
            getattr(usuario, "pk", None),
            getattr(usuario, "username", "") or str(usuario),
            str(getattr(usuario, "rol", "") or ""),
        )
    return None, str(usuario), ""


def registrar_evento(tipo: str, usuario=None, detalle: dict = None, ip: str = None) -> bool:
    """Guarda un evento de auditoría y devuelve ``True`` si se registró.

    Nunca levanta excepciones hacia el llamador: la auditoría es secundaria y
    no debe romper ventas, anulaciones, cierres de caja ni ajustes de precios.
    """
    usuario_id, usuario_nombre, usuario_rol = _datos_usuario(usuario)
    try:
        EventoAuditoria.objects.create(
            tipo=str(tipo)[:40],
            usuario_id=usuario_id,
            usuario_nombre=usuario_nombre[:150],
            usuario_rol=usuario_rol[:20],
            detalle=limpiar_detalle(detalle),
            ip=str(ip or "")[:45],
        )
        return True
    except Exception:  # noqa: BLE001 - la auditoría no puede romper el flujo
        logger.exception("No se pudo registrar el evento de auditoría '%s'", tipo)
        return False
