"""Servicios transaccionales del módulo de ventas."""
import logging
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from . import integracion_analizador, integraciones
from .carrito import armar_lineas, modelo_producto, normalizar_items
from .descuentos import cotizar
from .excepciones import (
    CarritoInvalido,
    MotivoObligatorio,
    PagoInvalido,
    ReglaPendiente,
    SinPermiso,
    TicketInvalido,
    TicketYaVendido,
    VentaYaAnulada,
)
from .models import DetalleVenta, Pago, Venta
from .pricing import normalizar_monto_descuento, normalizar_porcentaje
from .validacion import normalizar_documento

ADMIN = "admin"
MEDIOS = {m.value for m in Pago.Medio}
MAX_MONTO = Decimal("999999999")

logger = logging.getLogger(__name__)


def es_admin(usuario):
    return getattr(usuario, "rol", None) == ADMIN


def _monto(valor):
    """Importe entero positivo en pesos, como Decimal."""
    if isinstance(valor, bool):
        raise PagoInvalido("Monto inválido")
    try:
        monto = Decimal(str(valor).strip())
    except (InvalidOperation, ValueError):
        raise PagoInvalido("Monto inválido") from None
    if not monto.is_finite() or monto <= 0 or monto != monto.to_integral_value():
        raise PagoInvalido("Monto inválido")
    if monto > MAX_MONTO:
        raise PagoInvalido("Monto inválido")
    return monto


def resolver_pagos(pagos, total):
    """Valida los pagos recibidos y calcula lo aplicado y el vuelto.

    Cada pago es ``{"medio": ..., "monto": ...}`` y, para el POS no
    integrado, opcionalmente ``{"tipo_tarjeta": "debito"|"credito"|"prepago",
    "codigo_autorizacion": "..."}`` (solo con medio ``tarjeta``: es lo que el
    cajero copia del voucher del terminal externo). En efectivo, ``monto`` es
    el dinero ENTREGADO por el cliente; en tarjeta y transferencia es lo
    cobrado.

    * Tarjeta y transferencia no generan vuelto: en conjunto no pueden superar
      el total.
    * El efectivo cubre el resto; si entrega más de lo necesario, la diferencia
      es el vuelto. Varias líneas de efectivo se suman en un solo pago.

    Devuelve una lista de ``(medio, monto, monto_entregado | None,
    tipo_tarjeta, codigo_autorizacion)``.
    """
    if total == 0 and pagos == []:
        return []
    if not isinstance(pagos, list) or not pagos:
        raise PagoInvalido("Debes registrar al menos un pago")

    efectivo = Decimal("0")
    otros = []
    for pago in pagos:
        if not isinstance(pago, dict):
            raise PagoInvalido("Pago inválido")
        medio = pago.get("medio")
        if medio not in MEDIOS:
            raise PagoInvalido("Medio de pago inválido")
        monto = _monto(pago.get("monto"))

        tipo_tarjeta = pago.get("tipo_tarjeta") or ""
        if tipo_tarjeta not in ("", *[t.value for t in Pago.TipoTarjeta]):
            raise PagoInvalido("Tipo de tarjeta inválido")
        if tipo_tarjeta and medio != Pago.Medio.TARJETA:
            raise PagoInvalido("El tipo de tarjeta solo aplica a pagos con tarjeta")
        codigo = str(pago.get("codigo_autorizacion") or "").strip()
        if len(codigo) > 30:
            raise PagoInvalido("El código de autorización es demasiado largo")
        if codigo and medio == Pago.Medio.EFECTIVO:
            raise PagoInvalido("El código de autorización solo aplica a pagos con tarjeta")

        if medio == Pago.Medio.EFECTIVO:
            efectivo += monto
        else:
            otros.append((medio, monto, tipo_tarjeta, codigo))

    suma_otros = sum((m for _, m, _, _ in otros), Decimal("0"))
    if suma_otros > total:
        raise PagoInvalido("Los pagos con tarjeta o transferencia superan el total")
    pendiente = total - suma_otros

    if efectivo == 0:
        if suma_otros != total:
            raise PagoInvalido("Pago insuficiente")
        return [
            (medio, monto, None, tipo, codigo)
            for medio, monto, tipo, codigo in otros
        ]

    if pendiente == 0:
        raise PagoInvalido("El pago en efectivo no es necesario")
    if efectivo < pendiente:
        raise PagoInvalido("Pago insuficiente")

    resultado = [
        (medio, monto, None, tipo, codigo)
        for medio, monto, tipo, codigo in otros
    ]
    resultado.append((Pago.Medio.EFECTIVO, pendiente, efectivo, "", ""))
    return resultado


