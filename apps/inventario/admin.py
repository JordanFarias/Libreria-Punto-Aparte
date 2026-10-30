from django.contrib import admin

from .models import Categoria, Marca, Producto, Proveedor


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "categoria_padre", "activo")
    list_filter = ("activo",)
    search_fields = ("nombre",)


@admin.register(Marca)
class MarcaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "activo")
    list_filter = ("activo",)
    search_fields = ("nombre",)


@admin.register(Proveedor)
class ProveedorAdmin(admin.ModelAdmin):
    list_display = ("nombre", "rut", "telefono", "email", "activo")
    list_filter = ("activo",)
    search_fields = ("nombre", "rut", "email")


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = (
        "sku",
        "nombre",
        "categoria",
        "marca",
        "precio_venta",
        "stock_actual",
        "stock_minimo",
        "activo",
    )
    list_filter = ("activo", "categoria", "marca", "proveedor")
    search_fields = ("sku", "codigo_barras", "nombre")
    autocomplete_fields = ("categoria", "marca", "proveedor")
    readonly_fields = ("creado", "actualizado")
