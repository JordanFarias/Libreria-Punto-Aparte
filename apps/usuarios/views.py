from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db.models import F
from django.shortcuts import render

from apps.inventario.models import Producto

from .forms import FormularioLogin
from .models import Usuario


class LoginVista(LoginView):
    template_name = "usuarios/login.html"
    authentication_form = FormularioLogin
    redirect_authenticated_user = True


def _datos_admin():
    """Cifras del inicio del administrador.

    Las que valen None se conectan cuando existan los módulos de ventas
    y de promociones; la plantilla muestra "—" mientras tanto.
    """
    activos = Usuario.objects.filter(is_active=True)
    return {
        "usuarios_admin": activos.filter(rol=Usuario.Rol.ADMIN).count(),
        "usuarios_vendedor": activos.filter(rol=Usuario.Rol.VENDEDOR).count(),
        "stock_bajo": Producto.objects.filter(
            activo=True, stock_actual__lte=F("stock_minimo")
        ).count(),
        "ventas_dia": None,
        "promociones_activas": None,
        "transacciones_turno": None,
    }


@login_required
def inicio(request):
    if request.user.es_admin:
        return render(request, "usuarios/admin_dashboard.html", _datos_admin())
    return render(
        request,
        "usuarios/cajero_dashboard.html",
        {"ventas_turno": None, "total_turno": None},
    )
