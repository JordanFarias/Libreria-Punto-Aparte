"""Lógica de ajustes de precios masivos e individuales.

Todos los cálculos usan ``Decimal`` y redondean a pesos chilenos enteros
(``Decimal("1")`` con ``ROUND_HALF_UP``).

El ajuste porcentual de precios sube o baja el ``precio_venta`` actual de
cada producto en el porcentaje indicado, sin fórmulas de margen ni costo.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from apps.auditoria.servicio import registrar_evento

from .models import Categoria, HistorialCambioPrecio, Producto

PESO = Decimal("1")
CERO = Decimal("0")
MUESTRA = 15  # ejemplos que se guardan/muestran por ajuste

CAMPOS = {"venta": "precio_venta", "costo": "precio_costo"}


def _cuantizar(valor):
    """Redondea a pesos enteros (medio peso hacia arriba)."""
    return valor.quantize(PESO, rounding=ROUND_HALF_UP)


def _decimal(valor):
    return Decimal(str(valor or 0))


def _productos_de_alcance(alcance, categoria_id):
    """QuerySet base según el alcance elegido."""
    qs = Producto.objects.filter(activo=True).select_related("categoria")
    if alcance == "categoria" and categoria_id:
        qs = qs.filter(categoria_id=categoria_id)
    return qs


def _fila(producto, anterior, nuevo):
    return {
        "sku": producto.sku,
        "nombre": producto.nombre,
        "categoria": producto.categoria.nombre if producto.categoria_id else "",
        "anterior": str(anterior),
        "nuevo": str(nuevo),
    }


def _texto_porcentaje(valor):
    """Presenta ``10.00`` como ``10`` sin notación científica."""
    return format(_decimal(valor).normalize(), "f")


def calcular_margen(productos, porcentaje, sentido, omitir):
    """Sube o baja el precio de venta actual en ``porcentaje``.

    ``sentido`` acepta ``subir``/``aumentar`` o ``bajar``/``disminuir``.
    Devuelve ``(cambios, omitidos)`` con los precios redondeados a pesos.
    """
    porcentaje = _decimal(porcentaje)
    if porcentaje <= CERO:
        raise ValueError("El porcentaje debe ser mayor a cero.")
    if sentido not in ("subir", "aumentar", "bajar", "disminuir"):
        raise ValueError("La acción debe ser subir o bajar precios.")
    subir = sentido in ("subir", "aumentar")
    if not subir and porcentaje > Decimal("100"):
        raise ValueError("Para bajar precios el porcentaje no puede superar 100%.")

    factor = porcentaje / Decimal("100")
    cambios = []
    omitidos = 0
    for producto in productos:
        anterior = producto.precio_venta
        variacion = anterior * factor
        nuevo = anterior + variacion if subir else anterior - variacion
        nuevo = _cuantizar(nuevo)

        if nuevo < CERO:
            omitidos += 1
            continue
        # Protección: la venta nueva no puede quedar bajo el costo.
        if omitir and producto.precio_costo > CERO and nuevo < producto.precio_costo:
            omitidos += 1
            continue
        if nuevo == anterior:
            continue
        cambios.append((producto, anterior, nuevo))
    return cambios, omitidos


def calcular_personalizado(productos, campo, sentido, tipo, valor, omitir):
    """Devuelve (cambios, omitidos) para el cambio masivo personalizado."""
    campo_db = CAMPOS.get(campo)
    if campo_db is None:
        raise ValueError("Campo objetivo inválido.")
    if sentido not in ("aumentar", "disminuir"):
        raise ValueError("Sentido inválido.")
    if tipo not in ("porcentaje", "monto"):
        raise ValueError("Tipo de ajuste inválido.")

    valor = _decimal(valor)
    if valor <= CERO:
        raise ValueError("El valor del ajuste debe ser mayor a cero.")

    cambios = []
    omitidos = 0
    for producto in productos:
        anterior = getattr(producto, campo_db)
        if tipo == "porcentaje":
            variacion = anterior * valor / Decimal("100")
        else:
            variacion = valor
        nuevo = anterior + variacion if sentido == "aumentar" else anterior - variacion
        nuevo = _cuantizar(nuevo)

        if nuevo < CERO:
            omitidos += 1
            continue
        # Protección: la venta nueva no puede quedar bajo el costo.
        if omitir and campo == "venta" and producto.precio_costo > CERO and nuevo < producto.precio_costo:
            omitidos += 1
            continue
        if nuevo == anterior:
            continue
        cambios.append((producto, anterior, nuevo))
    return cambios, omitidos


def _descripcion_cambios(cambios):
    """Convierte los cambios en filas serializables para el historial."""
    return [_fila(producto, anterior, nuevo) for producto, anterior, nuevo in cambios[:MUESTRA]]


def _registrar_historial(usuario, tipo, alcance, categoria, regla, cambios):
    HistorialCambioPrecio.objects.create(
        usuario=usuario,
        tipo=tipo,
        alcance=alcance,
        categoria=categoria,
        regla=regla,
        productos_afectados=len(cambios),
        detalle=_descripcion_cambios(cambios),
    )


def _aplicar_cambios(cambios, campo_db, usuario, tipo, alcance, categoria, regla):
    """Aplica los cambios dentro de una transacción y deja la bitácora."""
    if not cambios:
        return 0
    with transaction.atomic():
        for producto, _, nuevo in cambios:
            setattr(producto, campo_db, nuevo)
        Producto.objects.bulk_update(
            [producto for producto, _, _ in cambios], [campo_db]
        )
        _registrar_historial(usuario, tipo, alcance, categoria, regla, cambios)
    registrar_evento(
        tipo="ajuste_precios",
        usuario=usuario,
        detalle={
            "ajuste": tipo,
            "alcance": alcance,
            "categoria": categoria.nombre if categoria else "",
            "regla": regla,
            "productos_afectados": len(cambios),
        },
    )
    return len(cambios)


def aplicar_margen(usuario, alcance, categoria_id, porcentaje, sentido, omitir):
    """Aplica el ajuste porcentual y devuelve (aplicados, omitidos)."""
    productos = _productos_de_alcance(alcance, categoria_id)
    categoria = (
        Categoria.objects.get(pk=categoria_id)
        if alcance == "categoria" and categoria_id
        else None
    )
    cambios, omitidos = calcular_margen(productos, porcentaje, sentido, omitir)
    accion = "Subir" if sentido in ("subir", "aumentar") else "Bajar"
    regla = (
        f"{accion} precios {_texto_porcentaje(porcentaje)}% "
        "sobre el precio de venta actual"
    )
    aplicados = _aplicar_cambios(
        cambios, "precio_venta", usuario, HistorialCambioPrecio.Tipo.MARGEN,
        alcance, categoria, regla,
    )
    return aplicados, omitidos


def aplicar_personalizado(
    usuario, alcance, categoria_id, campo, sentido, tipo, valor, omitir
):
    """Aplica el cambio masivo personalizado y devuelve (aplicados, omitidos)."""
    productos = _productos_de_alcance(alcance, categoria_id)
    categoria = (
        Categoria.objects.get(pk=categoria_id)
        if alcance == "categoria" and categoria_id
        else None
    )
    cambios, omitidos = calcular_personalizado(
        productos, campo, sentido, tipo, valor, omitir
    )
    campo_nombre = "Precio de venta" if campo == "venta" else "Precio de costo"
    sentido_nombre = "Aumentar" if sentido == "aumentar" else "Disminuir"
    unidad = f"{valor}%" if tipo == "porcentaje" else f"${valor} CLP"
    regla = f"{sentido_nombre} {campo_nombre} en {unidad}"
    aplicados = _aplicar_cambios(
        cambios, CAMPOS[campo], usuario, HistorialCambioPrecio.Tipo.PERSONALIZADO,
        alcance, categoria, regla,
    )
    return aplicados, omitidos


def guardar_individual(usuario, cambios):
    """Guarda una edición individual en lote.

    ``cambios`` es una lista de ``(producto, costo_anterior, costo_nuevo,
    venta_anterior, venta_nuevo)`` con al menos un precio modificado.
    """
    if not cambios:
        return 0
    with transaction.atomic():
        Producto.objects.bulk_update(
            [fila[0] for fila in cambios], ["precio_costo", "precio_venta"]
        )
        detalle = [
            {
                "sku": fila[0].sku,
                "nombre": fila[0].nombre,
                "costo_anterior": str(fila[1]),
                "costo_nuevo": str(fila[2]),
                "venta_anterior": str(fila[3]),
                "venta_nuevo": str(fila[4]),
            }
            for fila in cambios[:MUESTRA]
        ]
        HistorialCambioPrecio.objects.create(
            usuario=usuario,
            tipo=HistorialCambioPrecio.Tipo.INDIVIDUAL,
            alcance="todos",
            regla=f"Edición individual en tabla ({len(cambios)} productos)",
            productos_afectados=len(cambios),
            detalle=detalle,
        )
    registrar_evento(
        tipo="ajuste_precios",
        usuario=usuario,
        detalle={
            "ajuste": "individual",
            "productos_afectados": len(cambios),
        },
    )
    return len(cambios)
