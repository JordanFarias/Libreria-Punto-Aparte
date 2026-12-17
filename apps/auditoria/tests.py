"""Pruebas del registro de auditoría en PostgreSQL."""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicio import limpiar_detalle, registrar_evento
from apps.usuarios.models import Usuario

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_user():
    return Usuario.objects.create_superuser("admin_audit", password="Password123!")


@pytest.fixture
def vendedor_user():
    return Usuario.objects.create_user(
        "cajero_audit", password="Password123!", rol=Usuario.Rol.VENDEDOR
    )


# ---------- Servicio registrar_evento ----------


def test_registrar_evento_guarda_usuario_detalle_e_ip(admin_user):
    ok = registrar_evento(
        tipo="venta_cobrada",
        usuario=admin_user,
        detalle={"total": 3500, "items": 2},
        ip="127.0.0.1",
    )

    assert ok is True
    evento = EventoAuditoria.objects.get()
    assert evento.tipo == "venta_cobrada"
    assert evento.usuario == admin_user
    assert evento.usuario_nombre == "admin_audit"
    assert evento.usuario_rol == Usuario.Rol.ADMIN
    assert evento.detalle == {"total": 3500, "items": 2}
    assert evento.ip == "127.0.0.1"


def test_registrar_evento_con_usuario_anonimo():
    assert registrar_evento("login_fallido", usuario=None) is True
    evento = EventoAuditoria.objects.get()
    assert evento.usuario is None
    assert evento.usuario_nombre == ""
    assert evento.detalle == {}


def test_registrar_evento_acepta_usuario_como_dict():
    assert (
        registrar_evento(
            "login_fallido",
            usuario={"id": None, "username": "intruso", "rol": None},
            detalle={"usuario_intentado": "intruso"},
        )
        is True
    )
    evento = EventoAuditoria.objects.get()
    assert evento.usuario_nombre == "intruso"
    assert evento.usuario_rol == ""


def test_registrar_evento_sanitiza_contrasenas():
    registrar_evento(
        tipo="cambio_clave",
        usuario="admin1",
        detalle={
            "accion": "reset",
            "password": "secreto_super_inseguro",
            "nueva_clave": "123456",
            "token": "token_secreto",
            "exitoso": True,
        },
    )

    evento = EventoAuditoria.objects.get()
    assert "password" not in evento.detalle
    assert "nueva_clave" not in evento.detalle
    assert "token" not in evento.detalle
    assert evento.detalle == {"accion": "reset", "exitoso": True}


def test_registrar_evento_normaliza_valores_no_json():
    registrar_evento(
        "ajuste_precios",
        detalle={"total": Decimal("10.50"), "cuando": timezone.now(), "lista": [Decimal("1")]},
    )
    evento = EventoAuditoria.objects.get()
    assert evento.detalle["total"] == "10.50"
    assert isinstance(evento.detalle["cuando"], str)
    assert evento.detalle["lista"] == ["1"]


def test_limpiar_detalle_quita_claves_sensibles_en_subniveles():
    limpio = limpiar_detalle(
        {"usuario": "x", "datos": {"password": "123", "rol": "admin"}}
    )
    assert limpio == {"usuario": "x", "datos": {"rol": "admin"}}


def test_registrar_evento_no_lanza_si_falla_el_guardado():
    with patch(
        "apps.auditoria.models.EventoAuditoria.objects.create",
        side_effect=RuntimeError("base caída"),
    ):
        assert registrar_evento("login", usuario="test") is False
    assert EventoAuditoria.objects.count() == 0


# ---------- Señales de Django ----------


def test_senales_login_y_logout(client, admin_user):
    client.post(
        reverse("usuarios:login"),
        {"username": "admin_audit", "password": "Password123!"},
    )
    assert EventoAuditoria.objects.filter(tipo="login").exists()

    client.post(reverse("usuarios:logout"))
    assert EventoAuditoria.objects.filter(tipo="logout").exists()


def test_senal_login_fallido(client):
    client.post(
        reverse("usuarios:login"),
        {"username": "usuario_inexistente", "password": "clave_erronea"},
    )
    fallo = EventoAuditoria.objects.get(tipo="login_fallido")
    assert fallo.detalle["usuario_intentado"] == "usuario_inexistente"


# ---------- Vista /auditoria/ ----------


def test_vista_auditoria_bloquea_vendedor(client, vendedor_user):
    client.force_login(vendedor_user)
    res = client.get(reverse("auditoria:inicio"))
    assert res.status_code == 403
    assert "Acceso restringido" in res.content.decode()


def test_vista_auditoria_permite_admin_y_muestra_eventos(client, admin_user):
    registrar_evento(
        "login",
        usuario=admin_user,
        detalle={"mensaje": "Inicio de sesión"},
        ip="127.0.0.1",
    )

    client.force_login(admin_user)
    res = client.get(reverse("auditoria:inicio"))

    assert res.status_code == 200
    contenido = res.content.decode()
    assert "Registro de Eventos y Seguridad" in contenido
    assert "admin_audit" in contenido
    assert "127.0.0.1" in contenido
    assert "MongoDB" not in contenido


def test_vista_auditoria_filtra_por_tipo_y_usuario(client, admin_user):
    registrar_evento("login", usuario=admin_user, detalle={"mensaje": "entró"})
    registrar_evento(
        "venta_anulada",
        usuario=admin_user,
        detalle={"mensaje": "anuló una venta"},
    )

    client.force_login(admin_user)
    res = client.get(reverse("auditoria:inicio"), {"tipo": "venta_anulada"})

    contenido = res.content.decode()
    assert "anuló una venta" in contenido
    assert "entró" not in contenido


def test_vista_auditoria_filtra_por_rango_de_fechas(client, admin_user):
    viejo = EventoAuditoria.objects.create(
        tipo="login",
        usuario_nombre="admin_audit",
        detalle={"mensaje": "evento viejo"},
        fecha=timezone.now() - timedelta(days=10),
    )
    registrar_evento("login", usuario=admin_user, detalle={"mensaje": "evento nuevo"})

    client.force_login(admin_user)
    res = client.get(
        reverse("auditoria:inicio"),
        {"fecha_desde": timezone.localdate().isoformat()},
    )
    contenido = res.content.decode()

    assert "evento nuevo" in contenido
    assert viejo.detalle["mensaje"] not in contenido


def test_historial_ventas_se_renderiza_dentro_de_auditoria(client, admin_user):
    client.force_login(admin_user)
    res = client.get(reverse("auditoria:ventas"))
    contenido = res.content.decode()

    assert res.status_code == 200
    assert "Historial de ventas" in contenido
    assert "Registro de Eventos" in contenido
    assert "Historial de Merma" in contenido
    assert f'href="{reverse("auditoria:ventas")}"' in contenido
    assert 'class="activo">Historial de Ventas</a>' in contenido


def test_historial_ventas_de_auditoria_bloquea_vendedor(client, vendedor_user):
    client.force_login(vendedor_user)
    res = client.get(reverse("auditoria:ventas"))
    assert res.status_code == 403


def test_historial_merma_solo_muestra_mermas(client, admin_user):
    registrar_evento("login", usuario=admin_user, detalle={"mensaje": "un login"})
    registrar_evento(
        "merma_stock",
        usuario=admin_user,
        detalle={"mensaje": "libro dañado", "cantidad_merma": 2},
    )

    client.force_login(admin_user)
    res = client.get(reverse("auditoria:mermas"))
    contenido = res.content.decode()

    assert "libro dañado" in contenido
    assert "un login" not in contenido
