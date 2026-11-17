import json
from decimal import Decimal

import pytest
from asgiref.sync import async_to_sync
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse

from apps.inventario.models import Categoria, Marca, Producto
from apps.pantalla.consumers import CajeroConsumer
from apps.ventas.carrito import validar_items
from apps.ventas.descuentos import cotizar
from apps.ventas.forms import DescuentoForm
from apps.ventas.models import Descuento
from apps.ventas.services import crear_venta

pytestmark = pytest.mark.django_db


def regla(tipo="GENERAL", porcentaje=20, **extra):
    return Descuento.objects.create(nombre="Oferta", porcentaje=porcentaje, tipo_aplicacion=tipo, **extra)


def post_json(client, nombre, datos):
    return client.post(reverse(nombre), json.dumps(datos), content_type="application/json")


@pytest.fixture
def mixto(crear_producto, categoria):
    marca = Marca.objects.create(nombre="Editorial")
    libro = crear_producto(precio=1001, stock=10, marca=marca)
    lapiz = Producto.objects.create(sku="LAP", nombre="Lápiz", precio_venta=501,
                                    stock_actual=10, categoria=Categoria.objects.create(nombre="Lápices"))
    regla("CATEGORIA", 20, categoria=categoria)
    regla("MARCA", 30, marca=marca)
    return [{"producto_id": libro.pk, "cantidad": 2}, {"producto_id": lapiz.pk, "cantidad": 2}]


def test_descuento_solo_productos_coincidentes_y_mayor_porcentaje(mixto):
    lineas, totales = cotizar(validar_items(mixto))
    assert [linea.descuento for linea in lineas] == [Decimal(601), Decimal(0)]
    assert [linea.descuento_porcentaje for linea in lineas] == [30, 0]
    assert totales.subtotal == 3004
    assert totales.descuento == 601
    assert totales.total == 2403
    assert totales.total == sum(linea.total for linea in lineas)
    assert totales.total - totales.iva + totales.iva == totales.total


def test_inactivo_no_se_aplica(mixto):
    Descuento.objects.update(activo=False)
    lineas, totales = cotizar(validar_items(mixto))
    assert totales.descuento == 0
    assert all(linea.descuento == 0 for linea in lineas)


def test_general_se_aplica_al_saldo_y_se_puede_omitir_por_fila(mixto):
    general = regla(porcentaje=10)
    lineas, totales = cotizar(validar_items(mixto), descuento_general_id=general.pk)
    assert [linea.descuento for linea in lineas] == [741, 100]
    assert [linea.descuento_porcentaje for linea in lineas] == [37, 10]
    assert totales.descuento == 841
    lineas, totales = cotizar(validar_items(mixto), descuento_general_id=general.pk,
                              sin_descuento_ids=[mixto[0]["producto_id"]])
    assert [linea.descuento for linea in lineas] == [0, 100]
    assert lineas[0].descuento_omitido
    assert totales.total == 2904


def test_redondeo_general_reparte_cada_peso_exactamente(crear_producto):
    productos = [crear_producto(sku=f"P-{i}", precio=1) for i in range(3)]
    items = [{"producto_id": p.pk, "cantidad": 1} for p in productos]
    general = regla(porcentaje=33)
    lineas, totales = cotizar(validar_items(items), descuento_general_id=general.pk)
    assert [linea.descuento for linea in lineas] == [1, 0, 0]
    assert totales.descuento == sum(linea.descuento for linea in lineas) == 1
    assert totales.total == 2


def test_vendedor_puede_aplicar_general_pero_no_inventar_porcentajes(cliente_vendedor, mixto):
    general = regla(porcentaje=10)
    r = post_json(cliente_vendedor, "ventas:api_calcular_carrito", {
        "items": mixto, "descuento_general_id": general.pk,
    })
    assert r.status_code == 200
    assert r.json()["total"] == "2163"
    assert post_json(cliente_vendedor, "ventas:api_calcular_carrito", {
        "items": mixto, "descuento_pct": 100,
    }).status_code == 403
    general.activo = False
    general.save()
    assert post_json(cliente_vendedor, "ventas:api_calcular_carrito", {
        "items": mixto, "descuento_general_id": general.pk,
    }).status_code == 400


