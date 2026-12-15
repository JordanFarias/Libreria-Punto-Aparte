import json
from urllib.error import URLError

import pytest

from apps.ventas import integracion_analizador as analizador
from apps.ventas.integracion_analizador import (
    AnalizadorNoDisponible,
    CodigoTicketInvalido,
    TicketInvalido,
    TicketNoEncontrado,
    TicketYaPagado,
)

pytestmark = pytest.mark.django_db


class RespuestaFalsa:
    def __init__(self, status, payload):
        self.status = status
        if isinstance(payload, bytes):
            self.cuerpo = payload
        elif isinstance(payload, str):
            self.cuerpo = payload.encode("utf-8")
        else:
            self.cuerpo = json.dumps(payload).encode("utf-8")

    def read(self, cantidad=-1):
        return self.cuerpo if cantidad < 0 else self.cuerpo[:cantidad]

    def getcode(self):
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.fixture
def ajustes(settings):
    settings.ANALYZER_API_URL = "https://analizador.test"
    settings.ANALYZER_API_TOKEN = "token-secreto"
    settings.ANALYZER_API_TIMEOUT = 8


@pytest.fixture
def responder(monkeypatch):
    llamadas = []

    def _responder(status=200, payload=None, error=None):
        def _abrir(solicitud, timeout):
            llamadas.append(
                {
                    "url": solicitud.full_url,
                    "metodo": solicitud.get_method(),
                    "authorization": solicitud.get_header("Authorization"),
                    "content_type": solicitud.get_header("Content-type"),
                    "body": solicitud.data,
                    "timeout": timeout,
                }
            )
            if error is not None:
                raise error
            return RespuestaFalsa(status, payload)

        monkeypatch.setattr(analizador, "_abrir_solicitud", _abrir)
        return llamadas

    return _responder


def ticket_payload(**extra):
    data = {
        "numero_ticket": "T-0001",
        "estado": "PENDIENTE",
        "total_cotizado": 20000,
        "items": [{"sku": "SKU-1", "codigo_barras": None, "cantidad": 2}],
    }
    data.update(extra)
    return data


def test_normalizar_codigo():
    assert analizador.normalizar_codigo("  t-0001  ") == "T-0001"
    assert analizador.normalizar_codigo("t   0001") == "T 0001"
    with pytest.raises(CodigoTicketInvalido):
        analizador.normalizar_codigo("")
    with pytest.raises(CodigoTicketInvalido):
        analizador.normalizar_codigo("T\n0001")
    with pytest.raises(CodigoTicketInvalido):
        analizador.normalizar_codigo("X" * 161)


def test_obtener_ticket_mapea_sku_y_codigo_barras(
    ajustes, responder, crear_producto, django_assert_num_queries
):
    por_sku = crear_producto(sku="SKU-1", nombre="Uno", precio=10000, stock=5)
    por_codigo = crear_producto(
        sku="SKU-2", codigo_barras="780123", nombre="Dos", precio=2500, stock=4
    )
    llamadas = responder(
        payload=ticket_payload(
            items=[
                {"sku": "SKU-1", "codigo_barras": None, "cantidad": 2},
                {"sku": "", "codigo_barras": "780123", "cantidad": 1},
            ]
        )
    )

    with django_assert_num_queries(1):
        ticket = analizador.obtener_ticket(" t-0001 ")

    assert ticket.numero_ticket == "T-0001"
    assert ticket.total_cotizado == "20000"
    assert ticket.incidencias == []
    assert [(i["producto_id"], i["cantidad"], i["precio"]) for i in ticket.items] == [
        (por_codigo.pk, 1, "2500"),
        (por_sku.pk, 2, "10000"),
    ]
    llamada = llamadas[0]
    assert llamada["url"] == "https://analizador.test/api/integracion/ordenes/T-0001/"
    assert llamada["metodo"] == "GET"
    assert llamada["authorization"] == "Bearer token-secreto"
    assert llamada["timeout"] == 8


def test_lineas_repetidas_suman_cantidad_y_stock(
    ajustes, responder, crear_producto
):
    crear_producto(sku="SKU-1", stock=5)
    responder(
        payload=ticket_payload(
            items=[
                {"sku": "SKU-1", "codigo_barras": None, "cantidad": 3},
                {"sku": "SKU-1", "codigo_barras": None, "cantidad": 3},
            ]
        )
    )

    ticket = analizador.obtener_ticket("T-0001")

    assert ticket.items == []
    assert len(ticket.incidencias) == 1
    assert "Stock insuficiente: hay 5" in ticket.incidencias[0]["detalle"]


