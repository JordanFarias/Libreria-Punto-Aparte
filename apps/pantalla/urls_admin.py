from django.urls import path

from . import views_admin

app_name = "pantalla_admin"

urlpatterns = [
    path("", views_admin.lista, name="lista"),
    path("nueva/", views_admin.crear, name="crear"),
    path("<str:pk>/editar/", views_admin.editar, name="editar"),
    path("<str:pk>/toggle/", views_admin.toggle, name="toggle"),
    path("<str:pk>/eliminar/", views_admin.eliminar, name="eliminar"),
]
