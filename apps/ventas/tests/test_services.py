import threading
from decimal import Decimal as D

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.inventario.models import Producto
from apps.ventas import integraciones, reglas, services
from apps.ventas.excepciones import (
    CarritoInvalido,
    PagoInvalido,
    ReglaPendiente,
    SinPermiso,
    StockInsuficiente,
)
from apps.ventas.models import DetalleVenta, Pago, Venta

pytestmark = pytest.mark.django_db
postgres = pytest.mark.skipif(
    connection.vendor != "postgresql", reason="requiere bloqueos reales de PostgreSQL"
)


def item(p, cantidad=1):
    return {"producto_id": p.pk, "cantidad": cantidad}


def efectivo(monto):
    return {"medio": "efectivo", "monto": monto}


def stock(p):
    return Producto.objects.get(pk=p.pk).stock_actual


def sin_registros():
    return (Venta.objects.count(), DetalleVenta.objects.count(), Pago.objects.count())


# ------------------------------------------------------------- venta válida

def test_venta_valida_efectivo_exacto(reglas_iva, vendedor, crear_producto):
    p = crear_producto(precio=10000, stock=5)
    v = services.crear_venta(vendedor, [item(p, 2)], [efectivo(20000)])
    assert (v.subtotal, v.descuento, v.total) == (D("20000"), D("0"), D("20000"))
    assert v.iva == D("3193")  # 20000 - 20000/1.19 = 3193,28 -> 3193
    assert v.estado == "completada" and v.vendedor == vendedor
    (d,) = v.detalles.all()
    assert (d.producto, d.cantidad, d.precio_unitario, d.subtotal) == (p, 2, D("10000"), D("20000"))
    (pago,) = v.pagos.all()
    assert (pago.medio, pago.monto, pago.monto_entregado) == ("efectivo", D("20000"), D("20000"))
    assert v.vuelto == 0 and stock(p) == 3


def test_totales_con_descuento_de_administrador(reglas_iva, admin_user, crear_producto):
    p = crear_producto(precio=10000, stock=5)
    v = services.crear_venta(admin_user, [item(p, 2)], [efectivo(18000)], descuento_pct="10")
    # 20000 - 2000 = 18000 con IVA incluido -> IVA 2874
    assert (v.subtotal, v.descuento, v.iva, v.total) == (D("20000"), D("2000"), D("2874"), D("18000"))


def test_vendedor_no_puede_aplicar_descuento(reglas_iva, vendedor, crear_producto):
    p = crear_producto(stock=5)
    with pytest.raises(SinPermiso):
        services.crear_venta(vendedor, [item(p)], [efectivo(10000)], descuento_pct=5)
    assert sin_registros() == (0, 0, 0) and stock(p) == 5


def test_iva_pendiente_no_vende(monkeypatch, vendedor, crear_producto):
    monkeypatch.setattr(reglas, "TASA_IVA", None)
    p = crear_producto(stock=5)
    with pytest.raises(ReglaPendiente):
        services.crear_venta(vendedor, [item(p)], [efectivo(10000)])
    assert sin_registros() == (0, 0, 0) and stock(p) == 5


def test_precio_historico_se_conserva(reglas_iva, vendedor, crear_producto):
    p = crear_producto(precio=10000, stock=5)
    v = services.crear_venta(vendedor, [item(p)], [efectivo(10000)])
    p.precio_venta = 99999
    p.save()
    assert v.detalles.get().precio_unitario == D("10000")
    assert Venta.objects.get(pk=v.pk).total == D("10000")


# ------------------------------------------------------------------- pagos

def test_pago_efectivo_con_vuelto(reglas_iva, vendedor, crear_producto):
    p = crear_producto(precio=10000, stock=5)
    v = services.crear_venta(vendedor, [item(p, 2)], [efectivo(25000)])
    (pago,) = v.pagos.all()
    assert (pago.monto, pago.monto_entregado) == (D("20000"), D("25000"))
    assert v.vuelto == D("5000")
    assert sum(x.monto for x in v.pagos.all()) == v.total  # lo aplicado = total


def test_pagos_mixtos(reglas_iva, vendedor, crear_producto):
    p = crear_producto(precio=10000, stock=5)
    pagos = [{"medio": "tarjeta", "monto": 5000}, {"medio": "transferencia", "monto": 3000}, efectivo(20000)]
    v = services.crear_venta(vendedor, [item(p, 2)], pagos)
    aplicados = {x.medio: x.monto for x in v.pagos.all()}
    assert aplicados == {"tarjeta": D("5000"), "transferencia": D("3000"), "efectivo": D("12000")}
    assert v.pagos.get(medio="efectivo").monto_entregado == D("20000")
    assert v.vuelto == D("8000") and sum(aplicados.values()) == v.total


