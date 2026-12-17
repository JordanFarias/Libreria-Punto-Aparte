"""URLs de la app auditoría."""
from django.urls import path

from . import views

app_name = "auditoria"

urlpatterns = [
    path("", views.auditoria_lista, name="inicio"),
    path("mermas/", views.historial_merma, name="mermas"),
    path("ventas/", views.historial_ventas, name="ventas"),
]
