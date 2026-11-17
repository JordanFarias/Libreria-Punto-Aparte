from datetime import datetime, time, timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from apps.inventario.models import Categoria, Producto
from apps.usuarios.models import Usuario
from apps.ventas.models import DetalleVenta, Pago, Venta


@pytest.fixture
def admin(db):
    return Usuario.objects.create_superuser("admin_reportes", password="Clave12345!")


@pytest.fixture
def vendedor(db):
    return Usuario.objects.create_user(
        "vendedor_reportes", password="Clave12345!", rol=Usuario.Rol.VENDEDOR
    )


@pytest.fixture
def vendedor_dos(db):
    return Usuario.objects.create_user(
        "vendedor_reportes_2",
        password="Clave12345!",
        rol=Usuario.Rol.VENDEDOR,
        first_name="Ana",
        last_name="Pérez",
    )


@pytest.fixture
def producto(db):
    categoria = Categoria.objects.create(nombre="Libros de reportes")
    return Producto.objects.create(
        sku="REP-001",
        nombre="Libro de prueba",
        precio_costo=5000,
        precio_venta=10000,
        stock_actual=100,
        categoria=categoria,
    )


def _mediodia(dia):
    return timezone.make_aware(
        datetime.combine(dia, time(12, 0)), timezone.get_current_timezone()
    )


@pytest.fixture
def crear_venta(db, admin):
    def _crear(
        vendedor,
        producto,
        cantidad=1,
        total=None,
        estado=Venta.Estado.COMPLETADA,
        fecha=None,
        medio=Pago.Medio.EFECTIVO,
    ):
        total = total if total is not None else producto.precio_venta * cantidad
        datos = {}
        if estado == Venta.Estado.ANULADA:
            datos = {
                "motivo_anulacion": "Prueba de anulación",
                "fecha_anulacion": timezone.now(),
                "anulada_por": admin,
            }
        venta = Venta.objects.create(
            vendedor=vendedor,
            subtotal=total,
            descuento=0,
            iva=0,
            total=total,
            estado=estado,
            **datos,
        )
        DetalleVenta.objects.create(
            venta=venta,
            producto=producto,
            cantidad=cantidad,
            precio_unitario=producto.precio_venta,
            subtotal=producto.precio_venta * cantidad,
        )
        Pago.objects.create(venta=venta, medio=medio, monto=total)
        if fecha is not None:
            Venta.objects.filter(pk=venta.pk).update(creada=fecha)
        venta.refresh_from_db()
        return venta

    return _crear


def _consulta(nombre, **parametros):
    base = reverse(nombre)
    if not parametros:
        return base
    query = "&".join(f"{clave}={valor}" for clave, valor in parametros.items())
    return f"{base}?{query}"


def test_reporte_requiere_administrador(client, vendedor):
    client.force_login(vendedor)
    client.raise_request_exception = False

    respuesta = client.get(reverse("reportes:inicio"))

    assert respuesta.status_code == 403


def test_reporte_redirige_al_login_sin_sesion(client):
    respuesta = client.get(reverse("reportes:inicio"))

    assert respuesta.status_code == 302
    assert reverse("usuarios:login") in respuesta.url


@pytest.mark.django_db
def test_resumen_excluye_anuladas_de_los_totales(client, admin, vendedor, producto, crear_venta):
    hoy = timezone.localdate()
    completada = crear_venta(vendedor, producto, total=10000, fecha=_mediodia(hoy))
    anulada = crear_venta(
        vendedor,
        producto,
        total=5000,
        estado=Venta.Estado.ANULADA,
        fecha=_mediodia(hoy),
    )
    client.force_login(admin)

    respuesta = client.get(
        _consulta("reportes:inicio", desde=hoy.isoformat(), hasta=hoy.isoformat())
    )

    assert respuesta.status_code == 200
    reporte = respuesta.context["reporte"]
    assert reporte.cantidad_ventas == 1
    assert reporte.total_vendido == Decimal("10000")
    assert reporte.ticket_promedio == Decimal("10000")
    assert reporte.cantidad_anuladas == 1
    assert reporte.total_anulado == Decimal("5000")
    assert reporte.por_dia[0]["cantidad"] == 1
    assert reporte.por_dia[0]["total"] == Decimal("10000")
    assert {venta.pk for venta in reporte.ventas} == {completada.pk, anulada.pk}


