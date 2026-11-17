from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator

class ListaEscolar(models.Model):
    ESTADOS = [('PENDIENTE', 'Pendiente'), ('COTIZADA', 'Cotizada'), ('COBRADA', 'Cobrada en Caja')]
    alumno = models.CharField(max_length=120, blank=True)
    curso = models.CharField(max_length=100, blank=True)
    vendedor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    estado = models.CharField(max_length=12, choices=ESTADOS, default='PENDIENTE')
    creada = models.DateTimeField(auto_now_add=True)
    venta = models.OneToOneField('ventas.Venta', null=True, blank=True, on_delete=models.PROTECT)

class ItemLista(models.Model):
    lista = models.ForeignKey(ListaEscolar, related_name='items', on_delete=models.CASCADE)
    texto = models.CharField(max_length=300)
    producto = models.ForeignKey('inventario.Producto', null=True, blank=True, on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    @property
    def subtotal(self):
        return self.cantidad * self.producto.precio_venta if self.producto else 0

class Boleta(models.Model):
    """Cotización: instantánea comercial, sin emisión tributaria ni reserva de stock."""
    lista = models.ForeignKey(ListaEscolar, related_name='cotizaciones', on_delete=models.PROTECT)
    creada = models.DateTimeField(auto_now_add=True)
    lineas = models.JSONField(default=list)
    total = models.DecimalField(max_digits=14, decimal_places=0)


class TicketRapido(models.Model):
    nombre = models.CharField(max_length=160)
    activo = models.BooleanField(default=True)
    creador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    origen = models.ForeignKey(ListaEscolar, null=True, blank=True, on_delete=models.SET_NULL)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['nombre', 'pk']

    @property
    def codigo(self):
        return f'TK-{self.pk:03d}'

    def __str__(self):
        return f'{self.codigo} · {self.nombre}'

class ItemTicketRapido(models.Model):
    ticket = models.ForeignKey(TicketRapido, related_name='items', on_delete=models.CASCADE)
    producto = models.ForeignKey('inventario.Producto', on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['ticket', 'producto'], name='ticket_producto_unico'),
            models.CheckConstraint(condition=models.Q(cantidad__gte=1, cantidad__lte=9999), name='ticket_cantidad_valida'),
        ]
