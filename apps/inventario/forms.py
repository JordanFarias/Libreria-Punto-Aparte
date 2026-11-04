"""Formularios de la app inventario."""
import re

from django import forms
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.db.models import Q

from .models import Categoria, Marca, Producto, Proveedor
from .services import MOTIVOS_AJUSTE, TIPOS_AJUSTE, calcular_stock_nuevo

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


class AjusteStockForm(forms.Form):
    """Ajuste manual de stock: siempre con tipo, cantidad y motivo."""

    tipo = forms.ChoiceField(label="Tipo de ajuste *", choices=TIPOS_AJUSTE)
    cantidad = forms.IntegerField(
        label="Cantidad *",
        min_value=0,
        max_value=1_000_000,
        widget=forms.NumberInput(attrs={"min": 0, "step": 1}),
        help_text="En «Fijar stock» es el nuevo stock total.",
    )
    motivo = forms.ChoiceField(
        label="Motivo *", choices=[("", "Selecciona un motivo")] + MOTIVOS_AJUSTE
    )
    comentario = forms.CharField(
        label="Comentario",
        required=False,
        max_length=200,
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    def __init__(self, *args, producto, **kwargs):
        super().__init__(*args, **kwargs)
        self.producto = producto

    def clean(self):
        datos = super().clean()
        tipo = datos.get("tipo")
        cantidad = datos.get("cantidad")
        comentario = (datos.get("comentario") or "").strip()
        datos["comentario"] = comentario

        if datos.get("motivo") == "otro" and not comentario:
            self.add_error("comentario", "Explica el motivo cuando eliges «Otro».")

        if tipo and cantidad is not None:
            if tipo != "fijar" and cantidad == 0:
                self.add_error("cantidad", "La cantidad debe ser mayor que 0.")
            else:
                try:
                    calcular_stock_nuevo(self.producto.stock_actual, tipo, cantidad)
                except ValidationError as exc:
                    self.add_error("cantidad", exc)
        return datos


class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ("nombre", "descripcion", "categoria_padre", "activo")
        labels = {
            "nombre": "Nombre *",
            "descripcion": "Descripción",
            "categoria_padre": "Categoría superior",
            "activo": "Categoría activa",
        }
        widgets = {
            "nombre": forms.TextInput(attrs={"maxlength": 100}),
            "descripcion": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        queryset = Categoria.objects.filter(activo=True)
        if self.instance.pk:
            descendientes = set()
            nivel = {self.instance.pk}
            while nivel:
                hijos = set(
                    Categoria.objects.filter(categoria_padre_id__in=nivel)
                    .values_list("pk", flat=True)
                )
                hijos -= descendientes
                descendientes.update(hijos)
                nivel = hijos
            queryset = Categoria.objects.filter(
                Q(activo=True) | Q(pk=self.instance.categoria_padre_id)
            ).exclude(pk=self.instance.pk).exclude(pk__in=descendientes)
        self.fields["categoria_padre"].queryset = queryset.order_by("nombre")
        self.fields["categoria_padre"].empty_label = "Sin categoría superior"

    def clean_nombre(self):
        return re.sub(r"\s+", " ", self.cleaned_data["nombre"]).strip()

    def clean(self):
        datos = super().clean()
        nombre = datos.get("nombre")
        padre = datos.get("categoria_padre")
        if not nombre:
            return datos
        duplicados = Categoria.objects.filter(nombre__iexact=nombre)
        duplicados = (
            duplicados.filter(categoria_padre=padre)
            if padre
            else duplicados.filter(categoria_padre__isnull=True)
        )
        if self.instance.pk:
            duplicados = duplicados.exclude(pk=self.instance.pk)
        if duplicados.exists():
            self.add_error("nombre", "Ya existe una categoría con ese nombre en ese nivel.")
        return datos


class MarcaForm(forms.ModelForm):
    class Meta:
        model = Marca
        fields = ("nombre", "activo")
        labels = {"nombre": "Nombre *", "activo": "Marca activa"}

    def clean_nombre(self):
        nombre = re.sub(r"\s+", " ", self.cleaned_data["nombre"]).strip()
        duplicados = Marca.objects.filter(nombre__iexact=nombre)
        if self.instance.pk:
            duplicados = duplicados.exclude(pk=self.instance.pk)
        if duplicados.exists():
            raise ValidationError("Ya existe una marca con ese nombre.")
        return nombre


class ProveedorForm(forms.ModelForm):
    class Meta:
        model = Proveedor
        fields = ("nombre", "rut", "telefono", "email", "direccion", "activo")
        labels = {
            "nombre": "Nombre o razón social *",
            "rut": "RUT",
            "telefono": "Teléfono",
            "email": "Correo electrónico",
            "direccion": "Dirección",
            "activo": "Proveedor activo",
        }
        widgets = {"direccion": forms.TextInput(attrs={"maxlength": 200})}

    def clean_nombre(self):
        nombre = re.sub(r"\s+", " ", self.cleaned_data["nombre"]).strip()
        duplicados = Proveedor.objects.filter(nombre__iexact=nombre)
        if self.instance.pk:
            duplicados = duplicados.exclude(pk=self.instance.pk)
        if duplicados.exists():
            raise ValidationError("Ya existe un proveedor con ese nombre.")
        return nombre

    def clean_rut(self):
        return (self.cleaned_data.get("rut") or "").strip().upper()

    def clean_telefono(self):
        return (self.cleaned_data.get("telefono") or "").strip()
