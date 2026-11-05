import pytest
from django.urls import reverse

from apps.usuarios.models import Usuario

from .models import Categoria, Marca, Producto, Proveedor

CLAVE = "Clave12345!"


@pytest.fixture
def admin(db):
    return Usuario.objects.create_superuser("admin_inventario", password=CLAVE)


@pytest.fixture
def vendedor(db):
    return Usuario.objects.create_user(
        "vendedor_inventario", password=CLAVE, rol=Usuario.Rol.VENDEDOR
    )


@pytest.fixture
def categoria(db):
    return Categoria.objects.create(nombre="Libros")


@pytest.fixture
def producto(db, categoria):
    return Producto.objects.create(
        sku="INV-001",
        nombre="Libro inicial",
        precio_costo=1000,
        precio_venta=2000,
        stock_actual=10,
        stock_minimo=2,
        categoria=categoria,
    )


def test_inventario_requiere_sesion(client):
    respuesta = client.get(reverse("inventario:inicio"))

    assert respuesta.status_code == 302
    assert reverse("usuarios:login") in respuesta.url


def test_panel_no_enlaza_al_admin_de_django(client, admin):
    client.force_login(admin)

    respuesta = client.get(reverse("inventario:inicio"))

    assert respuesta.status_code == 200
    assert "/admin/inventario/" not in respuesta.content.decode()
    assert reverse("inventario:productos") in respuesta.content.decode()


def test_vendedor_no_puede_crear_productos(client, vendedor, categoria):
    client.force_login(vendedor)
    client.raise_request_exception = False

    respuesta = client.post(
        reverse("inventario:producto_crear"),
        {
            "sku": "INV-002",
            "nombre": "Producto no permitido",
            "precio_costo": 1000,
            "precio_venta": 2000,
            "stock_actual": 1,
            "stock_minimo": 0,
            "categoria": categoria.pk,
        },
    )

    assert respuesta.status_code == 403
    assert not Producto.objects.filter(sku="INV-002").exists()


def test_admin_crea_producto_y_codigo_vacio_queda_nulo(client, admin, categoria):
    client.force_login(admin)

    respuesta = client.post(
        reverse("inventario:producto_crear"),
        {
            "sku": "INV-002",
            "codigo_barras": "",
            "nombre": "Cuaderno nuevo",
            "descripcion": "Producto de prueba",
            "precio_costo": 1500,
            "precio_venta": 2500,
            "stock_actual": 8,
            "stock_minimo": 3,
            "categoria": categoria.pk,
            "activo": "on",
        },
    )

    assert respuesta.status_code == 302
    producto = Producto.objects.get(sku="INV-002")
    assert producto.codigo_barras is None
    assert producto.categoria == categoria
    assert producto.activo is True


def test_admin_edita_producto(client, admin, producto):
    client.force_login(admin)

    respuesta = client.post(
        reverse("inventario:producto_editar", args=[producto.pk]),
        {
            "sku": producto.sku,
            "codigo_barras": producto.codigo_barras or "",
            "nombre": "Libro actualizado",
            "descripcion": "",
            "precio_costo": producto.precio_costo,
            "precio_venta": 3000,
            "stock_actual": 4,
            "stock_minimo": producto.stock_minimo,
            "categoria": producto.categoria_id,
            "activo": "on",
        },
    )

    assert respuesta.status_code == 302
    producto.refresh_from_db()
    assert producto.nombre == "Libro actualizado"
    assert producto.precio_venta == 3000
    assert producto.stock_actual == 4


def test_producto_desactivado_no_aparece_al_vendedor(client, admin, vendedor, producto):
    client.force_login(admin)
    respuesta = client.post(
        reverse("inventario:producto_toggle", args=[producto.pk])
    )
    assert respuesta.status_code == 302
    producto.refresh_from_db()
    assert producto.activo is False

    client.force_login(vendedor)
    lista = client.get(reverse("inventario:productos"))
    assert lista.status_code == 200
    assert producto.nombre not in lista.content.decode()


def test_admin_puede_reactivar_producto(client, admin, producto):
    producto.activo = False
    producto.save(update_fields=["activo"])
    client.force_login(admin)

    client.post(reverse("inventario:producto_toggle", args=[producto.pk]))

    producto.refresh_from_db()
    assert producto.activo is True


def test_admin_crea_categoria_marca_y_proveedor(client, admin):
    client.force_login(admin)

    categoria = client.post(
        reverse("inventario:categoria_crear"),
        {"nombre": "Escritorio", "activo": "on"},
    )
    marca = client.post(
        reverse("inventario:marca_crear"),
        {"nombre": "Marca nueva", "activo": "on"},
    )
    proveedor = client.post(
        reverse("inventario:proveedor_crear"),
        {
            "nombre": "Proveedor nuevo",
            "rut": "76.123.456-7",
            "telefono": "+56 9 1234 5678",
            "email": "proveedor@example.com",
            "activo": "on",
        },
    )

    assert categoria.status_code == 302
    assert marca.status_code == 302
    assert proveedor.status_code == 302
    assert Categoria.objects.filter(nombre="Escritorio").exists()
    assert Marca.objects.filter(nombre="Marca nueva").exists()
    assert Proveedor.objects.filter(nombre="Proveedor nuevo").exists()


def test_categoria_no_permite_padre_descendiente(client, admin, categoria):
    hija = Categoria.objects.create(nombre="Hija", categoria_padre=categoria)
    client.force_login(admin)

    respuesta = client.post(
        reverse("inventario:categoria_editar", args=[categoria.pk]),
        {
            "nombre": categoria.nombre,
            "categoria_padre": hija.pk,
            "activo": "on",
        },
    )

    assert respuesta.status_code == 200
    assert "no puede ser" in respuesta.content.decode()
    categoria.refresh_from_db()
    assert categoria.categoria_padre is None


def test_categoria_duplicada_en_mismo_nivel_es_rechazada(client, admin, categoria):
    client.force_login(admin)

    respuesta = client.post(
        reverse("inventario:categoria_crear"),
        {"nombre": categoria.nombre, "activo": "on"},
    )

    assert respuesta.status_code == 200
    assert Categoria.objects.filter(nombre=categoria.nombre).count() == 1


def test_paginas_de_gestion_renderizan_sin_etiquetas_literales(
    client, admin, producto
):
    client.force_login(admin)
    urls = [
        reverse("inventario:productos"),
        reverse("inventario:producto_crear"),
        reverse("inventario:producto_editar", args=[producto.pk]),
        reverse("inventario:categorias"),
        reverse("inventario:categoria_crear"),
        reverse("inventario:marcas"),
        reverse("inventario:marca_crear"),
        reverse("inventario:proveedores"),
        reverse("inventario:proveedor_crear"),
    ]

    for url in urls:
        respuesta = client.get(url)
        contenido = respuesta.content.decode()
        assert respuesta.status_code == 200
        assert "{%" not in contenido
        assert "{{" not in contenido
