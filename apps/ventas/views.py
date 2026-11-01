"""
Vistas de la app ventas (Punto de Venta).
Responsable: Darek (lógica y cobro) y Jordan (maqueta visual inicial).
"""
from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def pos_view(request):
    """
    Vista del Punto de Venta (POS).
    En el Bloque C se entrega la maqueta completa con todos los estados visuales.
    """
    estado = request.GET.get("estado", "vacio")
    return render(request, "ventas/pos.html", {"estado": estado})
