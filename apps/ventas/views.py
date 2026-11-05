import json

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db.models import Prefetch
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_GET, require_POST

from apps.usuarios.permisos import ADMIN, VENDEDOR, rol_requerido

from . import integraciones
from .carrito import buscar_productos, validar_items
from .excepciones import (
    CarritoInvalido,
    DescuentoInvalido,
    MotivoObligatorio,
    PagoInvalido,
    ReglaPendiente,
    SinPermiso,
    StockInsuficiente,
    VentaYaAnulada,
)
from .models import DetalleVenta, Venta
from .pricing import calcular_totales, normalizar_porcentaje
from .services import anular_venta, crear_venta, es_admin

MENSAJE_DESCUENTO = "Solo un administrador puede aplicar descuentos"


def _dinero(valor):
    """Importes en pesos sin decimales, como texto (sin perder precisión)."""
    return None if valor is None else str(valor)


def _producto_json(p):
    return {
        "id": p.pk,
        "sku": p.sku,
        "codigo_barras": p.codigo_barras,
        "nombre": p.nombre,
        "precio": _dinero(p.precio_venta),
        "stock": p.stock_actual,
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
    return render(request, "ventas/pos.html", {"puede_descontar": es_admin(request.user)})


@rol_requerido(ADMIN, VENDEDOR)
@require_GET
def api_buscar_producto(request):
    productos, exacto = buscar_productos(request.GET.get("q", ""))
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
        if pct > 0 and not es_admin(request.user):
            return _error(MENSAJE_DESCUENTO, 403)
        lineas = validar_items(datos.get("items", []))
        totales = calcular_totales((linea.subtotal for linea in lineas), pct)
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
@require_POST
def api_cobrar(request):
    """POST /ventas/api/cobrar/ — registra la venta con sus pagos.

    La vista solo traduce HTTP: las reglas de negocio viven en ``crear_venta``.
    El vendedor es siempre el usuario autenticado, nunca un dato del cliente.
    Cuerpo: ``{"items": [...], "pagos": [{"medio": "efectivo", "monto": 5000}],
    "descuento_pct": "0"}``.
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
        )
    except StockInsuficiente as exc:
        return _error(str(exc), 409, producto_id=exc.producto_id)
    except SinPermiso as exc:
        return _error(str(exc), 403)
    except ReglaPendiente as exc:
        return _error(str(exc), 409)
    except (CarritoInvalido, DescuentoInvalido, PagoInvalido) as exc:
        return _error(str(exc), 400)

    return JsonResponse(
        {
            "venta_id": venta.pk,
            "subtotal": _dinero(venta.subtotal),
            "descuento": _dinero(venta.descuento),
            "iva": _dinero(venta.iva),
            "total": _dinero(venta.total),
            "vuelto": _dinero(venta.vuelto),
            "pagos": [
                {"medio": p.medio, "monto": _dinero(p.monto),
                 "monto_entregado": _dinero(p.monto_entregado)}
                for p in venta.pagos.all()
            ],
            "boleta_url": integraciones.url_boleta(venta),
        },
        status=201,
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
def historial(request):
    admin = es_admin(request.user)
    qs = _ventas_visibles(request.user)

    desde = parse_date(request.GET.get("desde", "") or "")
    hasta = parse_date(request.GET.get("hasta", "") or "")
    vendedor_id = request.GET.get("vendedor", "")
    estado = request.GET.get("estado", "")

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
        "filtros": {"desde": desde, "hasta": hasta, "vendedor": vendedor_id, "estado": estado},
        "vendedores": get_user_model().objects.order_by("username") if admin else [],
        "estados": Venta.Estado.choices,
        "consulta": consulta.urlencode(),
    }
    return render(request, "ventas/historial.html", contexto)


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


@rol_requerido(ADMIN)
@require_POST
def anular(request, pk):
    venta = get_object_or_404(Venta, pk=pk)
    try:
        anular_venta(venta, request.user, request.POST.get("motivo", ""))
    except MotivoObligatorio as exc:
        messages.error(request, str(exc))
    except VentaYaAnulada as exc:
        messages.error(request, str(exc))
    except SinPermiso as exc:  # no debería ocurrir: el decorador ya filtra
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Venta #{venta.pk} anulada y stock repuesto.")
    return redirect("ventas:detalle", pk=pk)
