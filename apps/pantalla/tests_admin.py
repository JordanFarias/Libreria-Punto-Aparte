from types import SimpleNamespace

import pytest
from bson import ObjectId
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.usuarios.models import Usuario

CLAVE = "Clave12345!"


@pytest.fixture(params=[Usuario.Rol.ADMIN, Usuario.Rol.VENDEDOR])
def admin(db, request):
    return Usuario.objects.create_user(
        "usuario_promociones", password=CLAVE, rol=request.param
    )


@pytest.fixture
def vendedor(db):
    return Usuario.objects.create_user(
        "vendedor_promociones", password=CLAVE, rol=Usuario.Rol.VENDEDOR
    )


class _Cursor(list):
    def sort(self, campo, orden=1):
        return _Cursor(
            sorted(
                self,
                key=lambda documento: documento.get(campo, 0),
                reverse=orden == -1,
            )
        )


class _Coleccion:
    def __init__(self, documentos=None):
        self.documentos = documentos or []

    def find(self, filtro, proyeccion=None):
        return _Cursor(self.documentos)

    def find_one(self, filtro):
        for documento in self.documentos:
            if documento["_id"] == filtro["_id"]:
                return documento
        return None

    def insert_one(self, documento):
        documento["_id"] = ObjectId()
        self.documentos.append(documento)
        return SimpleNamespace(inserted_id=documento["_id"])

    def update_one(self, filtro, actualizacion):
        for documento in self.documentos:
            if documento["_id"] == filtro["_id"]:
                documento.update(actualizacion["$set"])
                return SimpleNamespace(modified_count=1)
        return SimpleNamespace(modified_count=0)

    def delete_one(self, filtro):
        for indice, documento in enumerate(self.documentos):
            if documento["_id"] == filtro["_id"]:
                self.documentos.pop(indice)
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)


class _Storage:
    def __init__(self):
        self.guardados = []
        self.borrados = []

    def save(self, nombre, archivo):
        self.guardados.append(nombre)
        return nombre

    def url(self, nombre):
        return f"/media/{nombre}"

    def delete(self, nombre):
        self.borrados.append(nombre)


def _db(documentos=None):
    return SimpleNamespace(promociones_pantalla=_Coleccion(documentos or []))


def _promo_documento(**cambios):
    datos = {
        "_id": ObjectId(),
        "titulo": "Promocion de prueba",
        "tipo_archivo": "imagen",
        "ruta_archivo": "/media/promociones/promo.jpg",
        "duracion_segundos": 10,
        "orden": 1,
        "activo": True,
    }
    datos.update(cambios)
    return datos


def test_promociones_admin_requiere_sesion(client):
    respuesta = client.get(reverse("pantalla_admin:lista"))

    assert respuesta.status_code == 302
    assert reverse("usuarios:login") in respuesta.url


def test_promociones_admin_permite_vendedor(client, vendedor, monkeypatch):
    monkeypatch.setattr("apps.pantalla.views_admin.get_db", lambda: _db())
    client.force_login(vendedor)

    respuesta = client.get(reverse("pantalla_admin:lista"))
    assert respuesta.status_code == 200
    assert 'title="Promociones de Pantalla"' in respuesta.content.decode()
    assert "Gestión de Cuentas" not in respuesta.content.decode()


def test_lista_promociones_renderiza(client, admin, monkeypatch):
    monkeypatch.setattr(
        "apps.pantalla.views_admin.get_db",
        lambda: _db([_promo_documento()]),
    )
    client.force_login(admin)

    respuesta = client.get(reverse("pantalla_admin:lista"))

    assert respuesta.status_code == 200
    contenido = respuesta.content.decode()
    assert "Promocion de prueba" in contenido
    assert "{%" not in contenido
    assert "{{" not in contenido


def test_crear_promocion_guarda_documento_y_archivo(client, admin, monkeypatch):
    db = _db()
    storage = _Storage()
    monkeypatch.setattr("apps.pantalla.views_admin.get_db", lambda: db)
    monkeypatch.setattr("apps.pantalla.views_admin.default_storage", storage)
    client.force_login(admin)
    archivo = SimpleUploadedFile(
        "promo.jpg", b"contenido", content_type="image/jpeg"
    )

    respuesta = client.post(
        reverse("pantalla_admin:crear"),
        {
            "titulo": "Nueva promocion",
            "tipo_archivo": "imagen",
            "archivo": archivo,
            "duracion_segundos": 8,
            "orden": 2,
            "activo": "on",
        },
    )

    assert respuesta.status_code == 302
    assert len(db.promociones_pantalla.documentos) == 1
    documento = db.promociones_pantalla.documentos[0]
    assert documento["titulo"] == "Nueva promocion"
    assert documento["orden"] == 2
    assert documento["activo"] is True
    assert documento["ruta_archivo"].startswith("/media/promociones/")
    assert storage.guardados[0].startswith("promociones/")


def test_crear_promocion_rechaza_extension_invalida(client, admin, monkeypatch):
    db = _db()
    monkeypatch.setattr("apps.pantalla.views_admin.get_db", lambda: db)
    client.force_login(admin)
    archivo = SimpleUploadedFile("malware.exe", b"contenido")

    respuesta = client.post(
        reverse("pantalla_admin:crear"),
        {
            "titulo": "Archivo invalido",
            "tipo_archivo": "imagen",
            "archivo": archivo,
            "duracion_segundos": 8,
            "orden": 2,
        },
    )

    assert respuesta.status_code == 200
    assert "Extension no permitida" in respuesta.content.decode()
    assert db.promociones_pantalla.documentos == []


def test_editar_promocion_conserva_archivo_si_no_se_reemplaza(client, admin, monkeypatch):
    documento = _promo_documento()
    db = _db([documento])
    storage = _Storage()
    monkeypatch.setattr("apps.pantalla.views_admin.get_db", lambda: db)
    monkeypatch.setattr("apps.pantalla.views_admin.default_storage", storage)
    client.force_login(admin)

    respuesta = client.post(
        reverse("pantalla_admin:editar", args=[documento["_id"]]),
        {
            "titulo": "Promocion editada",
            "tipo_archivo": "imagen",
            "duracion_segundos": 12,
            "orden": 3,
            "activo": "on",
        },
    )

    assert respuesta.status_code == 302
    assert documento["titulo"] == "Promocion editada"
    assert documento["ruta_archivo"] == "/media/promociones/promo.jpg"
    assert storage.guardados == []
    assert storage.borrados == []


def test_toggle_y_eliminar_promocion(client, admin, monkeypatch):
    documento = _promo_documento()
    db = _db([documento])
    storage = _Storage()
    monkeypatch.setattr("apps.pantalla.views_admin.get_db", lambda: db)
    monkeypatch.setattr("apps.pantalla.views_admin.default_storage", storage)
    client.force_login(admin)

    toggle = client.post(
        reverse("pantalla_admin:toggle", args=[documento["_id"]])
    )
    assert toggle.status_code == 302
    assert documento["activo"] is False

    eliminar = client.post(
        reverse("pantalla_admin:eliminar", args=[documento["_id"]])
    )
    assert eliminar.status_code == 302
    assert db.promociones_pantalla.documentos == []
    assert storage.borrados == ["promociones/promo.jpg"]


def test_lista_promociones_sin_mongo_no_falla(client, admin, monkeypatch):
    monkeypatch.setattr("apps.pantalla.views_admin.get_db", lambda: None)
    client.force_login(admin)

    respuesta = client.get(reverse("pantalla_admin:lista"))

    assert respuesta.status_code == 200
    assert "MongoDB no esta disponible" in respuesta.content.decode()
