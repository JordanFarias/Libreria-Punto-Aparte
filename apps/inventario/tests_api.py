"""
Pruebas para la API de inventario del POS y la vista de inicio provisional.
Responsable: Jordan (Parte A - contrato para Darek).
"""
import pytest
from django.urls import reverse

from apps.inventario.models import Categoria, Marca, Producto, Proveedor
from apps.usuarios.models import Usuario


@pytest.fixture
def categoria(db):
    return Categoria.objects.create(nombre="Papelería", activo=True)


@pytest.fixture
def marca(db):
    return Marca.objects.create(nombre="Torre", activo=True)


@pytest.fixture
def proveedor(db):
    return Proveedor.objects.create(nombre="Distribuidora Central", activo=True)


@pytest.fixture
def productos_muestra(db, categoria, marca, proveedor):
    p1 = Producto.objects.create(
        sku="CUAD-001",
        codigo_barras="7801234567890",
        nombre="Cuaderno College 100 Hojas",
        precio_costo=1000,
        precio_venta=1890,
        stock_actual=50,
        stock_minimo=10,
        categoria=categoria,
        marca=marca,
        proveedor=proveedor,
        activo=True,
    )
    p2 = Producto.objects.create(
        sku="LAPIZ-AZUL",
        codigo_barras="7809876543210",
        nombre="Lápiz Pasta Azul",
        precio_costo=200,
        precio_venta=490,
        stock_actual=3,
        stock_minimo=10,
        categoria=categoria,
        marca=marca,
        proveedor=proveedor,
        activo=True,
    )
    p3 = Producto.objects.create(
        sku="BORRADOR-01",
        codigo_barras=None,
        nombre="Goma de Borrar",
        precio_costo=150,
        precio_venta=350,
        stock_actual=0,
        stock_minimo=5,
        categoria=categoria,
        marca=marca,
        proveedor=proveedor,
        activo=False,  # Inactivo
    )
    return [p1, p2, p3]


@pytest.fixture
def cajero_user(db):
    return Usuario.objects.create_user(
        username="cajero1",
        password="CajeroPass123!",
        rol=Usuario.Rol.VENDEDOR,
        first_name="Carlos",
    )


@pytest.fixture
def admin_user(db):
    return Usuario.objects.create_superuser(
        username="admin1",
        password="AdminPass123!",
        first_name="Ana",
    )


def test_api_requiere_login(client):
    """Las rutas de API y la vista provisional exigen autenticación."""
    r1 = client.get(reverse("inventario:inventario_api:buscar"))
    assert r1.status_code == 302
    assert reverse("usuarios:login") in r1.url

    r2 = client.get(reverse("inventario:inventario_api:codigo", args=["7801234567890"]))
    assert r2.status_code == 302
    assert reverse("usuarios:login") in r2.url

    r3 = client.get(reverse("inventario:inicio"))
    assert r3.status_code == 302
    assert reverse("usuarios:login") in r3.url


def test_api_buscar_por_nombre(client, cajero_user, productos_muestra):
    """Busca productos activos por coincidencia de nombre."""
    client.force_login(cajero_user)
    res = client.get(reverse("inventario:inventario_api:buscar"), {"q": "Cuaderno"})
    assert res.status_code == 200
    assert "no-store" in res.headers.get("Cache-Control", "")
    data = res.json()
    assert len(data) == 1
    assert data[0]["sku"] == "CUAD-001"
    assert data[0]["nombre"] == "Cuaderno College 100 Hojas"
    assert data[0]["precio_venta"] == 1890
    assert data[0]["stock_actual"] == 50
    assert data[0]["codigo_barras"] == "7801234567890"


def test_api_buscar_por_sku(client, cajero_user, productos_muestra):
    """Busca productos activos por SKU."""
    client.force_login(cajero_user)
    res = client.get(reverse("inventario:inventario_api:buscar"), {"q": "LAPIZ-AZUL"})
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 1
    assert data[0]["nombre"] == "Lápiz Pasta Azul"


def test_api_buscar_por_codigo_barras(client, cajero_user, productos_muestra):
    """Busca productos activos por código de barras."""
    client.force_login(cajero_user)
    res = client.get(reverse("inventario:inventario_api:buscar"), {"q": "7801234567890"})
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 1
    assert data[0]["sku"] == "CUAD-001"


def test_api_buscar_excluye_inactivos(client, cajero_user, productos_muestra):
    """Los productos inactivos no deben aparecer en la búsqueda."""
    client.force_login(cajero_user)
    res = client.get(reverse("inventario:inventario_api:buscar"), {"q": "Goma"})
    assert res.status_code == 200
    assert res.json() == []


def test_api_buscar_sin_termino_o_sin_resultados(client, cajero_user, productos_muestra):
    """Búsqueda vacía o inexistente retorna lista vacía."""
    client.force_login(cajero_user)
    r1 = client.get(reverse("inventario:inventario_api:buscar"), {"q": ""})
    assert r1.status_code == 200
    assert r1.json() == []

    r2 = client.get(reverse("inventario:inventario_api:buscar"), {"q": "no-existe-xyz"})
    assert r2.status_code == 200
    assert r2.json() == []


def test_api_codigo_existente_por_codigo_barras(client, cajero_user, productos_muestra):
    """Retorna un producto por código de barras exacto."""
    client.force_login(cajero_user)
    res = client.get(reverse("inventario:inventario_api:codigo", args=["7801234567890"]))
    assert res.status_code == 200
    assert "no-store" in res.headers.get("Cache-Control", "")
    data = res.json()
    assert data["sku"] == "CUAD-001"
    assert data["precio_venta"] == 1890


def test_api_codigo_existente_por_sku(client, cajero_user, productos_muestra):
    """Retorna un producto por SKU si no tiene código de barras o si se escanea SKU."""
    client.force_login(cajero_user)
    res = client.get(reverse("inventario:inventario_api:codigo", args=["CUAD-001"]))
    assert res.status_code == 200
    data = res.json()
    assert data["nombre"] == "Cuaderno College 100 Hojas"


def test_api_codigo_inexistente_o_inactivo(client, cajero_user, productos_muestra):
    """Código inexistente o producto inactivo retorna 404 en JSON."""
    client.force_login(cajero_user)
    # Inexistente
    r1 = client.get(reverse("inventario:inventario_api:codigo", args=["9999999999999"]))
    assert r1.status_code == 404
    assert "error" in r1.json()

    # Inactivo
    r2 = client.get(reverse("inventario:inventario_api:codigo", args=["BORRADOR-01"]))
    assert r2.status_code == 404
    assert "error" in r2.json()


def test_vista_inicio_inventario_admin(client, admin_user, productos_muestra):
    """Admin puede ver el panel de inventario con métricas reales y atajos."""
    client.force_login(admin_user)
    res = client.get(reverse("inventario:inicio"))
    assert res.status_code == 200
    contenido = res.content.decode()
    assert "Gestión de Inventario" in contenido
    assert "Administración de Catálogo" in contenido
    assert reverse("inventario:producto_crear") in contenido
    assert "CUAD-001" in contenido


def test_vista_inicio_inventario_vendedor(client, cajero_user, productos_muestra):
    """Vendedor puede consultar productos pero no ve atajos de administración."""
    client.force_login(cajero_user)
    res = client.get(reverse("inventario:inicio"))
    assert res.status_code == 200
    contenido = res.content.decode()
    assert "Gestión de Inventario" in contenido
    assert "Administración de Catálogo" not in contenido
    assert "CUAD-001" in contenido
