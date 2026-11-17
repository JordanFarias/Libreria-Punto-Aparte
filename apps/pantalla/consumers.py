"""Consumers WebSocket de la pantalla dual."""
import logging

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from apps.usuarios.permisos import ADMIN, VENDEDOR
from apps.ventas.carrito import armar_lineas, modelo_producto, normalizar_items
from apps.ventas.descuentos import cotizar
from apps.ventas.excepciones import (
    CarritoInvalido,
    DescuentoInvalido,
    ReglaPendiente,
    StockInsuficiente,
)
from apps.ventas.pricing import normalizar_monto_descuento, normalizar_porcentaje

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
        if tipo == "pausada":
            # El cajero pausó la venta para atender a otro cliente.
            await self._publicar({
                "tipo": "pausada",
                "n_items": int(content.get("n_items") or 0),
                "hora": str(content.get("hora") or ""),
            })
            return
        if tipo != "carrito":
            await self._error("Mensaje invalido")
            return

        try:
            payload = await self._armar_payload(
                content.get("items"),
                descuento_pct=content.get("descuento_pct", 0),
                descuento_monto=content.get("descuento_monto"),
                usuario=self.scope.get("user"),
                descuento_general_id=content.get("descuento_general_id"),
                sin_descuento_ids=content.get("sin_descuento_ids"),
            )
        except (CarritoInvalido, StockInsuficiente, ReglaPendiente,
                DescuentoInvalido) as exc:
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
    def _armar_payload(self, items, descuento_pct=0, descuento_monto=None,
                       usuario=None, descuento_general_id=None, sin_descuento_ids=None):
        cantidades = normalizar_items(items or [])
        if not cantidades:
            return {"tipo": "reposo"}

        pct = normalizar_porcentaje(descuento_pct)
        monto = (
            normalizar_monto_descuento(descuento_monto)
            if descuento_monto not in (None, "", 0, "0")
            else None
        )
        if (pct > 0 or (monto is not None and monto > 0)) and getattr(
            usuario, "rol", None
        ) != ADMIN:
            raise DescuentoInvalido("Solo un administrador puede aplicar descuentos")

        productos = {
            p.pk: p
            for p in modelo_producto()
            .objects.filter(pk__in=cantidades, activo=True)
            .order_by("pk")
        }
        lineas = armar_lineas(cantidades, productos)
        lineas, totales = cotizar(
            lineas, pct, descuento_monto=monto,
            descuento_general_id=descuento_general_id, sin_descuento_ids=sin_descuento_ids,
        )
        if totales.iva_pendiente:
            raise ReglaPendiente("La regla de IVA aun no esta definida")

        return {
            "tipo": "carrito",
            "estado": "activa",
            "items": [
                {
                    "nombre": linea.producto.nombre,
                    "foto_url": _url_imagen(linea.producto),
                    "cantidad": linea.cantidad,
                    "precio": int(linea.precio_unitario),
                    "descuento": int(linea.descuento),
                    "descuento_porcentaje": str(linea.descuento_porcentaje),
                    "descuento_nombre": linea.descuento_nombre,
                    "subtotal": int(linea.total),
                }
                for linea in lineas
            ],
            "subtotal": int(totales.subtotal),
            "descuento": int(totales.descuento),
            "neto": int(totales.total - totales.iva),
            "iva": int(totales.iva),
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
