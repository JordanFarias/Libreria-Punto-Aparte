"""
Pruebas del listado y el CRUD de productos (Julio).
Ejecutar con:  pytest apps/inventario/tests_crud.py
"""
import pytest
from django.urls import reverse

from apps.inventario.models import Categoria, Marca, Producto
from apps.usuarios.models import Usuario


@pytest.fixture(autouse=True)
def auditoria(monkeypatch):
    """Evita conectarse a MongoDB en las pruebas y permite revisar qué se registró."""
    eventos = []

    def falso_registrar(tipo, usuario=None, detalle=None, ip=None):
        eventos.append({"tipo": tipo, "usuario": usuario, "detalle": detalle})
        return True

    monkeypatch.setattr("apps.inventario.views.registrar_evento", falso_registrar)
    monkeypatch.setattr("apps.auditoria.signals.registrar_evento", falso_registrar)
    return eventos


@pytest.fixture
def admin_user(db):
    return Usuario.objects.create_superuser(username="admin1", password="AdminPass123!")


@pytest.fixture
def vendedor(db):
    return Usuario.objects.create_user(
        username="cajero1", password="CajeroPass123!", rol=Usuario.Rol.VENDEDOR
    )


@pytest.fixture
def datos(db):
    cuadernos = Categoria.objects.create(nombre="Cuadernos")
    universitarios = Categoria.objects.create(nombre="Universitarios", categoria_padre=cuadernos)
    lapices = Categoria.objects.create(nombre="Lápices")
    torre = Marca.objects.create(nombre="Torre")
    faber = Marca.objects.create(nombre="Faber")
    p1 = Producto.objects.create(
        sku="CUA-001", codigo_barras="7801111111111", nombre="Cuaderno universitario 100 hojas",
        precio_venta=1990, stock_actual=25, stock_minimo=5, categoria=universitarios, marca=torre,
    )
    p2 = Producto.objects.create(
        sku="LAP-001", codigo_barras="7802222222222", nombre="Lápiz grafito",
        precio_venta=490, stock_actual=2, stock_minimo=5, categoria=lapices, marca=faber,
    )
    p3 = Producto.objects.create(
        sku="GOM-001", nombre="Goma inactiva", precio_venta=350, stock_actual=9,
        stock_minimo=1, categoria=lapices, activo=False,
    )
    return {
        "cuadernos": cuadernos, "universitarios": universitarios, "lapices": lapices,
        "torre": torre, "faber": faber, "p1": p1, "p2": p2, "p3": p3,
    }


def _datos_post(categoria, **cambios):
    base = {
        "sku": "NUE-001",
        "codigo_barras": "",
        "nombre": "Producto nuevo",
        "descripcion": "",
        "precio_costo": "1000",
        "precio_venta": "1990",
        "stock_actual": "5",
        "stock_minimo": "2",
        "categoria": categoria.pk,
        "marca": "",
        "proveedor": "",
        "activo": "on",
    }
    base.update(cambios)
    return base


# ---------- Listado ----------

def test_listado_requiere_login(client):
    r = client.get(reverse("inventario:inicio"))
    assert r.status_code == 302
    assert reverse("usuarios:login") in r.url


def test_vendedor_ve_listado_sin_acciones_de_edicion(client, vendedor, datos):
    client.force_login(vendedor)
    r = client.get(reverse("inventario:inicio"))
    html = r.content.decode()
    assert r.status_code == 200
    assert "CUA-001" in html
    assert reverse("inventario:producto_crear") not in html
    assert reverse("inventario:producto_editar", args=[datos["p1"].pk]) not in html


def test_vendedor_no_ve_inactivos_aunque_lo_pida(client, vendedor, datos):
    client.force_login(vendedor)
    r = client.get(reverse("inventario:inicio"), {"estado": "todos"})
    assert "GOM-001" not in r.content.decode()


def test_admin_ve_activos_por_defecto_e_inactivos_con_filtro(client, admin_user, datos):
    client.force_login(admin_user)
    por_defecto = client.get(reverse("inventario:inicio")).content.decode()
    assert "GOM-001" not in por_defecto
    inactivos = client.get(reverse("inventario:inicio"), {"estado": "inactivo"}).content.decode()
    assert "GOM-001" in inactivos and "CUA-001" not in inactivos
    todos = client.get(reverse("inventario:inicio"), {"estado": "todos"}).content.decode()
    assert "GOM-001" in todos and "CUA-001" in todos


@pytest.mark.parametrize("busqueda", ["universitario", "cua-001", "7801111", "cuaderno 100"])
def test_busqueda_por_nombre_sku_codigo_o_varias_palabras(client, vendedor, datos, busqueda):
    client.force_login(vendedor)
    html = client.get(reverse("inventario:inicio"), {"q": busqueda}).content.decode()
    assert "CUA-001" in html
    assert "LAP-001" not in html


def test_filtro_categoria_incluye_subcategorias(client, vendedor, datos):
    client.force_login(vendedor)
    r = client.get(reverse("inventario:inicio"), {"categoria": datos["cuadernos"].pk})
    html = r.content.decode()
    assert "CUA-001" in html  # está en la subcategoría "Universitarios"
    assert "LAP-001" not in html


def test_filtro_marca(client, vendedor, datos):
    client.force_login(vendedor)
    html = client.get(reverse("inventario:inicio"), {"marca": datos["faber"].pk}).content.decode()
    assert "LAP-001" in html and "CUA-001" not in html


def test_filtro_stock_bajo(client, vendedor, datos):
    client.force_login(vendedor)
    html = client.get(reverse("inventario:inicio"), {"stock_bajo": "1"}).content.decode()
    assert "LAP-001" in html  # stock 2 <= mínimo 5
    assert "CUA-001" not in html  # stock 25 > mínimo 5


