"""
Pruebas del ajuste manual de stock (Julio).
Ejecutar con:  pytest apps/inventario/tests_stock.py
"""
import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.inventario.models import Categoria, Producto
from apps.inventario.services import ajustar_stock, calcular_stock_nuevo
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
def producto(db):
    categoria = Categoria.objects.create(nombre="Cuadernos")
    return Producto.objects.create(
        sku="CUA-001", nombre="Cuaderno universitario", precio_venta=1990,
        stock_actual=10, stock_minimo=3, categoria=categoria,
    )


def _url(producto):
    return reverse("inventario:producto_ajustar_stock", args=[producto.pk])


def _post(client, producto, **cambios):
    datos = {"tipo": "entrada", "cantidad": "5", "motivo": "reposicion", "comentario": ""}
    datos.update(cambios)
    return client.post(_url(producto), datos)


# ---------- Servicio ----------

def test_calcular_stock_nuevo():
    assert calcular_stock_nuevo(10, "entrada", 5) == 15
    assert calcular_stock_nuevo(10, "salida", 4) == 6
    assert calcular_stock_nuevo(10, "salida", 10) == 0
    assert calcular_stock_nuevo(10, "fijar", 3) == 3
    with pytest.raises(ValidationError):
        calcular_stock_nuevo(10, "salida", 11)


def test_ajustar_stock_servicio(producto):
    assert ajustar_stock(producto.pk, "entrada", 5) == (10, 15)
    producto.refresh_from_db()
    assert producto.stock_actual == 15
    with pytest.raises(ValidationError):
        ajustar_stock(producto.pk, "salida", 99)
    producto.refresh_from_db()
    assert producto.stock_actual == 15


# ---------- Vista ----------

def test_entrada_suma_y_registra_auditoria(client, admin_user, producto, auditoria):
    client.force_login(admin_user)
    r = _post(client, producto, tipo="entrada", cantidad="5", motivo="reposicion")
    assert r.status_code == 302
    producto.refresh_from_db()
    assert producto.stock_actual == 15
    eventos = [e for e in auditoria if e["tipo"] == "stock_ajustado"]
    assert len(eventos) == 1
    detalle = eventos[0]["detalle"]
    assert detalle["sku"] == "CUA-001"
    assert detalle["stock_anterior"] == 10 and detalle["stock_nuevo"] == 15
    assert detalle["tipo_ajuste"] == "entrada" and detalle["cantidad"] == 5
    assert "Reposición" in detalle["motivo"]
    assert eventos[0]["usuario"] == admin_user


def test_salida_resta(client, admin_user, producto):
    client.force_login(admin_user)
    _post(client, producto, tipo="salida", cantidad="4", motivo="merma")
    producto.refresh_from_db()
    assert producto.stock_actual == 6


def test_fijar_stock(client, admin_user, producto):
    client.force_login(admin_user)
    _post(client, producto, tipo="fijar", cantidad="42", motivo="conteo")
    producto.refresh_from_db()
    assert producto.stock_actual == 42


def test_fijar_stock_en_cero_es_valido(client, admin_user, producto):
    client.force_login(admin_user)
    r = _post(client, producto, tipo="fijar", cantidad="0", motivo="conteo")
    assert r.status_code == 302
    producto.refresh_from_db()
    assert producto.stock_actual == 0


def test_salida_mayor_al_stock_se_rechaza(client, admin_user, producto, auditoria):
    client.force_login(admin_user)
    r = _post(client, producto, tipo="salida", cantidad="11", motivo="merma")
    assert r.status_code == 200
    assert r.context["form"].errors["cantidad"]
    producto.refresh_from_db()
    assert producto.stock_actual == 10
    assert not [e for e in auditoria if e["tipo"] == "stock_ajustado"]


def test_cantidad_cero_en_entrada_se_rechaza(client, admin_user, producto):
    client.force_login(admin_user)
    r = _post(client, producto, tipo="entrada", cantidad="0")
    assert r.status_code == 200
    assert r.context["form"].errors["cantidad"]


def test_cantidad_negativa_se_rechaza(client, admin_user, producto):
    client.force_login(admin_user)
    r = _post(client, producto, cantidad="-5")
    assert r.status_code == 200
    assert r.context["form"].errors["cantidad"]
    producto.refresh_from_db()
    assert producto.stock_actual == 10


def test_motivo_es_obligatorio(client, admin_user, producto):
    client.force_login(admin_user)
    r = _post(client, producto, motivo="")
    assert r.status_code == 200
    assert r.context["form"].errors["motivo"]
    producto.refresh_from_db()
    assert producto.stock_actual == 10


def test_motivo_otro_exige_comentario(client, admin_user, producto):
    client.force_login(admin_user)
    r = _post(client, producto, motivo="otro", comentario="  ")
    assert r.status_code == 200
    assert r.context["form"].errors["comentario"]
    r = _post(client, producto, motivo="otro", comentario="Regalo para el colegio")
    assert r.status_code == 302


def test_se_puede_ajustar_un_producto_desactivado(client, admin_user, producto):
    producto.activo = False
    producto.save()
    client.force_login(admin_user)
    r = _post(client, producto, tipo="entrada", cantidad="1")
    assert r.status_code == 302
    producto.refresh_from_db()
    assert producto.stock_actual == 11 and producto.activo is False


def test_avisa_si_la_auditoria_no_esta_disponible(client, admin_user, producto, monkeypatch):
    monkeypatch.setattr("apps.inventario.views.registrar_evento", lambda *a, **k: False)
    client.force_login(admin_user)
    r = client.post(
        _url(producto),
        {"tipo": "entrada", "cantidad": "2", "motivo": "reposicion", "comentario": ""},
        follow=True,
    )
    producto.refresh_from_db()
    assert producto.stock_actual == 12  # el ajuste se aplica igual
    assert "no se pudo registrar en la auditoría" in r.content.decode()


def test_formulario_muestra_stock_actual(client, admin_user, producto):
    client.force_login(admin_user)
    r = client.get(_url(producto))
    assert r.status_code == 200
    html = r.content.decode()
    assert "Ajustar stock" in html and "CUA-001" in html


# ---------- Permisos ----------

def test_vendedor_no_puede_ajustar_stock(client, vendedor, producto):
    client.force_login(vendedor)
    assert client.get(_url(producto)).status_code == 403
    assert _post(client, producto).status_code == 403
    producto.refresh_from_db()
    assert producto.stock_actual == 10


def test_sin_login_redirige(client, producto):
    r = client.get(_url(producto))
    assert r.status_code == 302 and reverse("usuarios:login") in r.url


def test_producto_inexistente_da_404(client, admin_user):
    client.force_login(admin_user)
    r = client.get(reverse("inventario:producto_ajustar_stock", args=[99999]))
    assert r.status_code == 404
