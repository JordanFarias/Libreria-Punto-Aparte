"""Cliente del cotizador externo usando solo la librería estándar.

El POS consulta el ticket pendiente y, tras confirmar el cobro, avisa que la
orden fue vendida. La venta local nunca depende de este servicio: los fallos de
red se informan como notificación pendiente y se pueden reintentar.

El token vive exclusivamente en el servidor (``TOKEN_INTEGRACION``) y jamás se
devuelve al navegador.
"""
from __future__ import annotations

import json
import logging
import socket
from dataclasses import dataclass, field
from decimal import ROUND_FLOOR, Decimal, InvalidOperation
from urllib import error as urlerror
from urllib import parse
from urllib import request as urlrequest

from django.conf import settings
from django.db.models import Q

from .carrito import modelo_producto

logger = logging.getLogger(__name__)

MAX_CODIGO = 40
MAX_LINEAS = 100
MAX_CANTIDAD = 9999
MAX_RESPUESTA = 1_000_000
TIMEOUT_COTIZADOR = 8


class ErrorAnalizador(Exception):
    """Base de los errores controlados de la integración."""


class AnalizadorNoConfigurado(ErrorAnalizador):
    """Falta la URL o el token del analizador."""


class CodigoTicketInvalido(ErrorAnalizador):
    """El código recibido no tiene una forma válida."""


class TicketNoEncontrado(ErrorAnalizador):
    """El analizador no conoce el ticket (HTTP 404)."""


class TicketYaPagado(ErrorAnalizador):
    """El ticket ya no está pendiente (HTTP 409 o estado distinto)."""


class TicketInvalido(ErrorAnalizador):
    """La respuesta del analizador no cumple el contrato."""


class AnalizadorNoAutorizado(ErrorAnalizador):
    """El analizador rechazó el token configurado."""


class AnalizadorNoDisponible(ErrorAnalizador):
    """Timeout, error de red o respuesta 5xx del analizador."""


@dataclass(frozen=True)
class IncidenciaTicket:
    sku: str = ""
    codigo_barras: str = ""
    cantidad: int = 0
    detalle: str = ""

    def a_dict(self):
        return {
            "sku": self.sku,
            "codigo_barras": self.codigo_barras,
            "cantidad": self.cantidad,
            "detalle": self.detalle,
        }


@dataclass
class TicketImportado:
    numero_ticket: str
    estado: str
    total_cotizado: str | None
    items: list[dict] = field(default_factory=list)
    incidencias: list[dict] = field(default_factory=list)

    def a_dict(self):
        return {
            "numero_ticket": self.numero_ticket,
            "estado": self.estado,
            "total_cotizado": self.total_cotizado,
            "items": self.items,
            "incidencias": self.incidencias,
        }


@dataclass(frozen=True)
class ResultadoNotificacion:
    confirmada: bool
    estado: str
    detalle: str = ""


def normalizar_codigo(codigo):
    """Normaliza el código del ticket: sin extremos, sin espacios dobles, mayúsculas."""
    if not isinstance(codigo, str):
        raise CodigoTicketInvalido("El código de ticket no es válido.")
    texto = codigo.strip()
    if any(ord(caracter) < 32 or ord(caracter) == 127 for caracter in texto):
        raise CodigoTicketInvalido("El código de ticket no es válido.")
    texto = " ".join(texto.split())
    if not texto or len(texto) > MAX_CODIGO:
        raise CodigoTicketInvalido("El código de ticket no es válido.")
    return texto.upper()


def _configuracion():
    url = (getattr(settings, "URL_COTIZADOR", "") or "").strip()
    token = (getattr(settings, "TOKEN_INTEGRACION", "") or "").strip()
    if not url or not token:
        raise AnalizadorNoConfigurado(
            "La integración con el Analizador de Listas no está configurada."
        )
    partes = parse.urlsplit(url)
    if (
        partes.scheme not in ("http", "https")
        or not partes.netloc
        or partes.username
        or partes.password
    ):
        raise AnalizadorNoConfigurado("La URL del analizador no es válida.")
    return partes, token


