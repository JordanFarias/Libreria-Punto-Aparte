"""Cálculo de totales de una venta (funciones puras, sin acceso a la base).

Orden de cálculo:
    subtotal  = suma(precio_unitario * cantidad)
    descuento = redondeo(subtotal * porcentaje / 100)      (descuento global)
    neto/base = subtotal - descuento
    IVA y total dependen de ``reglas.PRECIOS_INCLUYEN_IVA``:
      * precios sin IVA:  iva = redondeo(base * tasa);  total = base + iva
      * precios con IVA:  total = base;  iva = redondeo(base - base / (1 + tasa))

Todo con ``Decimal``. Si la regla de IVA está pendiente, ``iva`` y ``total``
quedan en ``None`` y ``iva_pendiente`` es True.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Iterable, Optional

from . import reglas
from .excepciones import DescuentoInvalido

UNIDAD = Decimal("1")  # CLP sin decimales
CIEN = Decimal("100")


@dataclass(frozen=True)
class Totales:
    subtotal: Decimal
    descuento: Decimal
    iva: Optional[Decimal]
    total: Optional[Decimal]

    @property
    def iva_pendiente(self) -> bool:
        return self.iva is None


def redondear(valor: Decimal) -> Decimal:
    return valor.quantize(UNIDAD, rounding=reglas.REDONDEO)


def normalizar_porcentaje(valor) -> Decimal:
    """Convierte la entrada a Decimal y valida 0 <= pct <= 100."""
    if valor is None or valor == "":
        return Decimal("0")
    if isinstance(valor, bool):
        raise DescuentoInvalido("Descuento inválido")
    try:
        pct = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        raise DescuentoInvalido("Descuento inválido") from None
    if not pct.is_finite() or pct < 0 or pct > CIEN:
        raise DescuentoInvalido("El descuento debe estar entre 0 y 100%")
    return pct


def calcular_totales(
    subtotales_de_linea: Iterable[Decimal],
    descuento_pct=0,
    *,
    tasa_iva=None,
    precios_incluyen_iva=None,
) -> Totales:
    """Calcula los totales a partir de los subtotales de cada línea.

    ``tasa_iva`` y ``precios_incluyen_iva`` toman por defecto las reglas del
    módulo (``reglas.py``); se pueden pasar explícitos para pruebas.
    """
    tasa = reglas.TASA_IVA if tasa_iva is None else Decimal(tasa_iva)
    incluye = (
        reglas.PRECIOS_INCLUYEN_IVA
        if precios_incluyen_iva is None
        else precios_incluyen_iva
    )
    pct = normalizar_porcentaje(descuento_pct)

    subtotal = sum((Decimal(s) for s in subtotales_de_linea), Decimal("0"))
    descuento = redondear(subtotal * pct / CIEN)
    base = subtotal - descuento

    if tasa is None or incluye is None:
        return Totales(subtotal, descuento, None, None)

    if incluye:
        total = base
        iva = redondear(base - base / (Decimal("1") + tasa))
    else:
        iva = redondear(base * tasa)
        total = base + iva
    return Totales(subtotal, descuento, iva, total)
