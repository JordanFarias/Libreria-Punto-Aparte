import json
import re
from collections import Counter
from django.db import transaction
from django.db.models import Q, Prefetch
from django.http import JsonResponse
from django.contrib import messages
from django.shortcuts import get_object_or_404, render, redirect
from django.views.decorators.http import require_GET, require_POST
from apps.usuarios.permisos import rol_requerido, ADMIN, VENDEDOR
from apps.inventario.models import Producto
from apps.ventas.excepciones import CarritoInvalido, StockInsuficiente
from .models import TicketRapido, ItemTicketRapido
from .rapidas import combinar
from .views import visibles


def consulta():
    return TicketRapido.objects.prefetch_related(Prefetch('items', queryset=ItemTicketRapido.objects.select_related('producto')))

@rol_requerido(ADMIN, VENDEDOR)
@require_GET
def buscar(request):
    q = request.GET.get('q', '').strip()[:160]
    tickets = consulta().filter(activo=True)
    filtro = Q(nombre__icontains=q)
    codigo = re.fullmatch(r'(?:TK-)?(\d{1,18})', q, re.IGNORECASE)
    if codigo:
        filtro |= Q(pk=int(codigo[1]))
    datos = []
    for ticket in tickets.filter(filtro)[:40]:
        items = list(ticket.items.all())
        datos.append({'id': ticket.pk, 'codigo': ticket.codigo, 'nombre': ticket.nombre, 'productos': len(items), 'unidades': sum(i.cantidad for i in items), 'total': str(sum(i.cantidad * i.producto.precio_venta for i in items))})
    return JsonResponse({'resultados': datos})

@rol_requerido(ADMIN, VENDEDOR)
@require_POST
def cargar(request):
    try:
        datos = json.loads(request.body)
        if not isinstance(datos, dict):
            raise ValueError()
        ticket_id, lista_id = datos.get('ticket_id'), datos.get('lista_id')
        ident = ticket_id if ticket_id is not None else lista_id
        if isinstance(ident, bool) or not isinstance(ident, int) or not 0 < ident < 2**63 or (ticket_id is not None and lista_id is not None):
            raise ValueError()
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'Solicitud de lista inválida.'}, status=400)
    if ticket_id is not None:
        ticket = get_object_or_404(consulta(), pk=ticket_id, activo=True)
        detalles = ticket.items.all()
    else:
        lista = get_object_or_404(visibles(request.user), pk=lista_id)
        detalles = lista.items.select_related('producto')
    try:
        return JsonResponse(combinar(datos.get('items', []), detalles))
    except (CarritoInvalido, StockInsuficiente) as exc:
        return JsonResponse({'error': str(exc)}, status=409)

@rol_requerido(ADMIN, VENDEDOR)
def administrar(request):
    tickets = consulta()
    if not request.user.es_admin:
        tickets = tickets.filter(creador=request.user)
    return render(request, 'listas/tickets.html', {'tickets': tickets})

@rol_requerido(ADMIN, VENDEDOR)
def editar(request, pk):
    qs = consulta()
    if not request.user.es_admin:
        qs = qs.filter(creador=request.user)
    ticket = get_object_or_404(qs, pk=pk)
    if request.method == 'POST':
        try:
            with transaction.atomic():
                ticket = TicketRapido.objects.select_for_update().get(pk=ticket.pk)
                nombre = request.POST.get('nombre', '').strip()
                if not nombre or len(nombre) > 160:
                    raise ValueError('Indica un nombre de hasta 160 caracteres.')
                cantidades = Counter()
                for item in ticket.items.all():
                    pid = request.POST.get('producto_'+str(item.pk), '')
                    if not pid:
                        continue
                    producto = get_object_or_404(Producto, pk=pid)
                    cantidad = int(request.POST.get('cantidad_'+str(item.pk), '0'))
                    if not 1 <= cantidad <= 9999:
                        raise ValueError('La cantidad debe estar entre 1 y 9999.')
                    cantidades[producto.pk] += cantidad
                if not cantidades or any(n > 9999 for n in cantidades.values()):
                    raise ValueError('El ticket debe contener productos, con un máximo de 9999 unidades por producto.')
                ticket.nombre = nombre
                ticket.activo = request.POST.get('activo') == 'on'
                ticket.save(update_fields=['nombre', 'activo'])
                ticket.items.all().delete()
                ItemTicketRapido.objects.bulk_create([ItemTicketRapido(ticket=ticket, producto_id=pid, cantidad=n) for pid,n in cantidades.items()])
            messages.success(request, 'Ticket actualizado.')
            return redirect('listas:tickets')
        except ValueError as exc:
            messages.error(request, str(exc))
    return render(request, 'listas/ticket_editar.html', {'ticket': ticket, 'items': ticket.items.select_related('producto')})
