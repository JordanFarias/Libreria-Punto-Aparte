# Pruebas de la maqueta visual del POS (vista, permisos y estados de demostración).
import pytest
from django.urls import reverse

from apps.usuarios.models import Usuario


@pytest.fixture
def vendedor(db):
    return Usuario.objects.create_user("caja.pos", password="Fuerte2026#", rol="vendedor")


@pytest.fixture
def admin(db):
    return Usuario.objects.create_superuser("admin.pos", password="Fuerte2026#")


def test_pos_requiere_sesion(client):
    r = client.get(reverse("ventas:pos"))
    assert r.status_code == 302
    assert r.url.startswith(reverse("usuarios:login"))


def test_pos_accesible_al_admin_y_vendedor(client, admin, vendedor):
    for usuario in (admin, vendedor):
        client.force_login(usuario)
        r = client.get(reverse("ventas:pos"))
        assert r.status_code == 200
        html = r.content.decode()
        assert "ventas/pos.html" in [t.name for t in r.templates]
        assert 'data-pos-contenedor' in html
        assert 'data-pos-buscar' in html
        assert 'data-pos-cobrar' in html


def test_pos_estados_de_demostracion(client, vendedor):
    client.force_login(vendedor)
    for estado in ("vacio", "resultados", "carrito", "cobro", "gracias"):
        r = client.get(reverse("ventas:pos"), {"estado": estado})
        assert r.status_code == 200
        assert f'window.__POS_ESTADO_INICIAL = "{estado}";' in r.content.decode()


def test_pos_sin_etiquetas_django_literales(client, vendedor):
    client.force_login(vendedor)
    r = client.get(reverse("ventas:pos"), {"estado": "carrito"})
    html = r.content.decode()
    assert "{%" not in html, "Se encontró '{%' literal en la maqueta del POS"
    assert "{{" not in html, "Se encontró '{{' literal en la maqueta del POS"


def test_pos_no_consulta_bd_de_negocio(client, vendedor, django_assert_max_num_queries):
    """La maqueta es estática del lado del servidor: solo sesión y usuario."""
    client.force_login(vendedor)
    with django_assert_max_num_queries(5):
        client.get(reverse("ventas:pos"))
