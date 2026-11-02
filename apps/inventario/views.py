"""
Vistas de la app inventario.
NOTA: Esta vista es provisional, Julio la reemplaza con su CRUD completo.
"""
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.shortcuts import render

from .models import Categoria, Marca, Producto, Proveedor


# provisional, Julio lo reemplaza con su CRUD
@login_required
def inicio(request):
    """
    Panel provisional de inventario.
    - Admin: tarjetas con conteos reales y atajos al admin de Django.
    - Vendedor: catálogo de solo lectura con buscador y filtro de stock bajo.
    """
    # Conteos reales
    productos_activos = Producto.objects.filter(activo=True).count()
    stock_bajo_count = Producto.objects.filter(
        activo=True, stock_actual__lte=F("stock_minimo")
    ).count()
    categorias_count = Categoria.objects.filter(activo=True).count()
    marcas_count = Marca.objects.filter(activo=True).count()
    proveedores_count = Proveedor.objects.filter(activo=True).count()

    # Búsqueda y filtros (solo lectura para vendedor y apoyo para admin)
    query = request.GET.get("q", "").strip()
    filtro_stock_bajo = request.GET.get("stock_bajo") == "1"

    productos_qs = (
        Producto.objects.filter(activo=True)
        .select_related("categoria", "marca")
        .order_by("nombre")
    )

    if query:
        productos_qs = productos_qs.filter(
            Q(nombre__icontains=query)
            | Q(sku__icontains=query)
            | Q(codigo_barras__icontains=query)
        )

    if filtro_stock_bajo:
        productos_qs = productos_qs.filter(stock_actual__lte=F("stock_minimo"))

    paginator = Paginator(productos_qs, 20)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    context = {
        "productos_activos": productos_activos,
        "stock_bajo_count": stock_bajo_count,
        "categorias_count": categorias_count,
        "marcas_count": marcas_count,
        "proveedores_count": proveedores_count,
        "productos": page_obj,
        "query": query,
        "filtro_stock_bajo": filtro_stock_bajo,
    }
    return render(request, "inventario/inicio.html", context)
