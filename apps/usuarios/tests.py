import time
from unittest.mock import patch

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

# ==========================================================
# Gesti�n de Usuarios (exclusivo administrador)
# ==========================================================


CLAVE = "Fuerte2026#"


@pytest.fixture
def otro_admin(db):
    return Usuario.objects.create_user("admin2", password=CLAVE, rol="admin")


def test_gestion_requiere_sesion(client):
    r = client.get(reverse("usuarios:gestion"))
    assert r.status_code == 302
    assert r.url.startswith(reverse("usuarios:login"))


def test_gestion_rechaza_al_vendedor(client, vendedor):
    client.force_login(vendedor)
    assert client.get(reverse("usuarios:gestion")).status_code == 403
    assert client.get(reverse("usuarios:gestion_crear")).status_code == 403


def test_gestion_muestra_y_filtra(client, admin, vendedor):
    client.force_login(admin)
    assert client.get(reverse("usuarios:gestion")).status_code == 200

    r = client.get(reverse("usuarios:gestion"), {"q": "vendedor1"})
    assert vendedor.username in r.content.decode()

    r_rol = client.get(reverse("usuarios:gestion"), {"rol": "admin"})
    assert "vendedor1" not in r_rol.content.decode()

    r_estado = client.get(reverse("usuarios:gestion"), {"estado": "inactivo"})
    assert no_hay_usuarios(r_estado)


def no_hay_usuarios(respuesta):
    return "Sin usuarios" in respuesta.content.decode()


def test_crear_usuario_por_admin(client, admin):
    client.force_login(admin)
    datos = {
        "username": "caja.dos",
        "first_name": "Caixa",
        "last_name": "Dos",
        "rol": "vendedor",
        "password": CLAVE,
        "confirmar_password": CLAVE,
    }
    r = client.post(reverse("usuarios:gestion_crear"), datos)
    assert r.status_code == 302
    nuevo = Usuario.objects.get(username="caja.dos")
    assert nuevo.rol == "vendedor"
    assert nuevo.check_password(CLAVE)


def test_crear_usuario_username_duplicado(client, admin, vendedor):
    client.force_login(admin)
    r = client.post(
        reverse("usuarios:gestion_crear"),
        {
            "username": vendedor.username.upper(),
            "first_name": "A",
            "last_name": "B",
            "rol": "vendedor",
            "password": CLAVE,
            "confirmar_password": CLAVE,
        },
    )
    assert r.status_code == 200
    assert "username" in r.context["form"].errors
    assert not Usuario.objects.filter(username="caja.dos").exists()


def test_crear_usuario_password_debil_rechazada(client, admin):
    client.force_login(admin)
    r = client.post(
        reverse("usuarios:gestion_crear"),
        {
            "username": "debil",
            "first_name": "A",
            "last_name": "B",
            "rol": "vendedor",
            "password": "1234",
            "confirmar_password": "1234",
        },
    )
    assert r.status_code == 200
    assert "password" in r.context["form"].errors
    assert not Usuario.objects.filter(username="debil").exists()


def test_editar_datos_normales(client, admin, vendedor):
    client.force_login(admin)
    r = client.post(
        reverse("usuarios:gestion_editar", args=[vendedor.pk]),
        {
            "first_name": "Nuevo",
            "last_name": "Nombre",
            "rol": "vendedor",
            "is_active": "on",
        },
    )
    assert r.status_code == 302
    vendedor.refresh_from_db()
    assert vendedor.first_name == "Nuevo"


def test_admin_no_puede_desactivarse(client, admin):
    client.force_login(admin)
    r = client.post(
        reverse("usuarios:gestion_editar", args=[admin.pk]),
        {"first_name": admin.first_name, "last_name": admin.last_name, "rol": "admin"},
    )
    assert r.status_code == 200
    assert "is_active" in r.context["form"].errors


def test_admin_no_puede_degradarse(client, admin):
    client.force_login(admin)
    r = client.post(
        reverse("usuarios:gestion_editar", args=[admin.pk]),
        {
            "first_name": admin.first_name,
            "last_name": admin.last_name,
            "rol": "vendedor",
            "is_active": "on",
        },
    )
    assert r.status_code == 200
    assert "rol" in r.context["form"].errors


