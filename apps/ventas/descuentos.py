"""Cotización única para POS, pantalla del cliente y registro de ventas."""
from dataclasses import replace
from decimal import ROUND_FLOOR, Decimal

from .excepciones import DescuentoInvalido
from .models import Descuento
from .pricing import calcular_totales, normalizar_porcentaje, redondear


def cotizar(lineas, descuento_pct=0, *, descuento_monto=None,
            descuento_general_id=None, sin_descuento_ids=None):
    omitidos = sin_descuento_ids if sin_descuento_ids is not None else []
    if not isinstance(omitidos, list) or any(
        isinstance(pid, bool) or not isinstance(pid, int) or pid < 1 for pid in omitidos
    ):
        raise DescuentoInvalido("Lista de descuentos omitidos inválida")
    omitidos = set(omitidos)
    reglas = list(Descuento.objects.filter(activo=True).order_by("-porcentaje", "pk"))
    pct = normalizar_porcentaje(descuento_pct)
    general = None
    if descuento_general_id not in (None, ""):
        if (isinstance(descuento_general_id, bool)
                or not isinstance(descuento_general_id, int) or descuento_general_id < 1):
            raise DescuentoInvalido("Descuento general inválido")
        general = next((d for d in reglas if d.pk == descuento_general_id
                        and d.tipo_aplicacion == Descuento.Tipo.GENERAL), None)
        if general is None:
            raise DescuentoInvalido("El descuento general ya no está activo o no existe")
        if pct or descuento_monto not in (None, "", 0, "0"):
            raise DescuentoInvalido("Selecciona solo un descuento general")
        pct = general.porcentaje

    descuentos = []
    porcentajes = []
    nombres = []
    bases = []
    for linea in lineas:
        regla = next((d for d in reglas if (
            d.tipo_aplicacion == Descuento.Tipo.CATEGORIA
            and d.categoria_id == linea.producto.categoria_id
        ) or (
            d.tipo_aplicacion == Descuento.Tipo.MARCA
            and d.marca_id == linea.producto.marca_id
        )), None)
        omitido = linea.producto.pk in omitidos
        monto = redondear(linea.subtotal * regla.porcentaje / 100) if regla and not omitido else Decimal(0)
        descuentos.append(monto)
        porcentajes.append(regla.porcentaje if regla and not omitido else Decimal(0))
        nombres.append(regla.nombre if monto else "")
        bases.append(linea.subtotal - monto if not omitido else Decimal(0))

    # El general se aplica al saldo después de los automáticos. Reparto por
    # restos mayores: cada peso queda asignado una sola vez, sin diferencias.
    globales = calcular_totales(bases, pct, descuento_monto=descuento_monto)
    suma_base = sum(bases, Decimal(0))
    cuotas = [globales.descuento * base / suma_base if suma_base else Decimal(0) for base in bases]
    reparto = [cuota.to_integral_value(rounding=ROUND_FLOOR) for cuota in cuotas]
    faltan = int(globales.descuento - sum(reparto))
    orden = sorted(range(len(lineas)), key=lambda i: (-(cuotas[i] - reparto[i]), lineas[i].producto.pk))
    for i in orden[:faltan]:
        reparto[i] += 1
    resultado = []
    for i, linea in enumerate(lineas):
        monto = descuentos[i] + reparto[i]
        nombre = nombres[i]
        if reparto[i]:
            nombre = " + ".join(filter(None, [nombre, general.nombre if general else "Descuento manual"]))
        if linea.producto.pk in omitidos:
            porcentaje = Decimal(0)
        elif descuento_monto not in (None, "", 0, "0"):
            porcentaje = (monto * 100 / linea.subtotal) if linea.subtotal else Decimal(0)
        else:
            porcentaje = porcentajes[i] + (100 - porcentajes[i]) * pct / 100
        porcentaje = porcentaje.quantize(Decimal("0.01"))
        resultado.append(replace(linea, descuento=monto, descuento_porcentaje=porcentaje,
                                 descuento_nombre=nombre, descuento_omitido=linea.producto.pk in omitidos))
    totales = calcular_totales(
        (linea.subtotal for linea in resultado),
        descuento_monto=sum((linea.descuento for linea in resultado), Decimal(0)),
    )
    return resultado, totales
