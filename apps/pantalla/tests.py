import asyncio
import time
from types import SimpleNamespace

import pytest
from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse

from apps.inventario.models import Categoria, Producto
from apps.pantalla import servicios
from apps.pantalla.consumers import CajeroConsumer, ClienteConsumer
from apps.ventas import integraciones


@pytest.fixture(autouse=True)
def estado_reposo():
    servicios.fijar_estado({"tipo": "reposo"})
    yield
    servicios.fijar_estado({"tipo": "reposo"})


@pytest.fixture
def vendedor(db):
    return get_user_model().objects.create_user(
        "cajero_pantalla", password="x", rol="vendedor"
    )


@pytest.fixture
def admin(db):
    return get_user_model().objects.create_superuser("admin_pantalla", password="x")


@pytest.fixture
def producto(db):
    categoria = Categoria.objects.create(nombre="Cuadernos")
    return Producto.objects.create(
        sku="SKU-PANTALLA",
        nombre="Cuaderno universitario",
        precio_costo=6000,
        precio_venta=10000,
        stock_actual=10,
        categoria=categoria,
    )


def _conectar_cliente():
    comunicador = WebsocketCommunicator(
        ClienteConsumer.as_asgi(), "/ws/pantalla/cliente/"
    )
    comunicador.scope["client"] = ("127.0.0.1", 55000)
    return comunicador


def _conectar_cajero(usuario):
    comunicador = WebsocketCommunicator(
        CajeroConsumer.as_asgi(), "/ws/pantalla/cajero/"
    )
    comunicador.scope["user"] = usuario
    return comunicador


def test_cliente_rechaza_equipos_que_no_son_la_caja():
    async def caso():
        comunicador = WebsocketCommunicator(
            ClienteConsumer.as_asgi(), "/ws/pantalla/cliente/"
        )
        comunicador.scope["client"] = ("192.168.0.25", 55000)
        conectado, codigo = await comunicador.connect()
        assert not conectado
        assert codigo == 4403
        await comunicador.disconnect()

    asyncio.run(caso())


def test_cajero_rechaza_usuarios_anonimos():
    async def caso():
        comunicador = _conectar_cajero(AnonymousUser())
        conectado, codigo = await comunicador.connect()
        assert not conectado
        assert codigo == 4401
        await comunicador.disconnect()

    asyncio.run(caso())


@pytest.mark.django_db(transaction=True)
def test_cajero_acepta_vendedor(vendedor):
    async def caso():
        comunicador = _conectar_cajero(vendedor)
        conectado, _ = await comunicador.connect()
        assert conectado
        await comunicador.disconnect()

    asyncio.run(caso())


@pytest.mark.django_db(transaction=True)
def test_cliente_recibe_estado_inicial_de_reposo():
    async def caso():
        comunicador = _conectar_cliente()
        conectado, _ = await comunicador.connect()
        assert conectado
        assert await comunicador.receive_json_from(timeout=1) == {"tipo": "reposo"}
        await comunicador.disconnect()

    asyncio.run(caso())


@pytest.mark.django_db(transaction=True)
def test_carrito_publico_solo_datos_de_la_pantalla(vendedor, producto):
    async def caso():
        cliente = _conectar_cliente()
        assert (await cliente.connect())[0]
        assert (await cliente.receive_json_from(timeout=1))["tipo"] == "reposo"

        cajero = _conectar_cajero(vendedor)
        assert (await cajero.connect())[0]
        await cajero.send_json_to(
            {
                "tipo": "carrito",
                "items": [{"producto_id": producto.pk, "cantidad": 2}],
            }
        )

        mensaje = await cliente.receive_json_from(timeout=1)
        assert mensaje["tipo"] == "carrito"
        assert mensaje["estado"] == "activa"
        assert mensaje["total"] == 20000
        assert (mensaje["subtotal"], mensaje["descuento"]) == (20000, 0)
        assert (mensaje["neto"], mensaje["iva"]) == (16807, 3193)
        assert mensaje["items"] == [
            {
                "nombre": "Cuaderno universitario",
                "foto_url": None,
                "cantidad": 2,
                "precio": 10000,
                "descuento": 0,
                "descuento_porcentaje": "0.00",
                "descuento_nombre": "",
                "subtotal": 20000,
            }
        ]
        assert set(mensaje["items"][0]) == {
            "nombre",
            "foto_url",
            "cantidad",
            "precio",
            "descuento",
            "descuento_porcentaje",
            "descuento_nombre",
            "subtotal",
        }
        texto = str(mensaje)
        assert "SKU-PANTALLA" not in texto
        assert "precio_costo" not in texto
        assert "stock_actual" not in texto

        await cajero.disconnect()
        await cliente.disconnect()

    asyncio.run(caso())


