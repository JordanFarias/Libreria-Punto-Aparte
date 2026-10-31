import pytest
from django.contrib.auth import get_user_model

from apps.inventario.models import Categoria, Producto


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
def admin_user(db):
    return get_user_model().objects.create_user("admin1", password="x", rol="admin")


@pytest.fixture
def cliente_vendedor(client, vendedor):
    client.force_login(vendedor)
    return client
