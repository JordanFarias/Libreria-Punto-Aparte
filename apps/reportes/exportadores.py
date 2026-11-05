"""Exportación del reporte de ventas a Excel y PDF."""
from io import BytesIO
from xml.sax.saxutils import escape

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    LongTable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)

AZUL = "0B3A75"
GRIS = "E2E8F0"
FORMATO_MONEDA = "#,##0"
BORDE_FINO = Side(style="thin", color=GRIS)


def _pesos(valor):
    return f"${int(valor or 0):,}".replace(",", ".")


def _fecha_hora(valor):
    if timezone.is_aware(valor):
        valor = timezone.localtime(valor)
    return valor.strftime("%d/%m/%Y %H:%M")


def _fecha_dia(valor):
    return valor.strftime("%d/%m/%Y")


def _nombre_vendedor(reporte):
    if reporte.vendedor is None:
        return "Todos los vendedores"
    return reporte.vendedor.get_full_name() or reporte.vendedor.username


def _estado(venta):
    return venta.get_estado_display()


def _cabecera_excel(hoja, fila, columnas):
    for columna in range(1, columnas + 1):
        celda = hoja.cell(row=fila, column=columna)
        celda.fill = PatternFill("solid", fgColor=AZUL)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )
        celda.border = Border(bottom=BORDE_FINO)


def _tabla_excel(hoja, fila, titulo, columnas, filas, formatos=None):
    hoja.cell(row=fila, column=1, value=titulo).font = Font(
        bold=True, size=12, color=AZUL
    )
    fila += 1
    for indice, nombre in enumerate(columnas, start=1):
        hoja.cell(row=fila, column=indice, value=nombre)
    _cabecera_excel(hoja, fila, len(columnas))
    fila += 1

    if not filas:
        filas = [["Sin registros"] + [""] * (len(columnas) - 1)]

    for datos in filas:
        for indice, valor in enumerate(datos, start=1):
            celda = hoja.cell(row=fila, column=indice, value=valor)
            if formatos and formatos[indice - 1]:
                celda.number_format = formatos[indice - 1]
            celda.border = Border(bottom=BORDE_FINO)
        fila += 1

    return fila + 1


def _anchos(hoja, anchos):
    for indice, ancho in enumerate(anchos, start=1):
        hoja.column_dimensions[get_column_letter(indice)].width = ancho


