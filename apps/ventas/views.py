import json

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Prefetch
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_GET, require_POST

from apps.inventario.models import Categoria
from apps.usuarios.permisos import ADMIN, VENDEDOR, rol_requerido

from . import integracion_analizador, integraciones
from .carrito import buscar_productos, listar_catalogo, validar_items
from .descuentos import cotizar
from .excepciones import (
    CarritoInvalido,
    DescuentoInvalido,
    DocumentoInvalido,
    MotivoObligatorio,
    PagoInvalido,
    ReglaPendiente,
    SinPermiso,
    StockInsuficiente,
    TicketInvalido,
    TicketYaVendido,
    VentaYaAnulada,
)
from .models import Descuento, DetalleVenta, Venta
from .pricing import normalizar_monto_descuento, normalizar_porcentaje
from .services import (
    anular_venta,
    crear_venta,
    es_admin,
    reintentar_ticket_venta,
)

MENSAJE_DESCUENTO = "Solo un administrador puede aplicar descuentos"
LIMITE_CATALOGO = 60


def _dinero(valor):
    """Importes en pesos sin decimales, como texto (sin perder precisión)."""
    return None if valor is None else str(valor)


def _producto_json(p):
    foto = ""
    try:
        if p.imagen:
            foto = p.imagen.url
    except ValueError:
        foto = ""
    return {
        "id": p.pk,
        "sku": p.sku,
        "codigo_barras": p.codigo_barras,
        "nombre": p.nombre,
        "precio": _dinero(p.precio_venta),
        "stock": p.stock_actual,
        "stock_minimo": p.stock_minimo,
        "categoria_id": p.categoria_id,
        "categoria": p.categoria.nombre if p.categoria_id else "",
        "foto": foto,
    }


def _leer_json(request):
    try:
        datos = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return None
    return datos if isinstance(datos, dict) else None


def _error(mensaje, status, **extra):
    return JsonResponse({"error": mensaje, **extra}, status=status)


# ----------------------------------------------------------------- POS

@rol_requerido(ADMIN, VENDEDOR)
def pos(request):
    categorias = Categoria.objects.filter(activo=True).order_by("nombre")
    return render(
        request,
        "ventas/pos.html",
        {
            "puede_descontar": es_admin(request.user),
            "categorias": categorias,
            "descuentos_generales": Descuento.objects.filter(
                activo=True, tipo_aplicacion=Descuento.Tipo.GENERAL,
            ),
        },
    )


def _filtrar_por_categoria(productos, categoria_id):
    """Filtra la lista ya buscada por categoría (valida la entrada)."""
    if not str(categoria_id).isdigit():
        return productos, True
    cid = int(categoria_id)
    filtrados = [p for p in productos if p.categoria_id == cid]
    return filtrados, bool(filtrados)


@rol_requerido(ADMIN, VENDEDOR)
@require_GET
def api_buscar_producto(request):
    """Búsqueda para el POS: ``?q=...&categoria_id=...`` (ambos opcionales).

    * Con ``q``: escáner (código de barras/SKU exacto) o búsqueda por nombre.
    * Sin ``q``: catálogo para la grilla (opcionalmente de una categoría).
    """
    categoria_id = request.GET.get("categoria_id", "")
    termino = request.GET.get("q", "").strip()

    if termino:
        productos, exacto = buscar_productos(termino)
        if categoria_id:
            productos, exacto = _filtrar_por_categoria(productos, categoria_id)
    else:
        productos, exacto = listar_catalogo(
            categoria_id if str(categoria_id).isdigit() else None,
            limite=LIMITE_CATALOGO,
        )

    return JsonResponse(
        {"exacto": exacto, "resultados": [_producto_json(p) for p in productos]}
    )


