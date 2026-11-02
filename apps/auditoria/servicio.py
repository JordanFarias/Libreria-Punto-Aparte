"""
Servicio de registro de auditoría en MongoDB.
Incluye corte de circuito (circuit breaker) y sanitización estricta de contraseñas.
"""
import logging
import time
from datetime import datetime, timezone

from apps.auditoria.mongo import get_db

logger = logging.getLogger(__name__)

# Control del corte de circuito
_CIRCUITO_ABIERTO_HASTA = 0
_SEGUNDOS_CORTE = 30


def registrar_evento(tipo: str, usuario=None, detalle: dict = None, ip: str = None) -> bool:
    """
    Registra un evento de auditoría en la colección 'auditoria' de MongoDB.

    Retorna True si el evento fue guardado, o False si MongoDB no está disponible
    o si el circuito de reintento está abierto. Nunca levanta excepciones a la app.
    """
    global _CIRCUITO_ABIERTO_HASTA

    ahora_ts = time.time()
    if ahora_ts < _CIRCUITO_ABIERTO_HASTA:
        # El circuito está abierto: MongoDB falló recientemente, omitir llamada
        logger.debug(
            "Circuito de auditoría abierto. Se omite registro del evento '%s'.", tipo
        )
        return False

    detalle = detalle or {}
    detalle_limpio = {}
    # Sanitización: jamás registrar contraseñas ni datos sensibles
    for k, v in detalle.items():
        k_lower = str(k).lower()
        if any(sec in k_lower for sec in ("password", "clave", "contrasena", "contraseña", "secret", "token")):
            continue
        detalle_limpio[k] = v

    # Estructura del usuario
    user_info = None
    if usuario and hasattr(usuario, "is_authenticated"):
        if usuario.is_authenticated:
            user_info = {
                "id": getattr(usuario, "id", None),
                "username": getattr(usuario, "username", str(usuario)),
                "rol": getattr(usuario, "rol", ""),
            }
    elif isinstance(usuario, dict):
        user_info = usuario
    elif usuario is not None:
        user_info = {"id": None, "username": str(usuario)}

    documento = {
        "tipo": str(tipo),
        "usuario": user_info,
        "fecha": datetime.now(timezone.utc),
        "detalle": detalle_limpio,
        "ip": ip,
    }

    try:
        db = get_db()
        if db is None:
            _CIRCUITO_ABIERTO_HASTA = time.time() + _SEGUNDOS_CORTE
            logger.warning(
                "MongoDB inaccesible al registrar evento '%s'. Circuito abierto por %ds.",
                tipo,
                _SEGUNDOS_CORTE,
            )
            return False

        db.auditoria.insert_one(documento)
        return True
    except Exception as exc:
        _CIRCUITO_ABIERTO_HASTA = time.time() + _SEGUNDOS_CORTE
        logger.warning(
            "Fallo al registrar evento '%s' en MongoDB: %s. Circuito abierto por %ds.",
            tipo,
            exc,
            _SEGUNDOS_CORTE,
        )
        return False


def reiniciar_circuito():
    """Restablece el estado del corte de circuito (usado en tests)."""
    global _CIRCUITO_ABIERTO_HASTA
    _CIRCUITO_ABIERTO_HASTA = 0


def esta_circuito_abierto() -> bool:
    """Indica si el circuito de corte está actualmente activo."""
    return time.time() < _CIRCUITO_ABIERTO_HASTA
