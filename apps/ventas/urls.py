"""URLs de la app ventas."""
from django.urls import path
from django.views.generic import RedirectView

from . import views

from . import views

app_name = "ventas"

urlpatterns = [
    # El menú principal enlaza a /ventas/: lleva directo al POS.
    path("", RedirectView.as_view(pattern_name="ventas:pos"), name="inicio"),
    path("pos/", views.pos, name="pos"),
    path("api/productos/buscar/", views.api_buscar_producto, name="api_buscar_producto"),
    path("api/carrito/calcular/", views.api_calcular_carrito, name="api_calcular_carrito"),
    path("api/cobrar/", views.api_cobrar, name="api_cobrar"),
    path("historial/", views.historial, name="historial"),
    path("<int:pk>/", views.detalle, name="detalle"),
    path("<int:pk>/anular/", views.anular, name="anular"),
]