def test_otro_admin_puede_degradar_un_segundo_admin(client, admin, otro_admin):
    """Con dos admins, degradar uno es válido porque queda otro activo."""
    client.force_login(otro_admin)
    r = client.post(
        reverse("usuarios:gestion_editar", args=[admin.pk]),
        {"first_name": admin.first_name, "last_name": admin.last_name, "rol": "vendedor"},
    )
    assert r.status_code == 302
    admin.refresh_from_db()
    assert admin.rol == Usuario.Rol.VENDEDOR
    assert otro_admin.rol == Usuario.Rol.ADMIN


def test_toggle_desactiva_vendedor(client, admin, vendedor):
    client.force_login(admin)
    r = client.post(reverse("usuarios:gestion_toggle_activo", args=[vendedor.pk]))
    assert r.status_code == 302
    vendedor.refresh_from_db()
    assert not vendedor.is_active


def test_toggle_no_desactiva_al_propio_admin(client, admin):
    client.force_login(admin)
    client.post(reverse("usuarios:gestion_toggle_activo", args=[admin.pk]))
    admin.refresh_from_db()
    assert admin.is_active


def test_toggle_reactiva(client, admin, vendedor):
    vendedor.is_active = False
    vendedor.save()
    client.force_login(admin)
    client.post(reverse("usuarios:gestion_toggle_activo", args=[vendedor.pk]))
    vendedor.refresh_from_db()
    assert vendedor.is_active


def test_reset_password_por_admin(client, admin, vendedor):
    client.force_login(admin)
    nueva = "CasiNueva2026#"
    r = client.post(
        reverse("usuarios:gestion_reset_password", args=[vendedor.pk]),
        {"nueva_password": nueva, "confirmar_password": nueva},
    )
    assert r.status_code == 302
    vendedor.refresh_from_db()
    assert vendedor.check_password(nueva)


def test_reset_password_debil_rechazada(client, admin, vendedor):
    client.force_login(admin)
    r = client.post(
        reverse("usuarios:gestion_reset_password", args=[vendedor.pk]),
        {"nueva_password": "1234", "confirmar_password": "1234"},
    )
    assert r.status_code == 200
    assert "nueva_password" in r.context["form"].errors


def test_cambio_propia_password(client, admin):
    client.force_login(admin)
    nueva = "MiClaveNueva2026#"
    r = client.post(
        reverse("usuarios:mi_cuenta_password"),
        {
            "old_password": "Clave12345!",
            "new_password1": nueva,
            "new_password2": nueva,
        },
    )
    assert r.status_code == 302
    admin.refresh_from_db()
    assert admin.check_password(nueva)


def test_cambio_propia_password_antigua_mal(client, admin):
    client.force_login(admin)
    r = client.post(
        reverse("usuarios:mi_cuenta_password"),
        {
            "old_password": "equivicada",
            "new_password1": "MiClaveNueva2026#",
            "new_password2": "MiClaveNueva2026#",
        },
    )
    assert r.status_code == 200
    assert "old_password" in r.context["form"].errors


def test_vendedor_no_puede_cambiar_password(client, vendedor):
    client.force_login(vendedor)
    r = client.get(reverse("usuarios:mi_cuenta_password"))
    assert r.status_code == 302


def test_mi_cuenta_requiere_sesion(client):
    assert client.get(reverse("usuarios:mi_cuenta_password")).status_code == 302


@patch("apps.usuarios.views.registrar_evento")
def test_acciones_de_gestion_registran_eventos(mock_evento, client, admin, vendedor):
    client.force_login(admin)
    client.post(
        reverse("usuarios:gestion_crear"),
        {
            "username": "tercero",
            "first_name": "Ter",
            "last_name": "Cero",
            "rol": "vendedor",
            "password": CLAVE,
            "confirmar_password": CLAVE,
        },
    )
    tipos = [c.kwargs["tipo"] for c in mock_evento.call_args_list]
    assert "usuario_creado" in tipos


# ==========================================================
# Eliminar usuario (con modal de confirmación)
# ==========================================================


