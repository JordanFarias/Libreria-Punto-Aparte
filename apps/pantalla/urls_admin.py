
from django.urls import path

from . import views_admin

app_name = "pantalla_admin"

urlpatterns = [
    path("", views_admin.lista_promociones, name="inicio"),
    path("promociones/", views_admin.lista_promociones, name="promociones_lista"),
    path("promociones/nueva/", views_admin.editar_promocion, name="promocion_crear"),
    path("promociones/<str:pk>/editar/", views_admin.editar_promocion, name="promocion_editar"),
    path("promociones/<str:pk>/estado/", views_admin.alternar_promocion, name="promocion_estado"),
    path("promociones/<str:pk>/eliminar/", views_admin.eliminar_promocion, name="promocion_eliminar"),
]