def test_varias_lineas_de_efectivo_se_suman(reglas_iva, vendedor, crear_producto):
    p = crear_producto(precio=10000, stock=5)
    v = services.crear_venta(vendedor, [item(p)], [efectivo(6000), efectivo(5000)])
    (pago,) = v.pagos.all()
    assert (pago.monto, pago.monto_entregado) == (D("10000"), D("11000"))


@pytest.mark.parametrize("pagos,mensaje", [
    ([], "Debes registrar al menos un pago"),
    (None, "Debes registrar al menos un pago"),
    ([efectivo(9999)], "Pago insuficiente"),
    ([{"medio": "tarjeta", "monto": 9000}], "Pago insuficiente"),
    ([{"medio": "tarjeta", "monto": 10001}], "superan el total"),
    ([{"medio": "tarjeta", "monto": 10000}, efectivo(500)], "no es necesario"),
    ([{"medio": "cheque", "monto": 10000}], "Medio de pago inválido"),
    ([efectivo(0)], "Monto inválido"),
    ([efectivo(-5)], "Monto inválido"),
    ([efectivo(1.5)], "Monto inválido"),
    ([efectivo("abc")], "Monto inválido"),
    ([efectivo(True)], "Monto inválido"),
    ([efectivo(float("nan"))], "Monto inválido"),
    (["efectivo"], "Pago inválido"),
])
def test_pagos_invalidos_no_dejan_rastro(reglas_iva, vendedor, crear_producto, pagos, mensaje):
    p = crear_producto(precio=10000, stock=5)
    with pytest.raises(PagoInvalido, match=mensaje):
        services.crear_venta(vendedor, [item(p)], pagos)
    assert sin_registros() == (0, 0, 0) and stock(p) == 5


# ------------------------------------------------------------ carrito/stock

@pytest.mark.parametrize("cantidad", [0, -1, 1.5, "2", None, True])
def test_cantidades_invalidas(reglas_iva, vendedor, crear_producto, cantidad):
    p = crear_producto()
    with pytest.raises(CarritoInvalido):
        services.crear_venta(vendedor, [{"producto_id": p.pk, "cantidad": cantidad}], [efectivo(10000)])
    assert sin_registros() == (0, 0, 0)


def test_carrito_vacio_y_producto_inexistente_o_inactivo(reglas_iva, vendedor, crear_producto):
    with pytest.raises(CarritoInvalido):
        services.crear_venta(vendedor, [], [efectivo(1)])
    with pytest.raises(CarritoInvalido):
        services.crear_venta(vendedor, [{"producto_id": 999999, "cantidad": 1}], [efectivo(1)])
    inactivo = crear_producto(sku="X", activo=False)
    with pytest.raises(CarritoInvalido):
        services.crear_venta(vendedor, [item(inactivo)], [efectivo(10000)])
    assert sin_registros() == (0, 0, 0)


def test_stock_insuficiente(reglas_iva, vendedor, crear_producto):
    p = crear_producto(stock=1)
    with pytest.raises(StockInsuficiente, match="^Stock insuficiente$"):
        services.crear_venta(vendedor, [item(p, 2)], [efectivo(20000)])
    assert sin_registros() == (0, 0, 0) and stock(p) == 1


def test_stock_justo_llega_a_cero_sin_negativos(reglas_iva, vendedor, crear_producto):
    p = crear_producto(stock=2)
    services.crear_venta(vendedor, [item(p, 2)], [efectivo(20000)])
    assert stock(p) == 0


def test_descuenta_stock_de_varios_productos(reglas_iva, vendedor, crear_producto):
    a, b = crear_producto(sku="A", stock=5), crear_producto(sku="B", nombre="Otro", precio=500, stock=9)
    services.crear_venta(vendedor, [item(b, 4), item(a, 1)], [efectivo(12000)])
    assert (stock(a), stock(b)) == (4, 5)


# ------------------------------------------------- CP-04: fallo a mitad de venta

@pytest.mark.parametrize("donde", ["_descontar_stock", "pagos"])
def test_cp04_fallo_a_mitad_de_venta_revierte_todo(reglas_iva, monkeypatch, vendedor, crear_producto, donde):
    p = crear_producto(precio=10000, stock=5)
    if donde == "_descontar_stock":
        def falla(_):
            raise RuntimeError("fallo simulado después de crear venta, detalles y pagos")
        monkeypatch.setattr(services, "_descontar_stock", falla)
    else:
        def falla(*a, **k):
            raise RuntimeError("fallo simulado al crear los pagos")
        monkeypatch.setattr(services.Pago.objects, "bulk_create", falla)

    with pytest.raises(RuntimeError):
        services.crear_venta(vendedor, [item(p, 2)], [efectivo(20000)])

    assert sin_registros() == (0, 0, 0)
    assert stock(p) == 5