@rol_requerido(ADMIN, VENDEDOR)
@require_POST
def api_calcular_carrito(request):
    """Valida el carrito en el servidor y devuelve líneas y totales.

    Cuerpo JSON: ``{"items": [{"producto_id": 1, "cantidad": 2}], "descuento_pct": "10"}``.
    El precio siempre sale de la base, nunca del cliente.
    """
    datos = _leer_json(request)
    if datos is None:
        return _error("Solicitud inválida", 400)

    try:
        pct = normalizar_porcentaje(datos.get("descuento_pct", 0))
        monto_raw = datos.get("descuento_monto")
        monto = (
            normalizar_monto_descuento(monto_raw)
            if monto_raw not in (None, "", 0, "0")
            else None
        )
        if ((pct > 0 or (monto is not None and monto > 0))
                and not es_admin(request.user)):
            return _error(MENSAJE_DESCUENTO, 403)
        lineas = validar_items(datos.get("items", []))
        lineas, totales = cotizar(
            lineas, pct, descuento_monto=monto,
            descuento_general_id=datos.get("descuento_general_id"),
            sin_descuento_ids=datos.get("sin_descuento_ids"),
        )
    except StockInsuficiente as exc:
        return _error(str(exc), 409, producto_id=exc.producto_id)
    except (CarritoInvalido, DescuentoInvalido) as exc:
        return _error(str(exc), 400)

    return JsonResponse(
        {
            "lineas": [
                {
                    "producto_id": linea.producto.pk,
                    "sku": linea.producto.sku,
                    "nombre": linea.producto.nombre,
                    "cantidad": linea.cantidad,
                    "precio_unitario": _dinero(linea.precio_unitario),
                    "subtotal": _dinero(linea.subtotal),
                    "stock": linea.producto.stock_actual,
                    "descuento": _dinero(linea.descuento),
                    "descuento_porcentaje": _dinero(linea.descuento_porcentaje),
                    "descuento_nombre": linea.descuento_nombre,
                    "descuento_omitido": linea.descuento_omitido,
                    "total": _dinero(linea.total),
                }
                for linea in lineas
            ],
            "subtotal": _dinero(totales.subtotal),
            "descuento": _dinero(totales.descuento),
            "iva": _dinero(totales.iva),
            "total": _dinero(totales.total),
            "iva_pendiente": totales.iva_pendiente,
        }
    )


@rol_requerido(ADMIN, VENDEDOR)
@require_GET
def api_consultar_ticket(request, codigo):
    """GET /ventas/api/tickets/<codigo>/ — consulta un ticket del analizador.

    El token del analizador queda siempre en el servidor. La respuesta incluye
    los productos disponibles y una lista de incidencias (inexistentes,
    inactivos o sin stock) para que el cajero decida antes de cobrar.
    """
    try:
        ticket = integracion_analizador.obtener_ticket(codigo)
    except integracion_analizador.CodigoTicketInvalido as exc:
        return _error(str(exc), 400)
    except integracion_analizador.TicketNoEncontrado as exc:
        return _error(str(exc), 404)
    except integracion_analizador.TicketYaPagado as exc:
        return _error(str(exc), 409)
    except integracion_analizador.TicketInvalido as exc:
        return _error(str(exc), 400)
    except integracion_analizador.AnalizadorNoAutorizado as exc:
        return _error(str(exc), 503)
    except integracion_analizador.AnalizadorNoConfigurado as exc:
        return _error(str(exc), 503)
    except integracion_analizador.AnalizadorNoDisponible as exc:
        return _error(str(exc), 503)

    return JsonResponse(ticket.a_dict())


def _ticket_venta_json(venta):
    """Estado de la notificación del ticket para el comprobante del POS."""
    return {
        "codigo_ticket": venta.codigo_ticket,
        "aviso_cotizador": venta.aviso_cotizador,
        "ticket_notificacion": venta.ticket_notificacion,
        "ticket_reintento_url": (
            reverse("ventas:api_reintentar_ticket", args=[venta.pk])
            if venta.codigo_ticket
            else None
        ),
    }


