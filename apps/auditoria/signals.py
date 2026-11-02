"""
Señales de autenticación conectadas a la auditoría del sistema.
"""
from django.contrib.auth.signals import (
    user_logged_in,
    user_logged_out,
    user_login_failed,
)
from django.dispatch import receiver

from .servicio import registrar_evento


def _obtener_ip(request):
    """Obtiene la IP real del cliente considerando posibles proxies locales."""
    if not request:
        return None
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


@receiver(user_logged_in)
def auditar_login(sender, request, user, **kwargs):
    """Registra el inicio de sesión exitoso."""
    ip = _obtener_ip(request)
    registrar_evento(
        tipo="login",
        usuario=user,
        detalle={
            "mensaje": f"Inicio de sesión exitoso del usuario '{user.username}'",
            "rol": getattr(user, "rol", ""),
        },
        ip=ip,
    )


@receiver(user_logged_out)
def auditar_logout(sender, request, user, **kwargs):
    """Registra el cierre de sesión."""
    ip = _obtener_ip(request)
    username = user.username if user else "anónimo"
    registrar_evento(
        tipo="logout",
        usuario=user,
        detalle={
            "mensaje": f"Cierre de sesión del usuario '{username}'",
        },
        ip=ip,
    )


@receiver(user_login_failed)
def auditar_login_fallido(sender, credentials, request, **kwargs):
    """Registra el intento fallido de inicio de sesión."""
    ip = _obtener_ip(request)
    usuario_intentado = credentials.get("username", "desconocido") if credentials else "desconocido"
    registrar_evento(
        tipo="login_fallido",
        usuario={"id": None, "username": usuario_intentado, "rol": None},
        detalle={
            "mensaje": f"Intento fallido de inicio de sesión con usuario '{usuario_intentado}'",
            "usuario_intentado": usuario_intentado,
        },
        ip=ip,
    )
