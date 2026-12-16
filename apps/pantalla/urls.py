from django.urls import path

from . import views

app_name = "pantalla"

urlpatterns = [
    path("cliente/", views.cliente, name="cliente"),
]
