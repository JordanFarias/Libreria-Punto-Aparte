import time

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from apps.usuarios.models import Usuario
from apps.usuarios.permisos import rol_requerido


@pytest.fixture
def vendedor(db):
    return Usuario.objects.create_user("vendedor1", password="Clave12345!", rol="vendedor")


@pytest.fixture
def admin(db):
    return Usuario.objects.create_superuser("admin1", password="Clave12345!")


def _plantillas(respuesta):
    return [t.name for t in respuesta.templates if t.name]


def test_superusuario_queda_como_admin(admin):
    assert admin.rol == Usuario.Rol.ADMIN


def test_ruta_privada_redirige_al_login(client):
    r = client.get(reverse("usuarios:inicio"))
    assert r.status_code == 302
    assert r.url.startswith(reverse("usuarios:login"))


def test_pagina_de_login_es_publica(client):
    assert client.get(reverse("usuarios:login")).status_code == 200


def test_login_correcto(client, vendedor):
    r = client.post(
        reverse("usuarios:login"), {"username": "vendedor1", "password": "Clave12345!"}
    )
    assert r.status_code == 302
    assert r.url == reverse("usuarios:inicio")


def test_login_incorrecto_no_entra(client, vendedor):
    r = client.post(reverse("usuarios:login"), {"username": "vendedor1", "password": "mala"})
    assert r.status_code == 200
    assert "_auth_user_id" not in client.session
    assert "Usuario o contraseña incorrectos" in r.content.decode()


def test_decorador_bloquea_al_vendedor(rf, vendedor):
    @rol_requerido("admin")
    def vista(request):
        return "ok"

    request = rf.get("/x/")
    request.user = vendedor
    with pytest.raises(PermissionDenied):
        vista(request)


def test_decorador_deja_pasar_al_admin(rf, admin):
    @rol_requerido("admin")
    def vista(request):
        return "ok"

    request = rf.get("/x/")
    request.user = admin
    assert vista(request) == "ok"


def test_inactividad_cierra_la_sesion(client, vendedor, settings):
    client.force_login(vendedor)
    sesion = client.session
    sesion["ultima_actividad"] = time.time() - (settings.INACTIVIDAD_MINUTOS * 60 + 10)
    sesion.save()
    r = client.get(reverse("usuarios:inicio"))
    assert r.status_code == 302
    assert reverse("usuarios:login") in r.url


def test_aviso_de_inactividad_se_ve_en_el_login(client, vendedor, settings):
    client.force_login(vendedor)
    sesion = client.session
    sesion["ultima_actividad"] = time.time() - (settings.INACTIVIDAD_MINUTOS * 60 + 10)
    sesion.save()
    r = client.get(reverse("usuarios:inicio"), follow=True)
    assert "expirado por inactividad" in r.content.decode()


def test_inicio_admin_muestra_el_panel_de_administrador(client, admin):
    client.force_login(admin)
    r = client.get(reverse("usuarios:inicio"))
    assert r.status_code == 200
    assert "usuarios/admin_dashboard.html" in _plantillas(r)
    assert "Auditoría" in r.content.decode()


def test_inicio_vendedor_muestra_el_panel_de_cajero(client, vendedor):
    client.force_login(vendedor)
    r = client.get(reverse("usuarios:inicio"))
    assert r.status_code == 200
    assert "usuarios/cajero_dashboard.html" in _plantillas(r)
    assert "Auditoría" not in r.content.decode()
    assert "Abrir Punto de Venta" in r.content.decode()


def test_sin_etiquetas_django_literales_en_html(client, admin, vendedor):
    """
    Verifica que ninguna de las vistas principales (/auditoria/, /inventario/,
    inicio de admin e inicio de cajero) contenga etiquetas {% o {{ literales sin procesar.
    """
    # 1. Inicio admin
    client.force_login(admin)
    r_admin = client.get(reverse("usuarios:inicio"))
    assert r_admin.status_code == 200
    html_admin = r_admin.content.decode()
    assert "{%" not in html_admin, "Se encontró '{%' literal en el inicio de admin"
    assert "{{" not in html_admin, "Se encontró '{{' literal en el inicio de admin"

    # 2. Inicio cajero
    client.force_login(vendedor)
    r_vendedor = client.get(reverse("usuarios:inicio"))
    assert r_vendedor.status_code == 200
    html_vendedor = r_vendedor.content.decode()
    assert "{%" not in html_vendedor, "Se encontró '{%' literal en el inicio de cajero"
    assert "{{" not in html_vendedor, "Se encontró '{{' literal en el inicio de cajero"

    # 3. Inventario (vendedor)
    r_inv_vend = client.get(reverse("inventario:inicio"))
    assert r_inv_vend.status_code == 200
    html_inv_vend = r_inv_vend.content.decode()
    assert "{%" not in html_inv_vend, "Se encontró '{%' literal en /inventario/ (vendedor)"
    assert "{{" not in html_inv_vend, "Se encontró '{{' literal en /inventario/ (vendedor)"

    # 4. Inventario (admin)
    client.force_login(admin)
    r_inv_admin = client.get(reverse("inventario:inicio"))
    assert r_inv_admin.status_code == 200
    html_inv_admin = r_inv_admin.content.decode()
    assert "{%" not in html_inv_admin, "Se encontró '{%' literal en /inventario/ (admin)"
    assert "{{" not in html_inv_admin, "Se encontró '{{' literal en /inventario/ (admin)"

    # 5. Auditoría (admin)
    r_audit = client.get(reverse("auditoria:inicio"))
    assert r_audit.status_code == 200
    html_audit = r_audit.content.decode()
    assert "{%" not in html_audit, "Se encontró '{%' literal en /auditoria/"
    assert "{{" not in html_audit, "Se encontró '{{' literal en /auditoria/"
