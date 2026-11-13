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


def normalizar_monto_descuento(valor) -> Decimal:
    """Convierte la entrada a Decimal y valida que sea un monto >= 0."""
    if valor is None or valor == "":
        return Decimal("0")
    if isinstance(valor, bool):
        raise DescuentoInvalido("Descuento inválido")
    try:
        monto = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        raise DescuentoInvalido("Descuento inválido") from None
    if not monto.is_finite() or monto < 0:
        raise DescuentoInvalido("Descuento inválido")
    return redondear(monto)


def calcular_totales(
    subtotales_de_linea: Iterable[Decimal],
    descuento_pct=0,
    *,
    descuento_monto=None,
    tasa_iva=None,
    precios_incluyen_iva=None,
) -> Totales:
    """Calcula los totales del carrito.

    El descuento (por porcentaje o por monto fijo) se aplica sobre el total
    bruto de las líneas (subtotal) y **nunca puede superarlo** — así el total
    final jamás queda negativo. Neto e IVA se recalculan sobre ese total con
    descuento usando ``Decimal`` y redondeo a pesos enteros.
    """
    tasa = reglas.TASA_IVA if tasa_iva is None else Decimal(tasa_iva)
    incluye = (
        reglas.PRECIOS_INCLUYEN_IVA
        if precios_incluyen_iva is None
        else precios_incluyen_iva
    )
    pct = normalizar_porcentaje(descuento_pct)
    monto = (
        normalizar_monto_descuento(descuento_monto)
        if descuento_monto is not None
        else None
    )
    if pct > 0 and monto not in (None, Decimal("0")):
        raise DescuentoInvalido("Usa solo un tipo de descuento: % o monto fijo")

    subtotal = sum((Decimal(s) for s in subtotales_de_linea), Decimal("0"))

    if monto is not None:
        descuento = monto
    else:
        descuento = redondear(subtotal * pct / CIEN)
    # Protección doble: el descuento no supera el subtotal (total >= 0).
    if descuento > subtotal:
        raise DescuentoInvalido("El descuento no puede superar el total de la venta")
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