def _descontar_stock(cantidades):
    """Descuenta stock con los productos ya bloqueados (orden ascendente de ID).

    Inventario no expone un servicio para esto, así que se actualiza
    ``Producto.stock_actual`` con una expresión atómica; el CHECK
    ``stock_actual >= 0`` de la base es la última defensa.
    """
    Producto = modelo_producto()
    for pid in sorted(cantidades):
        Producto.objects.filter(pk=pid).update(
            stock_actual=F("stock_actual") - cantidades[pid]
        )


def _reponer_stock(cantidades):
    Producto = modelo_producto()
    for pid in sorted(cantidades):
        Producto.objects.filter(pk=pid).update(
            stock_actual=F("stock_actual") + cantidades[pid]
        )


def crear_venta(usuario, items, pagos, descuento_pct=0, documento=None,
                descuento_monto=None, nota="", descuento_general_id=None,
                sin_descuento_ids=None, ticket_codigo=None):
    """Registra una venta completa de forma atómica.

    1. Valida la forma del carrito, el descuento (% o monto fijo, excluyentes
       entre sí) y el documento (boleta por defecto; factura exige RUT
       módulo 11 + datos del receptor).
    2. Bloquea los productos con ``select_for_update()`` ordenados por ID
       (evita deadlocks) y vuelve a validar existencia, estado y stock.
    3. Calcula totales (el descuento nunca supera el subtotal) y valida pagos.
    4. Crea Venta, DetalleVenta y Pago, y descuenta el stock.
    Cualquier error revierte todo. Las notificaciones (pantalla y ticket del
    analizador) se ejecutan solo después del commit; un fallo del analizador
    deja la notificación pendiente sin revertir la venta.
    """
    cantidades = normalizar_items(items)
    if not cantidades:
        raise CarritoInvalido("El carrito está vacío")

    ticket = ""
    if ticket_codigo not in (None, ""):
        try:
            ticket = integracion_analizador.normalizar_codigo(ticket_codigo)
        except integracion_analizador.CodigoTicketInvalido:
            raise TicketInvalido("El código del ticket no es válido") from None

    pct = normalizar_porcentaje(descuento_pct)
    monto = (
        normalizar_monto_descuento(descuento_monto)
        if descuento_monto not in (None, "", 0, "0")
        else Decimal("0")
    )
    if (pct > 0 or monto > 0) and not es_admin(usuario):
        raise SinPermiso("Solo un administrador puede aplicar descuentos")

    documento = normalizar_documento(documento)
    nota = (str(nota) if nota is not None else "").strip()[:280]

    with transaction.atomic():
        if ticket:
            # La restricción única de la base es la última defensa ante dos cajas
            # que intenten vender el mismo ticket al mismo tiempo.
            if Venta.objects.filter(codigo_ticket=ticket).exists():
                raise TicketYaVendido(
                    "El ticket del analizador ya está asociado a otra venta"
                )

        Producto = modelo_producto()
        bloqueados = {
            p.pk: p
            for p in Producto.objects.select_for_update()
            .filter(pk__in=cantidades)
            .order_by("pk")
        }
        lineas = armar_lineas(cantidades, bloqueados)  # revalida stock bajo bloqueo

        lineas, totales = cotizar(
            lineas,
            pct,
            descuento_monto=monto or None,
            descuento_general_id=descuento_general_id,
            sin_descuento_ids=sin_descuento_ids,
        )
        if totales.iva_pendiente:
            raise ReglaPendiente("La regla de IVA aún no está definida")

        pagos_resueltos = resolver_pagos(pagos, totales.total)

        venta = Venta.objects.create(
            vendedor=usuario,
            subtotal=totales.subtotal,
            descuento=totales.descuento,
            iva=totales.iva,
            total=totales.total,
            nota=nota,
            tipo_documento=documento["tipo_documento"],
            rut_receptor=documento["rut_receptor"],
            razon_social=documento["razon_social"],
            giro=documento["giro"],
            direccion_receptor=documento["direccion_receptor"],
            codigo_ticket=ticket,
            ticket_notificacion=(
                Venta.NotificacionTicket.PENDIENTE
                if ticket
                else Venta.NotificacionTicket.NO_APLICA
            ),
        )
        DetalleVenta.objects.bulk_create(
            [
                DetalleVenta(
                    venta=venta,
                    producto=linea.producto,
                    cantidad=linea.cantidad,
                    precio_unitario=linea.precio_unitario,
                    subtotal=linea.subtotal,
                    descuento=linea.descuento,
                    descuento_porcentaje=linea.descuento_porcentaje,
                    descuento_nombre=linea.descuento_nombre,
                )
                for linea in lineas
            ]
        )
        Pago.objects.bulk_create(
            [
                Pago(
                    venta=venta,
                    medio=medio,
                    monto=monto,
                    monto_entregado=entregado,
                    tipo_tarjeta=tipo_tarjeta,
                    codigo_autorizacion=codigo,
                )
                for medio, monto, entregado, tipo_tarjeta, codigo in pagos_resueltos
            ]
        )
        _descontar_stock(cantidades)

        total = venta.total
        vuelto = venta.vuelto
        pagos = [
            {
                "medio": medio,
                "medio_display": Pago.Medio(medio).label,
                "monto": monto,
                "monto_entregado": entregado,
            }
            for medio, monto, entregado, _, _ in pagos_resueltos
        ]
        transaction.on_commit(
            lambda: integraciones.notificar_venta_finalizada(
                total, vuelto=vuelto, pagos=pagos
            )
        )
        if ticket:
            transaction.on_commit(
                lambda: notificar_ticket_venta(venta.pk, ticket)
            )
    return venta