def construir_excel(reporte):
    """Genera un libro .xlsx con resumen, ventas, detalle y productos."""
    libro = Workbook()
    resumen = libro.active
    resumen.title = "Resumen"

    resumen.merge_cells("A1:F1")
    resumen["A1"] = "Reporte de ventas - Librería Punto Aparte"
    resumen["A1"].font = Font(bold=True, size=16, color=AZUL)
    resumen["A2"] = f"Período: {_fecha_dia(reporte.desde)} al {_fecha_dia(reporte.hasta)}"
    resumen["A3"] = f"Generado: {_fecha_hora(timezone.now())}"
    resumen["A4"] = f"Vendedor: {_nombre_vendedor(reporte)}"
    for fila in (2, 3, 4):
        resumen.cell(row=fila, column=1).font = Font(size=10, color="64748B")

    fila = 6
    fila = _tabla_excel(
        resumen,
        fila,
        "Indicadores",
        ["Indicador", "Valor"],
        [
            ["Ventas completadas", reporte.cantidad_ventas],
            ["Total vendido", int(reporte.total_vendido)],
            ["Ticket promedio", int(reporte.ticket_promedio)],
            ["Unidades vendidas", reporte.unidades_vendidas],
            ["Subtotal vendido", int(reporte.subtotal_vendido)],
            ["Descuentos", int(reporte.descuento_total)],
            ["IVA", int(reporte.iva_total)],
            ["Ventas anuladas", reporte.cantidad_anuladas],
            ["Monto anulado", int(reporte.total_anulado)],
        ],
        [None, FORMATO_MONEDA],
    )
    fila = _tabla_excel(
        resumen,
        fila,
        "Ventas por día",
        ["Fecha", "Ventas", "Total"],
        [
            [_fecha_dia(dia["fecha"]), dia["cantidad"], int(dia["total"])]
            for dia in reporte.por_dia
        ],
        [None, "0", FORMATO_MONEDA],
    )
    fila = _tabla_excel(
        resumen,
        fila,
        "Ventas por vendedor",
        ["Vendedor", "Ventas", "Total"],
        [
            [fila_vendedor["nombre"], fila_vendedor["cantidad"], int(fila_vendedor["total"])]
            for fila_vendedor in reporte.por_vendedor
        ],
        [None, "0", FORMATO_MONEDA],
    )
    fila = _tabla_excel(
        resumen,
        fila,
        "Medios de pago",
        ["Medio", "Pagos", "Total"],
        [
            [medio["nombre"], medio["cantidad"], int(medio["total"])]
            for medio in reporte.por_medio
        ],
        [None, "0", FORMATO_MONEDA],
    )
    fila = _tabla_excel(
        resumen,
        fila,
        "Top productos",
        ["SKU", "Producto", "Cantidad", "Subtotal"],
        [
            [producto["sku"], producto["nombre"], producto["cantidad"], int(producto["total"])]
            for producto in reporte.top_productos
        ],
        [None, None, "0", FORMATO_MONEDA],
    )
    _tabla_excel(
        resumen,
        fila,
        "Stock bajo",
        ["SKU", "Producto", "Categoria", "Stock actual", "Stock minimo", "Faltante"],
        [
            [
                producto["sku"],
                producto["nombre"],
                producto["categoria"],
                producto["stock_actual"],
                producto["stock_minimo"],
                producto["faltante"],
            ]
            for producto in reporte.stock_bajo
        ],
        [None, None, None, "0", "0", "0"],
    )
    _anchos(resumen, [22, 42, 18, 18, 18, 18])

    ventas = libro.create_sheet("Ventas")
    columnas_ventas = [
        "ID",
        "Fecha",
        "Vendedor",
        "Estado",
        "Subtotal",
        "Descuento",
        "IVA",
        "Total",
        "Medios de pago",
    ]
    for indice, nombre in enumerate(columnas_ventas, start=1):
        ventas.cell(row=1, column=indice, value=nombre)
    _cabecera_excel(ventas, 1, len(columnas_ventas))

    fila = 2
    for venta in reporte.ventas:
        medios = ", ".join(pago.get_medio_display() for pago in venta.pagos.all())
        datos = [
            venta.pk,
            _fecha_hora(venta.creada),
            venta.vendedor.get_full_name() or venta.vendedor.username,
            _estado(venta),
            int(venta.subtotal),
            int(venta.descuento),
            int(venta.iva),
            int(venta.total),
            medios,
        ]
        for indice, valor in enumerate(datos, start=1):
            celda = ventas.cell(row=fila, column=indice, value=valor)
            if indice in (5, 6, 7, 8):
                celda.number_format = FORMATO_MONEDA
            celda.border = Border(bottom=BORDE_FINO)
        fila += 1
    ventas.auto_filter.ref = f"A1:I{max(1, fila - 1)}"
    ventas.freeze_panes = "A2"
    _anchos(ventas, [8, 18, 28, 14, 14, 14, 14, 14, 32])

    detalle = libro.create_sheet("Detalle")
    columnas_detalle = [
        "Venta",
        "Fecha",
        "SKU",
        "Producto",
        "Cantidad",
        "Precio unitario",
        "Subtotal",
        "Estado",
    ]
    for indice, nombre in enumerate(columnas_detalle, start=1):
        detalle.cell(row=1, column=indice, value=nombre)
    _cabecera_excel(detalle, 1, len(columnas_detalle))

    fila = 2
    for linea in reporte.detalles:
        datos = [
            linea.venta_id,
            _fecha_hora(linea.venta.creada),
            linea.producto.sku,
            linea.producto.nombre,
            linea.cantidad,
            int(linea.precio_unitario),
            int(linea.subtotal),
            _estado(linea.venta),
        ]
        for indice, valor in enumerate(datos, start=1):
            celda = detalle.cell(row=fila, column=indice, value=valor)
            if indice in (6, 7):
                celda.number_format = FORMATO_MONEDA
            celda.border = Border(bottom=BORDE_FINO)
        fila += 1
    detalle.auto_filter.ref = f"A1:H{max(1, fila - 1)}"
    detalle.freeze_panes = "A2"
    _anchos(detalle, [8, 18, 18, 42, 12, 16, 14, 14])

    productos = libro.create_sheet("Productos")
    columnas_productos = ["SKU", "Producto", "Cantidad vendida", "Subtotal"]
    for indice, nombre in enumerate(columnas_productos, start=1):
        productos.cell(row=1, column=indice, value=nombre)
    _cabecera_excel(productos, 1, len(columnas_productos))

    fila = 2
    for producto in reporte.productos:
        datos = [
            producto["sku"],
            producto["nombre"],
            producto["cantidad"],
            int(producto["total"]),
        ]
        for indice, valor in enumerate(datos, start=1):
            celda = productos.cell(row=fila, column=indice, value=valor)
            if indice == 4:
                celda.number_format = FORMATO_MONEDA
            celda.border = Border(bottom=BORDE_FINO)
        fila += 1
    productos.auto_filter.ref = f"A1:D{max(1, fila - 1)}"
    productos.freeze_panes = "A2"
    _anchos(productos, [18, 42, 18, 18])

    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def _estilos_pdf():
    base = getSampleStyleSheet()
    base.add(
        ParagraphStyle(
            name="TituloReporte",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=18,
            leading=22,
            textColor=colors.HexColor(f"#{AZUL}"),
            spaceAfter=2,
        )
    )
    base.add(
        ParagraphStyle(
            name="SubtituloReporte",
            parent=base["Normal"],
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#64748B"),
        )
    )
    base.add(
        ParagraphStyle(
            name="SeccionReporte",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=colors.HexColor(f"#{AZUL}"),
            spaceBefore=10,
            spaceAfter=5,
        )
    )
    base.add(
        ParagraphStyle(
            name="CeldaReporte",
            parent=base["Normal"],
            fontSize=8,
            leading=10,
        )
    )
    base.add(
        ParagraphStyle(
            name="CeldaReporteDerecha",
            parent=base["Normal"],
            fontSize=8,
            leading=10,
            alignment=2,
        )
    )
    base.add(
        ParagraphStyle(
            name="CeldaReporteCabecera",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.white,
        )
    )
    return base


