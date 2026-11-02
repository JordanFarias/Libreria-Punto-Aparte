"""Reglas de negocio configurables del módulo de ventas.

PENDIENTE DE DEFINICIÓN POR EL EQUIPO: mientras estos valores sean ``None`` el
sistema NO calcula IVA ni total, en lugar de asumir una tasa. Para activarlos
basta definirlos aquí (un solo lugar), por ejemplo::

    TASA_IVA = Decimal("0.19")
    PRECIOS_INCLUYEN_IVA = True
"""
from decimal import ROUND_HALF_UP

# Tasa de IVA como fracción (Decimal). None = no definida.
TASA_IVA = None

# True si ``Producto.precio_venta`` ya incluye IVA; False si es precio neto.
# None = no definido.
# Provisional: según el equipo, el precio de Producto ya incluye IVA
# (pendiente de confirmación final).
PRECIOS_INCLUYEN_IVA = True

# Los precios están en pesos chilenos, sin decimales. Redondeo supuesto de los
# importes calculados (descuento e IVA); a confirmar por el equipo.
REDONDEO = ROUND_HALF_UP
