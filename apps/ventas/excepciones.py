"""Errores controlados del módulo de ventas.

Las vistas los traducen a respuestas HTTP; los servicios los lanzan sin
conocer HTTP. ``StockInsuficiente`` usa el mensaje exigido por el equipo.
"""


class ErrorDeVentas(Exception):
    """Base de los errores de negocio del módulo."""


class CarritoInvalido(ErrorDeVentas):
    """Carrito mal formado: cantidades inválidas, producto inexistente o inactivo."""


class StockInsuficiente(ErrorDeVentas):
    def __init__(self, producto_id=None):
        super().__init__("Stock insuficiente")
        self.producto_id = producto_id


class DescuentoInvalido(ErrorDeVentas):
    """El porcentaje de descuento no es un número entre 0 y 100."""


class ReglaPendiente(ErrorDeVentas):
    """Falta una decisión de negocio (por ejemplo la tasa de IVA)."""


class PagoInvalido(ErrorDeVentas):
    """Pagos insuficientes, excesivos o mal formados."""


class SinPermiso(ErrorDeVentas):
    """El usuario no tiene permiso para la operación."""


class VentaYaAnulada(ErrorDeVentas):
    """La venta ya estaba anulada."""


class MotivoObligatorio(ErrorDeVentas):
    """La anulación exige un motivo."""


class DocumentoInvalido(ErrorDeVentas):
    """Boleta/Factura mal formada: tipo desconocido o receptor inválido."""


class TicketInvalido(ErrorDeVentas):
    """El código del ticket del analizador viene mal formado."""


class TicketYaVendido(ErrorDeVentas):
    """El ticket del analizador ya está asociado a otra venta local."""
