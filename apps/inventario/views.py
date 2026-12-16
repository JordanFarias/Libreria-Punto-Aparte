"""Vistas del modulo de inventario."""
from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from apps.usuarios.permisos import ADMIN, VENDEDOR, rol_requerido

from . import precios
from .forms import CategoriaForm, MarcaForm, ProductoForm, ProveedorForm
from .models import Categoria, HistorialCambioPrecio, Marca, Producto, Proveedor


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

# ==========================================================
# Ajustes de precios (pestañas Posnic)
# ==========================================================

PESTANAS = ("individual", "personalizado", "margen", "historial")


def _contexto_ajustes(tab, **extra):
    """Contexto común de la vista de ajustes de precios."""
    base = {
        "tab": tab,
        "productos_editables": (
            Producto.objects.filter(activo=True)
            .select_related("categoria", "marca")
            .order_by("nombre")[:500]
        ),
        "categorias": Categoria.objects.filter(activo=True).order_by("nombre"),
        "historial": HistorialCambioPrecio.objects.select_related(
            "usuario", "categoria"
        )[:60],
    }
    base.update(extra)
    return base


@rol_requerido(ADMIN)
@require_GET
def ajustes_precios(request):
    tab = request.GET.get("tab", "individual")
    if tab not in PESTANAS:
        tab = "individual"
    extra = {}
    # El POST redirige acá; la vista previa viaja en sesión para no reenviar el formulario.
    pendiente = request.session.pop("precios_ajuste", None)
    if pendiente and pendiente.get("tab") == tab:
        extra["vista_previa"] = pendiente.get("vista_previa")
        extra["post"] = pendiente.get("post", {})
    return render(
        request,
        "inventario/ajustes_precios.html",
        _contexto_ajustes(tab, **extra),
    )


@rol_requerido(ADMIN)
@require_POST
def precios_individual(request):
    """Guarda en lote la edición de precios de la tabla individual."""
    cambios = []
    productos = {
        p.pk: p
        for p in Producto.objects.filter(activo=True)
    }
    for pk, producto in productos.items():
        venta_raw = request.POST.get(f"venta_{pk}", "").strip()
        costo_raw = request.POST.get(f"costo_{pk}", "").strip()
        if not venta_raw and not costo_raw:
            continue
        try:
            venta_nueva = Decimal(venta_raw or producto.precio_venta)
            costo_nuevo = Decimal(costo_raw or producto.precio_costo)
        except ValueError:
            messages.error(
                request, f"Precio inválido para '{producto.nombre}'; se omitió."
            )
            continue
        if venta_nueva < 0 or costo_nuevo < 0:
            messages.error(
                request,
                f"Los precios no pueden ser negativos ('{producto.nombre}'); se omitió.",
            )
            continue
        if venta_nueva != producto.precio_venta or costo_nuevo != producto.precio_costo:
            cambios.append(
                (
                    producto,
                    producto.precio_costo,
                    costo_nuevo,
                    producto.precio_venta,
                    venta_nueva,
                )
            )
            producto.precio_costo = costo_nuevo
            producto.precio_venta = venta_nueva

    aplicados = precios.guardar_individual(request.user, cambios)
    if aplicados:
        messages.success(
            request, f"Se actualizaron los precios de {aplicados} producto(s)."
        )
    else:
        messages.info(request, "No hubo cambios de precios que guardar.")
    return redirect("inventario:precios")


def _leer_alcance(request):
    """Lee el alcance (todos / categoria) de un formulario masivo."""
    alcance = request.POST.get("alcance", "todos")
    categoria_id = request.POST.get("categoria", "").strip()
    if alcance == "categoria" and categoria_id.isdigit():
        return alcance, int(categoria_id)
    return "todos", None


def _previsualizar(request, tipo):
    """Ejecuta 'Comprobar': calcula sin modificar la base de datos."""
    alcance, categoria_id = _leer_alcance(request)
    productos = precios._productos_de_alcance(alcance, categoria_id)
    omitir = request.POST.get("omitir") == "1"
    try:
        if tipo == HistorialCambioPrecio.Tipo.MARGEN:
            sentido = request.POST.get("sentido", "subir")
            cambios, omitidos = precios.calcular_margen(
                productos,
                request.POST.get("porcentaje"),
                sentido,
                omitir,
            )
            accion = "Subir" if sentido in ("subir", "aumentar") else "Bajar"
            regla = (
                f"{accion} precios {request.POST.get('porcentaje')}% "
                "sobre el precio de venta actual"
            )
        else:
            cambios, omitidos = precios.calcular_personalizado(
                productos,
                request.POST.get("campo", "venta"),
                request.POST.get("sentido", "aumentar"),
                request.POST.get("tipo_valor", "porcentaje"),
                request.POST.get("valor"),
                omitir,
            )
            campo_nombre = (
                "Precio de venta" if request.POST.get("campo") == "venta"
                else "Precio de costo"
            )
            sentido_nombre = (
                "Aumentar" if request.POST.get("sentido") == "aumentar"
                else "Disminuir"
            )
            unidad = (
                f"{request.POST.get('valor')}%"
                if request.POST.get("tipo_valor") == "porcentaje"
                else f"${request.POST.get('valor')} CLP"
            )
            regla = f"{sentido_nombre} {campo_nombre} en {unidad}"
    except (ValueError, Exception) as error:  # noqa: BLE001 - mensaje amable
        messages.error(request, f"No se pudo calcular la vista previa: {error}")
        return None, alcance, categoria_id

    filas = [
        {
            "sku": producto.sku,
            "nombre": producto.nombre,
            "anterior": str(anterior),
            "nuevo": str(nuevo),
        }
        for producto, anterior, nuevo in cambios[:15]
    ]
    resumen = {"regla": regla, "total": len(cambios), "omitidos": omitidos, "filas": filas}
    return resumen, alcance, categoria_id


