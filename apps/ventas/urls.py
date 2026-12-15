"""URLs de la app ventas."""
from django.urls import path
from django.views.generic import RedirectView

from . import views

app_name = "ventas"

urlpatterns = [
    # El menú principal enlaza a /ventas/: lleva directo al POS.
    path("", RedirectView.as_view(pattern_name="ventas:pos"), name="inicio"),
    path("pos/", views.pos, name="pos"),
    path("api/productos/buscar/", views.api_buscar_producto, name="api_buscar_producto"),
    path("api/carrito/calcular/", views.api_calcular_carrito, name="api_calcular_carrito"),
    path("api/cobrar/", views.api_cobrar, name="api_cobrar"),
    path("api/tickets/<str:codigo>/", views.api_consultar_ticket, name="api_consultar_ticket"),
    path(
        "api/ventas/<int:pk>/reintentar-ticket/",
        views.api_reintentar_ticket,
        name="api_reintentar_ticket",
    ),
    path("api/historial-hoy/", views.api_historial_hoy, name="api_historial_hoy"),
    path("historial/", views.historial, name="historial"),
    path("<int:pk>/boleta/", views.api_boleta, name="api_boleta"),
    path("<int:pk>/boleta/imprimir/", views.imprimir_boleta, name="boleta_imprimir"),
    path("<int:pk>/", views.detalle, name="detalle"),
    path("<int:pk>/anular/", views.anular, name="anular"),
]
