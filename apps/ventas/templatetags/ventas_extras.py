from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def clp(valor):
    """Formatea pesos chilenos: 12345 -> $12.345 (igual que el POS en pantalla)."""
    if valor is None or valor == "":
        return "—"
    try:
        entero = int(Decimal(str(valor)).to_integral_value())
    except (InvalidOperation, ValueError):
        return "—"
    signo = "-" if entero < 0 else ""
    return f"{signo}${abs(entero):,}".replace(",", ".")
