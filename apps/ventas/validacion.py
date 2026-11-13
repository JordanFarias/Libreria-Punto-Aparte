"""Validaciones tributarias para documentos electrónicos (SII Chile).

El RUT se valida con el algoritmo oficial módulo 11: se multiplica cada
dígito del cuerpo por la serie 2-3-4-5-6-7 (cíclica, de derecha a izquierda),
se suma todo y el dígito verificador es ``11 - (suma % 11)``, donde 11 → "0"
y 10 → "K".
"""
from .excepciones import DocumentoInvalido

MAX_RUT = 12
MAX_RAZON = 200
MAX_GIRO = 150
MAX_DIRECCION = 250


def digito_verificador(cuerpo):
    """Calcula el dígito verificador del cuerpo numérico de un RUT."""
    suma = 0
    factor = 2
    for caracter in reversed(cuerpo):
        suma += int(caracter) * factor
        factor = 2 if factor == 7 else factor + 1
    resto = 11 - (suma % 11)
    if resto == 11:
        return "0"
    if resto == 10:
        return "K"
    return str(resto)


def normalizar_rut(rut):
    """Normaliza y valida un RUT chileno con dígito verificador módulo 11.

    Acepta ``12345678-5``, ``12.345.678-5`` o ``123456785``. Devuelve el RUT
    en forma canónica ``"12345678-5"`` o ``None`` si es inválido.
    """
    limpio = (rut or "").strip().upper().replace(".", "").replace(" ", "")
    if "-" in limpio:
        cuerpo, _, dv = limpio.rpartition("-")
    else:
        if len(limpio) < 2:
            return None
        cuerpo, dv = limpio[:-1], limpio[-1]
    cuerpo = cuerpo.strip().lstrip("0")
    dv = dv.strip()
    if not cuerpo.isdigit() or not (7 <= len(cuerpo) <= 8):
        return None
    if len(dv) != 1 or not (dv.isdigit() or dv == "K"):
        return None
    if digito_verificador(cuerpo) != dv:
        return None
    return f"{cuerpo}-{dv}"


def normalizar_documento(datos):
    """Valida los datos del documento emitido y devuelve un dict limpio.

    ``datos`` es ``{"tipo_documento": ..., "rut_receptor": ...}`` o ``None``
    (→ boleta). Para factura exige RUT válido (módulo 11), razón social,
    giro y dirección.
    """
    datos = datos if isinstance(datos, dict) else {}
    tipo = datos.get("tipo_documento") or "boleta"
    if tipo not in ("boleta", "factura"):
        raise DocumentoInvalido("Tipo de documento inválido")

    if tipo == "boleta":
        return {
            "tipo_documento": "boleta",
            "rut_receptor": "",
            "razon_social": "",
            "giro": "",
            "direccion_receptor": "",
        }

    rut = normalizar_rut(datos.get("rut_receptor") or "")
    if not rut:
        raise DocumentoInvalido("El RUT del receptor es inválido")

    razon_social = (datos.get("razon_social") or "").strip()
    giro = (datos.get("giro") or "").strip()
    direccion = (datos.get("direccion_receptor") or "").strip()
    faltan = [n for n, v in (
        ("razón social", razon_social), ("giro", giro), ("dirección", direccion)
    ) if not v]
    if faltan:
        raise DocumentoInvalido(
            "Para facturar debes indicar " + ", ".join(faltan)
        )

    return {
        "tipo_documento": "factura",
        "rut_receptor": rut[:MAX_RUT],
        "razon_social": razon_social[:MAX_RAZON],
        "giro": giro[:MAX_GIRO],
        "direccion_receptor": direccion[:MAX_DIRECCION],
    }
