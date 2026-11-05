"""Formulario de clientes frecuentes."""
from django import forms

from .models import Cliente


class ClienteForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ("nombre", "telefono", "rut")
        labels = {"nombre": "Nombre", "telefono": "Teléfono", "rut": "RUT (opcional)"}
        widgets = {
            "nombre": forms.TextInput(attrs={"autocomplete": "name"}),
            "telefono": forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel"}),
            "rut": forms.TextInput(attrs={"autocomplete": "off", "placeholder": "12.345.678-9"}),
        }

    def clean_nombre(self):
        return " ".join(self.cleaned_data["nombre"].split())

    def clean_telefono(self):
        return self.cleaned_data["telefono"].strip()

    def clean_rut(self):
        rut = (self.cleaned_data.get("rut") or "").strip().upper()
        return rut or None
