"""Registro del modelo de auditoría en el admin (solo lectura)."""
from django.contrib import admin

from .models import EventoAuditoria


@admin.register(EventoAuditoria)
class EventoAuditoriaAdmin(admin.ModelAdmin):
    list_display = ("fecha", "tipo", "usuario_nombre", "usuario_rol", "ip")
    list_filter = ("tipo", "usuario_rol")
    search_fields = ("usuario_nombre", "tipo", "ip")
    date_hierarchy = "fecha"
    ordering = ("-fecha", "-id")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
