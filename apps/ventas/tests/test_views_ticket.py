import json

import pytest
from django.test import Client
from django.urls import reverse

from apps.ventas import integracion_analizador as analizador
from apps.ventas.integracion_analizador import (
    AnalizadorNoDisponible,
    CodigoTicketInvalido,
    ResultadoNotificacion,
    TicketImportado,
    TicketNoEncontrado,
    TicketYaPagado,
)
from apps.ventas.models import Venta

pytestmark = pytest.mark.django_db


def post_json(client, url, datos):
    return client.post(
        url, data=json.dumps(datos), content_type="application/json"
    )


def ticket_importado(**extra):
    data = {
        "numero_ticket": "T-0001",
        "estado": "PENDIENTE",
        "total_cotizado": "20000",
        "items": [
            {
                "producto_id": 1,
                "sku": "SKU-1",
                "nombre": "Uno",
                "cantidad": 2,
                "precio": "10000",
                "subtotal": "20000",
                "stock": 5,
            }
        ],
        "incidencias": [],
    }
    data.update(extra)
    return TicketImportado(**data)


# --------------------------------------------------------------- consulta


def test_consulta_ticket_requiere_login(client):
    r = client.get(reverse("ventas:api_consultar_ticket", args=["T-0001"]))
    assert r.status_code == 302 and "login" in r["Location"]


def test_consulta_ticket_ok_sin_exponer_token(
    cliente_vendedor, monkeypatch, settings
):
    settings.TOKEN_INTEGRACION = "token-secreto"
    monkeypatch.setattr(
        analizador, "obtener_ticket", lambda codigo: ticket_importado()
    )
    r = cliente_vendedor.get(
        reverse("ventas:api_consultar_ticket", args=["T-0001"])
    )
    assert r.status_code == 200
    assert r.json()["numero_ticket"] == "T-0001"
    assert r.json()["items"][0]["producto_id"] == 1
    assert "token-secreto" not in r.content.decode()


@pytest.mark.parametrize(
    "error,status",
    [
        (CodigoTicketInvalido("Código inválido"), 400),
        (TicketNoEncontrado("Ticket no existe"), 404),
        (TicketYaPagado("Ticket ya pagado"), 409),
        (analizador.TicketInvalido("Ticket inválido"), 400),
        (analizador.AnalizadorNoAutorizado("No autorizado"), 503),
        (analizador.AnalizadorNoConfigurado("Sin configurar"), 503),
        (AnalizadorNoDisponible("Sin conexión"), 503),
    ],
)
def test_consulta_ticket_traduce_errores(
    cliente_vendedor, monkeypatch, error, status
):
    def falla(codigo):
        raise error

    monkeypatch.setattr(analizador, "obtener_ticket", falla)
    r = cliente_vendedor.get(
        reverse("ventas:api_consultar_ticket", args=["T-0001"])
    )
    assert r.status_code == status
    assert "error" in r.json()


def test_consulta_ticket_solo_get(cliente_vendedor):
    r = cliente_vendedor.post(
        reverse("ventas:api_consultar_ticket", args=["T-0001"])
    )
    assert r.status_code == 405


# --------------------------------------------------------------- cobro


def test_cobro_con_ticket_guarda_codigo_y_confirma(
    reglas_iva,
    cliente_vendedor,
    crear_producto,
    monkeypatch,
    django_capture_on_commit_callbacks,
):
    producto = crear_producto(precio=10000, stock=5)
    llamadas = []

    def confirmar(codigo, venta_id):
        llamadas.append((codigo, venta_id))
        return ResultadoNotificacion(True, "confirmada")

    monkeypatch.setattr(analizador, "marcar_ticket_vendido", confirmar)

    with django_capture_on_commit_callbacks(execute=True):
        r = post_json(
            cliente_vendedor,
            reverse("ventas:api_cobrar"),
            {
                "items": [{"producto_id": producto.pk, "cantidad": 1}],
                "pagos": [{"medio": "efectivo", "monto": 10000}],
                "ticket_codigo": " t-0001 ",
            },
        )

    assert r.status_code == 201
    venta = Venta.objects.get(pk=r.json()["venta_id"])
    assert venta.codigo_ticket == "T-0001"
    assert venta.aviso_cotizador is True
    assert venta.ticket_notificacion == Venta.NotificacionTicket.CONFIRMADA
    assert venta.ticket_notificado_en is not None
    assert llamadas == [("T-0001", venta.pk)]
    assert r.json()["codigo_ticket"] == "T-0001"
    assert "aviso_cotizador" in r.json()
    assert r.json()["ticket_reintento_url"]


def test_fallo_del_analizador_no_revierte_la_venta(
    reglas_iva,
    cliente_vendedor,
    crear_producto,
    monkeypatch,
    django_capture_on_commit_callbacks,
):
    producto = crear_producto(precio=10000, stock=5)

    def fallar(codigo, venta_id):
        raise AnalizadorNoDisponible("sin red")

    monkeypatch.setattr(analizador, "marcar_ticket_vendido", fallar)

    with django_capture_on_commit_callbacks(execute=True):
        r = post_json(
            cliente_vendedor,
            reverse("ventas:api_cobrar"),
            {
                "items": [{"producto_id": producto.pk, "cantidad": 2}],
                "pagos": [{"medio": "efectivo", "monto": 20000}],
                "ticket_codigo": "T-0001",
            },
        )

    assert r.status_code == 201
    venta = Venta.objects.get(pk=r.json()["venta_id"])
    assert venta.ticket_notificacion == Venta.NotificacionTicket.PENDIENTE
    assert venta.ticket_notificado_en is None
    assert venta.aviso_cotizador is False
    producto.refresh_from_db()
    assert producto.stock_actual == 3


