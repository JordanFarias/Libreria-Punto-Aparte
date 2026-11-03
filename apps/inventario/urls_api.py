"""URLs de la API de inventario para el POS."""
from django.urls import path

from . import api

app_name = "inventario_api"

urlpatterns = [
    path("buscar/", api.buscar_productos, name="buscar"),
    path("codigo/<str:codigo>/", api.obtener_por_codigo, name="codigo"),
]
