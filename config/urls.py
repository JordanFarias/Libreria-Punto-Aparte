from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("listas/", include("apps.listas.urls")),
    path("admin/", admin.site.urls),
    path("usuarios/", include("apps.usuarios.urls")),
    path("inventario/", include("apps.inventario.urls")),
    path("ventas/", include("apps.ventas.urls")),
    path("clientes/", include("apps.clientes.urls")),
    path("pantalla/admin/", include("apps.pantalla.urls_admin")),
    path("pantalla/", include("apps.pantalla.urls")),
    path("reportes/", include("apps.reportes.urls")),
    path("auditoria/", include("apps.auditoria.urls")),
    path("", RedirectView.as_view(pattern_name="usuarios:inicio"), name="raiz"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)