def test_producto_inexistente_e_inactivo_no_bloquean_el_resto(
    ajustes, responder, crear_producto
):
    activo = crear_producto(sku="SKU-1", stock=5)
    crear_producto(sku="SKU-2", stock=5, activo=False)
    responder(
        payload=ticket_payload(
            items=[
                {"sku": "SKU-1", "codigo_barras": None, "cantidad": 1},
                {"sku": "NO-EXISTE", "codigo_barras": None, "cantidad": 1},
                {"sku": "SKU-2", "codigo_barras": None, "cantidad": 1},
            ]
        )
    )

    ticket = analizador.obtener_ticket("T-0001")

    assert [i["producto_id"] for i in ticket.items] == [activo.pk]
    assert len(ticket.incidencias) == 2
    detalles = " ".join(i["detalle"] for i in ticket.incidencias)
    assert "No existe coincidencia exacta" in detalles
    assert "inactivo" in detalles


def test_nombre_solo_se_usa_si_es_unico(ajustes, responder, crear_producto):
    unico = crear_producto(sku="SKU-1", nombre="Libro único", stock=5)
    crear_producto(sku="SKU-2", nombre="Repetido", stock=5)
    crear_producto(sku="SKU-3", nombre="Repetido", stock=5)
    responder(
        payload=ticket_payload(
            items=[
                {"nombre": "Libro único", "cantidad": 1},
                {"nombre": "Repetido", "cantidad": 1},
            ]
        )
    )

    ticket = analizador.obtener_ticket("T-0001")

    assert [i["producto_id"] for i in ticket.items] == [unico.pk]
    assert len(ticket.incidencias) == 1
    assert "más de un producto" in ticket.incidencias[0]["detalle"]


def test_ticket_no_pendiente(ajustes, responder):
    responder(payload=ticket_payload(estado="PAGADA"))
    with pytest.raises(TicketYaPagado):
        analizador.obtener_ticket("T-0001")


def test_ticket_con_numero_distinto(ajustes, responder):
    responder(payload=ticket_payload(numero_ticket="T-9999"))
    with pytest.raises(TicketInvalido):
        analizador.obtener_ticket("T-0001")


@pytest.mark.parametrize(
    "items",
    [
        [],
        [{"sku": "SKU-1", "cantidad": 0}],
        [{"sku": "SKU-1", "cantidad": "2"}],
        [{"sku": "", "codigo_barras": "", "nombre": "", "cantidad": 1}],
    ],
)
def test_lineas_invalidas(ajustes, responder, items):
    responder(payload=ticket_payload(items=items))
    with pytest.raises(TicketInvalido):
        analizador.obtener_ticket("T-0001")


def test_http_404_y_401(ajustes, responder):
    responder(status=404, payload={"detalle": "Ticket no encontrado"})
    with pytest.raises(TicketNoEncontrado, match="Ticket no encontrado"):
        analizador.obtener_ticket("T-0001")

    responder(status=401, payload={"detalle": "No autorizado"})
    with pytest.raises(analizador.AnalizadorNoAutorizado):
        analizador.obtener_ticket("T-0001")


def test_error_de_red(ajustes, responder):
    responder(error=URLError("sin red"))
    with pytest.raises(AnalizadorNoDisponible):
        analizador.obtener_ticket("T-0001")


def test_json_invalido(ajustes, responder):
    responder(payload=b"<html>error</html>")
    with pytest.raises(TicketInvalido):
        analizador.obtener_ticket("T-0001")


def test_marcar_vendido_ok(ajustes, responder, crear_producto):
    llamadas = responder(payload={"estado": "PAGADA", "venta_id": 123})
    resultado = analizador.marcar_ticket_vendido("t-0001", 123)

    assert resultado.confirmada is True
    assert resultado.estado == "confirmada"
    llamada = llamadas[0]
    assert llamada["metodo"] == "POST"
    assert llamada["url"] == (
        "https://analizador.test/api/integracion/ordenes/T-0001/vendida/"
    )
    assert json.loads(llamada["body"]) == {"venta_id": 123}
    assert llamada["authorization"] == "Bearer token-secreto"


def test_marcar_vendido_con_venta_id_distinto_no_confirma(ajustes, responder):
    responder(payload={"estado": "PAGADA", "venta_id": 999})
    resultado = analizador.marcar_ticket_vendido("T-0001", 123)
    assert resultado.confirmada is False
    assert resultado.estado == "pendiente"


def test_marcar_vendido_timeout_deja_pendiente(ajustes, responder):
    responder(error=URLError("timeout"))
    with pytest.raises(AnalizadorNoDisponible):
        analizador.marcar_ticket_vendido("T-0001", 123)
