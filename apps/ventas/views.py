import json

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from apps.usuarios.permisos import ADMIN, VENDEDOR, rol_requerido

from .carrito import buscar_productos, validar_items
from .excepciones import CarritoInvalido, DescuentoInvalido, StockInsuficiente
from .pricing import calcular_totales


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


@rol_requerido(ADMIN, VENDEDOR)
def pos(request):
    return render(request, "ventas/pos.html")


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
    try:
        datos = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Solicitud inválida"}, status=400)
    if not isinstance(datos, dict):
        return JsonResponse({"error": "Solicitud inválida"}, status=400)

    try:
        lineas = validar_items(datos.get("items", []))
        totales = calcular_totales(
            (l.subtotal for l in lineas), datos.get("descuento_pct", 0)
        )
    except StockInsuficiente as exc:
        return JsonResponse(
            {"error": str(exc), "producto_id": exc.producto_id}, status=409
        )
    except (CarritoInvalido, DescuentoInvalido) as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    return JsonResponse(
        {
            "lineas": [
                {
                    "producto_id": l.producto.pk,
                    "sku": l.producto.sku,
                    "nombre": l.producto.nombre,
                    "cantidad": l.cantidad,
                    "precio_unitario": _dinero(l.precio_unitario),
                    "subtotal": _dinero(l.subtotal),
                    "stock": l.producto.stock_actual,
                }
                for l in lineas
            ],
            "subtotal": _dinero(totales.subtotal),
            "descuento": _dinero(totales.descuento),
            "iva": _dinero(totales.iva),
            "total": _dinero(totales.total),
            "iva_pendiente": totales.iva_pendiente,
        }
    )
