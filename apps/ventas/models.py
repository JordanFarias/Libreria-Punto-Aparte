from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q, Sum


class Venta(models.Model):
    class Estado(models.TextChoices):
        COMPLETADA = "completada", "Completada"
        ANULADA = "anulada", "Anulada"

    class TipoDocumento(models.TextChoices):
        BOLETA = "boleta", "Boleta Electrónica"
        FACTURA = "factura", "Factura Electrónica"

    creada = models.DateTimeField("fecha de creación", auto_now_add=True)
    vendedor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ventas"
    )
    # TODO(cliente): agregar FK opcional a clientes.Cliente cuando ese modelo
    # exista (hoy apps/clientes/models.py está vacío). Será una migración aditiva.

    # Pesos chilenos: sin decimales (igual que Producto.precio_venta).
    subtotal = models.DecimalField(max_digits=12, decimal_places=0)
    descuento = models.DecimalField(max_digits=12, decimal_places=0, default=0)
    iva = models.DecimalField(max_digits=12, decimal_places=0)
    total = models.DecimalField(max_digits=12, decimal_places=0)
    # Nota breve opcional de la venta (ej: "facturar a bodega norte").
    nota = models.CharField(max_length=280, blank=True)

    estado = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.COMPLETADA
    )
    tipo_documento = models.CharField(
        max_length=10, choices=TipoDocumento.choices, default=TipoDocumento.BOLETA
    )
    rut_receptor = models.CharField(max_length=12, blank=True)
    razon_social = models.CharField(max_length=200, blank=True)
    giro = models.CharField(max_length=150, blank=True)
    direccion_receptor = models.CharField(max_length=250, blank=True)
    motivo_anulacion = models.TextField(blank=True)
    fecha_anulacion = models.DateTimeField(null=True, blank=True)
    anulada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="ventas_anuladas",
    )

    class Meta:
        ordering = ["-creada", "-id"]
        indexes = [
            models.Index(fields=["creada"]),
            models.Index(fields=["estado", "creada"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(subtotal__gte=0)
                & Q(descuento__gte=0)
                & Q(iva__gte=0)
                & Q(total__gte=0),
                name="venta_importes_gte_0",
            ),
            models.CheckConstraint(
                condition=Q(descuento__lte=F("subtotal")),
                name="venta_descuento_lte_subtotal",
            ),
            # Una venta anulada siempre conserva quién, cuándo y por qué.
            models.CheckConstraint(
                condition=Q(estado="completada")
                | (
                    Q(estado="anulada")
                    & ~Q(motivo_anulacion="")
                    & Q(fecha_anulacion__isnull=False)
                    & Q(anulada_por__isnull=False)
                ),
                name="venta_anulada_con_datos",
            ),
            models.CheckConstraint(
                condition=Q(tipo_documento="boleta")
                | (
                    Q(tipo_documento="factura")
                    & ~Q(rut_receptor="")
                    & ~Q(razon_social="")
                    & ~Q(giro="")
                    & ~Q(direccion_receptor="")
                ),
                name="venta_factura_con_datos",
            ),
        ]

    def __str__(self):
        return f"Venta #{self.pk}"

    @property
    def esta_anulada(self):
        return self.estado == self.Estado.ANULADA

    @property
    def vuelto(self):
        """Dinero devuelto al cliente: efectivo entregado menos el aplicado."""
        agregado = self.pagos.filter(monto_entregado__isnull=False).aggregate(
            entregado=Sum("monto_entregado"), aplicado=Sum("monto")
        )
        return (agregado["entregado"] or 0) - (agregado["aplicado"] or 0)


class DetalleVenta(models.Model):
    venta = models.ForeignKey(Venta, on_delete=models.PROTECT, related_name="detalles")
    producto = models.ForeignKey(
        "inventario.Producto", on_delete=models.PROTECT, related_name="detalles_venta"
    )
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    # Precio congelado al momento de la venta: cambiar Producto.precio_venta
    # después no altera las ventas anteriores.
    precio_unitario = models.DecimalField(max_digits=12, decimal_places=0)
    subtotal = models.DecimalField(max_digits=12, decimal_places=0)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(cantidad__gt=0), name="detalle_cantidad_gt_0"
            ),
            models.CheckConstraint(
                condition=Q(precio_unitario__gte=0), name="detalle_precio_gte_0"
            ),
            models.CheckConstraint(
                condition=Q(subtotal=F("precio_unitario") * F("cantidad")),
                name="detalle_subtotal_coherente",
            ),
            models.UniqueConstraint(
                fields=["venta", "producto"], name="detalle_producto_unico_por_venta"
            ),
        ]

    def __str__(self):
        return f"{self.cantidad} × {self.producto_id} (venta {self.venta_id})"


class Pago(models.Model):
    class Medio(models.TextChoices):
        EFECTIVO = "efectivo", "Efectivo"
        TARJETA = "tarjeta", "Tarjeta"
        TRANSFERENCIA = "transferencia", "Transferencia"

    class TipoTarjeta(models.TextChoices):
        DEBITO = "debito", "Débito"
        CREDITO = "credito", "Crédito"
        PREPAGO = "prepago", "Prepago"

    venta = models.ForeignKey(Venta, on_delete=models.PROTECT, related_name="pagos")
    medio = models.CharField(max_length=15, choices=Medio.choices)
    # Importe realmente aplicado a la venta (la suma de pagos = total).
    monto = models.DecimalField(max_digits=12, decimal_places=0)
    # Solo en efectivo: dinero entregado por el cliente. El vuelto es
    # monto_entregado - monto. Nunca se usa para el total de la venta.
    monto_entregado = models.DecimalField(
        max_digits=12, decimal_places=0, null=True, blank=True
    )
    tipo_tarjeta = models.CharField(
        max_length=10, choices=TipoTarjeta.choices, blank=True
    )
    codigo_autorizacion = models.CharField(max_length=30, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=Q(monto__gt=0), name="pago_monto_gt_0"),
            models.CheckConstraint(
                condition=Q(monto_entregado__isnull=True)
                | (Q(medio="efectivo") & Q(monto_entregado__gte=F("monto"))),
                name="pago_entregado_solo_efectivo",
            ),
            models.CheckConstraint(
                condition=Q(tipo_tarjeta="") | Q(medio="tarjeta"),
                name="pago_tipo_tarjeta_solo_tarjeta",
            ),
        ]

    def __str__(self):
        return f"{self.get_medio_display()} ${self.monto} (venta {self.venta_id})"