def notificar_ticket_venta(venta_id, codigo):
    """Avisa al analizador que la venta ya fue cobrada.

    Nunca lanza: si la red o el servicio fallan, la venta local queda intacta y
    la notificación se marca como ``pendiente`` para reintentar después.
    """
    try:
        resultado = integracion_analizador.marcar_ticket_vendido(codigo, venta_id)
    except Exception:  # noqa: BLE001 - el analizador no puede romper la venta
        logger.exception(
            "No se pudo notificar el ticket %s para la venta %s", codigo, venta_id
        )
        Venta.objects.filter(pk=venta_id).update(
            aviso_cotizador=False,
            ticket_notificacion=Venta.NotificacionTicket.PENDIENTE,
            ticket_notificado_en=None,
        )
        return "pendiente"

    if resultado.confirmada:
        Venta.objects.filter(pk=venta_id).update(
            aviso_cotizador=True,
            ticket_notificacion=Venta.NotificacionTicket.CONFIRMADA,
            ticket_notificado_en=timezone.now(),
        )
        return "confirmada"

    logger.warning(
        "El analizador no confirmó el ticket %s para la venta %s: %s",
        codigo,
        venta_id,
        resultado.detalle,
    )
    Venta.objects.filter(pk=venta_id).update(
        aviso_cotizador=False,
        ticket_notificacion=Venta.NotificacionTicket.PENDIENTE,
        ticket_notificado_en=None,
    )
    return "pendiente"


def reintentar_ticket_venta(venta):
    """Reintenta la notificación de una venta ya registrada."""
    if not venta.codigo_ticket:
        raise TicketInvalido("La venta no tiene un ticket del cotizador")
    if venta.ticket_notificacion == Venta.NotificacionTicket.CONFIRMADA:
        return "confirmada"
    return notificar_ticket_venta(venta.pk, venta.codigo_ticket)


def anular_venta(venta, usuario, motivo, autorizador=None):
    """Anula por completo una venta y repone su stock, de forma atómica.

    Permitido para administradores directamente, o para vendedores si se suministra un
    administrador autorizador verificado.
    """
    admin_responsable = None
    if es_admin(usuario):
        admin_responsable = usuario
    elif autorizador and es_admin(autorizador):
        admin_responsable = autorizador
    else:
        raise SinPermiso("Solo un administrador (o vendedor con autorización de Administrador) puede anular ventas")

    motivo = (motivo or "").strip()
    if not motivo:
        raise MotivoObligatorio("El motivo de la anulación es obligatorio")

    with transaction.atomic():
        # Se bloquea la venta para que dos anulaciones simultáneas no repongan dos veces.
        venta = Venta.objects.select_for_update().get(pk=venta.pk)
        if venta.esta_anulada:
            raise VentaYaAnulada("La venta ya está anulada")

        cantidades = {}
        for d in venta.detalles.all():
            cantidades[d.producto_id] = cantidades.get(d.producto_id, 0) + d.cantidad

        # Bloqueo ordenado por ID, igual que en la venta.
        list(
            modelo_producto()
            .objects.select_for_update()
            .filter(pk__in=cantidades)
            .order_by("pk")
        )
        _reponer_stock(cantidades)

        venta.estado = Venta.Estado.ANULADA
        venta.motivo_anulacion = motivo
        venta.fecha_anulacion = timezone.now()
        venta.anulada_por = usuario
        venta.save(
            update_fields=["estado", "motivo_anulacion", "fecha_anulacion", "anulada_por"]
        )

        datos = {
            "venta_id": venta.pk,
            "total": str(venta.total),
            "motivo": motivo,
            "autorizado_por": admin_responsable.username if admin_responsable != usuario else None,
        }
        transaction.on_commit(
            lambda: integraciones.registrar_auditoria("venta_anulada", usuario, datos)
        )
    return venta
