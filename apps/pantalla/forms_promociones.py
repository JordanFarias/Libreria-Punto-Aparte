"""Formulario para administrar promociones de la pantalla de cliente."""
from pathlib import Path

from django import forms
from django.core.exceptions import ValidationError


EXTENSIONES_IMAGEN = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
EXTENSIONES_VIDEO = {".mp4", ".webm"}
TAMANO_MAXIMO_IMAGEN = 10 * 1024 * 1024
TAMANO_MAXIMO_VIDEO = 50 * 1024 * 1024


class PromocionForm(forms.Form):
    titulo = forms.CharField(label="Título", max_length=120)
    archivo = forms.FileField(label="Imagen o video", required=False)
    duracion_segundos = forms.IntegerField(
        label="Duración en pantalla (segundos)", min_value=1, max_value=120,
        initial=10,
    )
    orden = forms.IntegerField(label="Orden", min_value=0, initial=0)
    activo = forms.BooleanField(label="Activa", required=False, initial=True)

    def __init__(self, *args, archivo_requerido=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["archivo"].required = archivo_requerido

    def clean_titulo(self):
        titulo = self.cleaned_data["titulo"].strip()
        if not titulo:
            raise ValidationError("El título es obligatorio.")
        return titulo

    def clean_archivo(self):
        archivo = self.cleaned_data.get("archivo")
        if not archivo:
            return archivo
        extension = Path(archivo.name).suffix.lower()
        if extension not in EXTENSIONES_IMAGEN | EXTENSIONES_VIDEO:
            raise ValidationError("Usa una imagen JPG, PNG, WEBP o GIF, o un video MP4/WEBM.")
        maximo = TAMANO_MAXIMO_VIDEO if extension in EXTENSIONES_VIDEO else TAMANO_MAXIMO_IMAGEN
        if archivo.size > maximo:
            limite_mb = maximo // (1024 * 1024)
            raise ValidationError(f"El archivo supera el límite de {limite_mb} MB.")
        return archivo
