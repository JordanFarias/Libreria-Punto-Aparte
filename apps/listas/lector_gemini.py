"""Lector real de listas usando la API de Gemini (Google).

Configuración (variables de entorno, nunca en el código):
  GEMINI_API_KEY  clave de la API (se crea en Google AI Studio)
  GEMINI_MODEL    nombre del modelo con visión (opcional; por defecto gemini-3.8-flash)
  LECTOR_LISTAS   listas.lector_gemini.LectorGemini   (para activarlo)

Usa solo la librería estándar (urllib): no requiere instalar nada más.
Nivel gratuito: solo para desarrollo con listas de ejemplo (Google puede usar esos datos para
mejorar sus productos). Con listas reales de clientes se debe usar el nivel de pago.
"""
import base64
import http.client
import json
import os
import time
import urllib.error
import urllib.request

from .archivos import detectar_mime
from .lectores import LectorError, LectorLista

URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
MAX_LINEAS = 100
MAX_INTENTOS = 3
PROMPT = (
    "Los archivos adjuntos muestran una lista de útiles escolares; pueden ser varias fotos "
    "o un PDF y, juntos, representan la lista completa en el orden entregado. Devuelve SOLO "
    "un arreglo JSON de textos, uno por cada ítem, con la cantidad al inicio si aparece "
    '(ejemplo: "3 cuadernos universitarios 100 hojas"). '
    "Combina los ítems de todos los archivos y no repitas ítems que aparezcan en más de una foto. "
    "No incluyas nombres de personas, colegios, fechas ni títulos: solo los ítems."
)


class LectorGemini(LectorLista):
    def __init__(self, api_key=None, modelo=None, timeout=20):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self.modelo = modelo or os.environ.get("GEMINI_MODEL") or "gemini-3.8-flash"
        self.timeout = timeout

    def extraer_lineas(self, imagen):
        if not self.api_key:
            raise LectorError("Falta configurar GEMINI_API_KEY")
        archivos = imagen if isinstance(imagen, (list, tuple)) else [imagen]
        partes = [{"text": PROMPT}]
        for archivo in archivos:
            if isinstance(archivo, tuple) and len(archivo) == 2:
                mime_type, datos = archivo
                if detectar_mime(datos) != mime_type:
                    raise LectorError("El archivo no coincide con su tipo declarado")
            else:
                datos = archivo
                mime_type = detectar_mime(datos)
                if mime_type is None:
                    raise LectorError("El archivo no es una foto válida ni un PDF")
            partes.append({
                "inline_data": {
                    "mime_type": mime_type,
                    "data": base64.b64encode(datos).decode("ascii"),
                },
            })
        cuerpo = {
            "contents": [{"parts": partes}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }
        solicitud = urllib.request.Request(
            URL.format(modelo=self.modelo),
            data=json.dumps(cuerpo).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},  # clave en cabecera, no en la URL
            method="POST",
        )
        for intento in range(MAX_INTENTOS):
            try:
                with urllib.request.urlopen(solicitud, timeout=self.timeout) as respuesta:
                    datos = json.loads(respuesta.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                if e.code in (429, 503) and intento < MAX_INTENTOS - 1:
                    e.close()
                    time.sleep(2 ** intento)
                    continue
                try:
                    error = json.loads(e.read().decode("utf-8", errors="replace")).get("error", {})
                    detalle = error.get("message") or e.reason
                except (AttributeError, TypeError, ValueError):
                    detalle = e.reason
                if e.code in (429, 503):
                    detalle += f" (tras {MAX_INTENTOS} intentos; vuelve a probar en unos segundos)"
                raise LectorError(f"Gemini respondió HTTP {e.code}: {detalle}") from e
            except (urllib.error.URLError, TimeoutError, http.client.HTTPException, OSError) as e:
                raise LectorError("No se pudo contactar al servicio de lectura") from e
            except (UnicodeDecodeError, ValueError) as e:
                raise LectorError("Gemini devolvió una respuesta ilegible") from e
        return self._parsear(datos)

    @staticmethod
    def _parsear(datos):
        try:
            lineas = json.loads(datos["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError, TypeError, ValueError) as e:
            raise LectorError("Respuesta inesperada del servicio de lectura") from e
        if not isinstance(lineas, list):
            raise LectorError("Respuesta inesperada del servicio de lectura")
        limpias = [str(l).strip() for l in lineas if str(l).strip()]
        return limpias[:MAX_LINEAS]
