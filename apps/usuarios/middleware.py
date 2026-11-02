import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login

CLAVE_ACTIVIDAD = "ultima_actividad"


class InactividadMiddleware:
    """Cierra la sesión si el usuario lleva X minutos sin hacer nada."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            ahora = time.time()
            ultima = request.session.get(CLAVE_ACTIVIDAD)
            if ultima is not None and ahora - ultima > settings.INACTIVIDAD_MINUTOS * 60:
                logout(request)
                messages.warning(request, "Tu sesión ha expirado por inactividad. Ingresa de nuevo.")
                return redirect_to_login(request.get_full_path())
            if ultima is None or ahora - ultima > 30:
                request.session[CLAVE_ACTIVIDAD] = ahora
        return self.get_response(request)


class LoginRequeridoMiddleware:
    """Todas las rutas exigen login, salvo las de settings.RUTAS_PUBLICAS."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated and not self._es_publica(request.path):
            return redirect_to_login(request.get_full_path())
        return self.get_response(request)

    @staticmethod
    def _es_publica(path):
        return any(path.startswith(prefijo) for prefijo in settings.RUTAS_PUBLICAS)