@pytest.mark.parametrize("extra", [
    {"descuento_general_id": True}, {"descuento_general_id": "1"},
    {"descuento_general_id": 999999}, {"sin_descuento_ids": "1"},
    {"sin_descuento_ids": [True]}, {"sin_descuento_ids": [-1]},
])
def test_api_rechaza_configuracion_invalida(cliente_vendedor, mixto, extra):
    r = post_json(cliente_vendedor, "ventas:api_calcular_carrito", {"items": mixto, **extra})
    assert r.status_code == 400


def test_cobrar_guarda_descuentos_por_fila_y_total(cliente_vendedor, mixto):
    general = regla(porcentaje=10)
    datos = {"items": mixto, "descuento_general_id": general.pk}
    calculo = post_json(cliente_vendedor, "ventas:api_calcular_carrito", datos).json()
    cobro = post_json(cliente_vendedor, "ventas:api_cobrar", {
        **datos, "pagos": [{"medio": "efectivo", "monto": int(calculo["total"])}],
    })
    assert cobro.status_code == 201
    doc = cobro.json()
    assert doc["total"] == calculo["total"]
    assert doc["descuento"] == calculo["descuento"]
    assert [i["descuento"] for i in doc["items"]] == ["741", "100"]
    assert sum(int(i["descuento"]) for i in doc["items"]) == int(doc["descuento"])
    Descuento.objects.all().delete()
    guardado = cliente_vendedor.get(reverse("ventas:api_boleta", args=[doc["venta_id"]])).json()
    assert guardado["items"] == doc["items"]
    assert "Descuento" in cliente_vendedor.get(reverse("ventas:boleta_imprimir", args=[doc["venta_id"]])).content.decode()


def test_cobro_revalida_regla_desactivada(vendedor, mixto):
    general = regla(porcentaje=10, activo=False)
    from apps.ventas.excepciones import DescuentoInvalido
    with pytest.raises(DescuentoInvalido):
        crear_venta(vendedor, mixto, [], descuento_general_id=general.pk)


def test_venta_con_descuento_cien_por_ciento_no_exige_pago(vendedor, crear_producto):
    producto = crear_producto(precio=1000)
    general = regla(porcentaje=100)
    venta = crear_venta(vendedor, [{"producto_id": producto.pk, "cantidad": 1}], [],
                        descuento_general_id=general.pk)
    assert venta.total == venta.iva == 0
    assert venta.descuento == 1000
    assert venta.detalles.get().descuento == 1000
    assert not venta.pagos.exists()


@pytest.mark.django_db(transaction=True)
def test_pantalla_pos_y_cobro_comparten_importes(cliente_vendedor, vendedor, mixto):
    general = regla(porcentaje=10)
    datos = {"items": mixto, "descuento_general_id": general.pk,
             "sin_descuento_ids": [mixto[1]["producto_id"]]}
    pos = post_json(cliente_vendedor, "ventas:api_calcular_carrito", datos).json()
    pantalla = async_to_sync(CajeroConsumer()._armar_payload)(**datos, usuario=vendedor)
    assert pantalla["total"] == int(pos["total"])
    assert pantalla["iva"] == int(pos["iva"])
    assert [i["descuento"] for i in pantalla["items"]] == [int(i["descuento"]) for i in pos["lineas"]]
    assert [i["subtotal"] for i in pantalla["items"]] == [int(i["total"]) for i in pos["lineas"]]


@pytest.mark.parametrize("tipo,campo", [("CATEGORIA", "categoria"), ("MARCA", "marca")])
def test_formulario_exige_alcance_correcto(tipo, campo):
    form = DescuentoForm(data={"nombre": "Oferta", "porcentaje": 20, "tipo_aplicacion": tipo})
    assert not form.is_valid()
    assert campo in form.errors


