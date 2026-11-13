import pytest
from django.urls import reverse

from apps.ventas import validacion
from apps.ventas.models import Venta

pytestmark = pytest.mark.django_db


# ------------------------------------------------- RUT chileno (módulo 11)

@pytest.mark.parametrize("rut,esperado", [
    ("12.345.678-5", "12345678-5"),
    ("12345678-5", "12345678-5"),
    ("123456785", "12345678-5"),
    ("76.086.428-5", "76086428-5"),
    ("76.086.428-6", None),          # DV incorrecto
    ("12345678-0", None),            # DV incorrecto
    ("123-4", None),                 # cuerpo corto
    ("1-9", None),                   # el cuerpo debe tener 7 u 8 dígitos
    ("", None),
    ("abc", None),
])
def test_normalizar_rut(rut, esperado):
    assert validacion.normalizar_rut(rut) == esperado


@pytest.mark.parametrize("cuerpo,dv", [("12345678", "5"), ("76086428", "5"), ("1", "9")])
def test_digito_verificador(cuerpo, dv):
    assert validacion.digito_verificador(cuerpo) == dv


# --------------------------------------------------- datos de la factura

def test_documento_boleta_por_defecto():
    assert validacion.normalizar_documento(None)["tipo_documento"] == "boleta"


def test_documento_factura_canoniza_el_rut():
    doc = validacion.normalizar_documento({
        "tipo_documento": "factura", "rut_receptor": "12.345.678-5",
        "razon_social": " Libros Ltda. ", "giro": "Venta de libros",
        "direccion_receptor": "Providencia 123",
    })
    assert doc == {
        "tipo_documento": "factura", "rut_receptor": "12345678-5",
        "razon_social": "Libros Ltda.", "giro": "Venta de libros",
        "direccion_receptor": "Providencia 123",
    }


# ----------------------------------------------- api_historial_hoy y boleta

def test_historial_hoy_solo_ventas_del_dia(reglas_iva, cliente_vendedor, vendedor,
                                           otro_vendedor, crear_producto, venta_factory):
    venta_factory(vendedor, crear_producto(), total=10000)
    venta_factory(otro_vendedor, crear_producto(sku="X"), total=5000)
    r = cliente_vendedor.get(reverse("ventas:api_historial_hoy"))
    datos = r.json()
    assert r.status_code == 200
    # El vendedor solo ve SUS ventas y todas son de hoy.
    assert [v["vendedor"] for v in datos["ventas"]] == ["vendedor1"]
    assert datos["ventas"][0]["estado"] == "completada"


def test_historial_hoy_admin_ve_todo(cliente_admin, vendedor, otro_vendedor,
                                     crear_producto, venta_factory):
    venta_factory(vendedor, crear_producto(), total=10000)
    venta_factory(otro_vendedor, crear_producto(sku="X"), total=5000)
    datos = cliente_admin.get(reverse("ventas:api_historial_hoy")).json()
    assert len(datos["ventas"]) == 2


def test_historial_hoy_requiere_login(client):
    assert client.get(reverse("ventas:api_historial_hoy")).status_code == 302


def test_boleta_devuelve_documento_completo(reglas_iva, cliente_vendedor, vendedor,
                                            crear_producto, venta_factory):
    p = crear_producto(precio=10000)
    venta = venta_factory(vendedor, p, cantidad=2, total=20000, iva=3193)
    Venta.objects.filter(pk=venta.pk).update(
        tipo_documento="factura", rut_receptor="12345678-5",
        razon_social="Libros Ltda.", giro="Venta de libros",
        direccion_receptor="Providencia 123")
    r = cliente_vendedor.get(reverse("ventas:api_boleta", args=[venta.pk]))
    d = r.json()
    assert r.status_code == 200
    assert (d["folio"], d["tipo_documento"], d["total"], d["neto"]) == (
        venta.pk, "factura", "20000", "16807")
    assert d["receptor"]["rut"] == "12345678-5"
    assert d["items"][0]["cantidad"] == 2


def test_boleta_requiere_login(client):
    assert client.get(reverse("ventas:api_boleta", args=[1])).status_code == 302


def test_boleta_de_otro_vendedor_404(cliente_vendedor, admin_user, crear_producto, venta_factory):
    venta = venta_factory(admin_user, crear_producto())
    assert cliente_vendedor.get(reverse("ventas:api_boleta", args=[venta.pk])).status_code == 404
    assert cliente_admin_boleta(venta.pk).status_code == 200


def cliente_admin_boleta(pk):
    from django.test import Client

    c = Client()
    c.force_login(admin_user_for_boleta())
    return c.get(reverse("ventas:api_boleta", args=[pk]))


def admin_user_for_boleta():
    from django.contrib.auth import get_user_model

    return get_user_model().objects.get(rol="admin")