@pytest.mark.django_db
def test_filtra_por_vendedor(client, admin, vendedor, vendedor_dos, producto, crear_venta):
    hoy = timezone.localdate()
    crear_venta(vendedor, producto, total=10000, fecha=_mediodia(hoy))
    venta_ana = crear_venta(vendedor_dos, producto, total=20000, fecha=_mediodia(hoy))
    client.force_login(admin)

    respuesta = client.get(
        _consulta(
            "reportes:inicio",
            desde=hoy.isoformat(),
            hasta=hoy.isoformat(),
            vendedor=vendedor_dos.pk,
        )
    )

    reporte = respuesta.context["reporte"]
    assert reporte.cantidad_ventas == 1
    assert reporte.total_vendido == Decimal("20000")
    assert len(reporte.por_vendedor) == 1
    assert reporte.por_vendedor[0]["nombre"] == "Ana Pérez"
    assert [venta.pk for venta in reporte.ventas] == [venta_ana.pk]


@pytest.mark.django_db
def test_filtra_por_rango_de_fechas(client, admin, vendedor, producto, crear_venta):
    hoy = timezone.localdate()
    ayer = hoy - timedelta(days=1)
    crear_venta(vendedor, producto, total=10000, fecha=_mediodia(ayer))
    venta_hoy = crear_venta(vendedor, producto, total=20000, fecha=_mediodia(hoy))
    client.force_login(admin)

    respuesta = client.get(
        _consulta("reportes:inicio", desde=hoy.isoformat(), hasta=hoy.isoformat())
    )

    reporte = respuesta.context["reporte"]
    assert reporte.cantidad_ventas == 1
    assert reporte.total_vendido == Decimal("20000")
    assert [venta.pk for venta in reporte.ventas] == [venta_hoy.pk]


@pytest.mark.django_db
def test_vista_muestra_indicadores_y_acciones(client, admin, vendedor, producto, crear_venta):
    hoy = timezone.localdate()
    crear_venta(vendedor, producto, total=10000, fecha=_mediodia(hoy))
    client.force_login(admin)

    respuesta = client.get(
        _consulta("reportes:inicio", desde=hoy.isoformat(), hasta=hoy.isoformat())
    )

    contenido = respuesta.content.decode()
    assert respuesta.status_code == 200
    assert "Reporte de ventas" in contenido
    assert "Exportar Excel" in contenido
    assert "Exportar PDF" in contenido
    assert "Detalle de ventas" in contenido
    assert "$10.000" in contenido
    assert "{%" not in contenido
    assert "{{" not in contenido


