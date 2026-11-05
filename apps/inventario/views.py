"""Vistas del modulo de inventario."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from apps.usuarios.permisos import ADMIN, VENDEDOR, rol_requerido

from .forms import CategoriaForm, MarcaForm, ProductoForm, ProveedorForm
from .models import Categoria, Marca, Producto, Proveedor


@rol_requerido(ADMIN, VENDEDOR)
@require_GET
def inicio(request):
    productos_activos = Producto.objects.filter(activo=True).count()
    stock_bajo_count = Producto.objects.filter(
        activo=True, stock_actual__lte=F("stock_minimo")
    ).count()
    categorias_count = Categoria.objects.filter(activo=True).count()
    marcas_count = Marca.objects.filter(activo=True).count()
    proveedores_count = Proveedor.objects.filter(activo=True).count()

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

    page_obj = Paginator(productos_qs, 20).get_page(request.GET.get("page"))

    return render(
        request,
        "inventario/inicio.html",
        {
            "productos_activos": productos_activos,
            "stock_bajo_count": stock_bajo_count,
            "categorias_count": categorias_count,
            "marcas_count": marcas_count,
            "proveedores_count": proveedores_count,
            "productos": page_obj,
            "query": query,
            "filtro_stock_bajo": filtro_stock_bajo,
        },
    )


@rol_requerido(ADMIN, VENDEDOR)
@require_GET
def productos(request):
    productos_qs = Producto.objects.select_related(
        "categoria", "marca", "proveedor"
    ).order_by("nombre")

    if not request.user.es_admin:
        productos_qs = productos_qs.filter(activo=True)

    query = request.GET.get("q", "").strip()
    filtro_stock_bajo = request.GET.get("stock_bajo") == "1"
    estado = request.GET.get("estado", "")
    categoria_id = request.GET.get("categoria", "").strip()

    if query:
        productos_qs = productos_qs.filter(
            Q(nombre__icontains=query)
            | Q(sku__icontains=query)
            | Q(codigo_barras__icontains=query)
        )
    if filtro_stock_bajo:
        productos_qs = productos_qs.filter(stock_actual__lte=F("stock_minimo"))
    if request.user.es_admin and estado == "activos":
        productos_qs = productos_qs.filter(activo=True)
    elif request.user.es_admin and estado == "inactivos":
        productos_qs = productos_qs.filter(activo=False)
    if categoria_id.isdigit():
        productos_qs = productos_qs.filter(categoria_id=int(categoria_id))

    page_obj = Paginator(productos_qs, 20).get_page(request.GET.get("page"))
    query_extra = []
    if query:
        query_extra.append(f"q={query}")
    if filtro_stock_bajo:
        query_extra.append("stock_bajo=1")
    if estado:
        query_extra.append(f"estado={estado}")
    if categoria_id:
        query_extra.append(f"categoria={categoria_id}")

    return render(
        request,
        "inventario/productos_lista.html",
        {
            "productos": page_obj,
            "categorias": Categoria.objects.filter(activo=True).order_by("nombre"),
            "query": query,
            "filtro_stock_bajo": filtro_stock_bajo,
            "filtro_estado": estado,
            "categoria_id": categoria_id,
            "query_extra": "&".join(query_extra),
        },
    )


def _filas_catalogo(items, editar_url, toggle_url, valores):
    return [
        {
            "valores": valores(item),
            "editar_url": reverse(editar_url, args=[item.pk]),
            "toggle_url": reverse(toggle_url, args=[item.pk]),
            "activo": item.activo,
        }
        for item in items
    ]


@rol_requerido(ADMIN)
@require_GET
def categorias(request):
    items = Categoria.objects.annotate(total_productos=Count("productos")).order_by(
        "nombre"
    )
    return render(
        request,
        "inventario/catalogo_lista.html",
        {
            "titulo": "Categorias",
            "subtitulo": "Organiza los productos por categoria y subcategoria.",
            "columnas": ["Categoria", "Categoria padre", "Productos", "Estado"],
            "filas": _filas_catalogo(
                items,
                "inventario:categoria_editar",
                "inventario:categoria_toggle",
                lambda item: [
                    item.nombre,
                    item.categoria_padre.nombre if item.categoria_padre else "Sin padre",
                    item.total_productos,
                    "Activa" if item.activo else "Inactiva",
                ],
            ),
            "crear_url": reverse("inventario:categoria_crear"),
            "crear_texto": "Nueva categoria",
            "volver_url": reverse("inventario:inicio"),
        },
    )


@rol_requerido(ADMIN)
@require_GET
def marcas(request):
    items = Marca.objects.annotate(total_productos=Count("productos")).order_by("nombre")
    return render(
        request,
        "inventario/catalogo_lista.html",
        {
            "titulo": "Marcas",
            "subtitulo": "Administra las marcas asociadas al catalogo.",
            "columnas": ["Marca", "Productos", "Estado"],
            "filas": _filas_catalogo(
                items,
                "inventario:marca_editar",
                "inventario:marca_toggle",
                lambda item: [
                    item.nombre,
                    item.total_productos,
                    "Activa" if item.activo else "Inactiva",
                ],
            ),
            "crear_url": reverse("inventario:marca_crear"),
            "crear_texto": "Nueva marca",
            "volver_url": reverse("inventario:inicio"),
        },
    )


@rol_requerido(ADMIN)
@require_GET
def proveedores(request):
    items = Proveedor.objects.annotate(total_productos=Count("productos")).order_by(
        "nombre"
    )
    return render(
        request,
        "inventario/catalogo_lista.html",
        {
            "titulo": "Proveedores",
            "subtitulo": "Datos de contacto y productos asociados a cada proveedor.",
            "columnas": ["Proveedor", "RUT", "Telefono", "Email", "Productos", "Estado"],
            "filas": _filas_catalogo(
                items,
                "inventario:proveedor_editar",
                "inventario:proveedor_toggle",
                lambda item: [
                    item.nombre,
                    item.rut or "-",
                    item.telefono or "-",
                    item.email or "-",
                    item.total_productos,
                    "Activo" if item.activo else "Inactivo",
                ],
            ),
            "crear_url": reverse("inventario:proveedor_crear"),
            "crear_texto": "Nuevo proveedor",
            "volver_url": reverse("inventario:inicio"),
        },
    )


def _guardar_formulario(
    request, form, *, titulo, subtitulo, volver_url, mensaje, archivos=False
):
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, mensaje)
        return redirect(volver_url)
    return render(
        request,
        "inventario/formulario.html",
        {
            "form": form,
            "titulo": titulo,
            "subtitulo": subtitulo,
            "volver_url": reverse(volver_url),
            "archivos": archivos,
        },
    )


@rol_requerido(ADMIN)
def producto_crear(request):
    form = ProductoForm(request.POST or None, request.FILES or None)
    return _guardar_formulario(
        request,
        form,
        titulo="Nuevo producto",
        subtitulo="Ingresa los datos del producto para incorporarlo al catalogo.",
        volver_url="inventario:productos",
        mensaje="Producto creado correctamente.",
        archivos=True,
    )


@rol_requerido(ADMIN)
def producto_editar(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    form = ProductoForm(
        request.POST or None, request.FILES or None, instance=producto
    )
    return _guardar_formulario(
        request,
        form,
        titulo=f"Editar {producto.nombre}",
        subtitulo="Actualiza precios, stock y datos del producto.",
        volver_url="inventario:productos",
        mensaje="Producto actualizado correctamente.",
        archivos=True,
    )


@rol_requerido(ADMIN)
def categoria_crear(request):
    form = CategoriaForm(request.POST or None)
    return _guardar_formulario(
        request,
        form,
        titulo="Nueva categoria",
        subtitulo="Agrupa productos dentro del inventario.",
        volver_url="inventario:categorias",
        mensaje="Categoria creada correctamente.",
    )


@rol_requerido(ADMIN)
def categoria_editar(request, pk):
    categoria = get_object_or_404(Categoria, pk=pk)
    form = CategoriaForm(request.POST or None, instance=categoria)
    return _guardar_formulario(
        request,
        form,
        titulo=f"Editar {categoria.nombre}",
        subtitulo="Cambia el nombre o la categoria padre.",
        volver_url="inventario:categorias",
        mensaje="Categoria actualizada correctamente.",
    )


@rol_requerido(ADMIN)
def marca_crear(request):
    form = MarcaForm(request.POST or None)
    return _guardar_formulario(
        request,
        form,
        titulo="Nueva marca",
        subtitulo="Registra una marca para asociarla a los productos.",
        volver_url="inventario:marcas",
        mensaje="Marca creada correctamente.",
    )


@rol_requerido(ADMIN)
def marca_editar(request, pk):
    marca = get_object_or_404(Marca, pk=pk)
    form = MarcaForm(request.POST or None, instance=marca)
    return _guardar_formulario(
        request,
        form,
        titulo=f"Editar {marca.nombre}",
        subtitulo="Actualiza el nombre o estado de la marca.",
        volver_url="inventario:marcas",
        mensaje="Marca actualizada correctamente.",
    )


@rol_requerido(ADMIN)
def proveedor_crear(request):
    form = ProveedorForm(request.POST or None)
    return _guardar_formulario(
        request,
        form,
        titulo="Nuevo proveedor",
        subtitulo="Registra los datos de contacto del proveedor.",
        volver_url="inventario:proveedores",
        mensaje="Proveedor creado correctamente.",
    )


@rol_requerido(ADMIN)
def proveedor_editar(request, pk):
    proveedor = get_object_or_404(Proveedor, pk=pk)
    form = ProveedorForm(request.POST or None, instance=proveedor)
    return _guardar_formulario(
        request,
        form,
        titulo=f"Editar {proveedor.nombre}",
        subtitulo="Actualiza los datos del proveedor.",
        volver_url="inventario:proveedores",
        mensaje="Proveedor actualizado correctamente.",
    )


def _alternar_activo(request, modelo, pk, *, etiqueta, volver_url):
    objeto = get_object_or_404(modelo, pk=pk)
    objeto.activo = not objeto.activo
    objeto.save(update_fields=["activo"])
    estado = "activado" if objeto.activo else "desactivado"
    messages.success(request, f"{etiqueta} {estado} correctamente.")
    return redirect(volver_url)


@rol_requerido(ADMIN)
@require_POST
def producto_toggle(request, pk):
    return _alternar_activo(
        request,
        Producto,
        pk,
        etiqueta="Producto",
        volver_url="inventario:productos",
    )


@rol_requerido(ADMIN)
@require_POST
def categoria_toggle(request, pk):
    return _alternar_activo(
        request,
        Categoria,
        pk,
        etiqueta="Categoria",
        volver_url="inventario:categorias",
    )


@rol_requerido(ADMIN)
@require_POST
def marca_toggle(request, pk):
    return _alternar_activo(
        request,
        Marca,
        pk,
        etiqueta="Marca",
        volver_url="inventario:marcas",
    )


@rol_requerido(ADMIN)
@require_POST
def proveedor_toggle(request, pk):
    return _alternar_activo(
        request,
        Proveedor,
        pk,
        etiqueta="Proveedor",
        volver_url="inventario:proveedores",
    )
