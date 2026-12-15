"""Tests del módulo de ajustes de precios."""
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.usuarios.models import Usuario

from .models import Categoria, HistorialCambioPrecio, Producto

CLAVE = "Clave12345!"


@pytest.fixture
def admin(client, db):
    usuario = Usuario.objects.create_superuser("admin_precios", password=CLAVE)
    client.force_login(usuario)
    return usuario


@pytest.fixture
def vendedor(client, db):
    usuario = Usuario.objects.create_user(
        "vend_precios", password=CLAVE, rol=Usuario.Rol.VENDEDOR
    )
    client.force_login(usuario)
    return usuario


@pytest.fixture
def categoria(db):
    return Categoria.objects.create(nombre="Utiles")


@pytest.fixture
def producto(db, categoria):
    return Producto.objects.create(
        sku="PRE-001",
        nombre="Cuaderno grande",
        precio_costo=1000,
        precio_venta=1500,
        stock_actual=20,
        stock_minimo=2,
        categoria=categoria,
    )


@pytest.fixture
def producto_sin_costo(db, categoria):
    return Producto.objects.create(
        sku="PRE-002",
        nombre="Lapiz sin costo",
        precio_costo=0,
        precio_venta=500,
        stock_actual=50,
        stock_minimo=2,
        categoria=categoria,
    )


# ---------------- Página de ajustes ----------------


def test_pagina_requiere_admin(client, vendedor):
    r = client.get(reverse("inventario:precios"))
    assert r.status_code == 403


def test_pagina_renderiza_pestanas(client, admin, producto):
    html = client.get(reverse("inventario:precios")).content.decode()
    assert "Editar precios" in html
    assert "% Fijar margen" in html
    assert "Cambio personalizado" in html
    assert "Historial" in html
    assert "Cuaderno grande" in html


def test_pestanas_por_parametro(client, admin, producto):
    html = client.get(reverse("inventario:precios"), {"tab": "historial"}).content.decode()
    assert "Aún no hay ajustes de precios" in html


# ---------------- Edición individual ----------------


def test_guardar_individual_en_lote(client, admin, producto):
    otro = Producto.objects.create(
        sku="PRE-003", nombre="Lapiz", precio_costo=200,
        precio_venta=400, stock_actual=10, categoria=producto.categoria,
    )
    r = client.post(
        reverse("inventario:precios_individual"),
        {
            f"venta_{producto.pk}": "1800",
            f"costo_{producto.pk}": "1000",
            f"venta_{otro.pk}": "450",
            f"costo_{otro.pk}": "250",
        },
        follow=True,
    )
    assert r.status_code == 200
    producto.refresh_from_db()
    otro.refresh_from_db()
    assert producto.precio_venta == Decimal("1800")
    assert otro.precio_venta == Decimal("450")
    assert otro.precio_costo == Decimal("250")
    registro = HistorialCambioPrecio.objects.get(
        tipo=HistorialCambioPrecio.Tipo.INDIVIDUAL
    )
    assert registro.productos_afectados == 2
    assert registro.usuario == admin


def test_guardar_individual_ignora_sin_cambios(client, admin, producto):
    r = client.post(reverse("inventario:precios_individual"), {}, follow=True)
    assert r.status_code == 200
    assert not HistorialCambioPrecio.objects.exists()


def test_guardar_individual_rechaza_negativos(client, admin, producto):
    client.post(
        reverse("inventario:precios_individual"),
        {f"venta_{producto.pk}": "-5"},
        follow=True,
    )
    producto.refresh_from_db()
    assert producto.precio_venta == Decimal("1500")


# ---------------- Pestaña margen ----------------


@pytest.mark.django_db
def test_margen_subir_porcentaje_sobre_venta_actual(client, admin, producto):
    """Subir 30% sobre el precio de venta actual: 1500 * 1.30 = 1950."""
    client.post(
        reverse("inventario:precios_margen"),
        {
            "accion": "aplicar",
            "alcance": "todos",
            "porcentaje": "30",
            "sentido": "subir",
            "omitir": "1",
        },
        follow=True,
    )
    producto.refresh_from_db()
    assert producto.precio_venta == Decimal("1950")


@pytest.mark.django_db
def test_margen_bajar_porcentaje_sobre_venta_actual(client, admin, producto):
    """Bajar 10% sobre el precio de venta actual: 1500 * 0.90 = 1350."""
    client.post(
        reverse("inventario:precios_margen"),
        {
            "accion": "aplicar",
            "alcance": "todos",
            "porcentaje": "10",
            "sentido": "bajar",
            "omitir": "1",
        },
        follow=True,
    )
    producto.refresh_from_db()
    assert producto.precio_venta == Decimal("1350")


