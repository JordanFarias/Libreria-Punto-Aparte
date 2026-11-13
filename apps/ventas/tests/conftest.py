from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model

from apps.inventario.models import Categoria, Producto
from apps.ventas import reglas
from apps.ventas.models import DetalleVenta, Pago, Venta


@pytest.fixture
def categoria(db):
    return Categoria.objects.create(nombre="Libros")


@pytest.fixture
def crear_producto(categoria):
    def _crear(sku="SKU-1", nombre="Cien años de soledad", precio=10000, stock=5, **extra):
        return Producto.objects.create(
            sku=sku, nombre=nombre, precio_venta=precio, stock_actual=stock,
            categoria=categoria, **extra,
        )
    return _crear


@pytest.fixture
def vendedor(db):
    return get_user_model().objects.create_user("vendedor1", password="x", rol="vendedor")


@pytest.fixture
def otro_vendedor(db):
    return get_user_model().objects.create_user("vendedor2", password="x", rol="vendedor")


@pytest.fixture
def admin_user(db):
    return get_user_model().objects.create_user("admin1", password="x", rol="admin")


@pytest.fixture
def cliente_vendedor(client, vendedor):
    client.force_login(vendedor)
    return client


@pytest.fixture
def cliente_admin(admin_user):
    from django.test import Client

    c = Client()
    c.force_login(admin_user)
    return c


@pytest.fixture
def reglas_iva(monkeypatch):
    """IVA definido SOLO para estas pruebas (19 %, precios con IVA incluido).

    Es un valor de prueba explícito: la regla real del negocio sigue
    pendiente en apps/ventas/reglas.py.
    """
    monkeypatch.setattr(reglas, "TASA_IVA", Decimal("0.19"))
    monkeypatch.setattr(reglas, "PRECIOS_INCLUYEN_IVA", True)


@pytest.fixture
def venta_factory(db):
    """Crea ventas directamente en la base (sin pasar por crear_venta)."""
    def _crear(vendedor, producto, cantidad=1, total=None, **extra):
        total = total if total is not None else producto.precio_venta * cantidad
        extra.setdefault("iva", 0)
        venta = Venta.objects.create(
            vendedor=vendedor, subtotal=total, descuento=0, total=total, **extra
        )
        DetalleVenta.objects.create(
            venta=venta, producto=producto, cantidad=cantidad,
            precio_unitario=producto.precio_venta, subtotal=producto.precio_venta * cantidad,
        )
        Pago.objects.create(venta=venta, medio="tarjeta", monto=total)
        return venta
    return _crear