def test_ticket_duplicado_409(
    reglas_iva, cliente_vendedor, vendedor, crear_producto, venta_factory
):
    producto = crear_producto(stock=5)
    venta_factory(
        vendedor,
        producto,
        codigo_ticket="T-0001",
        ticket_notificacion=Venta.NotificacionTicket.PENDIENTE,
    )
    antes = Venta.objects.count()

    r = post_json(
        cliente_vendedor,
        reverse("ventas:api_cobrar"),
        {
            "items": [{"producto_id": producto.pk, "cantidad": 1}],
            "pagos": [{"medio": "efectivo", "monto": 10000}],
            "ticket_codigo": "t-0001",
        },
    )

    assert r.status_code == 409
    assert Venta.objects.count() == antes


# --------------------------------------------------------------- reintento


def test_reintento_confirma_y_actualiza_estado(
    cliente_vendedor, vendedor, crear_producto, venta_factory, monkeypatch
):
    producto = crear_producto(stock=5)
    venta = venta_factory(
        vendedor,
        producto,
        codigo_ticket="T-0001",
        ticket_notificacion=Venta.NotificacionTicket.PENDIENTE,
    )
    monkeypatch.setattr(
        analizador,
        "marcar_ticket_vendido",
        lambda codigo, venta_id: ResultadoNotificacion(True, "confirmada"),
    )

    r = cliente_vendedor.post(
        reverse("ventas:api_reintentar_ticket", args=[venta.pk])
    )

    assert r.status_code == 200
    assert r.json()["estado"] == "confirmada"
    venta.refresh_from_db()
    assert venta.aviso_cotizador is True
    assert venta.ticket_notificacion == Venta.NotificacionTicket.CONFIRMADA
    assert venta.ticket_notificado_en is not None


def test_reintento_fallido_503_y_sigue_pendiente(
    cliente_vendedor, vendedor, crear_producto, venta_factory, monkeypatch
):
    producto = crear_producto(stock=5)
    venta = venta_factory(
        vendedor,
        producto,
        codigo_ticket="T-0001",
        ticket_notificacion=Venta.NotificacionTicket.PENDIENTE,
    )

    def fallar(codigo, venta_id):
        raise AnalizadorNoDisponible("sin red")

    monkeypatch.setattr(analizador, "marcar_ticket_vendido", fallar)

    r = cliente_vendedor.post(
        reverse("ventas:api_reintentar_ticket", args=[venta.pk])
    )

    assert r.status_code == 503
    assert r.json()["estado"] == "pendiente"
    venta.refresh_from_db()
    assert venta.aviso_cotizador is False
    assert venta.ticket_notificacion == Venta.NotificacionTicket.PENDIENTE


def test_reintento_sin_ticket_409(
    cliente_vendedor, vendedor, crear_producto, venta_factory
):
    producto = crear_producto(stock=5)
    venta = venta_factory(vendedor, producto)
    r = cliente_vendedor.post(
        reverse("ventas:api_reintentar_ticket", args=[venta.pk])
    )
    assert r.status_code == 409


def test_reintento_ya_confirmado_es_idempotente(
    cliente_vendedor, vendedor, crear_producto, venta_factory, monkeypatch
):
    producto = crear_producto(stock=5)
    venta = venta_factory(
        vendedor,
        producto,
        codigo_ticket="T-0001",
        ticket_notificacion=Venta.NotificacionTicket.CONFIRMADA,
    )

    def no_llamar(codigo, venta_id):
        raise AssertionError("no debe llamar al analizador")

    monkeypatch.setattr(analizador, "marcar_ticket_vendido", no_llamar)
    r = cliente_vendedor.post(
        reverse("ventas:api_reintentar_ticket", args=[venta.pk])
    )
    assert r.status_code == 200
    assert r.json()["estado"] == "confirmada"


def test_reintento_solo_ventas_visibles(otro_vendedor, vendedor, crear_producto, venta_factory):
    producto = crear_producto(stock=5)
    venta = venta_factory(
        vendedor,
        producto,
        codigo_ticket="T-0001",
        ticket_notificacion=Venta.NotificacionTicket.PENDIENTE,
    )
    cliente = Client()
    cliente.force_login(otro_vendedor)
    r = cliente.post(reverse("ventas:api_reintentar_ticket", args=[venta.pk]))
    assert r.status_code == 404


def test_reintento_solo_post(cliente_vendedor, vendedor, crear_producto, venta_factory):
    producto = crear_producto(stock=5)
    venta = venta_factory(vendedor, producto)
    r = cliente_vendedor.get(
        reverse("ventas:api_reintentar_ticket", args=[venta.pk])
    )
    assert r.status_code == 405