def _tabla_pdf(estilos, columnas, filas, anchos, derecha=()):
    if not filas:
        filas = [["Sin registros"] + [""] * (len(columnas) - 1)]

    datos = [
        [
            Paragraph(escape(str(nombre)), estilos["CeldaReporteCabecera"])
            for nombre in columnas
        ]
    ]
    for fila in filas:
        datos.append(
            [
                Paragraph(
                    escape(str(valor)),
                    estilos[
                        "CeldaReporteDerecha" if indice in derecha else "CeldaReporte"
                    ],
                )
                for indice, valor in enumerate(fila)
            ]
        )

    tabla = LongTable(datos, colWidths=anchos, repeatRows=1)
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{AZUL}")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor(f"#{GRIS}")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return tabla


def _pie_pagina(canvas, documento):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawRightString(
        documento.pagesize[0] - documento.rightMargin,
        8 * mm,
        f"Página {documento.page}",
    )
    canvas.restoreState()


def construir_pdf(reporte):
    """Genera un PDF con resumen, ventas y detalle del período."""
    estilos = _estilos_pdf()
    salida = BytesIO()
    documento = SimpleDocTemplate(
        salida,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=14 * mm,
        title="Reporte de ventas - Librería Punto Aparte",
        author="Librería Punto Aparte",
    )

    historia = [
        Paragraph("Reporte de ventas", estilos["TituloReporte"]),
        Paragraph("Librería Punto Aparte", estilos["SubtituloReporte"]),
        Paragraph(
            f"Período: {_fecha_dia(reporte.desde)} al {_fecha_dia(reporte.hasta)}",
            estilos["SubtituloReporte"],
        ),
        Paragraph(
            f"Vendedor: {_nombre_vendedor(reporte)} | "
            f"Generado: {_fecha_hora(timezone.now())}",
            estilos["SubtituloReporte"],
        ),
        Spacer(1, 8),
        Paragraph("Indicadores", estilos["SeccionReporte"]),
        _tabla_pdf(
            estilos,
            ["Indicador", "Valor"],
            [
                ["Ventas completadas", reporte.cantidad_ventas],
                ["Total vendido", _pesos(reporte.total_vendido)],
                ["Ticket promedio", _pesos(reporte.ticket_promedio)],
                ["Unidades vendidas", reporte.unidades_vendidas],
                ["Subtotal vendido", _pesos(reporte.subtotal_vendido)],
                ["Descuentos", _pesos(reporte.descuento_total)],
                ["IVA", _pesos(reporte.iva_total)],
                ["Ventas anuladas", reporte.cantidad_anuladas],
                ["Monto anulado", _pesos(reporte.total_anulado)],
            ],
            [170, 170],
            derecha=(1,),
        ),
        Paragraph("Ventas por día", estilos["SeccionReporte"]),
        _tabla_pdf(
            estilos,
            ["Fecha", "Ventas", "Total"],
            [
                [_fecha_dia(dia["fecha"]), dia["cantidad"], _pesos(dia["total"])]
                for dia in reporte.por_dia
            ],
            [140, 100, 160],
            derecha=(1, 2),
        ),
        Paragraph("Ventas por vendedor", estilos["SeccionReporte"]),
        _tabla_pdf(
            estilos,
            ["Vendedor", "Ventas", "Total"],
            [
                [fila["nombre"], fila["cantidad"], _pesos(fila["total"])]
                for fila in reporte.por_vendedor
            ],
            [300, 100, 160],
            derecha=(1, 2),
        ),
        Paragraph("Medios de pago", estilos["SeccionReporte"]),
        _tabla_pdf(
            estilos,
            ["Medio", "Pagos", "Total"],
            [
                [fila["nombre"], fila["cantidad"], _pesos(fila["total"])]
                for fila in reporte.por_medio
            ],
            [240, 100, 160],
            derecha=(1, 2),
        ),
        Paragraph("Top productos", estilos["SeccionReporte"]),
        _tabla_pdf(
            estilos,
            ["SKU", "Producto", "Cantidad", "Subtotal"],
            [
                [
                    producto["sku"],
                    producto["nombre"],
                    producto["cantidad"],
                    _pesos(producto["total"]),
                ]
                for producto in reporte.top_productos
            ],
            [100, 300, 80, 120],
            derecha=(2, 3),
        ),
        Paragraph("Stock bajo", estilos["SeccionReporte"]),
        _tabla_pdf(
            estilos,
            ["SKU", "Producto", "Categoria", "Actual", "Minimo", "Faltante"],
            [
                [
                    producto["sku"],
                    producto["nombre"],
                    producto["categoria"],
                    producto["stock_actual"],
                    producto["stock_minimo"],
                    producto["faltante"],
                ]
                for producto in reporte.stock_bajo
            ],
            [100, 230, 150, 60, 60, 70],
            derecha=(3, 4, 5),
        ),
        PageBreak(),
        Paragraph("Ventas del período", estilos["SeccionReporte"]),
        _tabla_pdf(
            estilos,
            ["ID", "Fecha", "Vendedor", "Estado", "Subtotal", "Descuento", "IVA", "Total"],
            [
                [
                    venta.pk,
                    _fecha_hora(venta.creada),
                    venta.vendedor.get_full_name() or venta.vendedor.username,
                    _estado(venta),
                    _pesos(venta.subtotal),
                    _pesos(venta.descuento),
                    _pesos(venta.iva),
                    _pesos(venta.total),
                ]
                for venta in reporte.ventas
            ],
            [42, 105, 140, 70, 80, 80, 80, 80],
            derecha=(5, 6, 7, 8),
        ),
        Paragraph("Detalle de líneas", estilos["SeccionReporte"]),
        _tabla_pdf(
            estilos,
            ["Venta", "Fecha", "SKU", "Producto", "Cant.", "Precio", "Subtotal", "Estado"],
            [
                [
                    linea.venta_id,
                    _fecha_hora(linea.venta.creada),
                    linea.producto.sku,
                    linea.producto.nombre,
                    linea.cantidad,
                    _pesos(linea.precio_unitario),
                    _pesos(linea.subtotal),
                    _estado(linea.venta),
                ]
                for linea in reporte.detalles
            ],
            [45, 105, 80, 230, 45, 80, 80, 70],
            derecha=(4, 5, 6, 7),
        ),
    ]

    documento.build(historia, onFirstPage=_pie_pagina, onLaterPages=_pie_pagina)
    return salida.getvalue()
