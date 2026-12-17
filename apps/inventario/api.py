"""
API REST de inventario para el POS.
Contrato consumido por el módulo de ventas (Darek).
"""
import hmac
import json

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db.models import Case, IntegerField, Q, Value, When
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .models import Producto

MAX_ITEMS_STOCK = 100
DETALLE_NO_AUTORIZADO = "No autorizado."
DETALLE_DATOS_INVALIDOS = "Datos invalidos."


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


def _token_autorizado(request):
    """Valida ``Authorization: Bearer <TOKEN_INTEGRACION>`` en tiempo constante."""
    esperado = (getattr(settings, "TOKEN_INTEGRACION", "") or "").strip()
    if not esperado:
        return False
    cabecera = request.headers.get("Authorization", "")
    partes = cabecera.split(" ", 1)
    if len(partes) != 2 or partes[0].lower() != "bearer":
        return False
    token = partes[1].strip()
    if not token:
        return False
    return hmac.compare_digest(token.encode("utf-8"), esperado.encode("utf-8"))


@csrf_exempt
@require_POST
def consultar_stock(request):
    """POST /api/integracion/stock — stock y estado para el cotizador externo.

    Espera ``{"items": [{"sku": "...", "barcode": "..."}]}`` y responde con un
    resultado por ítem, conservando el orden recibido. Cada producto encontrado
    trae ``stock``, ``active`` y ``precio`` (precio de venta en pesos).
    """
    if not _token_autorizado(request):
        return JsonResponse({"detalle": DETALLE_NO_AUTORIZADO}, status=401)

    try:
        datos = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"detalle": DETALLE_DATOS_INVALIDOS}, status=400)

    items = datos.get("items") if isinstance(datos, dict) else None
    if (
        not isinstance(items, list)
        or not 1 <= len(items) <= MAX_ITEMS_STOCK
        or any(not isinstance(item, dict) for item in items)
    ):
        return JsonResponse({"detalle": DETALLE_DATOS_INVALIDOS}, status=400)

    resultados = []
    for index, item in enumerate(items):
        sku = str(item.get("sku") or "").strip()
        barcode = str(item.get("barcode") or "").strip()

        producto = Producto.objects.filter(sku=sku).first() if sku else None
        if producto is None and barcode:
            producto = Producto.objects.filter(codigo_barras=barcode).first()

        if producto is None:
            resultados.append(
                {"index": index, "found": False, "reason": "not_found"}
            )
            continue

        resultados.append(
            {
                "index": index,
                "found": True,
                "stock": max(int(producto.stock_actual), 0),
                "active": bool(producto.activo),
                # Precio de venta vigente: el cotizador lo usa para que el total
                # del ticket sea el mismo que cobra la caja.
                "precio": max(int(producto.precio_venta), 0),
            }
        )

    return JsonResponse({"results": resultados})


TAMANO_PAGINA_CATALOGO = 500


@csrf_exempt
@require_GET
def catalogo(request):
    """GET /api/integracion/catalogo?pagina=N — catálogo completo para el cotizador.

    Entrega todos los productos (activos e inactivos) por páginas de 500,
    ordenados por id. El cotizador recorre las páginas hasta que ``siguiente``
    sea ``null`` y deja inactivos los productos que ya no aparecen.
    """
    if not _token_autorizado(request):
        return JsonResponse({"detalle": DETALLE_NO_AUTORIZADO}, status=401)
    try:
        pagina = int(request.GET.get("pagina", "1"))
    except ValueError:
        return JsonResponse({"detalle": DETALLE_DATOS_INVALIDOS}, status=400)
    if pagina < 1:
        return JsonResponse({"detalle": DETALLE_DATOS_INVALIDOS}, status=400)

    inicio = (pagina - 1) * TAMANO_PAGINA_CATALOGO
    filas = list(
        Producto.objects.select_related("categoria", "marca")
        .order_by("id")[inicio : inicio + TAMANO_PAGINA_CATALOGO + 1]
    )
    hay_mas = len(filas) > TAMANO_PAGINA_CATALOGO
    productos = [
        {
            "sku": p.sku,
            "codigo_barras": p.codigo_barras or "",
            "nombre": p.nombre,
            "precio": max(int(p.precio_venta), 0),
            "stock": max(int(p.stock_actual), 0),
            "activo": bool(p.activo),
            "categoria": p.categoria.nombre if p.categoria_id else "",
            "marca": p.marca.nombre if p.marca_id else "",
            "articulo": p.articulo,
            "actualizado": p.actualizado.isoformat(),
        }
        for p in filas[:TAMANO_PAGINA_CATALOGO]
    ]
    return JsonResponse(
        {
            "productos": productos,
            "pagina": pagina,
            "siguiente": pagina + 1 if hay_mas else None,
        }
    )