def test_eliminar_usuario_sin_historial(client, admin, vendedor):
    client.force_login(admin)
    r = client.post(reverse("usuarios:gestion_eliminar", args=[vendedor.pk]))
    assert r.status_code == 302
    assert not Usuario.objects.filter(pk=vendedor.pk).exists()


def test_eliminar_no_puede_ser_el_propio_usuario(client, admin):
    client.force_login(admin)
    r = client.post(reverse("usuarios:gestion_eliminar", args=[admin.pk]), follow=True)
    assert r.status_code == 200
    assert Usuario.objects.filter(pk=admin.pk).exists()
    assert "No puedes eliminar tu propia cuenta" in r.content.decode()


def test_eliminar_usuario_con_ventas_esta_protegido(client, admin, vendedor, db):
    from apps.ventas.models import Venta

    Venta.objects.create(
        vendedor=vendedor, subtotal=1000, descuento=0, iva=0, total=1000,
    )
    client.force_login(admin)
    r = client.post(reverse("usuarios:gestion_eliminar", args=[vendedor.pk]), follow=True)
    assert r.status_code == 200
    assert Usuario.objects.filter(pk=vendedor.pk).exists()
    contenido = r.content.decode()
    assert "No se puede eliminar" in contenido and "historial" in contenido


def test_eliminar_no_llega_al_vendedor(client, vendedor, admin):
    client.force_login(vendedor)
    assert client.post(reverse("usuarios:gestion_eliminar", args=[admin.pk])).status_code == 403


def test_lista_muestra_boton_eliminar_y_modal(client, admin, vendedor):
    client.force_login(admin)
    html = client.get(reverse("usuarios:gestion")).content.decode()
    # Botón Eliminar con su modal bien enlazado.
    assert 'data-abrir-modal="modal-eliminar-%d"' % vendedor.pk in html
    assert 'id="modal-eliminar-%d"' % vendedor.pk in html
    assert 'action="%s"' % reverse("usuarios:gestion_eliminar", args=[vendedor.pk]) in html
    assert "PERMANENTE" in html and "vendedor1" in html
    # El modal de toggle quedó reparado: ID limpio y form_action completo.
    assert 'id="modal-toggle-%d"' % vendedor.pk in html
    assert 'data-abrir-modal="modal-toggle-%d"' % vendedor.pk in html
    assert 'action="%s"' % reverse("usuarios:gestion_toggle_activo", args=[vendedor.pk]) in html
    # CSRF presente en los formularios de los modales.
    assert 'name="csrfmiddlewaretoken"' in html
    # La búsqueda ya no autocompleta con el historial del navegador.
    assert 'autocomplete="off"' in html


# ==========================================================
# Navegación lateral de dos niveles (rail + sub-panel)
# ==========================================================


def test_admin_ve_sidebar_completa(client, admin):
    client.force_login(admin)
    html = client.get(reverse("usuarios:inicio")).content.decode()
    assert "sidebar-rail" in html
    assert "sidebar-subpanel" in html
    assert "Resumen / Dashboard" in html
    assert 'title="Reportes"' in html
    assert 'title="Usuarios"' not in html
    assert html.count('title="Mi cuenta"') == 1
    assert 'title="Auditoría"' in html


def test_vendedor_sidebar_filtrada(client, vendedor):
    client.force_login(vendedor)
    html = client.get(reverse("usuarios:inicio")).content.decode()
    assert "sidebar-rail" in html
    assert 'title="Reportes"' not in html
    assert 'title="Usuarios"' not in html
    assert 'title="Auditoría"' not in html


def test_subpanel_inventario_no_muestra_ajustes_precios(client, admin):
    client.force_login(admin)
    html = client.get(reverse("inventario:inicio")).content.decode()
    assert "Ajustes de Precios" not in html
    assert reverse("inventario:precios") not in html


def test_pos_marca_body_para_colapsar_subpanel(client, admin):
    client.force_login(admin)
    html = client.get(reverse("ventas:pos")).content.decode()
    # En el POS el body queda marcado para colapsar el sub-panel por CSS.
    assert "pos-page" in html
