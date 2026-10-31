from django.urls import path

from . import views

app_name = "ventas"

urlpatterns = [
    path("pos/", views.pos, name="pos"),
    path("api/productos/buscar/", views.api_buscar_producto, name="api_buscar_producto"),
    path("api/carrito/calcular/", views.api_calcular_carrito, name="api_calcular_carrito"),
]
