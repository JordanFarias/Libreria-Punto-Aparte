import json

import pytest

from apps.inventario.models import Categoria, Producto

pytestmark = pytest.mark.django_db

URL_STOCK = "/api/integracion/stock"
TOKEN = "token-secreto"


@pytest.fixture
def autorizacion(settings):
    settings.TOKEN_INTEGRACION = TOKEN
    return {"HTTP_AUTHORIZATION": f"Bearer {TOKEN}"}


@pytest.fixture
def categoria():
    return Categoria.objects.create(nombre="Libros")


@pytest.fixture
def crear_producto(categoria):
    def _crear(sku="SKU-1", nombre="Libro", stock=5, activo=True, **extra):
        return Producto.objects.create(
            sku=sku,
            nombre=nombre,
            precio_venta=10000,
            stock_actual=stock,
            activo=activo,
            categoria=categoria,
            **extra,
        )

    return _crear


def post(client, payload, **headers):
    return client.post(
        URL_STOCK,
        data=json.dumps(payload),
        content_type="application/json",
        **headers,
    )


def test_rechaza_sin_token_o_token_incorrecto(client, settings):
    settings.TOKEN_INTEGRACION = TOKEN

    r = post(client, {"items": [{"sku": "SKU-1"}]})
    assert r.status_code == 401
    assert r.json() == {"detalle": "No autorizado."}

    r = post(
        client,
        {"items": [{"sku": "SKU-1"}]},
        HTTP_AUTHORIZATION="Bearer otro-token",
    )
    assert r.status_code == 401
    assert r.json() == {"detalle": "No autorizado."}


def test_rechaza_si_el_token_configurado_esta_vacio(client, settings):
    settings.TOKEN_INTEGRACION = ""

    r = post(
        client,
        {"items": [{"sku": "SKU-1"}]},
        HTTP_AUTHORIZATION="Bearer ",
    )
    assert r.status_code == 401


def test_solo_post(client, autorizacion):
    r = client.get(URL_STOCK, **autorizacion)
    assert r.status_code == 405


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"items": []},
        {"items": "SKU-1"},
        {"items": [{"sku": "SKU-1"}] * 101},
        {"items": ["SKU-1"]},
        {"items": [None]},
    ],
)
def test_payload_invalido_400(client, autorizacion, payload):
    r = post(client, payload, **autorizacion)
    assert r.status_code == 400
    assert r.json() == {"detalle": "Datos invalidos."}


def test_json_invalido_400(client, autorizacion):
    r = client.post(
        URL_STOCK,
        data="{no es json",
        content_type="application/json",
        **autorizacion,
    )
    assert r.status_code == 400
    assert r.json() == {"detalle": "Datos invalidos."}


def test_busca_por_sku_y_devuelve_estado(client, autorizacion, crear_producto):
    producto = crear_producto(sku="SKU-1", stock=7)
    inactivo = crear_producto(sku="SKU-2", stock=3, activo=False)

    r = post(
        client,
        {"items": [{"sku": "SKU-1"}, {"sku": "SKU-2"}]},
        **autorizacion,
    )

    assert r.status_code == 200
    assert r.json() == {
        "results": [
            {
                "index": 0,
                "found": True,
                "stock": producto.stock_actual,
                "active": True,
                "precio": 10000,
            },
            {
                "index": 1,
                "found": True,
                "stock": inactivo.stock_actual,
                "active": False,
                "precio": 10000,
            },
        ]
    }


def test_fallback_por_codigo_de_barras(client, autorizacion, crear_producto):
    producto = crear_producto(sku="SKU-1", codigo_barras="780123", stock=4)

    r = post(
        client,
        {"items": [{"sku": "NO-EXISTE", "barcode": "780123"}]},
        **autorizacion,
    )

    assert r.status_code == 200
    assert r.json()["results"] == [
        {
            "index": 0,
            "found": True,
            "stock": producto.stock_actual,
            "active": True,
            "precio": 10000,
        }
    ]


def test_item_no_encontrado(client, autorizacion):
    r = post(
        client,
        {"items": [{"sku": "NO-EXISTE"}, {"barcode": "000000"}, {}]},
        **autorizacion,
    )

    assert r.status_code == 200
    assert r.json()["results"] == [
        {"index": 0, "found": False, "reason": "not_found"},
        {"index": 1, "found": False, "reason": "not_found"},
        {"index": 2, "found": False, "reason": "not_found"},
    ]


def test_conserva_el_orden_de_los_items(client, autorizacion, crear_producto):
    crear_producto(sku="SKU-1", stock=1)
    crear_producto(sku="SKU-2", stock=2)

    r = post(
        client,
        {"items": [{"sku": "SKU-2"}, {"sku": "NO-EXISTE"}, {"sku": "SKU-1"}]},
        **autorizacion,
    )

    indices = [item["index"] for item in r.json()["results"]]
    assert indices == [0, 1, 2]
    assert r.json()["results"][1]["found"] is False