@pytest.mark.django_db(transaction=True)
def test_cancelar_vuelve_a_reposo(vendedor, producto):
    async def caso():
        cliente = _conectar_cliente()
        assert (await cliente.connect())[0]
        await cliente.receive_json_from(timeout=1)
        cajero = _conectar_cajero(vendedor)
        assert (await cajero.connect())[0]

        await cajero.send_json_to(
            {
                "tipo": "carrito",
                "items": [{"producto_id": producto.pk, "cantidad": 1}],
            }
        )
        assert (await cliente.receive_json_from(timeout=1))["tipo"] == "carrito"

        await cajero.send_json_to({"tipo": "cancelar"})
        assert (await cliente.receive_json_from(timeout=1)) == {"tipo": "reposo"}

        await cajero.disconnect()
        await cliente.disconnect()

    asyncio.run(caso())


@pytest.mark.django_db(transaction=True)
def test_carrito_invalido_no_cambia_la_pantalla(vendedor, producto):
    async def caso():
        cliente = _conectar_cliente()
        assert (await cliente.connect())[0]
        await cliente.receive_json_from(timeout=1)
        cajero = _conectar_cajero(vendedor)
        assert (await cajero.connect())[0]

        await cajero.send_json_to(
            {
                "tipo": "carrito",
                "items": [{"producto_id": producto.pk, "cantidad": 0}],
            }
        )
        error = await cajero.receive_json_from(timeout=1)
        assert error["tipo"] == "error"
        assert await cliente.receive_nothing(timeout=0.2)

        await cajero.disconnect()
        await cliente.disconnect()

    asyncio.run(caso())


@pytest.mark.django_db(transaction=True)
def test_venta_finalizada_envia_gracias(vendedor):
    async def caso():
        cliente = _conectar_cliente()
        assert (await cliente.connect())[0]
        await cliente.receive_json_from(timeout=1)

        await sync_to_async(servicios.notificar_venta_finalizada)(12500)

        assert await cliente.receive_json_from(timeout=1) == {
            "tipo": "gracias",
            "total": 12500,
        }
        await cliente.disconnect()

    asyncio.run(caso())


@pytest.mark.django_db(transaction=True)
def test_pausada_notifica_a_la_pantalla(vendedor, producto):
    async def caso():
        cliente = _conectar_cliente()
        assert (await cliente.connect())[0]
        await cliente.receive_json_from(timeout=1)
        cajero = _conectar_cajero(vendedor)
        assert (await cajero.connect())[0]

        await cajero.send_json_to({"tipo": "pausada", "n_items": 3, "hora": "12:30"})
        mensaje = await cliente.receive_json_from(timeout=1)
        assert mensaje == {"tipo": "pausada", "n_items": 3, "hora": "12:30"}

        await cajero.disconnect()
        await cliente.disconnect()

    asyncio.run(caso())


@pytest.mark.django_db(transaction=True)
def test_carrito_con_descuento_en_la_pantalla(admin, producto):
    async def caso():
        cliente = _conectar_cliente()
        assert (await cliente.connect())[0]
        await cliente.receive_json_from(timeout=1)
        cajero = _conectar_cajero(admin)
        assert (await cajero.connect())[0]

        await cajero.send_json_to({
            "tipo": "carrito",
            "items": [{"producto_id": producto.pk, "cantidad": 2}],
            "descuento_pct": "10",
        })
        mensaje = await cliente.receive_json_from(timeout=1)
        assert mensaje["descuento"] == 2000
        assert mensaje["total"] == 18000
        # El descuento se reparte por línea: 2 × 1000 = 2000 sobre 20000.
        assert mensaje["items"][0]["descuento"] == 2000

        await cajero.disconnect()
        await cliente.disconnect()

    asyncio.run(caso())


@pytest.mark.django_db(transaction=True)
def test_carrito_con_descuento_vendedor_rechazado(vendedor, producto):
    async def caso():
        cajero = _conectar_cajero(vendedor)
        assert (await cajero.connect())[0]
        await cajero.send_json_to({
            "tipo": "carrito",
            "items": [{"producto_id": producto.pk, "cantidad": 1}],
            "descuento_pct": "10",
        })
        error = await cajero.receive_json_from(timeout=1)
        assert error["tipo"] == "error" and "administrador" in error["mensaje"]

        await cajero.disconnect()

    asyncio.run(caso())