@pytest.mark.django_db
def test_exportar_excel_incluye_hojas_y_datos(client, admin, vendedor, producto, crear_venta):
    hoy = timezone.localdate()
    venta = crear_venta(vendedor, producto, total=10000, fecha=_mediodia(hoy))
    client.force_login(admin)

    respuesta = client.get(
        _consulta(
            "reportes:exportar_excel",
            desde=hoy.isoformat(),
            hasta=hoy.isoformat(),
        )
    )

    assert respuesta.status_code == 200
    assert respuesta["Content-Type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert f"reporte_ventas_{hoy:%Y%m%d}_{hoy:%Y%m%d}.xlsx" in respuesta["Content-Disposition"]

    libro = load_workbook(BytesIO(respuesta.content))
    assert libro.sheetnames == ["Resumen", "Ventas", "Detalle", "Productos"]
    assert libro["Ventas"]["A1"].value == "ID"
    assert libro["Ventas"]["A2"].value == venta.pk
    assert libro["Ventas"]["H2"].value == 10000
    assert libro["Detalle"]["D2"].value == "Libro de prueba"
    assert libro["Productos"]["C2"].value == 1


@pytest.mark.django_db
def test_exportar_excel_respeta_filtro_vendedor(
    client, admin, vendedor, vendedor_dos, producto, crear_venta
):
    hoy = timezone.localdate()
    crear_venta(vendedor, producto, total=10000, fecha=_mediodia(hoy))
    venta_ana = crear_venta(vendedor_dos, producto, total=20000, fecha=_mediodia(hoy))
    client.force_login(admin)

    respuesta = client.get(
        _consulta(
            "reportes:exportar_excel",
            desde=hoy.isoformat(),
            hasta=hoy.isoformat(),
            vendedor=vendedor_dos.pk,
        )
    )

    libro = load_workbook(BytesIO(respuesta.content))
    hoja = libro["Ventas"]
    assert hoja.max_row == 2
    assert hoja["A2"].value == venta_ana.pk
    assert hoja["C2"].value == "Ana Pérez"


@pytest.mark.django_db
def test_exportar_pdf_entrega_un_archivo_valido(client, admin, vendedor, producto, crear_venta):
    hoy = timezone.localdate()
    crear_venta(vendedor, producto, total=10000, fecha=_mediodia(hoy))
    client.force_login(admin)

    respuesta = client.get(
        _consulta(
            "reportes:exportar_pdf",
            desde=hoy.isoformat(),
            hasta=hoy.isoformat(),
        )
    )

    assert respuesta.status_code == 200
    assert respuesta["Content-Type"] == "application/pdf"
    assert f"reporte_ventas_{hoy:%Y%m%d}_{hoy:%Y%m%d}.pdf" in respuesta["Content-Disposition"]
    assert respuesta.content.startswith(b"%PDF")
    assert len(respuesta.content) > 1000


@pytest.mark.django_db
def test_exportaciones_tambien_requieren_administrador(client, vendedor):
    client.force_login(vendedor)
    client.raise_request_exception = False

    for nombre in ("reportes:exportar_excel", "reportes:exportar_pdf"):
        respuesta = client.get(reverse(nombre))
        assert respuesta.status_code == 403


@pytest.mark.django_db
def test_reporte_incluye_productos_con_stock_bajo_y_exportacion(
    client, admin, producto
):
    bajo = Producto.objects.create(
        sku="REP-BAJO",
        nombre="Cuaderno con stock bajo",
        precio_costo=1000,
        precio_venta=2000,
        stock_actual=2,
        stock_minimo=5,
        categoria=producto.categoria,
    )
    hoy = timezone.localdate()
    client.force_login(admin)

    respuesta = client.get(
        _consulta("reportes:inicio", desde=hoy.isoformat(), hasta=hoy.isoformat())
    )

    assert respuesta.status_code == 200
    stock_bajo = respuesta.context["reporte"].stock_bajo
    assert len(stock_bajo) == 1
    assert stock_bajo[0]["sku"] == bajo.sku
    assert stock_bajo[0]["faltante"] == 3
    contenido = respuesta.content.decode()
    assert "Productos con stock bajo" in contenido
    assert bajo.nombre in contenido

    excel = client.get(
        _consulta("reportes:exportar_excel", desde=hoy.isoformat(), hasta=hoy.isoformat())
    )
    libro = load_workbook(BytesIO(excel.content))
    valores = [
        celda.value
        for fila in libro["Resumen"].iter_rows()
        for celda in fila
    ]
    assert "Stock bajo" in valores
    assert bajo.nombre in valores


@pytest.mark.django_db
def test_cierre_caja_registra_auditoria_y_muestra_totales(
    client, admin, vendedor, producto, crear_venta, monkeypatch
):
    hoy = timezone.localdate()
    crear_venta(
        vendedor, producto, total=10000, fecha=_mediodia(hoy), medio=Pago.Medio.EFECTIVO
    )
    crear_venta(
        vendedor, producto, total=5000, fecha=_mediodia(hoy), medio=Pago.Medio.TARJETA
    )
    crear_venta(
        vendedor,
        producto,
        total=7000,
        estado=Venta.Estado.ANULADA,
        fecha=_mediodia(hoy),
    )
    llamadas = []
    monkeypatch.setattr(
        "apps.reportes.views.registrar_evento",
        lambda **kwargs: llamadas.append(kwargs) or True,
    )
    client.force_login(admin)

    respuesta = client.post(
        reverse("reportes:cierre_caja"), {"dia": hoy.isoformat()}
    )

    assert respuesta.status_code == 200
    cierre = respuesta.context["cierre"]
    assert cierre.cantidad_ventas == 2
    assert cierre.total_vendido == Decimal("15000")
    assert cierre.cantidad_anuladas == 1
    assert cierre.total_anulado == Decimal("7000")
    assert {fila["nombre"]: fila["total"] for fila in cierre.por_medio} == {
        "Efectivo": Decimal("10000"),
        "Tarjeta": Decimal("5000"),
    }
    assert len(llamadas) == 1
    assert llamadas[0]["tipo"] == "cierre_caja"
    assert llamadas[0]["detalle"]["dia"] == hoy.isoformat()
    assert llamadas[0]["detalle"]["total_vendido"] == 15000
    contenido = respuesta.content.decode()
    assert "Cierre de caja" in contenido
    assert "$15.000" in contenido


@pytest.mark.django_db
def test_cierre_caja_requiere_administrador_y_post(client, admin, vendedor):
    client.force_login(vendedor)
    client.raise_request_exception = False
    assert client.post(reverse("reportes:cierre_caja"), {}).status_code == 403

    client.force_login(admin)
    assert client.get(reverse("reportes:cierre_caja")).status_code == 405


@pytest.mark.django_db
def test_dashboard_admin_muestra_ventas_del_dia(client, admin, vendedor, producto, crear_venta):
    hoy = timezone.localdate()
    crear_venta(vendedor, producto, total=10000, fecha=_mediodia(hoy))
    client.force_login(admin)

    respuesta = client.get(reverse("usuarios:inicio"))

    assert respuesta.status_code == 200
    assert respuesta.context["ventas_dia"] == Decimal("10000")
    assert respuesta.context["transacciones_turno"] == 1
    contenido = respuesta.content.decode()
    assert "$10.000" in contenido


# ==========================================================
# Reporte de inventario
# ==========================================================


@pytest.mark.django_db
def test_inventario_requiere_admin(client, vendedor):
    client.force_login(vendedor)
    assert client.get(reverse("reportes:inventario")).status_code == 403


@pytest.mark.django_db
def test_inventario_kpis(client, admin, producto):
    client.force_login(admin)
    Producto.objects.create(
        sku="REP-002", nombre="Libro agotado", precio_costo=1000,
        precio_venta=2000, stock_actual=0, stock_minimo=1,
        categoria=producto.categoria,
    )
    html = client.get(reverse("reportes:inventario")).content.decode()
    assert "Valorización a costo" in html
    assert "500.000" in html or "500000" in html  # 100 uds × 5.000
    assert "REP-002" in html


@pytest.mark.django_db
def test_inventario_filtro_estado_agotado(client, admin, producto):
    Producto.objects.create(
        sku="REP-003", nombre="Mapa agotado", precio_costo=2000,
        precio_venta=4000, stock_actual=0, stock_minimo=2,
        categoria=producto.categoria,
    )
    client.force_login(admin)
    html = client.get(
        reverse("reportes:inventario"), {"estado": "agotado"}
    ).content.decode()
    assert "REP-003" in html
    assert "REP-001" not in html


@pytest.mark.django_db
def test_inventario_filtro_categoria(client, admin, producto):
    otra = Categoria.objects.create(nombre="Revistas de reportes")
    Producto.objects.create(
        sku="REP-004", nombre="Revista", precio_costo=500,
        precio_venta=1000, stock_actual=30, categoria=otra,
    )
    client.force_login(admin)
    html = client.get(
        reverse("reportes:inventario"), {"categoria": producto.categoria.pk}
    ).content.decode()
    assert "REP-001" in html
    assert "REP-004" not in html


@pytest.mark.django_db
def test_inventario_export_csv(client, admin, producto):
    client.force_login(admin)
    r = client.get(reverse("reportes:inventario_csv"))
    assert r.status_code == 200
    assert r["Content-Type"].startswith("text/csv")
    cuerpo = r.content.decode("utf-8")
    assert "REP-001" in cuerpo
    assert "Valor costo" in cuerpo
