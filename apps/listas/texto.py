"""Procesamiento de texto de las listas (funciones puras, sin base de datos).

1) analizar_linea: separa cantidad y descripción de una línea de la lista.
2) normalizar: minúsculas, sin tildes, sin plurales simples.
3) emparejar: busca el artículo del catálogo más parecido y clasifica el resultado.
"""
import re
import unicodedata
from difflib import SequenceMatcher

UMBRAL_RECONOCIDO = 0.80
UMBRAL_DUDOSO = 0.55

_VINETAS = re.compile(r"^[\s\-\*\u2022\u25cf]+")
_NUMERACION = re.compile(r"^\d{1,2}[\.\)]\s+")
_CANTIDAD = re.compile(r"^(?:(\d{1,3})\s*[xX]?\s+|[xX]\s*(\d{1,3})\s+)?(.+)$")


def analizar_linea(texto):
    """Devuelve (cantidad, descripcion) o None si la línea está vacía.
    Si la línea no trae cantidad, se asume 1."""
    limpio = _VINETAS.sub("", (texto or "").strip())
    limpio = _NUMERACION.sub("", limpio).strip()
    if not limpio:
        return None
    m = _CANTIDAD.match(limpio)
    cantidad = m.group(1) or m.group(2)
    descripcion = m.group(3).strip()
    if not descripcion:
        return None
    return (int(cantidad) if cantidad else 1, descripcion)


_EXTRA_MAC = {'ç', 'î', 'ê', '¼'}


def reparar(texto):
    """Corrige caracteres rotos del catálogo (Mac Roman leído como Latin-1). Solo para mostrar y buscar: no toca los datos."""
    salida = []
    for ch in str(texto or ''):
        o = ord(ch)
        if 0x80 <= o <= 0x9F or ch in _EXTRA_MAC:
            salida.append(bytes([o]).decode('mac_roman'))
        elif ch == 'Ë':
            salida.append('Á')
        else:
            salida.append(ch)
    return ''.join(salida)


def _singular(palabra):
    if len(palabra) <= 3:
        return palabra
    if palabra.endswith("ces"):
        return palabra[:-3] + "z"
    if palabra.endswith(("les", "res", "nes", "des")) and len(palabra) > 4:
        return palabra[:-2]
    if palabra.endswith("s"):
        return palabra[:-1]
    return palabra


_ABREV = {'cuad': 'cuaderno', 'cuader': 'cuaderno', 'univ': 'universitario', 'pegam': 'pegamento',
          'gr': 'g', 'grs': 'g', 'cms': 'cm', 'hjs': 'hojas'}


def normalizar(texto):
    t = unicodedata.normalize("NFD", (texto or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"(\d)([a-z])", r"\1 \2", t)
    t = re.sub(r"([a-z])(\d)", r"\1 \2", t)
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    t = re.sub(r"(\d)\s+h\b", r"\1 hojas", t)          # "100 h" -> "100 hojas"
    return " ".join(_ABREV.get(p, p) for p in (_singular(x) for x in t.split()))


def similitud(descripcion, nombre_articulo):
    a, b = normalizar(descripcion), normalizar(nombre_articulo)
    if not a or not b:
        return 0.0
    ratio = SequenceMatcher(None, a, b).ratio()
    tokens_a, tokens_b = set(a.split()), set(b.split())
    cobertura = len(tokens_a & tokens_b) / len(tokens_b)
    puntaje = max(ratio, 0.85 * cobertura)
    # Medidas o cantidades distintas (ej. 15 cm vs 30 cm): nunca se reconoce sola
    nums_a = {t for t in tokens_a if t.isdigit()}
    nums_b = {t for t in tokens_b if t.isdigit()}
    if nums_a and nums_b and nums_a != nums_b:
        puntaje = min(puntaje, 0.70)
    return puntaje


def emparejar(descripcion, articulos, sinonimos):
    """articulos: lista de (id, nombre). sinonimos: dict {texto_normalizado: articulo_id}
    (solo los aprobados). Devuelve (articulo_id | None, estado, confianza)."""
    clave = normalizar(descripcion)
    if clave in sinonimos:
        return sinonimos[clave], "RECONOCIDO", 1.0
    mejor_id, mejor, mejor_n = None, 0.0, 0
    for art_id, nombre in articulos:
        s = similitud(descripcion, nombre)
        n = len(normalizar(nombre).split())
        if (s, n) > (mejor, mejor_n):
            mejor_id, mejor, mejor_n = art_id, s, n
    mejor = round(mejor, 2)
    if mejor >= UMBRAL_RECONOCIDO:
        return mejor_id, "RECONOCIDO", mejor
    if mejor >= UMBRAL_DUDOSO:
        return mejor_id, "DUDOSO", mejor
    return None, "NO_ENCONTRADO", mejor
