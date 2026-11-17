from decimal import Decimal as D

import pytest

from apps.ventas import reglas
from apps.ventas.excepciones import DescuentoInvalido
from apps.ventas.pricing import calcular_totales, normalizar_porcentaje


def test_iva_incluido_por_defecto():
    t = calcular_totales([D("10000"), D("5000")])
    assert (t.subtotal, t.descuento) == (D("15000"), D("0"))
    assert (t.iva, t.total) == (D("2395"), D("15000"))
    assert not t.iva_pendiente


def test_iva_pendiente_si_no_hay_tasa(monkeypatch):
    monkeypatch.setattr(reglas, "TASA_IVA", None)
    t = calcular_totales([D("10000")])
    assert t.iva is None and t.total is None and t.iva_pendiente


def test_descuento_porcentual():
    t = calcular_totales([D("20000")], "10")
    assert t.descuento == D("2000")


def test_descuento_se_redondea_a_peso_entero():
    # 12.5% de 999 = 124,875 -> 125 (mitad hacia arriba)
    assert calcular_totales([D("999")], "12.5").descuento == D("125")


def test_precios_sin_iva_con_tasa_explicita():
    t = calcular_totales([D("10000")], 10, tasa_iva=D("0.19"), precios_incluyen_iva=False)
    # base 9000 -> iva 1710 -> total 10710
    assert (t.subtotal, t.descuento, t.iva, t.total) == (D("10000"), D("1000"), D("1710"), D("10710"))


def test_precios_con_iva_incluido():
    t = calcular_totales([D("11900")], 0, tasa_iva=D("0.19"), precios_incluyen_iva=True)
    assert (t.iva, t.total) == (D("1900"), D("11900"))


def test_usa_las_reglas_del_modulo(monkeypatch):
    monkeypatch.setattr(reglas, "TASA_IVA", D("0.19"))
    monkeypatch.setattr(reglas, "PRECIOS_INCLUYEN_IVA", False)
    assert calcular_totales([D("1000")]).total == D("1190")


def test_carrito_vacio():
    t = calcular_totales([])
    assert (t.subtotal, t.descuento) == (D("0"), D("0"))


def test_descuento_100_por_ciento():
    t = calcular_totales([D("5000")], 100, tasa_iva=D("0.19"), precios_incluyen_iva=False)
    assert (t.descuento, t.iva, t.total) == (D("5000"), D("0"), D("0"))


@pytest.mark.parametrize("malo", [-1, "-0.01", 100.01, "101", "abc", "NaN", "Infinity", True])
def test_porcentaje_invalido(malo):
    with pytest.raises(DescuentoInvalido):
        normalizar_porcentaje(malo)


@pytest.mark.parametrize("vacio", [None, ""])
def test_porcentaje_vacio_es_cero(vacio):
    assert normalizar_porcentaje(vacio) == D("0")


def test_porcentaje_con_coma_decimal():
    assert normalizar_porcentaje("7,5") == D("7.5")


# ---------------- Descuento por monto fijo ----------------


def test_monto_descuento_sobre_subtotal():
    t = calcular_totales([D("10000"), D("5000")], descuento_monto=D("1500"))
    assert t.subtotal == D("15000")
    assert t.descuento == D("1500")
    assert t.total == D("13500")
    # IVA recalculado sobre el total con descuento: 13500 - 13500/1.19 = 2155.46
    assert t.iva == D("2155")


def test_monto_y_pct_mutuamente_excluyentes():
    with pytest.raises(DescuentoInvalido):
        calcular_totales([D("10000")], 10, descuento_monto=D("500"))


def test_monto_mayor_que_subtotal_rechazado():
    with pytest.raises(DescuentoInvalido):
        calcular_totales([D("5000")], descuento_monto=D("6000"))


def test_monto_igual_al_subtotal_total_cero():
    t = calcular_totales([D("5000")], descuento_monto=D("5000"))
    assert (t.descuento, t.total, t.iva) == (D("5000"), D("0"), D("0"))


def test_monto_se_redondea_a_peso_entero():
    t = calcular_totales([D("1000")], descuento_monto="100.7")
    assert t.descuento == D("101")


@pytest.mark.parametrize("malo", [-5, "-1", "abc", "NaN", True])
def test_monto_invalido(malo):
    with pytest.raises(DescuentoInvalido):
        calcular_totales([D("1000")], descuento_monto=malo)


@pytest.mark.parametrize("vacio", [None, "", 0, "0"])
def test_monto_vacio_es_cero(vacio):
    t = calcular_totales([D("1000")], descuento_monto=vacio)
    assert t.descuento == D("0")