@pytest.mark.django_db
def test_margen_ajusta_tambien_producto_sin_costo(
    client, admin, producto, producto_sin_costo
):
    client.post(
        reverse("inventario:precios_margen"),
        {
            "accion": "aplicar",
            "alcance": "todos",
            "porcentaje": "25",
            "sentido": "subir",
            "omitir": "1",
        },
        follow=True,
    )
    producto.refresh_from_db()
    producto_sin_costo.refresh_from_db()
    assert producto.precio_venta == Decimal("1875")  # 1500 * 1.25
    assert producto_sin_costo.precio_venta == Decimal("625")  # 500 * 1.25


@pytest.mark.django_db
def test_margen_alcance_categoria(client, admin, producto, producto_sin_costo):
    otra = Categoria.objects.create(nombre="Papelería")
    ajeno = Producto.objects.create(
        sku="PRE-004", nombre="Tijera", precio_costo=800,
        precio_venta=1200, stock_actual=5, categoria=otra,
    )
    client.post(
        reverse("inventario:precios_margen"),
        {
            "accion": "aplicar",
            "alcance": "categoria",
            "categoria": producto.categoria.pk,
            "porcentaje": "10",
            "sentido": "subir",
            "omitir": "1",
        },
        follow=True,
    )
    producto.refresh_from_db()
    ajeno.refresh_from_db()
    assert producto.precio_venta == Decimal("1650")
    assert ajeno.precio_venta == Decimal("1200")  # fuera del alcance
    registro = HistorialCambioPrecio.objects.get(
        tipo=HistorialCambioPrecio.Tipo.MARGEN
    )
    assert registro.categoria == producto.categoria


def test_margen_porcentaje_invalido(client, admin, producto):
    client.post(
        reverse("inventario:precios_margen"),
        {
            "accion": "aplicar",
            "alcance": "todos",
            "porcentaje": "0",
            "sentido": "subir",
        },
        follow=True,
    )
    producto.refresh_from_db()
    assert producto.precio_venta == Decimal("1500")


@pytest.mark.django_db
def test_margen_vista_previa_redirige_y_no_modifica(client, admin, producto):
    r = client.post(
        reverse("inventario:precios_margen"),
        {
            "accion": "comprobar",
            "alcance": "todos",
            "porcentaje": "30",
            "sentido": "subir",
        },
        follow=True,
    )
    html = r.content.decode()
    assert "Vista previa" in html
    assert "1950" in html  # precio calculado
    producto.refresh_from_db()
    assert producto.precio_venta == Decimal("1500")  # intacto


# ---------------- Pestaña cambio personalizado ----------------


@pytest.mark.django_db
def test_personalizado_aumenta_porcentaje(client, admin, producto):
    client.post(
        reverse("inventario:precios_personalizado"),
        {
            "accion": "aplicar",
            "alcance": "todos",
            "campo": "venta",
            "sentido": "aumentar",
            "tipo_valor": "porcentaje",
            "valor": "10",
            "omitir": "1",
        },
        follow=True,
    )
    producto.refresh_from_db()
    assert producto.precio_venta == Decimal("1650")  # 1500 + 10%


@pytest.mark.django_db
def test_personalizado_baja_costo_monto_fijo(client, admin, producto):
    client.post(
        reverse("inventario:precios_personalizado"),
        {
            "accion": "aplicar",
            "alcance": "todos",
            "campo": "costo",
            "sentido": "disminuir",
            "tipo_valor": "monto",
            "valor": "250",
        },
        follow=True,
    )
    producto.refresh_from_db()
    assert producto.precio_costo == Decimal("750")


@pytest.mark.django_db
def test_personalizado_protege_bajo_costo(client, admin, producto, producto_sin_costo):
    """Venta que quedaría bajo el costo se omite con la protección activa."""
    client.post(
        reverse("inventario:precios_personalizado"),
        {
            "accion": "aplicar",
            "alcance": "todos",
            "campo": "venta",
            "sentido": "disminuir",
            "tipo_valor": "porcentaje",
            "valor": "50",
            "omitir": "1",
        },
        follow=True,
    )
    producto.refresh_from_db()
    producto_sin_costo.refresh_from_db()
    # 1500 - 50% = 750 < costo 1000 → omitido.
    assert producto.precio_venta == Decimal("1500")
    # 500 - 50% = 250 ≥ costo 0 → aplicado.
    assert producto_sin_costo.precio_venta == Decimal("250")


# ---------------- Historial ----------------


@pytest.mark.django_db
def test_historial_registra_usuario_y_regla(client, admin, producto):
    client.post(
        reverse("inventario:precios_personalizado"),
        {
            "accion": "aplicar",
            "alcance": "todos",
            "campo": "venta",
            "sentido": "aumentar",
            "tipo_valor": "monto",
            "valor": "100",
        },
        follow=True,
    )
    registro = HistorialCambioPrecio.objects.get(
        tipo=HistorialCambioPrecio.Tipo.PERSONALIZADO
    )
    assert registro.usuario == admin
    assert "Aumentar Precio de venta en $100 CLP" == registro.regla
    assert registro.productos_afectados == 1
    assert registro.detalle[0]["nuevo"] == "1600"
