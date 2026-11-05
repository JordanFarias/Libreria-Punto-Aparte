"""Formularios de la app inventario."""
import re

from django import forms
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.db.models import Q

from .models import Categoria, Marca, Producto, Proveedor

TAMANO_MAXIMO_IMAGEN = 3 * 1024 * 1024  # 3 MB


class ProductoForm(forms.ModelForm):
    """Alta y edición de productos.

    - En la edición NO se puede cambiar el stock desde aquí: el stock se corrige
      con el ajuste manual (con motivo y auditoría), para no perder trazabilidad.
    - El código de barras vacío se guarda como NULL, así varios productos pueden
      no tenerlo sin chocar con la restricción de unicidad.
    """

    class Meta:
        model = Producto
        fields = [
            "sku",
            "codigo_barras",
            "nombre",
            "descripcion",
            "precio_costo",
            "precio_venta",
            "stock_actual",
            "stock_minimo",
            "categoria",
            "marca",
            "proveedor",
            "imagen",
            "activo",
        ]
        labels = {
            "sku": "SKU *",
            "codigo_barras": "Código de barras",
            "nombre": "Nombre del producto *",
            "descripcion": "Descripción",
            "precio_costo": "Precio de costo ($)",
            "precio_venta": "Precio de venta ($, IVA incluido) *",
            "stock_actual": "Stock inicial",
            "stock_minimo": "Stock mínimo (alerta)",
            "categoria": "Categoría *",
            "marca": "Marca",
            "proveedor": "Proveedor",
            "imagen": "Imagen",
            "activo": "Producto activo (disponible para la venta)",
        }
        widgets = {
            "sku": forms.TextInput(attrs={"placeholder": "Ej: CUA-001"}),
            "codigo_barras": forms.TextInput(attrs={"placeholder": "Ej: 7801234567890"}),
            "nombre": forms.TextInput(attrs={"placeholder": "Ej: Cuaderno universitario 100 hojas"}),
            "descripcion": forms.Textarea(attrs={"rows": 3}),
            "precio_costo": forms.NumberInput(attrs={"min": 0, "step": 1}),
            "precio_venta": forms.NumberInput(attrs={"min": 0, "step": 1}),
            "stock_actual": forms.NumberInput(attrs={"min": 0, "step": 1}),
            "stock_minimo": forms.NumberInput(attrs={"min": 0, "step": 1}),
            "imagen": forms.ClearableFileInput(attrs={"accept": "image/*"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        editando = self.instance.pk is not None
        if editando:
            del self.fields["stock_actual"]

        # Solo se ofrecen categorías, marcas y proveedores activos, más el que
        # ya tenga asignado el producto (aunque se haya desactivado después).
        self.fields["categoria"].queryset = Categoria.objects.filter(
            Q(activo=True) | Q(pk=self.instance.categoria_id)
        ).order_by("nombre")
        self.fields["marca"].queryset = Marca.objects.filter(
            Q(activo=True) | Q(pk=self.instance.marca_id)
        ).order_by("nombre")
        self.fields["proveedor"].queryset = Proveedor.objects.filter(
            Q(activo=True) | Q(pk=self.instance.proveedor_id)
        ).order_by("nombre")
        self.fields["categoria"].empty_label = "Selecciona una categoría"
        self.fields["marca"].empty_label = "Sin marca"
        self.fields["proveedor"].empty_label = "Sin proveedor"

    def clean_sku(self):
        sku = self.cleaned_data["sku"].strip()
        if not sku:
            raise ValidationError("El SKU es obligatorio.")
        duplicado = (
            Producto.objects.filter(sku__iexact=sku).exclude(pk=self.instance.pk).first()
        )
        if duplicado:
            raise ValidationError(f"Ya existe un producto con este SKU ({duplicado.nombre}).")
        return sku

    def clean_codigo_barras(self):
        codigo = (self.cleaned_data.get("codigo_barras") or "").strip()
        if not codigo:
            return None
        duplicado = (
            Producto.objects.filter(codigo_barras=codigo).exclude(pk=self.instance.pk).first()
        )
        if duplicado:
            raise ValidationError(
                f"Este código de barras ya lo usa el producto {duplicado.sku} - {duplicado.nombre}."
            )
        return codigo

    def clean_nombre(self):
        nombre = re.sub(r"\s+", " ", self.cleaned_data["nombre"]).strip()
        if not nombre:
            raise ValidationError("El nombre es obligatorio.")
        return nombre

    def clean_stock_actual(self):
        stock = self.cleaned_data["stock_actual"]
        if stock is not None and stock < 0:
            raise ValidationError("El stock no puede ser negativo.")
        return stock

    def clean_imagen(self):
        imagen = self.cleaned_data.get("imagen")
        # Solo se revisa el tamaño de archivos recién subidos.
        if isinstance(imagen, UploadedFile) and imagen.size > TAMANO_MAXIMO_IMAGEN:
            raise ValidationError("La imagen no puede pesar más de 3 MB.")
        return imagen
