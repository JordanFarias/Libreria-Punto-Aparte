"""
API REST de inventario para el POS.
Contrato consumido por el módulo de ventas (Darek).
"""
from django.contrib.auth.decorators import login_required
from django.db.models import Case, IntegerField, Q, Value, When
from django.http import JsonResponse
from django.views.decorators.cache import never_cache

from .models import Producto


def _serializar_producto(producto):
    """Serializa un producto según el contrato acordado para el POS."""
    imagen_url = producto.imagen.url if producto.imagen else None
    return {
        "id": producto.id,
        "sku": producto.sku,
        "codigo_barras": producto.codigo_barras,
        "nombre": producto.nombre,
        "precio_venta": int(producto.precio_venta),
        "stock_actual": producto.stock_actual,
        "imagen": imagen_url,
    }


@login_required
@never_cache
def buscar_productos(request):
    """
    GET /inventario/api/buscar/?q=texto
    Busca hasta 20 productos activos que coincidan por nombre, SKU o código de barras,
    ordenados por relevancia (coincidencia exacta en código/SKU > prefijo de nombre > resto).
    """
    q = request.GET.get("q", "").strip()
    if not q:
        return JsonResponse([], safe=False)

    productos = (
        Producto.objects.filter(activo=True)
        .select_related("categoria", "marca", "proveedor")
        .filter(
            Q(sku__icontains=q)
            | Q(codigo_barras__icontains=q)
            | Q(nombre__icontains=q)
        )
        .annotate(
            relevancia=Case(
                When(Q(sku__iexact=q) | Q(codigo_barras__iexact=q), then=Value(1)),
                When(nombre__istartswith=q, then=Value(2)),
                default=Value(3),
                output_field=IntegerField(),
            )
        )
        .order_by("relevancia", "nombre")[:20]
    )

    data = [_serializar_producto(p) for p in productos]
    return JsonResponse(data, safe=False)


@login_required
@never_cache
def obtener_por_codigo(request, codigo):
    """
    GET /inventario/api/codigo/<codigo>/
    Busca un producto activo por código de barras o SKU.
    Retorna 404 con JSON si no existe o está inactivo.
    """
    codigo = codigo.strip()
    if not codigo:
        return JsonResponse({"error": "Código requerido"}, status=400)

    producto = (
        Producto.objects.filter(activo=True)
        .select_related("categoria", "marca", "proveedor")
        .filter(Q(codigo_barras__iexact=codigo) | Q(sku__iexact=codigo))
        .first()
    )

    if not producto:
        return JsonResponse(
            {"error": f"Producto con código '{codigo}' no encontrado"},
            status=404,
        )

    return JsonResponse(_serializar_producto(producto))
