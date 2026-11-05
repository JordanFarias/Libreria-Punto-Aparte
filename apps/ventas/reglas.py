
from decimal import Decimal, ROUND_HALF_UP
from .constants import IVA_TASA
# Tasa de IVA como fracción (Decimal). None = no definida.
TASA_IVA = Decimal("0.19")

# True si ``Producto.precio_venta`` ya incluye IVA; False si es precio neto.
# None = no definido.
# Provisional: según el equipo, el precio de Producto ya incluye IVA
# (pendiente de confirmación final).
PRECIOS_INCLUYEN_IVA = True

# Los precios están en pesos chilenos, sin decimales. Redondeo supuesto de los
# importes calculados (descuento e IVA); a confirmar por el equipo.
REDONDEO = ROUND_HALF_UP
