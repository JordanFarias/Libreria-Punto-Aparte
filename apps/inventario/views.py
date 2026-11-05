"""Vistas de la app inventario: listado y CRUD de productos.

Permisos: el vendedor solo puede ver y buscar (productos activos); crear,
editar y desactivar es solo del administrador.
"""
from urllib.parse import urlencode

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import F, Q
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.auditoria.servicio import registrar_evento
from apps.usuarios.permisos import ADMIN, VENDEDOR, rol_requerido

from .forms import (
    AjusteStockForm,
    CategoriaForm,
    MarcaForm,
    ProductoForm,
    ProveedorForm,
)
from .models import Categoria, Marca, Producto, Proveedor
from .services import MOTIVOS_AJUSTE, ajustar_stock

PRODUCTOS_POR_PAGINA = 20
ESTADOS_VALIDOS = ("activo", "inactivo", "todos")
CATALOGOS = {
    "categoria": {
        "modelo": Categoria,
        "formulario": CategoriaForm,
        "titulo": "Categorías",
        "singular": "categoría",
        "lista_url": "inventario:categoria_lista",
        "crear_url": "inventario:categoria_crear",
        "editar_url": "inventario:categoria_editar",
        "toggle_url": "inventario:categoria_toggle_activo",
        "eliminar_url": "inventario:categoria_eliminar",
        "buscar": ("nombre", "descripcion"),
    },
    "marca": {
        "modelo": Marca,
        "formulario": MarcaForm,
        "titulo": "Marcas",
        "singular": "marca",
        "lista_url": "inventario:marca_lista",
        "crear_url": "inventario:marca_crear",
        "editar_url": "inventario:marca_editar",
        "toggle_url": "inventario:marca_toggle_activo",
        "eliminar_url": "inventario:marca_eliminar",
        "buscar": ("nombre",),
    },
    "proveedor": {
        "modelo": Proveedor,
        "formulario": ProveedorForm,
        "titulo": "Proveedores",
        "singular": "proveedor",
        "lista_url": "inventario:proveedor_lista",
        "crear_url": "inventario:proveedor_crear",
        "editar_url": "inventario:proveedor_editar",
        "toggle_url": "inventario:proveedor_toggle_activo",
        "eliminar_url": "inventario:proveedor_eliminar",
        "buscar": ("nombre", "rut", "telefono", "email"),
    },
}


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


def _catalogo_config(tipo):
    config = CATALOGOS.get(tipo)
    if config is None:
        from django.http import Http404

        raise Http404("Catálogo no encontrado")
    return config


@rol_requerido(ADMIN)
def catalogo_lista(request, tipo):
    config = _catalogo_config(tipo)
    query = request.GET.get("q", "").strip()
    estado = request.GET.get("estado", "activo")
    if estado not in ESTADOS_VALIDOS:
        estado = "activo"

    items = config["modelo"].objects.all()
    if tipo == "categoria":
        items = items.select_related("categoria_padre")
    if query:
        filtro = Q()
        for campo in config["buscar"]:
            filtro |= Q(**{f"{campo}__icontains": query})
        items = items.filter(filtro)
    if estado == "activo":
        items = items.filter(activo=True)
    elif estado == "inactivo":
        items = items.filter(activo=False)

    pagina = Paginator(items, 30).get_page(request.GET.get("page", 1))
    return render(
        request,
        "inventario/catalogo_lista.html",
        {
            "tipo": tipo,
            "titulo": config["titulo"],
            "singular": config["singular"],
            "items": pagina,
            "query": query,
            "estado": estado,
            "crear_url": config["crear_url"],
            "lista_url": config["lista_url"],
            "editar_url": config["editar_url"],
            "toggle_url": config["toggle_url"],
            "eliminar_url": config["eliminar_url"],
        },
    )


@rol_requerido(ADMIN)
def catalogo_guardar(request, tipo, pk=None):
    config = _catalogo_config(tipo)
    modelo = config["modelo"]
    objeto = get_object_or_404(modelo, pk=pk) if pk else None
    formulario = config["formulario"](request.POST or None, instance=objeto)
    if request.method == "POST" and formulario.is_valid():
        try:
            objeto = formulario.save()
        except IntegrityError:
            formulario.add_error(None, "Ya existe un registro con esos datos.")
        else:
            accion = "editado" if pk else "creado"
            registrar_evento(
                f"{tipo}_{accion}",
                request.user,
                {"id": objeto.pk, "nombre": objeto.nombre},
                ip=_ip(request),
            )
            messages.success(request, f"{config['singular'].capitalize()} «{objeto.nombre}» guardado.")
            return redirect(config["lista_url"])

    return render(
        request,
        "inventario/catalogo_form.html",
        {
            "tipo": tipo,
            "titulo": config["titulo"],
            "singular": config["singular"],
            "form": formulario,
            "objeto": objeto,
            "lista_url": config["lista_url"],
        },
    )


@rol_requerido(ADMIN)
@require_POST
def catalogo_toggle_activo(request, tipo, pk):
    config = _catalogo_config(tipo)
    objeto = get_object_or_404(config["modelo"], pk=pk)
    objeto.activo = not objeto.activo
    objeto.save(update_fields=["activo"])
    estado_texto = "activado" if objeto.activo else "desactivado"
    registrar_evento(
        f"{tipo}_{estado_texto}",
        request.user,
        {"id": objeto.pk, "nombre": objeto.nombre},
        ip=_ip(request),
    )
    messages.success(request, f"{config['singular'].capitalize()} «{objeto.nombre}» {estado_texto}.")
    return redirect(config["lista_url"])


@rol_requerido(ADMIN)
@require_POST
def catalogo_eliminar(request, tipo, pk):
    config = _catalogo_config(tipo)
    objeto = get_object_or_404(config["modelo"], pk=pk)
    nombre = objeto.nombre
    try:
        objeto.delete()
    except ProtectedError:
        messages.error(
            request,
            f"No se puede eliminar «{nombre}» porque tiene productos o subcategorías asociados. Desactívalo en su lugar.",
        )
    else:
        registrar_evento(
            f"{tipo}_eliminado",
            request.user,
            {"id": pk, "nombre": nombre},
            ip=_ip(request),
        )
        messages.success(request, f"{config['singular'].capitalize()} «{nombre}» eliminado.")
    return redirect(config["lista_url"])
