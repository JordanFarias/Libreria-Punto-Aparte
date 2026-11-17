from .models import Boleta

def cotizar(lista):
    lineas = [{'texto': i.texto, 'producto': i.producto.nombre if i.producto else 'Sin coincidencia', 'cantidad': i.cantidad, 'precio': str(i.producto.precio_venta if i.producto else 0), 'subtotal': str(i.subtotal)} for i in lista.items.select_related('producto')]
    return Boleta.objects.create(lista=lista, lineas=lineas, total=sum(i.subtotal for i in lista.items.select_related('producto')))
