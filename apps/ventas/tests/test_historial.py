from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.ventas.models import Venta

pytestmark = pytest.mark.django_db


def antigua(venta, dias):
    Venta.objects.filter(pk=venta.pk).update(creada=timezone.now() - timedelta(days=dias))
    return venta


def ids(respuesta):
    return {v.pk for v in respuesta.context["pagina"]}


def test_historial_requiere_login(client):
    assert client.get(reverse("ventas:historial")).status_code == 302


def test_vendedor_solo_ve_sus_ventas_del_dia(cliente_vendedor, vendedor, otro_vendedor, crear_producto, venta_factory):
    p = crear_producto(stock=5)
    mia_hoy = venta_factory(vendedor, p)
    mia_ayer = antigua(venta_factory(vendedor, p), 1)
    ajena_hoy = venta_factory(otro_vendedor, p)
    r = cliente_vendedor.get(reverse("ventas:historial"))
    assert ids(r) == {mia_hoy.pk}
    assert mia_ayer.pk not in ids(r) and ajena_hoy.pk not in ids(r)


def test_vendedor_no_puede_saltarse_la_restriccion_con_filtros(cliente_vendedor, vendedor, otro_vendedor,
                                                              crear_producto, venta_factory):
    p = crear_producto(stock=5)
    mia = venta_factory(vendedor, p)
    venta_factory(otro_vendedor, p)
    antigua(venta_factory(vendedor, p), 3)
    r = cliente_vendedor.get(reverse("ventas:historial"),
                             {"vendedor": otro_vendedor.pk, "desde": "2000-01-01", "estado": "anulada"})
    assert ids(r) == {mia.pk}
    # Sin formulario de filtros elevados (vendedor ni fechas).
    fragmento = r.content.decode().split("<table")[0]
    assert 'name="vendedor"' not in fragmento
    assert 'name="desde"' not in fragmento


def test_detalle_del_vendedor_solo_propias_del_dia(cliente_vendedor, vendedor, otro_vendedor, crear_producto, venta_factory):
    p = crear_producto(stock=5)
    mia = venta_factory(vendedor, p)
    ajena = venta_factory(otro_vendedor, p)
    vieja = antigua(venta_factory(vendedor, p), 2)
    assert cliente_vendedor.get(reverse("ventas:detalle", args=[mia.pk])).status_code == 200
    assert cliente_vendedor.get(reverse("ventas:detalle", args=[ajena.pk])).status_code == 404
    assert cliente_vendedor.get(reverse("ventas:detalle", args=[vieja.pk])).status_code == 404


def test_admin_ve_todo_y_filtra(cliente_admin, vendedor, otro_vendedor, crear_producto, venta_factory, admin_user):
    p = crear_producto(stock=9)
    a = venta_factory(vendedor, p)
    b = antigua(venta_factory(otro_vendedor, p), 10)
    c = venta_factory(otro_vendedor, p, estado="anulada", motivo_anulacion="x",
                      fecha_anulacion=timezone.now(), anulada_por=admin_user)
    url = reverse("ventas:historial")
    assert ids(cliente_admin.get(url)) == {a.pk, b.pk, c.pk}
    assert ids(cliente_admin.get(url, {"vendedor": otro_vendedor.pk})) == {b.pk, c.pk}
    assert ids(cliente_admin.get(url, {"estado": "anulada"})) == {c.pk}
    assert ids(cliente_admin.get(url, {"estado": "completada"})) == {a.pk, b.pk}
    hoy = timezone.localdate().isoformat()
    assert ids(cliente_admin.get(url, {"desde": hoy})) == {a.pk, c.pk}
    assert ids(cliente_admin.get(url, {"hasta": (timezone.localdate() - timedelta(days=5)).isoformat()})) == {b.pk}
    rango = {"desde": (timezone.localdate() - timedelta(days=12)).isoformat(),
             "hasta": (timezone.localdate() - timedelta(days=8)).isoformat()}
    assert ids(cliente_admin.get(url, rango)) == {b.pk}


def test_filtros_invalidos_se_ignoran(cliente_admin, vendedor, crear_producto, venta_factory):
    p = crear_producto(stock=5)
    a = venta_factory(vendedor, p)
    r = cliente_admin.get(reverse("ventas:historial"), {"desde": "basura", "vendedor": "x", "estado": "otro"})
    assert r.status_code == 200 and ids(r) == {a.pk}


def test_detalle_muestra_precios_historicos_y_pagos(cliente_admin, vendedor, crear_producto, venta_factory):
    p = crear_producto(precio=12345, nombre="Rayuela", stock=5)
    v = venta_factory(vendedor, p, cantidad=2)
    p.precio_venta = 1
    p.save()
    html = cliente_admin.get(reverse("ventas:detalle", args=[v.pk])).content.decode()
    assert "Rayuela" in html and "12.345" in html.replace(",", ".") and "24.690" in html.replace(",", ".")
    assert "Tarjeta" in html and "Completada" in html


def test_admin_anula_desde_el_detalle(cliente_admin, admin_user, vendedor, crear_producto, venta_factory):
    p = crear_producto(stock=5)
    v = venta_factory(vendedor, p)
    r = cliente_admin.post(reverse("ventas:anular", args=[v.pk]), {"motivo": "Cliente se arrepintió"}, follow=True)
    assert r.status_code == 200 and "anulada" in r.content.decode().lower()
    v.refresh_from_db()
    assert v.estado == "anulada" and v.anulada_por == admin_user
    html = cliente_admin.get(reverse("ventas:detalle", args=[v.pk])).content.decode()
    assert "Cliente se arrepintió" in html and "Venta anulada" in html


def test_anular_sin_motivo_muestra_error_y_no_anula(cliente_admin, vendedor, crear_producto, venta_factory):
    v = venta_factory(vendedor, crear_producto(stock=5))
    r = cliente_admin.post(reverse("ventas:anular", args=[v.pk]), {"motivo": "  "}, follow=True)
    assert "motivo" in r.content.decode().lower()
    v.refresh_from_db()
    assert v.estado == "completada"


def test_vendedor_no_puede_anular(cliente_vendedor, vendedor, crear_producto, venta_factory):
    v = venta_factory(vendedor, crear_producto(stock=5))
    assert cliente_vendedor.post(reverse("ventas:anular", args=[v.pk]), {"motivo": "x"}).status_code == 403
    v.refresh_from_db()
    assert v.estado == "completada"


def test_el_detalle_no_ofrece_anular_al_vendedor(cliente_vendedor, vendedor, crear_producto, venta_factory):
    v = venta_factory(vendedor, crear_producto(stock=5))
    assert "Anular venta" not in cliente_vendedor.get(reverse("ventas:detalle", args=[v.pk])).content.decode()


def test_anular_exige_post(cliente_admin, vendedor, crear_producto, venta_factory):
    v = venta_factory(vendedor, crear_producto(stock=5))
    assert cliente_admin.get(reverse("ventas:anular", args=[v.pk])).status_code == 405


def test_raiz_de_ventas_lleva_al_pos(cliente_vendedor):
    r = cliente_vendedor.get("/ventas/")
    assert r.status_code == 302 and r["Location"] == reverse("ventas:pos")


def test_filtro_clp():
    from decimal import Decimal

    from apps.ventas.templatetags.ventas_extras import clp
    assert clp(Decimal("12345")) == "$12.345" and clp(0) == "$0" and clp(1234567) == "$1.234.567"
    assert clp(None) == "—" and clp("x") == "—" and clp(-5000) == "-$5.000"
