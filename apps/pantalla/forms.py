"""Formularios para la gestion de promociones de pantalla."""
from pathlib import Path

from django import forms
from django.core.exceptions import ValidationError

EXTENSIONES = {
    "imagen": {".jpg", ".jpeg", ".png", ".webp", ".gif"},
    "video": {".mp4", ".webm", ".ogg"},
}
TAMANOS = {
    "imagen": 10 * 1024 * 1024,
    "video": 50 * 1024 * 1024,
}


class PromocionForm(forms.Form):
    TIPOS = [
        ("imagen", "Imagen"),
        ("video", "Video"),
    ]

    titulo = forms.CharField(
        max_length=120,
        label="Título *",
        widget=forms.TextInput(attrs={"placeholder": "Ej: 20% de descuento en novelas juveniles"}),
    )
    subtitulo = forms.CharField(
        max_length=200,
        required=False,
        label="Subtítulo / Descuento",
        widget=forms.TextInput(attrs={"placeholder": "Ej: Válido con todo medio de pago"}),
    )
    vigencia = forms.CharField(
        max_length=100,
        required=False,
        label="Vigencia",
        widget=forms.TextInput(attrs={"placeholder": "Ej: Hasta el 30 de noviembre"}),
    )
    tipo_archivo = forms.ChoiceField(
        choices=TIPOS,
        label="Tipo de archivo",
        widget=forms.Select(),
        initial="imagen",
    )
    archivo = forms.FileField(
        required=False,
        label="Banner o Imagen (opcional)",
        widget=forms.ClearableFileInput(attrs={"accept": "image/*,video/*"}),
        help_text="Imagen opcional (máx 10 MB) para proyectar en el carrusel.",
    )
    duracion_segundos = forms.IntegerField(
        min_value=1,
        max_value=120,
        initial=10,
        label="Duración en segundos",
    )
    orden = forms.IntegerField(
        min_value=0,
        max_value=999,
        initial=1,
        label="Orden de rotación",
    )
    activo = forms.BooleanField(
        required=False,
        initial=True,
        label="Activa en pantalla",
    )

    def __init__(self, *args, requerido=False, **kwargs):
        self.requerido = requerido
        super().__init__(*args, **kwargs)

    def clean_titulo(self):
        return self.cleaned_data["titulo"].strip()

    def clean_subtitulo(self):
        return (self.cleaned_data.get("subtitulo") or "").strip()

    def clean_vigencia(self):
        return (self.cleaned_data.get("vigencia") or "").strip()

    def clean_archivo(self):
        archivo = self.cleaned_data.get("archivo")
        if archivo is None:
            if self.requerido:
                raise ValidationError("Selecciona un archivo para la promocion.")
            return None

        tipo = self.cleaned_data.get("tipo_archivo") or "imagen"
        extension = Path(archivo.name).suffix.lower()
        if extension not in EXTENSIONES.get(tipo, set()):
            permitidas = ", ".join(sorted(EXTENSIONES.get(tipo, set())))
            raise ValidationError(
                f"Extension no permitida para {tipo}. Usa: {permitidas}."
            )

        if archivo.size > TAMANOS.get(tipo, TAMANOS["imagen"]):
            limite = TAMANOS.get(tipo, TAMANOS["imagen"]) // (1024 * 1024)
            raise ValidationError(f"El archivo supera el limite de {limite} MB.")

        return archivo
