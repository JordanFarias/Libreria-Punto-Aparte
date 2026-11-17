from difflib import SequenceMatcher
from django.db.models import Q
from apps.inventario.models import Producto
from .texto import normalizar

def buscar(texto):
    tokens = normalizar(texto).split()
    filtro = Q(sku__iexact=texto) | Q(codigo_barras=texto)
    for token in tokens:
        if len(token) > 2:
            filtro |= Q(nombre__icontains=token) | Q(categoria__nombre__icontains=token)
    candidatos = list(Producto.objects.filter(filtro, activo=True).select_related('categoria')[:150])
    candidatos.sort(key=lambda p: SequenceMatcher(None, normalizar(texto), normalizar(p.nombre)).ratio(), reverse=True)
    return candidatos[:15]
