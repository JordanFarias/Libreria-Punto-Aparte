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
    path("categorias/", views.catalogo_lista, {"tipo": "categoria"}, name="categoria_lista"),
    path("categorias/nueva/", views.catalogo_guardar, {"tipo": "categoria"}, name="categoria_crear"),
    path("categorias/<int:pk>/editar/", views.catalogo_guardar, {"tipo": "categoria"}, name="categoria_editar"),
    path("categorias/<int:pk>/estado/", views.catalogo_toggle_activo, {"tipo": "categoria"}, name="categoria_toggle_activo"),
    path("categorias/<int:pk>/eliminar/", views.catalogo_eliminar, {"tipo": "categoria"}, name="categoria_eliminar"),
    path("marcas/", views.catalogo_lista, {"tipo": "marca"}, name="marca_lista"),
    path("marcas/nueva/", views.catalogo_guardar, {"tipo": "marca"}, name="marca_crear"),
    path("marcas/<int:pk>/editar/", views.catalogo_guardar, {"tipo": "marca"}, name="marca_editar"),
    path("marcas/<int:pk>/estado/", views.catalogo_toggle_activo, {"tipo": "marca"}, name="marca_toggle_activo"),
    path("marcas/<int:pk>/eliminar/", views.catalogo_eliminar, {"tipo": "marca"}, name="marca_eliminar"),
    path("proveedores/", views.catalogo_lista, {"tipo": "proveedor"}, name="proveedor_lista"),
    path("proveedores/nuevo/", views.catalogo_guardar, {"tipo": "proveedor"}, name="proveedor_crear"),
    path("proveedores/<int:pk>/editar/", views.catalogo_guardar, {"tipo": "proveedor"}, name="proveedor_editar"),
    path("proveedores/<int:pk>/estado/", views.catalogo_toggle_activo, {"tipo": "proveedor"}, name="proveedor_toggle_activo"),
    path("proveedores/<int:pk>/eliminar/", views.catalogo_eliminar, {"tipo": "proveedor"}, name="proveedor_eliminar"),
    path("api/", include("apps.inventario.urls_api")),
]
