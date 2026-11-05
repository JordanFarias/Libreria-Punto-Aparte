"""Consumers WebSocket de la pantalla dual."""
import logging

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from apps.usuarios.permisos import ADMIN, VENDEDOR
from apps.ventas.carrito import armar_lineas, modelo_producto, normalizar_items
from apps.ventas.excepciones import CarritoInvalido, ReglaPendiente, StockInsuficiente
from apps.ventas.pricing import calcular_totales

from . import servicios

logger = logging.getLogger(__name__)


def _es_local(scope):
    cliente = scope.get("client") or ()
    ip = cliente[0] if cliente else None
    return ip in {"127.0.0.1", "::1", "::ffff:127.0.0.1", "::ffff:7f00:1"}


def _url_imagen(producto):
    return producto.imagen.url if producto.imagen else None


class CajeroConsumer(AsyncJsonWebsocketConsumer):
    """Recibe el carrito del POS y lo publica hacia la pantalla del cliente."""

    async def connect(self):
        usuario = self.scope.get("user")
        if (
            not getattr(usuario, "is_authenticated", False)
            or getattr(usuario, "rol", None) not in (ADMIN, VENDEDOR)
        ):
            await self.close(code=4401)
            return
        await self.accept()

    async def receive_json(self, content, **kwargs):
        if not isinstance(content, dict):
            await self._error("Mensaje invalido")
            return

        tipo = content.get("tipo")
        if tipo == "cancelar":
            await self._publicar({"tipo": "reposo"})
            return
        if tipo != "carrito":
            await self._error("Mensaje invalido")
            return

        try:
            payload = await self._armar_payload(content.get("items"))
        except (CarritoInvalido, StockInsuficiente, ReglaPendiente) as exc:
            await self._error(str(exc))
            return
        except Exception:  # noqa: BLE001 - nunca cerrar el socket por un dato malo
            logger.exception("Error al armar el carrito para la pantalla")
            await self._error("No se pudo actualizar la pantalla")
            return

        await self._publicar(payload)

    async def _publicar(self, payload):
        servicios.fijar_estado(payload)
        await self.channel_layer.group_send(
            servicios.GRUPO_CLIENTE,
            {"type": servicios.TIPO_MENSAJE, "mensaje": payload},
        )

    async def _error(self, mensaje):
        await self.send_json({"tipo": "error", "mensaje": mensaje})

    @database_sync_to_async
    def _armar_payload(self, items):
        cantidades = normalizar_items(items or [])
        if not cantidades:
            return {"tipo": "reposo"}

        productos = {
            p.pk: p
            for p in modelo_producto()
            .objects.filter(pk__in=cantidades, activo=True)
            .order_by("pk")
        }
        lineas = armar_lineas(cantidades, productos)
        totales = calcular_totales((linea.subtotal for linea in lineas))
        if totales.iva_pendiente:
            raise ReglaPendiente("La regla de IVA aun no esta definida")

        return {
            "tipo": "carrito",
            "items": [
                {
                    "nombre": linea.producto.nombre,
                    "foto_url": _url_imagen(linea.producto),
                    "cantidad": linea.cantidad,
                    "precio": int(linea.precio_unitario),
                    "subtotal": int(linea.subtotal),
                }
                for linea in lineas
            ],
            "total": int(totales.total),
        }


class ClienteConsumer(AsyncJsonWebsocketConsumer):
    """Pantalla publica de solo lectura, restringida al equipo de la caja."""

    async def connect(self):
        if not _es_local(self.scope):
            await self.close(code=4403)
            return
        await self.channel_layer.group_add(
            servicios.GRUPO_CLIENTE, self.channel_name
        )
        await self.accept()
        await self.send_json(servicios.estado_actual())

    async def disconnect(self, code):
        await self.channel_layer.group_discard(
            servicios.GRUPO_CLIENTE, self.channel_name
        )

    async def receive_json(self, content, **kwargs):
        # La pantalla del cliente es de solo lectura: se ignoran sus mensajes.
        return

    async def pantalla_mensaje(self, event):
        await self.send_json(event["mensaje"])
