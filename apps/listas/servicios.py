from collections import Counter
from django.db import transaction
from .models import ListaEscolar, ItemLista
from .busqueda import buscar
from .texto import analizar_linea
from .lectores import LectorError

@transaction.atomic
def crear(usuario, lineas, alumno='', curso=''):
    lista = ListaEscolar.objects.create(vendedor=usuario, alumno=alumno, curso=curso)
    for linea in lineas[:100]:
        resultado = analizar_linea(str(linea))
        if not resultado:
            continue
        cantidad, texto = resultado
        if not 1 <= cantidad <= 999:
            raise LectorError('La cantidad debe estar entre 1 y 999.')
        candidatos = buscar(texto)
        ItemLista.objects.create(lista=lista, texto=texto[:300], cantidad=cantidad, producto=candidatos[0] if candidatos else None)
    if not lista.items.exists():
        raise LectorError('No se encontraron ítems en la lista.')
    return lista

def items_pos(lista):
    cantidades = Counter()
    for item in lista.items.select_related('producto'):
        if item.producto and item.producto.activo:
            cantidades[item.producto_id] += item.cantidad
    productos = {i.producto_id: i.producto for i in lista.items.select_related('producto') if i.producto}
    return [{'producto_id': pk, 'cantidad': n} for pk, n in cantidades.items() if productos[pk].stock_actual >= n]

@transaction.atomic
def cobrar_lista(usuario, lista_id, items, pagos, **kwargs):
    from apps.ventas.services import crear_venta
    from apps.ventas.excepciones import CarritoInvalido
    lista = ListaEscolar.objects.select_for_update().get(pk=lista_id)
    if not usuario.es_admin and lista.vendedor_id != usuario.pk:
        raise CarritoInvalido('La lista pertenece a otro vendedor.')
    if lista.venta_id:
        raise CarritoInvalido('Esta lista ya fue cobrada.')
    # La venta registra los productos efectivos del carrito, incluidos cambios en caja.
    venta = crear_venta(usuario, items, pagos, **kwargs)
    lista.venta = venta
    lista.estado = 'COBRADA'
    lista.save(update_fields=['venta', 'estado'])
    return venta
