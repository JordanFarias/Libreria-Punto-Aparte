from decimal import Decimal as D

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.ventas.models import DetalleVenta, Pago, Venta

pytestmark = pytest.mark.django_db


def test_vuelto_es_entregado_menos_aplicado(vendedor, crear_producto, venta_factory):
    v = venta_factory(vendedor, crear_producto(precio=10000))
    assert v.vuelto == 0
    Pago.objects.all().delete()
    Pago.objects.create(venta=v, medio="efectivo", monto=6000, monto_entregado=10000)
    Pago.objects.create(venta=v, medio="tarjeta", monto=4000)
    assert v.vuelto == D("4000")


@pytest.mark.parametrize("datos", [
    {"medio": "tarjeta", "monto": 100, "monto_entregado": 200},   # entregado solo en efectivo
    {"medio": "efectivo", "monto": 100, "monto_entregado": 50},   # entregó menos de lo aplicado
    {"medio": "efectivo", "monto": 0},
    {"medio": "efectivo", "monto": -5},
])
def test_pago_restricciones_de_base(vendedor, crear_producto, venta_factory, datos):
    v = venta_factory(vendedor, crear_producto())
    with pytest.raises(IntegrityError), transaction.atomic():
        Pago.objects.create(venta=v, **datos)


@pytest.mark.parametrize("datos", [
    {"cantidad": 0, "precio_unitario": 100, "subtotal": 0},
    {"cantidad": 2, "precio_unitario": 100, "subtotal": 150},    # subtotal incoherente
    {"cantidad": 1, "precio_unitario": -1, "subtotal": -1},
])
def test_detalle_restricciones_de_base(vendedor, crear_producto, categoria, datos):
    v = Venta.objects.create(vendedor=vendedor, subtotal=0, iva=0, total=0)
    p = crear_producto()
    with pytest.raises(IntegrityError), transaction.atomic():
        DetalleVenta.objects.create(venta=v, producto=p, **datos)


def test_detalle_no_repite_producto_en_una_venta(vendedor, crear_producto, venta_factory):
    p = crear_producto()
    v = venta_factory(vendedor, p)
    with pytest.raises(IntegrityError), transaction.atomic():
        DetalleVenta.objects.create(venta=v, producto=p, cantidad=1, precio_unitario=1, subtotal=1)


def test_importes_negativos_o_descuento_mayor_al_subtotal(vendedor):
    for datos in ({"subtotal": -1, "iva": 0, "total": 0},
                  {"subtotal": 100, "descuento": 200, "iva": 0, "total": 0}):
        with pytest.raises(IntegrityError), transaction.atomic():
            Venta.objects.create(vendedor=vendedor, **datos)


def test_historial_protegido_contra_borrados(vendedor, crear_producto, venta_factory):
    p = crear_producto()
    v = venta_factory(vendedor, p)
    with pytest.raises(ProtectedError):
        p.delete()          # el producto vendido no se puede borrar
    with pytest.raises(ProtectedError):
        v.delete()          # la venta con detalles tampoco
    with pytest.raises(ProtectedError):
        vendedor.delete()


# --------------------------------------------------- restricciones nuevas

def test_factura_exige_datos_del_receptor(vendedor):
    datos_base = dict(vendedor=vendedor, subtotal=100, iva=19, total=119)
    Venta.objects.create(tipo_documento="boleta", **datos_base)  # ok
    with pytest.raises(IntegrityError), transaction.atomic():
        Venta.objects.create(tipo_documento="factura", **datos_base)
    Venta.objects.create(
        tipo_documento="factura", rut_receptor="12345678-5",
        razon_social="Libros Ltda.", giro="Venta de libros",
        direccion_receptor="Providencia 123", **datos_base,
    )  # completa sí se guarda


def test_tipo_tarjeta_solo_con_medio_tarjeta(vendedor, crear_producto, venta_factory):
    v = venta_factory(vendedor, crear_producto())
    with pytest.raises(IntegrityError), transaction.atomic():
        Pago.objects.create(venta=v, medio="efectivo", monto=100, tipo_tarjeta="debito")
    Pago.objects.create(
        venta=v, medio="tarjeta", monto=100,
        tipo_tarjeta="credito", codigo_autorizacion="0099",
    )  # con tarjeta sí se guarda
