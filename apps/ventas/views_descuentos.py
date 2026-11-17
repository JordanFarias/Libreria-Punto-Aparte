from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.usuarios.permisos import ADMIN, rol_requerido

from .forms import DescuentoForm
from .models import Descuento


@rol_requerido(ADMIN)
@require_GET
def lista(request):
    descuentos = Descuento.objects.select_related("categoria", "marca")
    return render(request, "ventas/descuentos_lista.html", {"descuentos": descuentos})


@rol_requerido(ADMIN)
@require_http_methods(["GET", "POST"])
def formulario(request, pk=None):
    descuento = get_object_or_404(Descuento, pk=pk) if pk else None
    form = DescuentoForm(request.POST if request.method == "POST" else None, instance=descuento)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Descuento guardado correctamente.")
        return redirect("inventario:descuentos")
    return render(request, "ventas/descuento_formulario.html", {
        "form": form, "titulo": "Editar descuento" if descuento else "Crear descuento",
    })


@rol_requerido(ADMIN)
@require_POST
def toggle(request, pk):
    descuento = get_object_or_404(Descuento, pk=pk)
    descuento.activo = not descuento.activo
    descuento.save(update_fields=["activo"])
    messages.success(request, "Estado del descuento actualizado.")
    return redirect("inventario:descuentos")


@rol_requerido(ADMIN)
@require_POST
def eliminar(request, pk):
    get_object_or_404(Descuento, pk=pk).delete()
    messages.success(request, "Descuento eliminado. Las ventas anteriores conservan sus importes.")
    return redirect("inventario:descuentos")
