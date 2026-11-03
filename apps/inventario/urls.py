"""URLs de la app inventario."""
from django.urls import include, path

from . import views

app_name = "inventario"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("api/", include("apps.inventario.urls_api")),
]
