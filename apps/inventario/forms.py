"""Formularios del modulo de inventario."""
from django import forms
from django.core.exceptions import ValidationError
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from .cotizador import listar_articulos
from .models import Categoria, Marca, Producto, Proveedor


class ArticuloInput(forms.TextInput):
    """Texto libre con sugerencias (``<datalist>``) de los artículos del cotizador."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.opciones = []

    def render(self, name, value, attrs=None, renderer=None):
        lista_id = f"{(attrs or {}).get('id') or name}-opciones"
        attrs = {**(attrs or {}), "list": lista_id}
        html = super().render(name, value, attrs, renderer)
        opciones = "".join(
            format_html('<option value="{}"></option>', opcion) for opcion in self.opciones
        )
        return mark_safe(f'{html}<datalist id="{lista_id}">{opciones}</datalist>')


class ProductoForm(forms.ModelForm):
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
            "articulo",
            "imagen",
            "activo",
        ]
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 3}),
            "sku": forms.TextInput(attrs={"placeholder": "Ej: LIB-001"}),
            "codigo_barras": forms.TextInput(
                attrs={"placeholder": "Opcional, se puede dejar vacio"}
            ),
            "nombre": forms.TextInput(attrs={"placeholder": "Nombre del producto"}),
            "articulo": ArticuloInput(
                attrs={"placeholder": "Escribe para buscar (ej: Adhesivo en barra)"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["articulo"].widget.opciones = listar_articulos()
        self.fields["categoria"].queryset = Categoria.objects.order_by("nombre")
        self.fields["marca"].queryset = Marca.objects.order_by("nombre")
        self.fields["proveedor"].queryset = Proveedor.objects.order_by("nombre")

    def clean_sku(self):
        return self.cleaned_data["sku"].strip()

    def clean_articulo(self):
        return " ".join((self.cleaned_data.get("articulo") or "").split())

    def clean_codigo_barras(self):
        codigo = (self.cleaned_data.get("codigo_barras") or "").strip()
        return codigo or None

    def clean_stock_actual(self):
        stock = self.cleaned_data["stock_actual"]
        if stock < 0:
            raise ValidationError("El stock actual no puede ser negativo.")
        return stock

    def clean(self):
        cleaned_data = super().clean()
        codigo = cleaned_data.get("codigo_barras")
        if codigo:
            repetido = Producto.objects.filter(codigo_barras=codigo)
            if self.instance.pk:
                repetido = repetido.exclude(pk=self.instance.pk)
            if repetido.exists():
                self.add_error(
                    "codigo_barras", "Ya existe un producto con este codigo de barras."
                )
        return cleaned_data


class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ["nombre", "descripcion", "categoria_padre", "activo"]
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 3}),
            "nombre": forms.TextInput(attrs={"placeholder": "Nombre de la categoria"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        padres = Categoria.objects.order_by("nombre")
        if self.instance.pk:
            padres = padres.exclude(pk=self.instance.pk)
        self.fields["categoria_padre"].queryset = padres
        self.fields["categoria_padre"].required = False

    def clean_nombre(self):
        return self.cleaned_data["nombre"].strip()

    def clean(self):
        cleaned_data = super().clean()
        nombre = cleaned_data.get("nombre")
        padre = cleaned_data.get("categoria_padre")
        if nombre:
            repetidas = Categoria.objects.filter(
                nombre__iexact=nombre, categoria_padre=padre
            )
            if self.instance.pk:
                repetidas = repetidas.exclude(pk=self.instance.pk)
            if repetidas.exists():
                self.add_error(
                    "nombre",
                    "Ya existe una categoria con este nombre en el mismo nivel.",
                )
        return cleaned_data

    def clean_categoria_padre(self):
        padre = self.cleaned_data.get("categoria_padre")
        if padre is None or not self.instance.pk:
            return padre

        actual = padre
        while actual is not None:
            if actual.pk == self.instance.pk:
                raise ValidationError(
                    "La categoria padre no puede ser la misma categoria ni una subcategoria."
                )
            actual = actual.categoria_padre
        return padre


class MarcaForm(forms.ModelForm):
    class Meta:
        model = Marca
        fields = ["nombre", "activo"]
        widgets = {
            "nombre": forms.TextInput(attrs={"placeholder": "Nombre de la marca"}),
        }

    def clean_nombre(self):
        return self.cleaned_data["nombre"].strip()


class ProveedorForm(forms.ModelForm):
    class Meta:
        model = Proveedor
        fields = ["nombre", "rut", "telefono", "email", "direccion", "activo"]
        widgets = {
            "nombre": forms.TextInput(attrs={"placeholder": "Nombre del proveedor"}),
            "rut": forms.TextInput(attrs={"placeholder": "Ej: 76.123.456-7"}),
            "telefono": forms.TextInput(attrs={"placeholder": "Ej: +56 9 1234 5678"}),
            "direccion": forms.TextInput(attrs={"placeholder": "Direccion"}),
        }

    def clean_nombre(self):
        return self.cleaned_data["nombre"].strip()

    def clean_rut(self):
        return (self.cleaned_data.get("rut") or "").strip()