def test_cp04_no_notifica_si_la_venta_falla(reglas_iva, monkeypatch, vendedor, crear_producto,
                                            django_capture_on_commit_callbacks):
    avisos = []
    monkeypatch.setattr(
        integraciones,
        "notificar_venta_finalizada",
        lambda total, vuelto=None, pagos=None: avisos.append(total),
    )
    monkeypatch.setattr(services, "_descontar_stock", lambda _: (_ for _ in ()).throw(RuntimeError()))
    p = crear_producto(stock=5)
    with django_capture_on_commit_callbacks(execute=True) as cbs:
        with pytest.raises(RuntimeError):
            services.crear_venta(vendedor, [item(p)], [efectivo(10000)])
    assert cbs == [] and avisos == []


def test_notifica_con_el_total_solo_tras_el_commit(reglas_iva, monkeypatch, vendedor, crear_producto,
                                                   django_capture_on_commit_callbacks):
    avisos = []
    monkeypatch.setattr(
        integraciones,
        "notificar_venta_finalizada",
        lambda total, vuelto=None, pagos=None: avisos.append(
            {"total": total, "vuelto": vuelto, "pagos": pagos}
        ),
    )
    p = crear_producto(precio=10000, stock=5)
    with django_capture_on_commit_callbacks(execute=False) as cbs:
        services.crear_venta(vendedor, [item(p, 2)], [efectivo(20000)])
        assert avisos == []          # todavía no hubo commit
    for cb in cbs:
        cb()
    assert [a["total"] for a in avisos] == [D("20000")]
    assert avisos[0]["vuelto"] == 0  # efectivo exacto: sin vuelto
    assert avisos[0]["pagos"][0]["medio"] == "efectivo"


@postgres
def test_bloquea_productos_en_orden_ascendente(reglas_iva, vendedor, crear_producto):
    a, b = crear_producto(sku="A"), crear_producto(sku="B", nombre="Otro")
    with CaptureQueriesContext(connection) as ctx:
        services.crear_venta(vendedor, [item(b), item(a)], [efectivo(20000)])
    bloqueo = [q["sql"] for q in ctx if "FOR UPDATE" in q["sql"]]
    assert bloqueo and 'ORDER BY "inventario_producto"."id"' in bloqueo[0]


# ----------------------------------------------- CP-03: ventas simultáneas

def _ejecutar_en_hilos(funciones):
    barrera = threading.Barrier(len(funciones))
    resultados = [None] * len(funciones)

    def correr(i, f):
        try:
            barrera.wait(timeout=10)
            resultados[i] = ("ok", f())
        except Exception as exc:  # noqa: BLE001
            resultados[i] = ("error", exc)
        finally:
            connection.close()

    hilos = [threading.Thread(target=correr, args=(i, f)) for i, f in enumerate(funciones)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=30)
        assert not h.is_alive(), "un hilo quedó bloqueado (posible deadlock)"
    return resultados


@postgres
@pytest.mark.django_db(transaction=True)
def test_cp03_dos_ventas_simultaneas_con_stock_1(reglas_iva, vendedor, otro_vendedor, crear_producto):
    p = crear_producto(precio=10000, stock=1)
    res = _ejecutar_en_hilos([
        lambda: services.crear_venta(vendedor, [item(p)], [efectivo(10000)]),
        lambda: services.crear_venta(otro_vendedor, [item(p)], [efectivo(10000)]),
    ])
    exitos = [r for r in res if r[0] == "ok"]
    fallos = [r for r in res if r[0] == "error"]
    assert len(exitos) == 1 and len(fallos) == 1
    assert isinstance(fallos[0][1], StockInsuficiente) and str(fallos[0][1]) == "Stock insuficiente"
    assert stock(p) == 0                                  # nunca negativo
    assert sin_registros() == (1, 1, 1)                   # sin registros de la operación fallida


@postgres
@pytest.mark.django_db(transaction=True)
def test_ventas_simultaneas_en_distinto_orden_no_se_bloquean(reglas_iva, vendedor, otro_vendedor, crear_producto):
    a, b = crear_producto(sku="A", stock=10), crear_producto(sku="B", nombre="Otro", stock=10)
    res = _ejecutar_en_hilos([
        lambda: services.crear_venta(vendedor, [item(a), item(b)], [efectivo(20000)]),
        lambda: services.crear_venta(otro_vendedor, [item(b), item(a)], [efectivo(20000)]),
    ])
    assert [r[0] for r in res] == ["ok", "ok"]
    assert (stock(a), stock(b)) == (8, 8)
