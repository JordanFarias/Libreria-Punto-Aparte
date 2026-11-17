from django.urls import path
from . import views, views_rapidas
app_name = 'listas'
urlpatterns = [
    path('tickets/', views_rapidas.administrar, name='tickets'),
    path('tickets/<int:pk>/', views_rapidas.editar, name='ticket_editar'),
    path('api/tickets/', views_rapidas.buscar, name='tickets_buscar'),
    path('api/cargar/', views_rapidas.cargar, name='tickets_cargar'),path('', views.procesar, name='procesar'), path('historial/', views.historial, name='historial'), path('productos/', views.productos, name='productos'), path('importar-pos/', views.importar_pos, name='importar_pos'), path('<int:pk>/', views.detalle, name='detalle'), path('<int:pk>/cotizacion/<int:cotizacion>/', views.imprimir, name='imprimir')]