@pytest.mark.parametrize("porcentaje", [0, -1, 101])
def test_modelo_rechaza_porcentaje_fuera_de_rango(porcentaje):
    with pytest.raises(ValidationError):
        Descuento(nombre="Inválido", porcentaje=porcentaje, tipo_aplicacion="GENERAL").full_clean()


def test_base_impide_reglas_incoherentes():
    with pytest.raises(IntegrityError), transaction.atomic():
        regla("CATEGORIA")


@pytest.mark.parametrize("nombre,metodo", [
    ("descuentos", "get"), ("descuento_crear", "get"), ("descuento_crear", "post"),
    ("descuento_editar", "get"), ("descuento_editar", "post"),
    ("descuento_toggle", "post"), ("descuento_eliminar", "post"),
])
def test_vendedor_no_administra_descuentos(cliente_vendedor, nombre, metodo):
    descuento = regla()
    args = [descuento.pk] if nombre not in ("descuentos", "descuento_crear") else []
    assert getattr(cliente_vendedor, metodo)(reverse(f"inventario:{nombre}", args=args)).status_code == 403
    assert Descuento.objects.get(pk=descuento.pk).activo


def test_crud_admin_y_menu(cliente_admin, cliente_vendedor, categoria):
    datos = {"nombre": "20% en Libros", "porcentaje": 20, "tipo_aplicacion": "CATEGORIA",
             "categoria": categoria.pk, "activo": "on"}
    assert cliente_admin.post(reverse("inventario:descuento_crear"), datos).status_code == 302
    descuento = Descuento.objects.get()
    pagina = cliente_admin.get(reverse("inventario:descuentos")).content.decode()
    assert "20% en Libros" in pagina and "Categoría: Libros" in pagina and "Activo" in pagina
    datos.update(nombre="General", tipo_aplicacion="GENERAL")
    assert cliente_admin.post(reverse("inventario:descuento_editar", args=[descuento.pk]), datos).status_code == 302
    descuento.refresh_from_db()
    assert descuento.categoria_id is None
    assert cliente_admin.get(reverse("inventario:descuento_toggle", args=[descuento.pk])).status_code == 405
    assert cliente_admin.post(reverse("inventario:descuento_toggle", args=[descuento.pk])).status_code == 302
    descuento.refresh_from_db()
    assert not descuento.activo
    url = reverse("inventario:descuentos")
    assert f'href="{url}"' not in cliente_vendedor.get(reverse("inventario:inicio")).content.decode()
    assert f'href="{url}"' in cliente_admin.get(reverse("inventario:inicio")).content.decode()
    assert cliente_admin.post(reverse("inventario:descuento_eliminar", args=[descuento.pk])).status_code == 302
    assert not Descuento.objects.exists()


def test_migracion_conserva_totales_y_reparte_descuentos_historicos(vendedor, crear_producto):
    from importlib import import_module

    from django.apps import apps
    from django.db import connection

    from apps.ventas.models import DetalleVenta, Venta

    venta = Venta.objects.create(vendedor=vendedor, subtotal=3, descuento=1, iva=0, total=2)
    for i in range(3):
        producto = crear_producto(sku=f"H-{i}", precio=1)
        DetalleVenta.objects.create(venta=venta, producto=producto, cantidad=1, precio_unitario=1, subtotal=1)
    modulo = import_module("apps.ventas.migrations.0005_repartir_descuentos_historicos")
    with connection.schema_editor(atomic=False) as editor:
        modulo.repartir_descuentos_historicos(apps, editor)
    venta.refresh_from_db()
    assert venta.total == 2 and venta.descuento == 1
    assert list(venta.detalles.values_list("descuento", flat=True)) == [1, 0, 0]


def test_anonimo_no_puede_administrar(client):
    assert client.get(reverse("inventario:descuentos")).status_code == 302
    assert client.post(reverse("inventario:descuento_crear"), {}).status_code == 302