def _url_orden(codigo, sufijo=""):
    partes, _ = _configuracion()
    ruta = (
        partes.path.rstrip("/")
        + "/api/integracion/ordenes/"
        + parse.quote(codigo, safe="")
        + "/"
    )
    if sufijo:
        ruta += sufijo if sufijo.endswith("/") else sufijo + "/"
    return parse.urlunsplit((partes.scheme, partes.netloc, ruta, "", ""))


def _abrir_solicitud(solicitud, timeout):
    """Punto único de red; las pruebas lo reemplazan para no salir a internet."""
    return urlrequest.urlopen(solicitud, timeout=timeout)


def _leer(respuesta):
    datos = respuesta.read(MAX_RESPUESTA + 1)
    if len(datos) > MAX_RESPUESTA:
        raise TicketInvalido("La respuesta del analizador es demasiado grande.")
    return datos


def _detalle(data, por_defecto):
    valor = data.get("detalle") if isinstance(data, dict) else None
    if isinstance(valor, str) and valor.strip():
        return valor.strip()[:300]
    return por_defecto


def _solicitar(metodo, url, payload=None):
    """Ejecuta la solicitud y devuelve ``(status, json_dict)``.

    Los errores HTTP no lanzan aquí: se traducen en ``obtener_ticket`` y
    ``marcar_ticket_vendido`` para poder leer el campo ``detalle`` del JSON.
    """
    _, token = _configuracion()
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "LibreriaPuntoAparte-POS/1.0",
    }
    cuerpo = None
    if payload is not None:
        cuerpo = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"

    solicitud = urlrequest.Request(url, data=cuerpo, headers=headers, method=metodo)
    try:
        with _abrir_solicitud(solicitud, timeout=TIMEOUT_COTIZADOR) as respuesta:
            status = getattr(respuesta, "status", None) or respuesta.getcode()
            datos = _leer(respuesta)
    except urlerror.HTTPError as exc:
        status = exc.code
        try:
            datos = _leer(exc)
        except Exception:  # noqa: BLE001 - el cuerpo del error es opcional
            datos = b""
    except (urlerror.URLError, socket.timeout, TimeoutError, OSError) as exc:
        logger.warning(
            "No se pudo conectar con el analizador (%s): %s",
            url,
            type(exc).__name__,
        )
        raise AnalizadorNoDisponible(
            "No se pudo conectar con el Analizador de Listas."
        ) from None

    texto = datos.decode("utf-8", errors="replace").strip()
    if texto:
        try:
            data = json.loads(texto)
        except ValueError:
            data = None
    else:
        data = {}
    if not isinstance(data, dict):
        data = {"detalle": texto[:300]} if texto else {}
    return status, data


def _validar_status(status, data):
    if 200 <= status < 300:
        return
    if status in (401, 403):
        logger.error("El cotizador rechazó el token configurado (HTTP %s).", status)
        raise AnalizadorNoAutorizado(
            _detalle(data, "No se pudo autenticar con el cotizador externo.")
        )
    if status == 404:
        raise TicketNoEncontrado(
            _detalle(data, "El ticket no existe en el Analizador de Listas.")
        )
    if status == 409:
        raise TicketYaPagado(
            _detalle(data, "El ticket ya fue pagado o no está pendiente.")
        )
    if status == 400:
        raise TicketInvalido(
            _detalle(data, "El Analizador de Listas rechazó la solicitud.")
        )
    logger.warning("El analizador respondió HTTP %s.", status)
    raise AnalizadorNoDisponible(
        "El Analizador de Listas no está disponible en este momento."
    )


def _texto_monto(valor):
    if valor is None or isinstance(valor, bool):
        return None
    try:
        numero = Decimal(str(valor).strip())
    except (InvalidOperation, ValueError):
        return None
    if not numero.is_finite():
        return None
    return str(numero.to_integral_value(rounding=ROUND_FLOOR))


