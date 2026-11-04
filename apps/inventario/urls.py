"""URLs de la app inventario."""
from django.urls import include, path

from . import views

app_name = "inventario"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("productos/nuevo/", views.producto_crear, name="producto_crear"),
    path("productos/<int:pk>/editar/", views.producto_editar, name="producto_editar"),
    path(
        "productos/<int:pk>/toggle-activo/",
        views.producto_toggle_activo,
        name="producto_toggle_activo",
    ),
    path(
        "productos/<int:pk>/ajustar-stock/",
        views.producto_ajustar_stock,
        name="producto_ajustar_stock",
    ),
    path("api/", include("apps.inventario.urls_api")),
]
