from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Categoria(models.Model):
    nombre = models.CharField(max_length=100)
    descripcion = models.TextField(blank=True)
    activo = models.BooleanField(default=True)
    # Subcategoría opcional: una categoría puede colgar de otra categoría.
    categoria_padre = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="subcategorias",
    )

    class Meta:
        ordering = ["nombre"]
        constraints = [
            # El mismo nombre puede repetirse en distintas categorías padre,
            # pero no dentro de la misma.
            models.UniqueConstraint(
                fields=["nombre", "categoria_padre"],
                name="categoria_nombre_padre_unico",
            ),
            # Evita duplicar nombres de categorías raíz (padre NULL).
            models.UniqueConstraint(
                fields=["nombre"],
                condition=models.Q(categoria_padre__isnull=True),
                name="categoria_raiz_nombre_unico",
            ),
        ]

    def __str__(self):
        if self.categoria_padre:
            return f"{self.categoria_padre} > {self.nombre}"
        return self.nombre


class Marca(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Proveedor(models.Model):
    nombre = models.CharField(max_length=150, unique=True)
    rut = models.CharField(max_length=12, blank=True)
    telefono = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    direccion = models.CharField(max_length=200, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name_plural = "proveedores"

    def __str__(self):
        return self.nombre


class Producto(models.Model):
    sku = models.CharField("SKU", max_length=50, unique=True)
    # null=True permite varios productos sin código de barras y mantiene la
    # unicidad entre los que sí lo tienen. Los formularios deben guardar
    # None (no "") cuando el campo venga vacío.
    codigo_barras = models.CharField(
        "código de barras", max_length=50, unique=True, null=True, blank=True
    )
    nombre = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True)
    # Pesos chilenos: sin decimales.
    precio_costo = models.DecimalField(
        max_digits=12, decimal_places=0, default=0, validators=[MinValueValidator(0)]
    )
    precio_venta = models.DecimalField(
        max_digits=12, decimal_places=0, default=0, validators=[MinValueValidator(0)]
    )
    stock_actual = models.IntegerField(default=0)
    stock_minimo = models.PositiveIntegerField(default=0)
    categoria = models.ForeignKey(
        Categoria, on_delete=models.PROTECT, related_name="productos"
    )
    marca = models.ForeignKey(
        Marca,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="productos",
    )
    proveedor = models.ForeignKey(
        Proveedor,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="productos",
    )
    imagen = models.ImageField(upload_to="productos/", blank=True)
    # Tipo de producto que usa el cotizador para reconocer las listas escolares
    # (p. ej. "Adhesivo en barra 21 g"). Opcional: si queda vacío, el cotizador
    # lo clasifica con IA al sincronizar el catálogo.
    articulo = models.CharField(
        "artículo (cotizador)",
        max_length=120,
        blank=True,
        default="",
        help_text="Opcional. Si lo dejas vacío, el cotizador lo clasifica solo.",
    )
    # Los productos se desactivan, no se borran (las ventas antiguas los referencian).
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]
        indexes = [models.Index(fields=["nombre"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(stock_actual__gte=0),
                name="producto_stock_gte_0",
            ),
            models.CheckConstraint(
                condition=models.Q(precio_costo__gte=0) & models.Q(precio_venta__gte=0),
                name="producto_precios_gte_0",
            ),
        ]

    def __str__(self):
        return f"{self.sku} - {self.nombre}"

    @property
    def stock_bajo(self):
        return self.stock_actual <= self.stock_minimo


class HistorialCambioPrecio(models.Model):
    """Bitácora de los ajustes de precios (individuales y masivos)."""

    class Tipo(models.TextChoices):
        INDIVIDUAL = "individual", "Edición individual"
        MARGEN = "margen", "Fijar margen"
        PERSONALIZADO = "personalizado", "Cambio personalizado"

    creado = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ajustes_precio",
    )
    tipo = models.CharField(max_length=15, choices=Tipo.choices)
    # "todos" o "categoria" (la categoría exacta queda en el FK).
    alcance = models.CharField(max_length=15, default="todos")
    categoria = models.ForeignKey(
        Categoria,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="ajustes_precio",
    )
    # Regla legible, ej: "Margen 25% sobre venta" o "Venta -10% en categoría X".
    regla = models.CharField(max_length=200)
    productos_afectados = models.PositiveIntegerField(default=0)
    # Muestra de los cambios aplicados: [{sku, nombre, anterior, nuevo}].
    detalle = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-creado", "-pk"]
        verbose_name = "historial de cambio de precio"
        verbose_name_plural = "historial de cambios de precio"

    def __str__(self):
        return (
            f"{self.get_tipo_display()} · {self.regla} · "
            f"{self.productos_afectados} productos"
        )
