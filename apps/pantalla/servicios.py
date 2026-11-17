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


def notificar_venta_finalizada(total, vuelto=None, pagos=None):
    """Avisa a la pantalla del cliente que la venta termino.

    ``pagos`` es una lista de diccionarios legibles
    ``{"medio": ..., "monto": ..., "monto_entregado": ...}`` para el resumen
    del pago; ``vuelto`` es el efectivo devuelto (o ``None``).
    """
    datos = {"tipo": "gracias", "total": int(total)}
    if vuelto is not None:
        datos["vuelto"] = int(vuelto)
    if pagos:
        datos["pagos"] = [
            {
                "medio": pago.get("medio", ""),
                "medio_display": pago.get("medio_display", ""),
                "monto": int(pago.get("monto") or 0),
                "monto_entregado": (
                    int(pago["monto_entregado"])
                    if pago.get("monto_entregado") not in (None, "")
                    else None
                ),
            }
            for pago in pagos
        ]
    return publicar(datos)


def notificar_reposo():
    """Vuelve la pantalla al estado de reposo."""
    return publicar({"tipo": "reposo"})
