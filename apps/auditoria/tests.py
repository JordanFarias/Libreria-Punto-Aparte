"""
Pruebas para el módulo de auditoría en MongoDB.
Utiliza dobles de prueba en memoria sin requerir un servidor real de Mongo.
"""
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from django.urls import reverse

from apps.auditoria.servicio import (
    esta_circuito_abierto,
    registrar_evento,
    reiniciar_circuito,
)
from apps.usuarios.models import Usuario


class FakeCursor:
    """Cursor simulado para consultas find() en MongoDB."""

    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, field, direction=-1):
        reverse = direction == -1
        self._docs.sort(key=lambda d: d.get(field) or "", reverse=reverse)
        return self

    def skip(self, n):
        self._docs = self._docs[n:]
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeCollection:
    """Colección simulada en memoria para la colección 'auditoria'."""

    def __init__(self):
        self.docs = []

    def insert_one(self, doc):
        copia = dict(doc)
        self.docs.append(copia)
        return type("InsertResult", (), {"inserted_id": "test_id"})()

    def count_documents(self, query):
        return len(self._filtrar(query))

    def distinct(self, field):
        return list({d.get(field) for d in self.docs if d.get(field)})

    def find(self, query=None):
        return FakeCursor(self._filtrar(query or {}))

    def _filtrar(self, query):
        res = list(self.docs)
        for k, v in query.items():
            if k == "tipo":
                res = [d for d in res if d.get("tipo") == v]
            elif k == "usuario.username" and isinstance(v, dict) and "$regex" in v:
                patron = v["$regex"].lower()
                res = [
                    d
                    for d in res
                    if d.get("usuario")
                    and patron in str(d["usuario"].get("username", "")).lower()
                ]
            elif k == "fecha" and isinstance(v, dict):
                if "$gte" in v:
                    res = [d for d in res if d.get("fecha") and d["fecha"] >= v["$gte"]]
                if "$lte" in v:
                    res = [d for d in res if d.get("fecha") and d["fecha"] <= v["$lte"]]
        return res


class FakeDB:
    """Base de datos simulada."""

    def __init__(self):
        self.auditoria = FakeCollection()


@pytest.fixture(autouse=True)
def reset_circuito():
    """Restaura el estado del circuito antes y después de cada prueba."""
    reiniciar_circuito()
    yield
    reiniciar_circuito()


@pytest.fixture
def fakedb():
    return FakeDB()


@pytest.fixture
def admin_user(db):
    return Usuario.objects.create_superuser("admin_audit", password="Password123!")


@pytest.fixture
def vendedor_user(db):
    return Usuario.objects.create_user(
        "cajero_audit", password="Password123!", rol=Usuario.Rol.VENDEDOR
    )


# ---------- Pruebas del servicio registrar_evento ----------


def test_registrar_evento_exitoso(fakedb):
    """Guarda documento con tipo, usuario, fecha UTC, detalle sanitizado e IP."""
    with patch("apps.auditoria.servicio.get_db", return_value=fakedb):
        ok = registrar_evento(
            tipo="venta_cobrada",
            usuario={"id": 1, "username": "cajero1", "rol": "vendedor"},
            detalle={"total": 3500, "items": 2},
            ip="127.0.0.1",
        )
        assert ok is True
        assert len(fakedb.auditoria.docs) == 1

        doc = fakedb.auditoria.docs[0]
        assert doc["tipo"] == "venta_cobrada"
        assert doc["usuario"]["username"] == "cajero1"
        assert doc["detalle"]["total"] == 3500
        assert doc["ip"] == "127.0.0.1"
        assert isinstance(doc["fecha"], datetime)
        assert doc["fecha"].tzinfo == timezone.utc


