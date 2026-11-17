import io
import zipfile
from xml.etree import ElementTree
from openpyxl import load_workbook
from django.conf import settings
from .lector_gemini import LectorGemini
from .lectores import LectorError

def leer(archivo):
    if archivo.size > 10 * 1024 * 1024:
        raise LectorError('El archivo supera los 10 MB.')
    datos = archivo.read()
    nombre = archivo.name.lower()
    if nombre.endswith(('.xlsx', '.docx')):
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            if sum(x.file_size for x in z.infolist()) > 20 * 1024 * 1024:
                raise LectorError('El documento descomprimido supera el límite.')
            if nombre.endswith('.docx'):
                xml = z.read('word/document.xml')
                if b'<!DOCTYPE' in xml or b'<!ENTITY' in xml:
                    raise LectorError('Documento no permitido.')
                raiz = ElementTree.fromstring(xml)
                ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
                return [' '.join(t.text or '' for t in p.iter(ns+'t')) for p in raiz.iter(ns+'p')][:100]
        libro = load_workbook(io.BytesIO(datos), read_only=True, data_only=True)
        try:
            return [' '.join(str(v) for v in row if v is not None) for row in libro.active.iter_rows(max_row=100, max_col=20, values_only=True)]
        finally:
            libro.close()
    return LectorGemini(api_key=settings.GEMINI_API_KEY, modelo=settings.GEMINI_MODEL).extraer_lineas(datos)
