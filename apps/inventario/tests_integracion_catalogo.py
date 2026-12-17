import pytest
from django.core.cache import cache

from apps.inventario import api, cotizador
from apps.inventario.forms import ProductoForm
from apps.inventario.models import Categoria, Marca, Producto
from apps.ventas import integracion_analizador as analizador

pytestmark = pytest.mark.django_db

URL = "/api/integracion/catalogo"
TOKEN = "token-secreto"


@pytest.fixture
def autorizacion(settings):
    settings.TOKEN_INTEGRACION = TOKEN
    return {"HTTP_AUTHORIZATION": f"Bearer {TOKEN}"}


@pytest.fixture(autouse=True)
def limpiar_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def categoria():
    return Categoria.objects.create(nombre="Adhesivos")


def crear(categoria, sku, **extra):
    datos = {"nombre": f"Producto {sku}", "precio_venta": 990, "stock_actual": 7}
    datos.update(extra)
    return Producto.objects.create(sku=sku, categoria=categoria, **datos)


def test_rechaza_sin_token(client, settings):
    settings.TOKEN_INTEGRACION = TOKEN
    assert client.get(URL).status_code == 401
    assert client.get(URL, HTTP_AUTHORIZATION="Bearer otro").status_code == 401


def test_solo_get(client, autorizacion):
    assert client.post(URL, **autorizacion).status_code == 405


def test_pagina_invalida(client, autorizacion):
    assert client.get(URL, {"pagina": "x"}, **autorizacion).status_code == 400
    assert client.get(URL, {"pagina": "0"}, **autorizacion).status_code == 400


def test_entrega_todos_los_campos_incluidos_inactivos(client, autorizacion, categoria):
    marca = Marca.objects.create(nombre="Pritt")
    crear(categoria, "AD-1", codigo_barras="780", marca=marca, articulo="Adhesivo en barra 21 g")
    crear(categoria, "AD-2", activo=False, stock_actual=0)

    r = client.get(URL, **autorizacion)

    assert r.status_code == 200
    datos = r.json()
    assert datos["siguiente"] is None
    primero, segundo = datos["productos"]
    assert {k: v for k, v in primero.items() if k != "actualizado"} == {
        "sku": "AD-1",
        "codigo_barras": "780",
        "nombre": "Producto AD-1",
        "precio": 990,
        "stock": 7,
        "activo": True,
        "categoria": "Adhesivos",
        "marca": "Pritt",
        "articulo": "Adhesivo en barra 21 g",
    }
    assert primero["actualizado"]
    assert segundo["sku"] == "AD-2" and segundo["activo"] is False
    assert segundo["codigo_barras"] == "" and segundo["marca"] == "" and segundo["articulo"] == ""


def test_pagina_de_a_500(client, autorizacion, categoria, monkeypatch):
    monkeypatch.setattr(api, "TAMANO_PAGINA_CATALOGO", 2)
    for i in range(5):
        crear(categoria, f"P-{i}")
    skus = []
    pagina = 1
    while pagina:
        datos = client.get(URL, {"pagina": pagina}, **autorizacion).json()
        skus += [p["sku"] for p in datos["productos"]]
        pagina = datos["siguiente"]
    assert skus == [f"P-{i}" for i in range(5)]


def test_formulario_sugiere_los_articulos_del_cotizador(monkeypatch, settings):
    settings.TOKEN_INTEGRACION = TOKEN
    settings.URL_COTIZADOR = "https://cotizador.test"
    llamadas = []

    def falso(metodo, url, payload=None):
        llamadas.append((metodo, url))
        return 200, {"articulos": ["Regla 30 cm", "Adhesivo en barra", "Regla 30 cm", ""]}

    monkeypatch.setattr(analizador, "_solicitar", falso)
    html = str(ProductoForm()["articulo"])
    assert llamadas == [("GET", "https://cotizador.test/api/integracion/articulos")]
    assert 'list="id_articulo-opciones"' in html
    assert html.index("Adhesivo en barra") < html.index("Regla 30 cm")
    assert html.count('value="Regla 30 cm"') == 1
    ProductoForm()  # queda en caché: no vuelve a llamar
    assert len(llamadas) == 1


def test_formulario_funciona_si_el_cotizador_no_responde(monkeypatch, settings, categoria):
    settings.TOKEN_INTEGRACION = TOKEN

    def falla(*args, **kwargs):
        raise analizador.AnalizadorNoDisponible("caído")

    monkeypatch.setattr(analizador, "_solicitar", falla)
    form = ProductoForm(
        data={
            "sku": "N-1",
            "nombre": "Nuevo",
            "precio_costo": 0,
            "precio_venta": 500,
            "stock_actual": 1,
            "stock_minimo": 0,
            "categoria": categoria.pk,
            "articulo": "  Adhesivo   en barra ",
            "activo": True,
        }
    )
    assert cotizador.listar_articulos() == []
    assert form.is_valid(), form.errors
    assert form.save().articulo == "Adhesivo en barra"