def _lineas_del_ticket(codigo, data):
    if not isinstance(data, dict):
        raise TicketInvalido("El analizador devolvió una respuesta inválida.")
    numero = data.get("numero_ticket")
    if not isinstance(numero, str) or normalizar_codigo(numero) != codigo:
        raise TicketInvalido("El analizador devolvió un ticket inválido.")
    estado = str(data.get("estado") or "").strip().upper()
    if estado != "PENDIENTE":
        raise TicketYaPagado("El ticket no está pendiente (puede que ya haya sido pagado).")

    items = data.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_LINEAS:
        raise TicketInvalido("El ticket no contiene líneas válidas.")

    lineas = []
    for item in items:
        if not isinstance(item, dict):
            raise TicketInvalido("El ticket contiene una línea inválida.")
        cantidad = item.get("cantidad")
        if (
            isinstance(cantidad, bool)
            or not isinstance(cantidad, int)
            or not 1 <= cantidad <= MAX_CANTIDAD
        ):
            raise TicketInvalido("El ticket contiene una cantidad inválida.")
        sku = str(item.get("sku") or "").strip()
        codigo_barras = str(
            item.get("codigo_barras") or item.get("barcode") or ""
        ).strip()
        nombre = str(item.get("nombre") or item.get("name") or "").strip()
        if not sku and not codigo_barras and not nombre:
            raise TicketInvalido("El ticket contiene un producto sin identificador.")
        lineas.append(
            {
                "sku": sku,
                "codigo_barras": codigo_barras,
                "nombre": nombre,
                "cantidad": cantidad,
            }
        )
    return estado, lineas


def _productos_por_identificadores(lineas):
    """Carga en pocas consultas todos los productos que podrían coincidir."""
    Producto = modelo_producto()
    skus = {linea["sku"] for linea in lineas if linea["sku"]}
    codigos = {linea["codigo_barras"] for linea in lineas if linea["codigo_barras"]}
    nombres = {
        linea["nombre"].lower()
        for linea in lineas
        if linea["nombre"] and not linea["sku"] and not linea["codigo_barras"]
    }

    productos = []
    consulta = Q()
    if skus:
        consulta |= Q(sku__in=skus)
    if codigos:
        consulta |= Q(codigo_barras__in=codigos)
    if consulta:
        productos.extend(Producto.objects.filter(consulta))

    if nombres:
        consulta_nombres = Q()
        for nombre in sorted(nombres):
            consulta_nombres |= Q(nombre__iexact=nombre)
        productos.extend(Producto.objects.filter(consulta_nombres))

    # Un producto puede aparecer por SKU y por nombre: se deduplica por PK.
    return {producto.pk: producto for producto in productos}.values()