@pytest.mark.django_db(transaction=True)
def test_latencia_carrito_menor_a_500_ms(vendedor, producto):
    async def caso():
        cliente = _conectar_cliente()
        assert (await cliente.connect())[0]
        await cliente.receive_json_from(timeout=1)
        cajero = _conectar_cajero(vendedor)
        assert (await cajero.connect())[0]

        inicio = time.perf_counter()
        await cajero.send_json_to(
            {
                "tipo": "carrito",
                "items": [{"producto_id": producto.pk, "cantidad": 1}],
            }
        )
        mensaje = await cliente.receive_json_from(timeout=1)
        transcurrido_ms = (time.perf_counter() - inicio) * 1000

        assert mensaje["tipo"] == "carrito"
        assert transcurrido_ms < 500

        await cajero.disconnect()
        await cliente.disconnect()

    asyncio.run(caso())


def test_vista_cliente_es_standalone(client):
    respuesta = client.get(reverse("pantalla:cliente"))

    assert respuesta.status_code == 200
    contenido = respuesta.content.decode()
    assert 'id="pantalla-cliente"' in contenido
    assert "js/pantalla.js" in contenido
    assert "css/pantalla.css" in contenido
    assert "<nav" not in contenido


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
    def __init__(self, documentos):
        self.documentos = documentos

    def find(self, filtro, proyeccion=None):
        documentos = self.documentos
        if filtro.get("activo") is True:
            documentos = [
                documento
                for documento in documentos
                if documento.get("activo", True) is True
            ]
        return _Cursor(documentos)


def _db_falsa(documentos):
    return SimpleNamespace(promociones_pantalla=_Coleccion(documentos))


def test_promociones_api_devuelve_solo_activas_y_ordenadas(client, monkeypatch):
    documentos = [
        {
            "titulo": "Afiche de octubre",
            "tipo_archivo": "imagen",
            "ruta_archivo": "media/pantalla/afiche.png",
            "duracion_segundos": "8",
            "activo": True,
            "orden": 2,
        },
        {
            "titulo": "Video institucional",
            "tipo_archivo": "video",
            "ruta_archivo": "https://cdn.ejemplo.cl/video.mp4",
            "duracion_segundos": 5,
            "activo": True,
            "orden": 1,
        },
        {
            "titulo": "Promoción vencida",
            "tipo_archivo": "imagen",
            "ruta_archivo": "/media/pantalla/vencida.png",
            "activo": False,
            "orden": 0,
        },
    ]
    monkeypatch.setattr("apps.pantalla.views.get_db", lambda: _db_falsa(documentos))

    respuesta = client.get(reverse("pantalla:api_promociones"))

    assert respuesta.status_code == 200
    promociones = respuesta.json()["promociones"]
    assert [promo["orden"] for promo in promociones] == [1, 2]
    assert [promo["titulo"] for promo in promociones] == [
        "Video institucional",
        "Afiche de octubre",
    ]
    assert promociones[1]["ruta_archivo"] == "/media/pantalla/afiche.png"
    assert promociones[1]["duracion_segundos"] == 8
    assert set(promociones[0]) == {
        "titulo",
        "tipo_archivo",
        "ruta_archivo",
        "duracion_segundos",
        "activo",
        "orden",
    }


def test_promociones_api_cae_vacio_si_mongo_no_esta(client, monkeypatch):
    monkeypatch.setattr("apps.pantalla.views.get_db", lambda: None)

    respuesta = client.get(reverse("pantalla:api_promociones"))

    assert respuesta.status_code == 200
    assert respuesta.json() == {"promociones": []}


def test_integracion_de_venta_llama_a_la_pantalla(monkeypatch):
    llamadas = []
    monkeypatch.setattr(
        "apps.pantalla.servicios.notificar_venta_finalizada",
        lambda total, vuelto=None, pagos=None: llamadas.append(
            {"total": total, "vuelto": vuelto, "pagos": pagos}
        ),
    )

    pagos = [{"medio": "efectivo", "monto": 20000, "monto_entregado": 25000}]
    integraciones.notificar_venta_finalizada(20000, vuelto=5000, pagos=pagos)

    assert llamadas == [{"total": 20000, "vuelto": 5000, "pagos": pagos}]


def test_integracion_de_venta_no_propaga_errores(monkeypatch):
    def fallar(total, vuelto=None, pagos=None):
        raise RuntimeError("pantalla caida")

    monkeypatch.setattr(
        "apps.pantalla.servicios.notificar_venta_finalizada", fallar
    )

    integraciones.notificar_venta_finalizada(12500)