def _documento_json(venta):
    """Payload completo del documento emitido (boleta/factura 80mm).

    Lo usan el cobro (respuesta inmediata) y la reimpresión desde el POS.
    """
    local = timezone.localtime(venta.creada)
    return {
        "venta_id": venta.pk,
        "folio": venta.pk,
        "fecha": local.strftime("%d-%m-%Y"),
        "hora": local.strftime("%H:%M"),
        "vendedor": (
            venta.vendedor.get_full_name() or venta.vendedor.get_username()
        ),
        "tipo_documento": venta.tipo_documento,
        "tipo_documento_display": venta.get_tipo_documento_display(),
        "receptor": {
            "rut": venta.rut_receptor,
            "razon_social": venta.razon_social,
            "giro": venta.giro,
            "direccion": venta.direccion_receptor,
        },
        "items": [
            {
                "nombre": d.producto.nombre,
                "sku": d.producto.sku,
                "cantidad": d.cantidad,
                "precio_unitario": _dinero(d.precio_unitario),
                "subtotal": _dinero(d.subtotal),
                "descuento": _dinero(d.descuento),
                "descuento_porcentaje": _dinero(d.descuento_porcentaje),
                "descuento_nombre": d.descuento_nombre,
                "total": _dinero(d.total),
            }
            for d in venta.detalles.all()
        ],
        # Precios con IVA incluido: neto = total - iva (cuadra exacto, en CLP).
        "subtotal": _dinero(venta.subtotal),
        "descuento": _dinero(venta.descuento),
        "neto": _dinero(venta.total - venta.iva),
        "iva": _dinero(venta.iva),
        "total": _dinero(venta.total),
        "pagos": [
            {
                "medio": p.medio,
                "medio_display": p.get_medio_display(),
                "tipo_tarjeta": p.tipo_tarjeta,
                "codigo_autorizacion": p.codigo_autorizacion,
                "monto": _dinero(p.monto),
                "monto_entregado": _dinero(p.monto_entregado),
            }
            for p in venta.pagos.all()
        ],
        "vuelto": _dinero(venta.vuelto),
        "nota": venta.nota,
        "estado": venta.estado,
        **_ticket_venta_json(venta),
    }


@rol_requerido(ADMIN, VENDEDOR)
@require_POST
def api_cobrar(request):
    """POST /ventas/api/cobrar/ — registra la venta con sus pagos.

    La vista solo traduce HTTP: las reglas de negocio viven en ``crear_venta``.
    El vendedor es siempre el usuario autenticado, nunca un dato del cliente.
    Cuerpo: ``{"items": [...], "pagos": [{"medio": "efectivo", "monto": 5000}],
    "descuento_pct": "0", "documento": {"tipo_documento": "boleta"|"factura",
    "rut_receptor": ..., "razon_social": ..., "giro": ..., "direccion_receptor": ...}}``.

    Devuelve el documento emitido completo para imprimir el ticket 80mm.
    """
    datos = _leer_json(request)
    if datos is None:
        return _error("Solicitud inválida", 400)

    try:
        venta = crear_venta(
            request.user,
            datos.get("items", []),
            datos.get("pagos", []),
            descuento_pct=datos.get("descuento_pct", 0),
            descuento_monto=datos.get("descuento_monto"),
            documento=datos.get("documento"),
            nota=datos.get("nota", ""),
            descuento_general_id=datos.get("descuento_general_id"),
            sin_descuento_ids=datos.get("sin_descuento_ids"),
            ticket_codigo=datos.get("ticket_codigo"),
        )
    except StockInsuficiente as exc:
        return _error(str(exc), 409, producto_id=exc.producto_id)
    except SinPermiso as exc:
        return _error(str(exc), 403)
    except ReglaPendiente as exc:
        return _error(str(exc), 409)
    except (DocumentoInvalido, TicketInvalido) as exc:
        return _error(str(exc), 400)
    except TicketYaVendido as exc:
        return _error(str(exc), 409)
    except IntegrityError as exc:
        if "venta_codigo_ticket_unico" in str(exc):
            return _error(
                "El ticket del cotizador ya está asociado a otra venta", 409
            )
        raise
    except (CarritoInvalido, DescuentoInvalido, PagoInvalido) as exc:
        return _error(str(exc), 400)

    # La notificación al analizador corre en on_commit; se relee para reflejar
    # si quedó confirmada o pendiente antes de responder al POS.
    venta.refresh_from_db(
        fields=["aviso_cotizador", "ticket_notificacion", "ticket_notificado_en"]
    )
    documento = _documento_json(venta)
    documento["boleta_url"] = integraciones.url_boleta(venta)
    return JsonResponse(documento, status=201)


