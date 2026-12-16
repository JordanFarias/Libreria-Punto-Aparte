"""Vistas HTTP de la pantalla dual."""
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


@require_GET
@never_cache
def cliente(request):
    """Pantalla publica que se orienta hacia el cliente."""
    return render(request, "pantalla/cliente.html")
