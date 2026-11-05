
"""Búsqueda y CRUD de clientes frecuentes."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.usuarios.permisos import ADMIN, VENDEDOR, rol_requerido

from .forms import ClienteForm
from .models import Cliente


@rol_requerido(ADMIN, VENDEDOR)
def lista(request):
    query = request.GET.get("q", "").strip()
    clientes = Cliente.objects.all()
    if query:
        clientes = clientes.filter(
            Q(nombre__icontains=query) | Q(telefono__icontains=query) | Q(rut__icontains=query)
        )
    pagina = Paginator(clientes, 25).get_page(request.GET.get("page", 1))
    return render(request, "clientes/lista.html", {"clientes": pagina, "query": query})


@rol_requerido(ADMIN, VENDEDOR)
def crear(request):
    form = ClienteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        cliente = form.save()
        messages.success(request, f"Cliente «{cliente.nombre}» creado.")
        return redirect("clientes:lista")
    return render(request, "clientes/formulario.html", {"form": form, "cliente": None})


@rol_requerido(ADMIN, VENDEDOR)
def editar(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    form = ClienteForm(request.POST or None, instance=cliente)
    if request.method == "POST" and form.is_valid():
        cliente = form.save()
        messages.success(request, f"Cliente «{cliente.nombre}» actualizado.")
        return redirect("clientes:lista")
    return render(request, "clientes/formulario.html", {"form": form, "cliente": cliente})


@rol_requerido(ADMIN, VENDEDOR)
@require_POST
def eliminar(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    nombre = cliente.nombre
    cliente.delete()
    messages.success(request, f"Cliente «{nombre}» eliminado.")
    return redirect("clientes:lista")