@rol_requerido(ADMIN, VENDEDOR)
@require_POST
def api_reintentar_ticket(request, pk):
    """POST /ventas/api/ventas/<pk>/reintentar-ticket/ — reintenta el aviso."""
    venta = get_object_or_404(_ventas_visibles(request.user), pk=pk)
    if not venta.codigo_ticket:
        return _error("La venta no tiene un ticket del cotizador", 409)

    try:
        estado = reintentar_ticket_venta(venta)
    except TicketInvalido as exc:
        return _error(str(exc), 409)

    venta.refresh_from_db(
        fields=["aviso_cotizador", "ticket_notificacion", "ticket_notificado_en"]
    )
    return JsonResponse(
        {
            "estado": estado,
            **_ticket_venta_json(venta),
        },
        status=200 if estado == "confirmada" else 503,
    )


# ------------------------------------------------------------ Historial

def _ventas_visibles(usuario):
    """Consulta base según el rol. El vendedor solo ve SUS ventas DEL DÍA."""
    qs = Venta.objects.select_related("vendedor", "anulada_por")
    if es_admin(usuario):
        return qs
    hoy = timezone.localdate()
    return qs.filter(vendedor=usuario, creada__date=hoy)


@rol_requerido(ADMIN, VENDEDOR)
@require_GET
def api_historial_hoy(request):
    """GET /ventas/api/historial-hoy/ — ventas del día para el modal del POS."""
    qs = _ventas_visibles(request.user).filter(creada__date=timezone.localdate())
    ventas = [
        {
            "id": v.pk,
            "folio": v.pk,
            "hora": timezone.localtime(v.creada).strftime("%H:%M"),
            "tipo_documento": v.tipo_documento,
            "tipo_documento_display": v.get_tipo_documento_display(),
            "vendedor": v.vendedor.get_username(),
            "total": _dinero(v.total),
            "estado": v.estado,
        }
        for v in qs[:50]
    ]
    return JsonResponse({"fecha": str(timezone.localdate()), "ventas": ventas})


@rol_requerido(ADMIN, VENDEDOR)
@require_GET
def api_boleta(request, pk):
    """GET /ventas/<pk>/boleta/ — documento emitido para reimpresión 80mm."""
    venta = get_object_or_404(
        _ventas_visibles(request.user).prefetch_related(
            Prefetch("detalles", queryset=DetalleVenta.objects.select_related("producto")),
            "pagos",
        ),
        pk=pk,
    )
    return JsonResponse(_documento_json(venta))


@rol_requerido(ADMIN, VENDEDOR)
def historial(request):
    contexto = _contexto_historial(request)
    return render(request, "ventas/historial.html", contexto)


