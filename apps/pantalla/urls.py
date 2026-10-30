from django.urls import include, path

app_name = "pantalla"

urlpatterns = [
    path("admin/", include("apps.pantalla.urls_admin")),
]
