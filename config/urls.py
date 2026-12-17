from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from apps.inventario import api as inventario_api

urlpatterns = [
    path("admin/", admin.site.urls),
    # Endpoint público (token Bearer) para consultar stock desde el cotizador.
    path("api/integracion/stock", inventario_api.consultar_stock),
    # Catálogo completo (token Bearer): el cotizador lo sincroniza cada 10 minutos.
    path("api/integracion/catalogo", inventario_api.catalogo),
    path("usuarios/", include("apps.usuarios.urls")),
    path("inventario/", include("apps.inventario.urls")),
    path("ventas/", include("apps.ventas.urls")),
    path("clientes/", include("apps.clientes.urls")),
    path("pantalla/", include("apps.pantalla.urls")),
    path("reportes/", include("apps.reportes.urls")),
    path("auditoria/", include("apps.auditoria.urls")),
    path("", RedirectView.as_view(pattern_name="usuarios:inicio"), name="raiz"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)