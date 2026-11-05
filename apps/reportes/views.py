
"""Reportes independientes del módulo de ventas."""
from io import BytesIO
from xml.sax.saxutils import escape

from django.db.models import F, Q
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse

from apps.inventario.models import Categoria, Marca, Producto
from apps.usuarios.permisos import ADMIN, rol_requerido


def _productos_con_stock_bajo(request):
    query = request.GET.get("q", "").strip()
    categoria_id = request.GET.get("categoria", "").strip()
    marca_id = request.GET.get("marca", "").strip()
    productos = (
        Producto.objects.filter(activo=True, stock_actual__lte=F("stock_minimo"))
        .select_related("categoria", "marca")
        .order_by("stock_actual", "nombre")
    )
    if query:
        productos = productos.filter(
            Q(nombre__icontains=query)
            | Q(sku__icontains=query)
            | Q(codigo_barras__icontains=query)
        )
    if categoria_id.isdigit():
        productos = productos.filter(categoria_id=categoria_id)
    if marca_id.isdigit():
        productos = productos.filter(marca_id=marca_id)
    return productos


def _url_exportacion(request, nombre):
    parametros = request.GET.copy()
    parametros.pop("page", None)
    query_string = parametros.urlencode()
    url = reverse(f"reportes:stock_bajo_{nombre}")
    return f"{url}?{query_string}" if query_string else url


@rol_requerido(ADMIN)
def stock_bajo(request):
    productos = _productos_con_stock_bajo(request)
    return render(
        request,
        "reportes/stock_bajo.html",
        {
            "productos": productos,
            "query": request.GET.get("q", "").strip(),
            "categoria_id": request.GET.get("categoria", ""),
            "marca_id": request.GET.get("marca", ""),
            "categorias": Categoria.objects.filter(activo=True).order_by("nombre"),
            "marcas": Marca.objects.filter(activo=True).order_by("nombre"),
            "total_productos": productos.count(),
            "exportar_excel_url": _url_exportacion(request, "excel"),
            "exportar_pdf_url": _url_exportacion(request, "pdf"),
        },
    )


@rol_requerido(ADMIN)
def exportar_stock_bajo_excel(request):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    productos = _productos_con_stock_bajo(request)
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Stock bajo"
    hoja.append(["SKU", "Código de barras", "Producto", "Categoría", "Marca", "Stock actual", "Stock mínimo", "Precio venta"])
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="0B3A75")
    for producto in productos:
        hoja.append(
            [
                producto.sku,
                producto.codigo_barras or "",
                producto.nombre,
                producto.categoria.nombre,
                producto.marca.nombre if producto.marca else "",
                producto.stock_actual,
                producto.stock_minimo,
                int(producto.precio_venta),
            ]
        )
    hoja.freeze_panes = "A2"
    hoja.auto_filter.ref = hoja.dimensions
    for columna, ancho in {"A": 18, "B": 20, "C": 38, "D": 24, "E": 22, "F": 14, "G": 14, "H": 18}.items():
        hoja.column_dimensions[columna].width = ancho

    contenido = BytesIO()
    libro.save(contenido)
    respuesta = HttpResponse(
        contenido.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    respuesta["Content-Disposition"] = 'attachment; filename="stock-bajo.xlsx"'
    return respuesta


@rol_requerido(ADMIN)
def exportar_stock_bajo_pdf(request):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    productos = _productos_con_stock_bajo(request)
    contenido = BytesIO()
    documento = SimpleDocTemplate(
        contenido,
        pagesize=landscape(A4),
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title="Reporte de stock bajo",
    )
    estilos = getSampleStyleSheet()
    celdas = estilos["BodyText"]
    celdas.fontSize = 7.5
    celdas.leading = 9
    filas = [["SKU", "Código", "Producto", "Categoría", "Marca", "Stock", "Mínimo", "Precio"]]
    for producto in productos:
        filas.append(
            [
                producto.sku,
                producto.codigo_barras or "—",
                Paragraph(escape(producto.nombre), celdas),
                Paragraph(escape(producto.categoria.nombre), celdas),
                Paragraph(escape(producto.marca.nombre if producto.marca else "—"), celdas),
                str(producto.stock_actual),
                str(producto.stock_minimo),
                f"${int(producto.precio_venta):,}".replace(",", "."),
            ]
        )
    tabla = Table(
        filas,
        colWidths=[25 * mm, 33 * mm, 57 * mm, 37 * mm, 32 * mm, 17 * mm, 18 * mm, 23 * mm],
        repeatRows=1,
    )
    estilo_tabla = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B3A75")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (5, 1), (-1, -1), "RIGHT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    if len(filas) > 1:
        estilo_tabla.append(
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F0F4F9")])
        )
    tabla.setStyle(TableStyle(estilo_tabla))
    documento.build(
        [
            Paragraph("Reporte de stock bajo", estilos["Title"]),
            Paragraph(f"Productos activos bajo su mínimo: {len(productos)}", estilos["Normal"]),
            Spacer(1, 8 * mm),
            tabla,
        ]
    )
    respuesta = HttpResponse(contenido.getvalue(), content_type="application/pdf")
    respuesta["Content-Disposition"] = 'attachment; filename="stock-bajo.pdf"'
    return respuesta
