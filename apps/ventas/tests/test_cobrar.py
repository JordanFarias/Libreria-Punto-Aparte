import json

import pytest
from django.test import Client
from django.urls import reverse

from apps.inventario.models import Producto
from apps.ventas import integraciones
from apps.ventas.models import Venta

pytestmark = pytest.mark.django_db
URL = "ventas:api_cobrar"


def cobrar(client, items, pagos, **extra):
    return client.post(reverse(URL), data=json.dumps({"items": items, "pagos": pagos, **extra}),
                       content_type="application/json")


def test_cobro_exitoso(reglas_iva, cliente_vendedor, vendedor, crear_producto):
    p = crear_producto(precio=10000, stock=5)
    r = cobrar(cliente_vendedor, [{"producto_id": p.pk, "cantidad": 2}],
               [{"medio": "efectivo", "monto": 25000}])
    d = r.json()
    assert r.status_code == 201
    assert (d["total"], d["vuelto"], d["boleta_url"]) == ("20000", "5000", None)
    assert d["pagos"] == [{"medio": "efectivo", "monto": "20000", "monto_entregado": "25000"}]
    venta = Venta.objects.get(pk=d["venta_id"])
    assert venta.vendedor == vendedor
    assert Producto.objects.get(pk=p.pk).stock_actual == 3


def test_el_vendedor_es_el_usuario_autenticado(reglas_iva, cliente_vendedor, vendedor, otro_vendedor, crear_producto):
    p = crear_producto(stock=5)
    r = cobrar(cliente_vendedor, [{"producto_id": p.pk, "cantidad": 1}],
               [{"medio": "efectivo", "monto": 10000}], vendedor=otro_vendedor.pk, vendedor_id=otro_vendedor.pk)
    assert Venta.objects.get(pk=r.json()["venta_id"]).vendedor == vendedor


def test_notifica_la_venta_tras_el_commit(reglas_iva, monkeypatch, cliente_vendedor, crear_producto,
                                          django_capture_on_commit_callbacks):
    avisos = []
    monkeypatch.setattr(integraciones, "notificar_venta_finalizada", avisos.append)
    p = crear_producto(precio=10000, stock=5)
    with django_capture_on_commit_callbacks(execute=True):
        cobrar(cliente_vendedor, [{"producto_id": p.pk, "cantidad": 1}], [{"medio": "tarjeta", "monto": 10000}])
    assert [str(a) for a in avisos] == ["10000"]


def test_exige_login_csrf_y_post(reglas_iva, client, vendedor):
    anonimo = cobrar(Client(enforce_csrf_checks=True), [], [])
    assert anonimo.status_code == 302 and "login" in anonimo["Location"]
    con_sesion = Client(enforce_csrf_checks=True)
    con_sesion.force_login(vendedor)
    assert cobrar(con_sesion, [], []).status_code == 403          # falta el token CSRF
    client.force_login(vendedor)
    assert client.get(reverse(URL)).status_code == 405


def test_stock_insuficiente_409(reglas_iva, cliente_vendedor, crear_producto):
    p = crear_producto(stock=1)
    r = cobrar(cliente_vendedor, [{"producto_id": p.pk, "cantidad": 2}], [{"medio": "efectivo", "monto": 20000}])
    assert r.status_code == 409 and r.json()["error"] == "Stock insuficiente"
    assert Venta.objects.count() == 0 and Producto.objects.get(pk=p.pk).stock_actual == 1


@pytest.mark.parametrize("pagos,mensaje", [
    ([{"medio": "efectivo", "monto": 5000}], "Pago insuficiente"),
    ([], "Debes registrar al menos un pago"),
    ([{"medio": "bitcoin", "monto": 10000}], "Medio de pago inválido"),
])
def test_pagos_invalidos_400(reglas_iva, cliente_vendedor, crear_producto, pagos, mensaje):
    p = crear_producto(precio=10000, stock=5)
    r = cobrar(cliente_vendedor, [{"producto_id": p.pk, "cantidad": 1}], pagos)
    assert r.status_code == 400 and r.json()["error"] == mensaje
    assert Venta.objects.count() == 0


def test_productos_invalidos_400(reglas_iva, cliente_vendedor):
    for items in ([], [{"producto_id": 999999, "cantidad": 1}], [{"producto_id": 1, "cantidad": 0}]):
        r = cobrar(cliente_vendedor, items, [{"medio": "efectivo", "monto": 1}])
        assert r.status_code == 400


def test_descuento_solo_administrador(reglas_iva, cliente_vendedor, cliente_admin, crear_producto):
    p = crear_producto(precio=10000, stock=5)
    items = [{"producto_id": p.pk, "cantidad": 1}]
    r = cobrar(cliente_vendedor, items, [{"medio": "efectivo", "monto": 10000}], descuento_pct="10")
    assert r.status_code == 403 and Venta.objects.count() == 0
    r = cobrar(cliente_admin, items, [{"medio": "efectivo", "monto": 9000}], descuento_pct="10")
    assert r.status_code == 201 and r.json()["descuento"] == "1000" and r.json()["total"] == "9000"


def test_descuento_fuera_de_rango_400(reglas_iva, cliente_admin, crear_producto):
    p = crear_producto(stock=5)
    r = cobrar(cliente_admin, [{"producto_id": p.pk, "cantidad": 1}],
               [{"medio": "efectivo", "monto": 10000}], descuento_pct="150")
    assert r.status_code == 400 and Venta.objects.count() == 0


def test_iva_pendiente_409(monkeypatch, cliente_vendedor, crear_producto):
    from apps.ventas import reglas
    monkeypatch.setattr(reglas, "TASA_IVA", None)
    p = crear_producto(stock=5)
    r = cobrar(cliente_vendedor, [{"producto_id": p.pk, "cantidad": 1}], [{"medio": "efectivo", "monto": 10000}])
    assert r.status_code == 409 and "IVA" in r.json()["error"] and Venta.objects.count() == 0


def test_json_roto_400(cliente_vendedor):
    r = cliente_vendedor.post(reverse(URL), data="{no", content_type="application/json")
    assert r.status_code == 400
