from django.urls import include, path

from . import views

app_name = "pantalla"

urlpatterns = [
    path("cliente/", views.cliente, name="cliente"),
    path("api/promociones/", views.promociones_api, name="api_promociones"),
    path("admin/", include("apps.pantalla.urls_admin")),
]
