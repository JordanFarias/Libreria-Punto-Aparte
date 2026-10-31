import pytest

from apps.ventas.carrito import buscar_productos, validar_items
from apps.ventas.excepciones import CarritoInvalido, StockInsuficiente

pytestmark = pytest.mark.django_db


def test_busqueda_por_codigo_de_barras_es_exacta(crear_producto):
    p = crear_producto(codigo_barras="7801234567890")
    crear_producto(sku="SKU-2", nombre="Otro 7801234567890")
    productos, exacto = buscar_productos("7801234567890")
    assert exacto and [x.pk for x in productos] == [p.pk]


def test_busqueda_por_sku_exacto(crear_producto):
    p = crear_producto(sku="ABC-1")
    assert buscar_productos("ABC-1") == ([p], True)


def test_busqueda_por_nombre_ignora_mayusculas(crear_producto):
    crear_producto(sku="A", nombre="Rayuela")
    crear_producto(sku="B", nombre="rayuela ilustrada")
    productos, exacto = buscar_productos("RAYUELA")
    assert not exacto and len(productos) == 2


def test_busqueda_ignora_inactivos_y_vacios(crear_producto):
    crear_producto(nombre="Descatalogado", activo=False)
    assert buscar_productos("Descatalogado") == ([], False)
    assert buscar_productos("   ") == ([], False)


def test_validar_items_ok_y_precio_viene_de_la_base(crear_producto):
    p = crear_producto(precio=8000, stock=3)
    (linea,) = validar_items([{"producto_id": p.pk, "cantidad": 2, "precio": 1}])
    assert linea.cantidad == 2 and linea.precio_unitario == 8000 and linea.subtotal == 16000


def test_duplicados_se_suman(crear_producto):
    p = crear_producto(stock=5)
    (linea,) = validar_items([{"producto_id": p.pk, "cantidad": 2}, {"producto_id": p.pk, "cantidad": 3}])
    assert linea.cantidad == 5


@pytest.mark.parametrize("cantidad", [0, -1, 1.5, "2", None, True, 10**6])
def test_cantidades_invalidas(crear_producto, cantidad):
    p = crear_producto()
    with pytest.raises(CarritoInvalido):
        validar_items([{"producto_id": p.pk, "cantidad": cantidad}])


@pytest.mark.parametrize("pid", [0, -3, "1", None, True, 1.0])
def test_producto_id_invalido(pid):
    with pytest.raises(CarritoInvalido):
        validar_items([{"producto_id": pid, "cantidad": 1}])


def test_producto_inexistente():
    with pytest.raises(CarritoInvalido):
        validar_items([{"producto_id": 999999, "cantidad": 1}])


def test_producto_inactivo(crear_producto):
    p = crear_producto(activo=False)
    with pytest.raises(CarritoInvalido):
        validar_items([{"producto_id": p.pk, "cantidad": 1}])


def test_stock_insuficiente_mensaje_exacto(crear_producto):
    p = crear_producto(stock=2)
    with pytest.raises(StockInsuficiente, match="^Stock insuficiente$") as exc:
        validar_items([{"producto_id": p.pk, "cantidad": 3}])
    assert exc.value.producto_id == p.pk


def test_estructura_invalida():
    for malo in ("x", {"a": 1}, [1], [None]):
        with pytest.raises(CarritoInvalido):
            validar_items(malo)