def test_registrar_evento_sanitiza_contrasenas(fakedb):
    """Garantía de seguridad: nunca guarda campos de contraseña ni credenciales."""
    with patch("apps.auditoria.servicio.get_db", return_value=fakedb):
        ok = registrar_evento(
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
        assert ok is True
        doc = fakedb.auditoria.docs[0]
        assert "password" not in doc["detalle"]
        assert "nueva_clave" not in doc["detalle"]
        assert "token" not in doc["detalle"]
        assert doc["detalle"]["accion"] == "reset"
        assert doc["detalle"]["exitoso"] is True


def test_registrar_evento_mongo_caido_no_rompe_y_abre_circuito():
    """Si Mongo no responde, retorna False y activa el corte de circuito."""
    with patch("apps.auditoria.servicio.get_db", return_value=None):
        assert esta_circuito_abierto() is False
        ok1 = registrar_evento("login", usuario="test")
        assert ok1 is False
        assert esta_circuito_abierto() is True

        # Siguiente llamado no intenta get_db porque circuito está abierto
        with patch("apps.auditoria.servicio.get_db") as mock_get_db:
            ok2 = registrar_evento("login", usuario="test")
            assert ok2 is False
            mock_get_db.assert_not_called()


# ---------- Pruebas de Señales de Django ----------


def test_senales_login_y_logout(client, admin_user, fakedb):
    """El login y logout de Django disparan eventos de auditoría automáticamente."""
    with patch("apps.auditoria.servicio.get_db", return_value=fakedb):
        # Login
        client.post(
            reverse("usuarios:login"),
            {"username": "admin_audit", "password": "Password123!"},
        )
        tipos = [d["tipo"] for d in fakedb.auditoria.docs]
        assert "login" in tipos

        # Logout
        client.post(reverse("usuarios:logout"))
        tipos = [d["tipo"] for d in fakedb.auditoria.docs]
        assert "logout" in tipos


def test_senal_login_fallido(client, db, fakedb):
    """Credenciales incorrectas registran evento tipo 'login_fallido'."""
    with patch("apps.auditoria.servicio.get_db", return_value=fakedb):
        client.post(
            reverse("usuarios:login"),
            {"username": "usuario_inexistente", "password": "clave_erronea"},
        )
        fallos = [
            d for d in fakedb.auditoria.docs if d["tipo"] == "login_fallido"
        ]
        assert len(fallos) >= 1
        assert fallos[0]["detalle"]["usuario_intentado"] == "usuario_inexistente"


# ---------- Pruebas de la Vista /auditoria/ ----------


def test_vista_auditoria_bloquea_vendedor(client, vendedor_user):
    """Un cajero/vendedor recibe 403 Forbidden al intentar ver auditoría."""
    client.force_login(vendedor_user)
    res = client.get(reverse("auditoria:inicio"))
    assert res.status_code == 403
    assert "Acceso restringido" in res.content.decode()


def test_vista_auditoria_permite_admin(client, admin_user, fakedb):
    """Admin puede ver la lista de auditoría con sus eventos."""
    fakedb.auditoria.insert_one(
        {
            "tipo": "login",
            "usuario": {"username": "admin_audit", "rol": "admin"},
            "fecha": datetime.now(timezone.utc),
            "detalle": {"mensaje": "Inicio de sesión"},
            "ip": "127.0.0.1",
        }
    )

    client.force_login(admin_user)
    with patch("apps.auditoria.views.get_db", return_value=fakedb):
        res = client.get(reverse("auditoria:inicio"))
        assert res.status_code == 200
        contenido = res.content.decode()
        assert "Registro de Eventos y Seguridad" in contenido
        assert "admin_audit" in contenido


def test_vista_auditoria_mongo_caido_muestra_aviso(client, admin_user):
    """Si Mongo está caído, la vista muestra un aviso amable sin lanzar error 500."""
    client.force_login(admin_user)
    with patch("apps.auditoria.views.get_db", return_value=None):
        res = client.get(reverse("auditoria:inicio"))
        assert res.status_code == 200
        contenido = res.content.decode()
        assert "MongoDB" in contenido
        assert "no está accesible en este momento" in contenido