def _ejecutar_ajuste(request, tipo):
    """Procesa Comprobar (vista previa) o Aplicar de un ajuste masivo."""
    accion = request.POST.get("accion", "comprobar")
    if accion == "aplicar":
        alcance, categoria_id = _leer_alcance(request)
        omitir = request.POST.get("omitir") == "1"
        try:
            if tipo == HistorialCambioPrecio.Tipo.MARGEN:
                aplicados, omitidos = precios.aplicar_margen(
                    request.user,
                    alcance,
                    categoria_id,
                    request.POST.get("porcentaje"),
                    request.POST.get("sentido", "subir"),
                    omitir,
                )
            else:
                aplicados, omitidos = precios.aplicar_personalizado(
                    request.user,
                    alcance,
                    categoria_id,
                    request.POST.get("campo", "venta"),
                    request.POST.get("sentido", "aumentar"),
                    request.POST.get("tipo_valor", "porcentaje"),
                    request.POST.get("valor"),
                    omitir,
                )
        except (ValueError, Categoria.DoesNotExist) as error:
            messages.error(request, f"No se pudo aplicar el ajuste: {error}")
            return None
        if aplicados:
            messages.success(
                request,
                f"Ajuste aplicado a {aplicados} producto(s). "
                f"({omitidos} omitidos por protección).",
            )
        else:
            messages.info(
                request,
                "Ningún producto cambió de precio (revisa la regla o la protección).",
            )
        return None

    resumen, alcance, categoria_id = _previsualizar(request, tipo)
    if resumen:
        messages.info(
            request,
            f"Vista previa: {resumen['total']} producto(s) cambiarían de precio.",
        )
    return resumen, alcance, categoria_id


def _redirigir_ajustes(request, tab, resultado=None):
    """Vuelve siempre por GET a la pestaña, guardando la vista previa en sesión."""
    if resultado is not None:
        resumen, alcance, categoria_id = resultado
        request.session["precios_ajuste"] = {
            "tab": tab,
            "vista_previa": resumen,
            "post": {"alcance": alcance, "categoria": categoria_id},
        }
    return redirect(f"{reverse('inventario:precios')}?tab={tab}")


@rol_requerido(ADMIN)
@require_POST
def precios_margen(request):
    resultado = _ejecutar_ajuste(request, HistorialCambioPrecio.Tipo.MARGEN)
    return _redirigir_ajustes(request, "margen", resultado)


@rol_requerido(ADMIN)
@require_POST
def precios_personalizado(request):
    resultado = _ejecutar_ajuste(
        request, HistorialCambioPrecio.Tipo.PERSONALIZADO
    )
    return _redirigir_ajustes(request, "personalizado", resultado)


@rol_requerido(ADMIN, VENDEDOR)
def reportar_merma(request):
    """Permite registrar stock dañado o merma, descontándolo de forma atómica y auditándolo."""
    from django.db import transaction

    from apps.auditoria.servicio import registrar_evento

    producto_id_get = request.GET.get("producto")
    producto_sel = None
    if producto_id_get and producto_id_get.isdigit():
        producto_sel = Producto.objects.filter(pk=producto_id_get, activo=True).first()

    if request.method == "POST":
        p_id = request.POST.get("producto_id")
        cantidad_raw = request.POST.get("cantidad", "1")
        motivo = request.POST.get("motivo", "").strip()
        observacion = request.POST.get("observacion", "").strip()

        try:
            cantidad = int(cantidad_raw)
            if cantidad <= 0:
                raise ValueError("La cantidad debe ser mayor a cero.")
        except ValueError:
            messages.error(request, "La cantidad ingresada no es válida.")
            return redirect("inventario:reportar_merma")

        if not motivo or not observacion:
            messages.error(request, "El motivo y la observación son obligatorios.")
            return redirect("inventario:reportar_merma")

        with transaction.atomic():
            prod = get_object_or_404(Producto.objects.select_for_update(), pk=p_id, activo=True)
            if prod.stock_actual < cantidad:
                messages.error(
                    request,
                    f"No se puede registrar merma de {cantidad} unidades: el producto '{prod.nombre}' solo tiene {prod.stock_actual} en stock.",
                )
                return redirect("inventario:reportar_merma")

            stock_anterior = prod.stock_actual
            prod.stock_actual -= cantidad
            prod.save(update_fields=["stock_actual"])

            datos_audit = {
                "producto_id": prod.pk,
                "sku": prod.sku,
                "producto_nombre": prod.nombre,
                "cantidad_merma": cantidad,
                "stock_anterior": stock_anterior,
                "stock_nuevo": prod.stock_actual,
                "motivo": motivo,
                "observacion": observacion,
            }
            transaction.on_commit(
                lambda: registrar_evento(
                    tipo="merma_stock",
                    usuario=request.user,
                    detalle=datos_audit,
                )
            )

        messages.success(
            request,
            f"Merma registrada: se descontaron {cantidad} unidad(es) de '{prod.nombre}'. Stock restante: {prod.stock_actual}.",
        )
        return redirect("inventario:inicio")

    productos = Producto.objects.filter(activo=True).order_by("nombre")
    return render(
        request,
        "inventario/reportar_merma.html",
        {"productos": productos, "producto_sel": producto_sel},
    )
