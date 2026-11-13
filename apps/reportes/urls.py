"""URLs del módulo de reportes."""
from django.urls import path

from . import views

app_name = "reportes"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("inventario/", views.inventario_vista, name="inventario"),
    path("inventario/exportar-csv/", views.exportar_inventario_csv, name="inventario_csv"),
    path("cierre-caja/", views.cierre_caja, name="cierre_caja"),
    path("exportar/excel/", views.exportar_excel, name="exportar_excel"),
    path("exportar/pdf/", views.exportar_pdf, name="exportar_pdf"),
]
