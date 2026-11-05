"""Servicios de la pantalla dual.

Mantiene el estado publico que ve el cliente y lo difunde por el canal de
Channels. El estado vive en memoria porque la caja usa un unico proceso.
"""
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)

GRUPO_CLIENTE = "pantalla_cliente"
TIPO_MENSAJE = "pantalla.mensaje"

_estado_actual = {"tipo": "reposo"}


def estado_actual():
    """Copia del ultimo mensaje publicado hacia la pantalla del cliente."""
    return dict(_estado_actual)


def fijar_estado(mensaje):
    """Actualiza el estado sin enviarlo por el canal."""
    global _estado_actual
    _estado_actual = dict(mensaje)


def _enviar_al_grupo(mensaje):
    layer = get_channel_layer()
    if layer is None:
        logger.warning("No hay channel layer configurado para la pantalla")
        return False
    try:
        async_to_sync(layer.group_send)(
            GRUPO_CLIENTE,
            {"type": TIPO_MENSAJE, "mensaje": mensaje},
        )
        return True
    except Exception:  # noqa: BLE001 - la pantalla no puede romper la caja
        logger.exception("No se pudo publicar el mensaje %s en la pantalla", mensaje)
        return False


def publicar(mensaje):
    """Fija el estado y lo envia a todas las pantallas conectadas."""
    fijar_estado(mensaje)
    return _enviar_al_grupo(mensaje)


def notificar_venta_finalizada(total):
    """Avisa a la pantalla del cliente que la venta termino."""
    return publicar({"tipo": "gracias", "total": int(total)})


def notificar_reposo():
    """Vuelve la pantalla al estado de reposo."""
    return publicar({"tipo": "reposo"})
