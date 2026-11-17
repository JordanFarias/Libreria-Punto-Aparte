
from django.contrib import admin

from .models import Descuento


@admin.register(Descuento)
class DescuentoAdmin(admin.ModelAdmin):
    list_display = ["nombre", "porcentaje", "tipo_aplicacion", "activo"]
    list_filter = ["tipo_aplicacion", "activo"]
    search_fields = ["nombre"]

    def has_module_permission(self, request):
        return request.user.es_admin

    def has_view_permission(self, request, obj=None):
        return request.user.es_admin and super().has_view_permission(request, obj)

    def has_add_permission(self, request):
        return request.user.es_admin and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return request.user.es_admin and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return request.user.es_admin and super().has_delete_permission(request, obj)
