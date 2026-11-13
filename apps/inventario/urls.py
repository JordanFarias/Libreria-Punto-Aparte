"""URLs de la app inventario."""
from django.urls import include, path

from . import views

app_name = "inventario"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("productos/", views.productos, name="productos"),
    path("productos/crear/", views.producto_crear, name="producto_crear"),
    path("productos/<int:pk>/editar/", views.producto_editar, name="producto_editar"),
    path(
        "productos/<int:pk>/desactivar/",
        views.producto_toggle,
        name="producto_toggle",
    ),
    path("categorias/", views.categorias, name="categorias"),
    path("categorias/crear/", views.categoria_crear, name="categoria_crear"),
    path(
        "categorias/<int:pk>/editar/",
        views.categoria_editar,
        name="categoria_editar",
    ),
    path(
        "categorias/<int:pk>/desactivar/",
        views.categoria_toggle,
        name="categoria_toggle",
    ),
    path("marcas/", views.marcas, name="marcas"),
    path("marcas/crear/", views.marca_crear, name="marca_crear"),
    path("marcas/<int:pk>/editar/", views.marca_editar, name="marca_editar"),
    path("marcas/<int:pk>/desactivar/", views.marca_toggle, name="marca_toggle"),
    path("proveedores/", views.proveedores, name="proveedores"),
    path("proveedores/crear/", views.proveedor_crear, name="proveedor_crear"),
    path(
        "proveedores/<int:pk>/editar/",
        views.proveedor_editar,
        name="proveedor_editar",
    ),
    path(
        "proveedores/<int:pk>/desactivar/",
        views.proveedor_toggle,
        name="proveedor_toggle",
    ),
    path("precios/", views.ajustes_precios, name="precios"),
    path("precios/individual/", views.precios_individual, name="precios_individual"),
    path("precios/margen/", views.precios_margen, name="precios_margen"),
    path(
        "precios/personalizado/",
        views.precios_personalizado,
        name="precios_personalizado",
    ),
    path("reportar-merma/", views.reportar_merma, name="reportar_merma"),
    path("api/", include("apps.inventario.urls_api")),
]
