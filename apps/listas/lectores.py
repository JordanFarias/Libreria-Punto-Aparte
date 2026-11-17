"""Lectores de listas (archivos -> líneas de texto).

Se usa un 'adaptador' para poder cambiar de proveedor (IA de visión en la nube u
OCR local) sin tocar el resto del sistema. Si el lector falla o no hay internet,
el sistema ofrece el ingreso manual como respaldo.
"""
from django.conf import settings
from django.utils.module_loading import import_string


class LectorError(Exception):
    """El servicio de reconocimiento no pudo leer la imagen."""


class LectorLista:
    def extraer_lineas(self, imagen: bytes) -> list:
        """Lee bytes o una secuencia de pares (mime_type, bytes)."""
        raise NotImplementedError


class LectorNoConfigurado(LectorLista):
    """Lector por defecto del mini proyecto: obliga a usar el respaldo manual.
    En el sistema real aquí va el adaptador que llama a la API de visión elegida."""

    def extraer_lineas(self, imagen):
        raise LectorError("El lector no está configurado. Define GEMINI_API_KEY y reinicia el servidor.")


class LectorDemo(LectorLista):
    """SOLO PARA DESARROLLO/DEMO SIN CLAVE: devuelve una lista de ejemplo sin analizar la imagen.
    No es un análisis real: para analizar listas de verdad se usa listas.lector_gemini.LectorGemini."""
    LINEAS = ["3 Cuadernos college 7 mm 100 hojas", "10 Lápices grafito 2HB", "1 Goma de borrar", "1 Regla 30 cm",
              "2 Pegamento en barra 36 g", "1 Tijera escolar punta roma", "1 Sacapuntas con depósito", "1 Mochila con ruedas"]

    def extraer_lineas(self, imagen):
        return list(self.LINEAS)


def obtener_lector():
    return import_string(settings.LECTOR_LISTAS)()
