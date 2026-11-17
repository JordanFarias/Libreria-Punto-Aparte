from django.contrib import admin
from .models import TicketRapido, ItemTicketRapido

class ItemTicketInline(admin.TabularInline):
    model = ItemTicketRapido
    extra = 0
    raw_id_fields = ['producto']

@admin.register(TicketRapido)
class TicketRapidoAdmin(admin.ModelAdmin):
    list_display = ['codigo', 'nombre', 'activo', 'creador']
    list_filter = ['activo']
    search_fields = ['nombre', '=id']
    inlines = [ItemTicketInline]
