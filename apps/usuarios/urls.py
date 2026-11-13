"""URLs de la app usuarios."""
from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

app_name = "usuarios"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("login/", views.LoginVista.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    # Mi Cuenta (Cambio de contraseña para cualquier usuario autenticado)
    path("mi-cuenta/password/", views.CambiarMiPasswordVista.as_view(), name="mi_cuenta_password"),
    # Gestión de Usuarios (Exclusivo Administrador)
    path("gestion/", views.UsuarioGestionListaVista.as_view(), name="gestion"),
    path("gestion/crear/", views.UsuarioCrearVista.as_view(), name="gestion_crear"),
    path("gestion/<int:pk>/editar/", views.UsuarioEditarVista.as_view(), name="gestion_editar"),
    path(
        "gestion/<int:pk>/toggle-activo/",
        views.UsuarioToggleActivoVista.as_view(),
        name="gestion_toggle_activo",
    ),
    path(
        "gestion/<int:pk>/eliminar/",
        views.UsuarioEliminarVista.as_view(),
        name="gestion_eliminar",
    ),
    path(
        "gestion/<int:pk>/reset-password/",
        views.UsuarioResetearPasswordVista.as_view(),
        name="gestion_reset_password",
    ),
]
