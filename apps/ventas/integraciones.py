"""Puntos de unión con piezas de otros integrantes.

Cada función de este archivo es un adaptador de UNA sola línea de integración:
cuando el equipo defina la pieza real, solo hay que cambiar aquí.
"""
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


def notificar_venta_finalizada(total, vuelto=None, pagos=None):
    """Avisa a la pantalla del cliente que la venta terminó.

    Se importa dentro de la función para evitar importaciones circulares con
    el módulo de pantalla. Un fallo de la pantalla nunca debe afectar la venta.
    """
    try:
        from apps.pantalla.servicios import notificar_venta_finalizada as notificar

        notificar(total, vuelto=vuelto, pagos=pagos)
    except Exception:  # noqa: BLE001 - la pantalla no puede romper la venta
        logger.exception("No se pudo notificar la venta a la pantalla (%s)", total)


def url_boleta(venta):
    """URL de reimpresión del documento de la venta (POS → api_boleta).

    ``api_boleta`` devuelve el documento emitido en JSON para el ticket 80mm
    del POS, así que sirve como boleta mientras el módulo de impresión del
    equipo no exista.
    """
    try:
        from django.urls import reverse

        return reverse("ventas:api_boleta", args=[venta.pk])
    except Exception:  # noqa: BLE001 - sin URL la venta sigue siendo válida
        return None


def registrar_auditoria(evento, usuario, datos):
    """Registra un evento en la auditoría (MongoDB, apps/auditoria/mongo.py).

    PENDIENTE: apps/auditoria solo expone ``get_db()``; no hay formato ni
    colección definidos. Se usa la colección ``auditoria`` con el documento
    ``{evento, usuario_id, usuario, fecha, datos}`` como formato PROVISIONAL.
    Un fallo de Mongo no debe deshacer una venta ya confirmada: se registra
    el error y se sigue.
    """
    try:
        from apps.auditoria.mongo import get_db

        get_db()["auditoria"].insert_one(
            {
                "evento": evento,
                "usuario_id": usuario.pk,
                "usuario": usuario.get_username(),
                "fecha": datetime.now(timezone.utc),
                "datos": datos,
            }
        )
    except Exception:  # noqa: BLE001 - la auditoría externa no puede romper la venta
        logger.exception("No se pudo registrar la auditoría del evento %s", evento)