def _contexto_historial(request):
    admin = es_admin(request.user)
    qs = _ventas_visibles(request.user)

    desde = parse_date(request.GET.get("desde", "") or "")
    hasta = parse_date(request.GET.get("hasta", "") or "")
    vendedor_id = request.GET.get("vendedor", "")
    estado = request.GET.get("estado", "")
    tipo = request.GET.get("tipo", "")

    # Filtros disponibles para ambos roles (a los vendedores sus ventas no
    # muestran más que lo propio).
    if tipo in Venta.TipoDocumento.values:
        qs = qs.filter(tipo_documento=tipo)
    if request.GET.get("hoy") == "1":
        qs = qs.filter(creada__date=timezone.localdate())

    if admin:  # los filtros solo se aplican al administrador
        if desde:
            qs = qs.filter(creada__date__gte=desde)
        if hasta:
            qs = qs.filter(creada__date__lte=hasta)
        if vendedor_id.isdigit():
            qs = qs.filter(vendedor_id=int(vendedor_id))
        if estado in Venta.Estado.values:
            qs = qs.filter(estado=estado)

    pagina = Paginator(qs, 25).get_page(request.GET.get("page"))
    consulta = request.GET.copy()
    consulta.pop("page", None)
    contexto = {
        "pagina": pagina,
        "es_admin": admin,
        "filtros": {
            "desde": desde,
            "hasta": hasta,
            "vendedor": vendedor_id,
            "estado": estado,
            "tipo": tipo,
            "hoy": request.GET.get("hoy") == "1",
        },
        "vendedores": get_user_model().objects.order_by("username") if admin else [],
        "estados": Venta.Estado.choices,
        "tipos_documento": Venta.TipoDocumento.choices,
        "consulta": consulta.urlencode(),
    }
    return contexto


@rol_requerido(ADMIN, VENDEDOR)
@require_GET
def imprimir_boleta(request, pk):
    """GET /ventas/<pk>/boleta/imprimir/ — documento 80mm para reimpresión."""
    venta = get_object_or_404(
        _ventas_visibles(request.user).prefetch_related(
            Prefetch("detalles", queryset=DetalleVenta.objects.select_related("producto")),
            "pagos",
        ),
        pk=pk,
    )
    return render(request, "ventas/boleta_print.html", {"venta": venta})


@rol_requerido(ADMIN, VENDEDOR)
def detalle(request, pk):
    venta = get_object_or_404(
        _ventas_visibles(request.user).prefetch_related(
            Prefetch("detalles", queryset=DetalleVenta.objects.select_related("producto")),
            "pagos",
        ),
        pk=pk,
    )
    return render(
        request,
        "ventas/detalle.html",
        {"venta": venta, "es_admin": es_admin(request.user), "vuelto": venta.vuelto},
    )


@rol_requerido(ADMIN, VENDEDOR)
@require_POST
def anular(request, pk):
    venta = get_object_or_404(Venta, pk=pk)
    admin = es_admin(request.user)
    autorizador = None

    if not admin:
        # Vendedor requiere PIN / contraseña de un Administrador para autorizar
        admin_usuario = request.POST.get("admin_usuario", "").strip()
        admin_password = request.POST.get("admin_password", "").strip()
        if not admin_usuario or not admin_password:
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied("Solo un administrador puede anular ventas directamente.")

        from django.contrib.auth import authenticate
        autorizador_user = authenticate(request, username=admin_usuario, password=admin_password)
        if not autorizador_user or not es_admin(autorizador_user):
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied("Autorización denegada: credenciales de administrador inválidas.")
        autorizador = autorizador_user

    motivo = request.POST.get("motivo", "").strip()
    motivo_predefinido = request.POST.get("motivo_predefinido", "").strip()
    if motivo_predefinido:
        motivo = f"[{motivo_predefinido}] {motivo}".strip()

    try:
        anular_venta(venta, request.user, motivo, autorizador=autorizador)
    except MotivoObligatorio as exc:
        messages.error(request, str(exc))
    except VentaYaAnulada as exc:
        messages.error(request, str(exc))
    except SinPermiso as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Venta #{venta.pk} anulada exitosamente y stock devuelto a bodega.")

    volver_a = request.POST.get("next")
    if volver_a == "historial":
        return redirect("ventas:historial")
    return redirect("ventas:detalle", pk=pk)