def test_filtros_invalidos_no_rompen_el_listado(client, vendedor, datos):
    client.force_login(vendedor)
    r = client.get(
        reverse("inventario:inicio"), {"categoria": "abc", "marca": "x'; --", "page": "999"}
    )
    assert r.status_code == 200


def test_paginacion(client, vendedor, datos):
    for i in range(25):
        Producto.objects.create(
            sku=f"MAS-{i:03d}", nombre=f"Producto masivo {i}", precio_venta=100,
            categoria=datos["lapices"],
        )
    client.force_login(vendedor)
    r = client.get(reverse("inventario:inicio"))
    assert len(r.context["productos"]) == 20
    r2 = client.get(reverse("inventario:inicio"), {"page": 2})
    assert r2.status_code == 200 and len(r2.context["productos"]) > 0


# ---------- Permisos ----------

def test_vendedor_no_puede_crear_editar_ni_desactivar(client, vendedor, datos):
    client.force_login(vendedor)
    p = datos["p1"]
    assert client.get(reverse("inventario:producto_crear")).status_code == 403
    assert client.get(reverse("inventario:producto_editar", args=[p.pk])).status_code == 403
    assert client.post(reverse("inventario:producto_toggle_activo", args=[p.pk])).status_code == 403
    p.refresh_from_db()
    assert p.activo is True


# ---------- Crear ----------

def test_admin_crea_producto(client, admin_user, datos, auditoria):
    client.force_login(admin_user)
    r = client.post(reverse("inventario:producto_crear"), _datos_post(datos["lapices"]))
    assert r.status_code == 302
    nuevo = Producto.objects.get(sku="NUE-001")
    assert nuevo.stock_actual == 5 and nuevo.codigo_barras is None
    assert [e["tipo"] for e in auditoria if e["tipo"].startswith("producto_")] == ["producto_creado"]


def test_crear_rechaza_sku_duplicado_sin_importar_mayusculas(client, admin_user, datos):
    client.force_login(admin_user)
    r = client.post(
        reverse("inventario:producto_crear"), _datos_post(datos["lapices"], sku="cua-001")
    )
    assert r.status_code == 200
    assert r.context["form"].errors["sku"]
    assert Producto.objects.filter(sku__iexact="cua-001").count() == 1


def test_crear_rechaza_codigo_de_barras_duplicado(client, admin_user, datos):
    client.force_login(admin_user)
    r = client.post(
        reverse("inventario:producto_crear"),
        _datos_post(datos["lapices"], codigo_barras="7801111111111"),
    )
    assert r.status_code == 200
    assert r.context["form"].errors["codigo_barras"]


def test_varios_productos_sin_codigo_de_barras(client, admin_user, datos):
    client.force_login(admin_user)
    for sku in ("SIN-001", "SIN-002"):
        r = client.post(reverse("inventario:producto_crear"), _datos_post(datos["lapices"], sku=sku))
        assert r.status_code == 302
    assert Producto.objects.filter(codigo_barras__isnull=True, sku__startswith="SIN-").count() == 2


def test_crear_rechaza_stock_negativo(client, admin_user, datos):
    client.force_login(admin_user)
    r = client.post(
        reverse("inventario:producto_crear"), _datos_post(datos["lapices"], stock_actual="-3")
    )
    assert r.status_code == 200
    assert r.context["form"].errors["stock_actual"]
    assert not Producto.objects.filter(sku="NUE-001").exists()


def test_crear_rechaza_precio_negativo(client, admin_user, datos):
    client.force_login(admin_user)
    r = client.post(
        reverse("inventario:producto_crear"), _datos_post(datos["lapices"], precio_venta="-10")
    )
    assert r.status_code == 200
    assert r.context["form"].errors["precio_venta"]


# ---------- Editar y desactivar ----------

def test_editar_actualiza_datos_pero_no_el_stock(client, admin_user, datos):
    client.force_login(admin_user)
    p = datos["p1"]
    r = client.post(
        reverse("inventario:producto_editar", args=[p.pk]),
        _datos_post(
            datos["universitarios"], sku="CUA-001", codigo_barras="7801111111111",
            nombre="Cuaderno renovado", precio_venta="2490", stock_actual="999",
        ),
    )
    assert r.status_code == 302
    p.refresh_from_db()
    assert p.nombre == "Cuaderno renovado" and p.precio_venta == 2490
    assert p.stock_actual == 25  # el stock solo cambia con el ajuste manual


def test_editar_permite_conservar_su_propio_sku_y_codigo(client, admin_user, datos):
    client.force_login(admin_user)
    p = datos["p1"]
    r = client.post(
        reverse("inventario:producto_editar", args=[p.pk]),
        _datos_post(datos["universitarios"], sku="CUA-001", codigo_barras="7801111111111"),
    )
    assert r.status_code == 302


def test_toggle_desactiva_y_reactiva_sin_borrar(client, admin_user, datos, auditoria):
    client.force_login(admin_user)
    p = datos["p1"]
    url = reverse("inventario:producto_toggle_activo", args=[p.pk])
    assert client.post(url).status_code == 302
    p.refresh_from_db()
    assert p.activo is False and Producto.objects.filter(pk=p.pk).exists()
    client.post(url)
    p.refresh_from_db()
    assert p.activo is True
    tipos = [e["tipo"] for e in auditoria if e["tipo"].startswith("producto_")]
    assert tipos == ["producto_desactivado", "producto_activado"]


def test_toggle_no_acepta_get(client, admin_user, datos):
    client.force_login(admin_user)
    r = client.get(reverse("inventario:producto_toggle_activo", args=[datos["p1"].pk]))
    assert r.status_code == 405
