from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q, Sum


class Descuento(models.Model):
    class Tipo(models.TextChoices):
        GENERAL = "GENERAL", "General"
        CATEGORIA = "CATEGORIA", "Categoría"
        MARCA = "MARCA", "Marca"

    nombre = models.CharField(max_length=150)
    porcentaje = models.DecimalField(
        max_digits=5, decimal_places=2,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )
    tipo_aplicacion = models.CharField(max_length=9, choices=Tipo.choices)
    categoria = models.ForeignKey(
        "inventario.Categoria", null=True, blank=True, on_delete=models.PROTECT,
        related_name="descuentos",
    )
    marca = models.ForeignKey(
        "inventario.Marca", null=True, blank=True, on_delete=models.PROTECT,
        related_name="descuentos",
    )
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nombre", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(porcentaje__gte=1, porcentaje__lte=100),
                name="descuento_porcentaje_valido",
            ),
            models.CheckConstraint(
                condition=(Q(tipo_aplicacion="GENERAL", categoria__isnull=True, marca__isnull=True)
                           | Q(tipo_aplicacion="CATEGORIA", categoria__isnull=False, marca__isnull=True)
                           | Q(tipo_aplicacion="MARCA", categoria__isnull=True, marca__isnull=False)),
                name="descuento_alcance_valido",
            ),
        ]

    def clean(self):
        super().clean()
        if self.tipo_aplicacion == self.Tipo.CATEGORIA and not self.categoria_id:
            raise ValidationError({"categoria": "Selecciona una categoría."})
        if self.tipo_aplicacion == self.Tipo.MARCA and not self.marca_id:
            raise ValidationError({"marca": "Selecciona una marca."})
        if self.tipo_aplicacion != self.Tipo.CATEGORIA:
            self.categoria = None
        if self.tipo_aplicacion != self.Tipo.MARCA:
            self.marca = None

    def __str__(self):
        return self.nombre

    @property
    def alcance(self):
        if self.tipo_aplicacion == self.Tipo.CATEGORIA:
            return f"Categoría: {self.categoria}"
        if self.tipo_aplicacion == self.Tipo.MARCA:
            return f"Marca: {self.marca}"
        return "General"


class Venta(models.Model):
    class Estado(models.TextChoices):
        COMPLETADA = "completada", "Completada"
        ANULADA = "anulada", "Anulada"

    class TipoDocumento(models.TextChoices):
        BOLETA = "boleta", "Boleta Electrónica"
        FACTURA = "factura", "Factura Electrónica"

    class NotificacionTicket(models.TextChoices):
        NO_APLICA = "no_aplica", "No aplica"
        PENDIENTE = "pendiente", "Pendiente"
        CONFIRMADA = "confirmada", "Confirmada"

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

    # Ticket del cotizador externo asociado a la venta (opcional).
    codigo_ticket = models.CharField(max_length=40, blank=True, db_index=True)
    # True solo cuando el cotizador confirmó la venta como PAGADA.
    aviso_cotizador = models.BooleanField(default=False)
    ticket_notificacion = models.CharField(
        max_length=12,
        choices=NotificacionTicket.choices,
        default=NotificacionTicket.NO_APLICA,
    )
    ticket_notificado_en = models.DateTimeField(null=True, blank=True)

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
            # Un ticket del cotizador solo puede venderse una vez en el POS.
            models.UniqueConstraint(
                fields=["codigo_ticket"],
                condition=~Q(codigo_ticket=""),
                name="venta_codigo_ticket_unico",
            ),
            # Si hay estado de notificación, debe existir el código del ticket.
            models.CheckConstraint(
                condition=Q(ticket_notificacion="no_aplica")
                | ~Q(codigo_ticket=""),
                name="venta_ticket_notificacion_con_codigo",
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
    descuento = models.DecimalField(max_digits=12, decimal_places=0, default=0)
    descuento_porcentaje = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    descuento_nombre = models.CharField(max_length=320, blank=True)

    @property
    def total(self):
        return self.subtotal - self.descuento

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
            models.CheckConstraint(
                condition=Q(descuento__gte=0, descuento__lte=F("subtotal"))
                & Q(descuento_porcentaje__gte=0, descuento_porcentaje__lte=100),
                name="detalle_descuento_valido",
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
