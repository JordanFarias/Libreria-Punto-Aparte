"""Vistas de la app inventario: listado y CRUD de productos.

Permisos: el vendedor solo puede ver y buscar (productos activos); crear,
editar y desactivar es solo del administrador.
"""
from urllib.parse import urlencode

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.auditoria.servicio import registrar_evento
from apps.usuarios.permisos import ADMIN, VENDEDOR, rol_requerido

from .forms import AjusteStockForm, ProductoForm
from .models import Categoria, Marca, Producto, Proveedor
from .services import MOTIVOS_AJUSTE, ajustar_stock

PRODUCTOS_POR_PAGINA = 20
ESTADOS_VALIDOS = ("activo", "inactivo", "todos")


def _ip(request):
    return request.META.get("REMOTE_ADDR")


@rol_requerido(ADMIN, VENDEDOR)
def inicio(request):
    """Listado de productos con búsqueda, filtros y paginación."""
    es_admin = request.user.es_admin

    query = request.GET.get("q", "").strip()
    categoria_id = request.GET.get("categoria", "").strip()
    marca_id = request.GET.get("marca", "").strip()
    stock_bajo = request.GET.get("stock_bajo") == "1"
    estado = request.GET.get("estado", "activo")
    # El vendedor solo ve productos activos.
    if not es_admin or estado not in ESTADOS_VALIDOS:
        estado = "activo"
    if not categoria_id.isdigit():
        categoria_id = ""
    if not marca_id.isdigit():
        marca_id = ""

    productos = Producto.objects.select_related("categoria", "marca").order_by("nombre")

    if estado == "activo":
        productos = productos.filter(activo=True)
    elif estado == "inactivo":
        productos = productos.filter(activo=False)

    # Cada palabra debe aparecer en el nombre, el SKU o el código de barras.
    for termino in query.split():
        productos = productos.filter(
            Q(nombre__icontains=termino)
            | Q(sku__icontains=termino)
            | Q(codigo_barras__icontains=termino)
        )

    if categoria_id:
        # Incluye los productos de las subcategorías de la categoría elegida.
        productos = productos.filter(
            Q(categoria_id=categoria_id) | Q(categoria__categoria_padre_id=categoria_id)
        )
    if marca_id:
        productos = productos.filter(marca_id=marca_id)
    if stock_bajo:
        productos = productos.filter(stock_actual__lte=F("stock_minimo"))

    # Parámetros que la paginación debe conservar (la búsqueda "q" la agrega la plantilla).
    extra = {}
    if categoria_id:
        extra["categoria"] = categoria_id
    if marca_id:
        extra["marca"] = marca_id
    if stock_bajo:
        extra["stock_bajo"] = "1"
    if es_admin and estado != "activo":
        extra["estado"] = estado

    pagina = Paginator(productos, PRODUCTOS_POR_PAGINA).get_page(request.GET.get("page", 1))

    activos = Producto.objects.filter(activo=True)
    contexto = {
        "productos": pagina,
        "query": query,
        "query_extra": urlencode(extra),
        "categorias": Categoria.objects.filter(activo=True).order_by("nombre"),
        "marcas": Marca.objects.filter(activo=True).order_by("nombre"),
        "filtro_categoria": categoria_id,
        "filtro_marca": marca_id,
        "filtro_estado": estado,
        "filtro_stock_bajo": stock_bajo,
        "hay_filtros": bool(query or extra),
        # Tarjetas de resumen
        "productos_activos": activos.count(),
        "stock_bajo_count": activos.filter(stock_actual__lte=F("stock_minimo")).count(),
        "categorias_count": Categoria.objects.filter(activo=True).count(),
        "marcas_count": Marca.objects.filter(activo=True).count(),
        "proveedores_count": Proveedor.objects.filter(activo=True).count(),
    }
    return render(request, "inventario/lista_productos.html", contexto)


@rol_requerido(ADMIN)
def producto_crear(request):
    form = ProductoForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        producto = form.save()
        registrar_evento(
            "producto_creado",
            request.user,
            {"producto_id": producto.pk, "sku": producto.sku, "nombre": producto.nombre},
            ip=_ip(request),
        )
        messages.success(request, f"Producto «{producto.nombre}» creado correctamente.")
        return redirect("inventario:inicio")
    return render(request, "inventario/form_producto.html", {"form": form, "producto": None})


@rol_requerido(ADMIN)
def producto_editar(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    form = ProductoForm(request.POST or None, request.FILES or None, instance=producto)
    if request.method == "POST" and form.is_valid():
        campos = list(form.changed_data)
        producto = form.save()
        registrar_evento(
            "producto_editado",
            request.user,
            {
                "producto_id": producto.pk,
                "sku": producto.sku,
                "campos_modificados": campos,
            },
            ip=_ip(request),
        )
        messages.success(request, f"Producto «{producto.nombre}» actualizado.")
        return redirect("inventario:inicio")
    return render(
        request, "inventario/form_producto.html", {"form": form, "producto": producto}
    )


@rol_requerido(ADMIN)
@require_POST
def producto_toggle_activo(request, pk):
    """Activa o desactiva un producto. Nunca se borra: las ventas antiguas lo referencian."""
    producto = get_object_or_404(Producto, pk=pk)
    producto.activo = not producto.activo
    producto.save(update_fields=["activo", "actualizado"])
    accion = "activado" if producto.activo else "desactivado"
    registrar_evento(
        f"producto_{accion}",
        request.user,
        {"producto_id": producto.pk, "sku": producto.sku},
        ip=_ip(request),
    )
    messages.success(request, f"Producto «{producto.nombre}» {accion}.")
    return redirect("inventario:inicio")


@rol_requerido(ADMIN)
def producto_ajustar_stock(request, pk):
    """Ajuste manual de stock con motivo; queda registrado en auditoría."""
    producto = get_object_or_404(Producto, pk=pk)
    form = AjusteStockForm(request.POST or None, producto=producto)
    if request.method == "POST" and form.is_valid():
        datos = form.cleaned_data
        try:
            anterior, nuevo = ajustar_stock(producto.pk, datos["tipo"], datos["cantidad"])
        except ValidationError as exc:
            # El stock cambió (por ejemplo, una venta) mientras se llenaba el formulario.
            form.add_error("cantidad", exc)
            producto.refresh_from_db()
        else:
            registrado = registrar_evento(
                "stock_ajustado",
                request.user,
                {
                    "producto_id": producto.pk,
                    "sku": producto.sku,
                    "tipo_ajuste": datos["tipo"],
                    "cantidad": datos["cantidad"],
                    "stock_anterior": anterior,
                    "stock_nuevo": nuevo,
                    "motivo": dict(MOTIVOS_AJUSTE)[datos["motivo"]],
                    "comentario": datos["comentario"],
                },
                ip=_ip(request),
            )
            messages.success(
                request,
                f"Stock de «{producto.nombre}» actualizado: {anterior} → {nuevo}.",
            )
            if not registrado:
                messages.warning(
                    request,
                    "El stock se actualizó, pero no se pudo registrar en la auditoría "
                    "(MongoDB no está disponible).",
                )
            return redirect("inventario:inicio")
    return render(
        request, "inventario/ajuste_stock.html", {"form": form, "producto": producto}
    )
