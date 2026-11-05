
from django.urls import path

from . import views

app_name = "reportes"

urlpatterns = [
    path("", views.stock_bajo, name="inicio"),
    path("stock-bajo/", views.stock_bajo, name="stock_bajo"),
    path("stock-bajo/excel/", views.exportar_stock_bajo_excel, name="stock_bajo_excel"),
    path("stock-bajo/pdf/", views.exportar_stock_bajo_pdf, name="stock_bajo_pdf"),
]
