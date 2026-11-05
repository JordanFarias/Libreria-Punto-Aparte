import json

import pytest
from django.test import Client
from django.urls import reverse

pytestmark = pytest.mark.django_db


def post_json(client, url, datos):
    return client.post(url, data=json.dumps(datos), content_type="application/json")


def test_pos_requiere_login(client):
    r = client.get(reverse("ventas:pos"))
    assert r.status_code == 302 and "login" in r["Location"]


def test_pos_carga_para_vendedor_y_admin(cliente_vendedor, client, admin_user):
    r = cliente_vendedor.get(reverse("ventas:pos"))
    assert r.status_code == 200 and b'id="pos-buscador"' in r.content
    client.force_login(admin_user)
    assert client.get(reverse("ventas:pos")).status_code == 200


def test_api_buscar_requiere_login(client):
    assert client.get(reverse("ventas:api_buscar_producto"), {"q": "x"}).status_code == 302


def test_api_buscar_por_codigo(cliente_vendedor, crear_producto):
    crear_producto(codigo_barras="123", nombre="Rayuela", precio=7000, stock=4)
    r = cliente_vendedor.get(reverse("ventas:api_buscar_producto"), {"q": "123"})
    datos = r.json()
    assert r.status_code == 200 and datos["exacto"] is True
    assert datos["resultados"][0]["nombre"] == "Rayuela"
    assert datos["resultados"][0]["precio"] == "7000"


def test_api_buscar_sin_resultados(cliente_vendedor):
    r = cliente_vendedor.get(reverse("ventas:api_buscar_producto"), {"q": "nada"})
    assert r.json() == {"exacto": False, "resultados": []}


def test_api_buscar_solo_get(cliente_vendedor):
    assert cliente_vendedor.post(reverse("ventas:api_buscar_producto")).status_code == 405


def test_calcular_ok_con_descuento(cliente_admin, crear_producto):
    p = crear_producto(precio=10000, stock=5)
    r = post_json(cliente_admin, reverse("ventas:api_calcular_carrito"),
                  {"items": [{"producto_id": p.pk, "cantidad": 2}], "descuento_pct": "10"})
    d = r.json()
    assert r.status_code == 200
    assert (d["subtotal"], d["descuento"]) == ("20000", "2000")
    assert (d["iva"], d["total"]) == ("2874", "18000") and d["iva_pendiente"] is False
    assert d["lineas"][0]["subtotal"] == "20000"


def test_calcular_descuento_solo_administrador(cliente_vendedor, crear_producto):
    p = crear_producto()
    r = post_json(cliente_vendedor, reverse("ventas:api_calcular_carrito"),
                  {"items": [{"producto_id": p.pk, "cantidad": 1}], "descuento_pct": "10"})
    assert r.status_code == 403
    assert r.json()["error"] == "Solo un administrador puede aplicar descuentos"
    # Un descuento de 0 sí lo puede enviar cualquier vendedor.
    r0 = post_json(cliente_vendedor, reverse("ventas:api_calcular_carrito"),
                   {"items": [{"producto_id": p.pk, "cantidad": 1}], "descuento_pct": "0"})
    assert r0.status_code == 200


def test_pos_descuento_deshabilitado_para_vendedor(cliente_vendedor, client, admin_user):
    html = cliente_vendedor.get(reverse("ventas:pos")).content.decode()
    assert 'id="pos-descuento-pct"' in html and "disabled" in html.split('id="pos-descuento-pct"')[1][:200]
    client.force_login(admin_user)
    html_admin = client.get(reverse("ventas:pos")).content.decode()
    assert "disabled" not in html_admin.split('id="pos-descuento-pct"')[1][:200]


def test_calcular_ignora_precio_enviado_por_el_cliente(cliente_vendedor, crear_producto):
    p = crear_producto(precio=10000)
    r = post_json(cliente_vendedor, reverse("ventas:api_calcular_carrito"),
                  {"items": [{"producto_id": p.pk, "cantidad": 1, "precio_unitario": 1}]})
    assert r.json()["subtotal"] == "10000"


def test_calcular_stock_insuficiente_409(cliente_vendedor, crear_producto):
    p = crear_producto(stock=1)
    r = post_json(cliente_vendedor, reverse("ventas:api_calcular_carrito"),
                  {"items": [{"producto_id": p.pk, "cantidad": 2}]})
    assert r.status_code == 409 and r.json()["error"] == "Stock insuficiente"


@pytest.mark.parametrize("cuerpo", [
    {"items": [{"producto_id": 999999, "cantidad": 1}]},
    {"items": [{"producto_id": 1, "cantidad": 0}]},
    {"items": "x"},
    {"items": [], "descuento_pct": "150"},
    {"items": [], "descuento_pct": "abc"},
])
def test_calcular_entradas_invalidas_400(cliente_vendedor, crear_producto, cuerpo):
    crear_producto()
    r = post_json(cliente_vendedor, reverse("ventas:api_calcular_carrito"), cuerpo)
    assert r.status_code == 400 and "error" in r.json()


def test_calcular_json_roto_400(cliente_vendedor):
    r = cliente_vendedor.post(reverse("ventas:api_calcular_carrito"), data="{no", content_type="application/json")
    assert r.status_code == 400


def test_calcular_carrito_vacio(cliente_vendedor):
    r = post_json(cliente_vendedor, reverse("ventas:api_calcular_carrito"), {"items": []})
    assert r.status_code == 200 and r.json()["lineas"] == [] and r.json()["subtotal"] == "0"


def test_calcular_exige_login_y_csrf(vendedor):
    anonimo = Client(enforce_csrf_checks=True)
    # El middleware de login del proyecto redirige antes de llegar a la vista.
    r = post_json(anonimo, reverse("ventas:api_calcular_carrito"), {"items": []})
    assert r.status_code == 302 and "login" in r["Location"]
    con_sesion = Client(enforce_csrf_checks=True)
    con_sesion.force_login(vendedor)
    assert post_json(con_sesion, reverse("ventas:api_calcular_carrito"), {"items": []}).status_code == 403


def test_calcular_solo_post(cliente_vendedor):
    assert cliente_vendedor.get(reverse("ventas:api_calcular_carrito")).status_code == 405
