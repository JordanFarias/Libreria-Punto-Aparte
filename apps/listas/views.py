import json
import zipfile
from xml.etree.ElementTree import ParseError
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from apps.usuarios.permisos import ADMIN, VENDEDOR, rol_requerido
from apps.inventario.models import Producto
from .models import ListaEscolar
from .servicios import crear, items_pos
from .entrada import leer
from .lectores import LectorError
from .busqueda import buscar
from .cotizacion import cotizar

def visibles(user):
    qs = ListaEscolar.objects.all()
    return qs if user.es_admin else qs.filter(vendedor=user)

@rol_requerido(ADMIN, VENDEDOR)
def procesar(request):
    if request.method == 'POST':
        try:
            texto = request.POST.get('texto', '')
            if len(texto) > 30000:
                raise LectorError('El texto supera los 30.000 caracteres.')
            archivo = request.FILES.get('archivo')
            lineas = leer(archivo) if archivo else texto.splitlines()
            lista = crear(request.user, lineas, request.POST.get('alumno', '')[:120], request.POST.get('curso', '')[:100])
            return redirect('listas:detalle', pk=lista.pk)
        except (LectorError, ValueError, zipfile.BadZipFile, KeyError, ParseError):
            messages.error(request, 'No se pudo leer la lista. Revisa el formato y la configuración de Gemini o pega el texto manualmente.')
    return render(request, 'listas/procesar.html')

@rol_requerido(ADMIN, VENDEDOR)
def historial(request):
    q = request.GET.get('q', '')[:120]
    listas = visibles(request.user).filter(Q(alumno__icontains=q) | Q(curso__icontains=q)).order_by('-creada')
    estado = request.GET.get('estado', '')
    if estado in dict(ListaEscolar.ESTADOS):
        listas = listas.filter(estado=estado)
    return render(request, 'listas/historial.html', {'pagina': Paginator(listas, 25).get_page(request.GET.get('page')), 'estados': ListaEscolar.ESTADOS, 'q': q, 'estado': estado})

@rol_requerido(ADMIN, VENDEDOR)
def detalle(request, pk):
    lista = get_object_or_404(visibles(request.user), pk=pk)
    if request.method == 'POST':
        try:
            with transaction.atomic():
                lista = ListaEscolar.objects.select_for_update().get(pk=lista.pk)
                if lista.venta_id and request.POST.get('accion') == 'rapido':
                    from .rapidas import guardar_ticket
                    ticket = guardar_ticket(lista, request.user, request.POST.get('nombre_ticket', ''))
                    return redirect('listas:ticket_editar', pk=ticket.pk)
                if lista.venta_id:
                    raise ValueError('Esta lista ya fue cobrada.')
                for item in lista.items.all():
                    cantidad = int(request.POST.get('cantidad_'+str(item.pk), item.cantidad))
                    if not 1 <= cantidad <= 999:
                        raise ValueError('La cantidad debe estar entre 1 y 999.')
                    pid = request.POST.get('producto_'+str(item.pk), '')
                    producto = get_object_or_404(Producto, pk=pid, activo=True) if pid else None
                    item.producto = producto
                    item.cantidad = cantidad
                    item.save()
                lista.estado = 'COTIZADA'
                lista.save(update_fields=['estado'])
                if request.POST.get('accion') == 'rapido':
                    from .rapidas import guardar_ticket
                    ticket = guardar_ticket(lista, request.user, request.POST.get('nombre_ticket', ''))
                    return redirect('listas:ticket_editar', pk=ticket.pk)
                if request.POST.get('accion') == 'imprimir':
                    boleta = cotizar(lista)
                    return redirect('listas:imprimir', pk=lista.pk, cotizacion=boleta.pk)
                if request.POST.get('accion') == 'pos':
                    items = items_pos(lista)
                    if not items:
                        raise ValueError('No hay productos con stock suficiente para enviar al POS.')
                    request.session['lista_ia_pos'] = {'lista_id': lista.pk, 'items': items}
                    messages.info(request, 'Se enviaron los productos con stock suficiente. Revisa las líneas excluidas en la lista.')
                    return redirect('/ventas/pos/?lista_ia=1')
            return redirect('listas:detalle', pk=lista.pk)
        except (ValueError, TypeError) as exc:
            messages.error(request, str(exc))
    items = list(lista.items.select_related('producto'))
    return render(request, 'listas/detalle.html', {'lista': lista, 'items': items, 'total': sum(i.subtotal for i in items)})

@rol_requerido(ADMIN, VENDEDOR)
def productos(request):
    return JsonResponse({'resultados': [{'id': p.pk, 'nombre': p.nombre, 'stock': p.stock_actual, 'precio': str(p.precio_venta)} for p in buscar(request.GET.get('q', '')[:200])]})

@rol_requerido(ADMIN, VENDEDOR)
def imprimir(request, pk, cotizacion):
    lista = get_object_or_404(visibles(request.user), pk=pk)
    boleta = get_object_or_404(lista.cotizaciones, pk=cotizacion)
    return render(request, 'listas/imprimir.html', {'lista': lista, 'boleta': boleta})

@rol_requerido(ADMIN, VENDEDOR)
@require_POST
def importar_pos(request):
    datos = request.session.get('lista_ia_pos')
    if not datos:
        return JsonResponse({'items': []})
    lista = get_object_or_404(visibles(request.user), pk=datos['lista_id'], venta__isnull=True)
    return JsonResponse({'lista_id': lista.pk, 'items': datos['items']})