def _mapear_ticket(codigo, data):
    estado, lineas = _lineas_del_ticket(codigo, data)
    productos = list(_productos_por_identificadores(lineas))

    por_sku = {producto.sku: producto for producto in productos if producto.sku}
    por_codigo = {
        producto.codigo_barras: producto
        for producto in productos
        if producto.codigo_barras
    }
    por_nombre = {}
    for producto in productos:
        por_nombre.setdefault(producto.nombre.strip().lower(), []).append(producto)

    incidencias = []
    acumulado = {}

    for linea in lineas:
        sku = linea["sku"]
        codigo_barras = linea["codigo_barras"]
        cantidad = linea["cantidad"]
        por_sku_encontrado = por_sku.get(sku) if sku else None
        por_codigo_encontrado = por_codigo.get(codigo_barras) if codigo_barras else None

        if (
            por_sku_encontrado
            and por_codigo_encontrado
            and por_sku_encontrado.pk != por_codigo_encontrado.pk
        ):
            incidencias.append(
                IncidenciaTicket(
                    sku=sku,
                    codigo_barras=codigo_barras,
                    cantidad=cantidad,
                    detalle="El SKU y el código de barras apuntan a productos distintos.",
                )
            )
            continue

        producto = por_sku_encontrado or por_codigo_encontrado
        if producto is None and linea["nombre"] and not sku and not codigo_barras:
            coincidencias = por_nombre.get(linea["nombre"].lower(), [])
            if len(coincidencias) == 1:
                producto = coincidencias[0]
            elif len(coincidencias) > 1:
                incidencias.append(
                    IncidenciaTicket(
                        sku=sku,
                        codigo_barras=codigo_barras,
                        cantidad=cantidad,
                        detalle="El nombre coincide con más de un producto del POS.",
                    )
                )
                continue

        if producto is None:
            incidencias.append(
                IncidenciaTicket(
                    sku=sku,
                    codigo_barras=codigo_barras,
                    cantidad=cantidad,
                    detalle="No existe coincidencia exacta en el inventario del POS.",
                )
            )
            continue
        if not producto.activo:
            incidencias.append(
                IncidenciaTicket(
                    sku=sku or producto.sku,
                    codigo_barras=codigo_barras or (producto.codigo_barras or ""),
                    cantidad=cantidad,
                    detalle="El producto está inactivo en el POS.",
                )
            )
            continue

        actual = acumulado.setdefault(
            producto.pk,
            {
                "producto": producto,
                "cantidad": 0,
                "sku": producto.sku,
                "codigo_barras": producto.codigo_barras or "",
            },
        )
        actual["cantidad"] += cantidad

    items = []
    for producto_id in acumulado:
        entrada = acumulado[producto_id]
        producto = entrada["producto"]
        cantidad = entrada["cantidad"]
        if cantidad > MAX_CANTIDAD:
            incidencias.append(
                IncidenciaTicket(
                    sku=entrada["sku"],
                    codigo_barras=entrada["codigo_barras"],
                    cantidad=cantidad,
                    detalle=f"La cantidad supera el máximo permitido ({MAX_CANTIDAD}).",
                )
            )
            continue
        if cantidad > producto.stock_actual:
            incidencias.append(
                IncidenciaTicket(
                    sku=entrada["sku"],
                    codigo_barras=entrada["codigo_barras"],
                    cantidad=cantidad,
                    detalle=f"Stock insuficiente: hay {producto.stock_actual}.",
                )
            )
            continue
        precio = producto.precio_venta
        items.append(
            {
                "producto_id": producto.pk,
                "sku": producto.sku,
                "nombre": producto.nombre,
                "cantidad": cantidad,
                "precio": str(precio),
                "subtotal": str(precio * cantidad),
                "stock": producto.stock_actual,
            }
        )

    items.sort(key=lambda item: (item["nombre"].lower(), item["producto_id"]))
    return TicketImportado(
        numero_ticket=codigo,
        estado=estado,
        total_cotizado=_texto_monto(data.get("total_cotizado")),
        items=items,
        incidencias=[incidencia.a_dict() for incidencia in incidencias],
    )


def obtener_ticket(codigo):
    """Consulta un ticket pendiente y lo cruza con el inventario local.

    Devuelve :class:`TicketImportado`. Solo incluye en ``items`` los productos
    activos con stock suficiente; el resto se informa en ``incidencias``.
    """
    codigo = normalizar_codigo(codigo)
    url = _url_orden(codigo)
    status, data = _solicitar("GET", url)
    _validar_status(status, data)
    return _mapear_ticket(codigo, data)


def marcar_ticket_vendido(codigo, venta_id):
    """Notifica al analizador que el ticket fue vendido con ``venta_id``.

    No revierte nada: el llamador decide qué hacer con un fallo (dejar la
    notificación pendiente y permitir reintento).
    """
    codigo = normalizar_codigo(codigo)
    if isinstance(venta_id, bool):
        raise TicketInvalido("El identificador de venta no es válido.")
    try:
        venta_id = int(venta_id)
    except (TypeError, ValueError):
        raise TicketInvalido("El identificador de venta no es válido.") from None
    if venta_id < 1:
        raise TicketInvalido("El identificador de venta no es válido.")

    url = _url_orden(codigo, "vendida/")
    status, data = _solicitar("POST", url, {"venta_id": venta_id})

    if 200 <= status < 300:
        estado = str(data.get("estado") or "").strip().upper()
        devuelto = data.get("venta_id")
        if estado == "PAGADA" and str(devuelto) == str(venta_id):
            return ResultadoNotificacion(True, "confirmada")
        return ResultadoNotificacion(
            False,
            "pendiente",
            "El analizador no confirmó la venta (respuesta incompleta).",
        )

    if status == 409:
        estado = str(data.get("estado") or "").strip().upper()
        if estado == "PAGADA" and str(data.get("venta_id")) == str(venta_id):
            return ResultadoNotificacion(True, "confirmada")
        raise TicketYaPagado(
            _detalle(data, "El ticket ya fue vendido o no está pendiente.")
        )

    _validar_status(status, data)
    return ResultadoNotificacion(
        False,
        "pendiente",
        "No se pudo confirmar la venta con el analizador.",
    )
