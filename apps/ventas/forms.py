from django import forms

from .models import Descuento


class DescuentoForm(forms.ModelForm):
    class Meta:
        model = Descuento
        fields = ["nombre", "porcentaje", "tipo_aplicacion", "categoria", "marca", "activo"]
        labels = {"tipo_aplicacion": "Aplicación", "categoria": "Categoría"}
        widgets = {"porcentaje": forms.NumberInput(attrs={"min": 1, "max": 100, "step": "0.01"})}

    def clean(self):
        datos = super().clean()
        if datos.get("tipo_aplicacion") != Descuento.Tipo.CATEGORIA:
            datos["categoria"] = None
        if datos.get("tipo_aplicacion") != Descuento.Tipo.MARCA:
            datos["marca"] = None
        return datos
