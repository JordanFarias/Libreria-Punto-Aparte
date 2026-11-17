"""Vistas de la app usuarios."""
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView
from django.db.models import F, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, FormView, ListView, UpdateView

from apps.auditoria.servicio import registrar_evento
from apps.inventario.models import Producto
from apps.reportes.consultas import resumen_dia

from .forms import (
    FormularioCambiarMiPassword,
    FormularioCrearUsuario,
    FormularioEditarUsuario,
    FormularioLogin,
    FormularioResetearPassword,
)
from .models import Usuario
from .permisos import RolRequeridoMixin


def _obtener_ip(request):
    """Extrae la IP del cliente considerando posibles proxies locales."""
    if not request:
        return None
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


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
    resumen = resumen_dia()

    promos_activas_count = 0
    try:
        from apps.auditoria.mongo import get_db
        db = get_db()
        if db is not None:
            promos_activas_count = db.promociones_pantalla.count_documents({"activo": True})
    except Exception:
        promos_activas_count = 0

    return {
        "usuarios_admin": activos.filter(rol=Usuario.Rol.ADMIN).count(),
        "usuarios_vendedor": activos.filter(rol=Usuario.Rol.VENDEDOR).count(),
        "stock_bajo": Producto.objects.filter(
            activo=True, stock_actual__lte=F("stock_minimo")
        ).count(),
        "ventas_dia": resumen["total"],
        "promociones_activas": promos_activas_count,
        "transacciones_turno": resumen["cantidad"],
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


# ==========================================================
# Gestión de Usuarios (Exclusivo Administrador)
# ==========================================================


class UsuarioGestionListaVista(RolRequeridoMixin, ListView):
    """Lista de cuentas de usuario con búsqueda, filtros y paginación."""

    model = Usuario
    template_name = "usuarios/gestion_lista.html"
    context_object_name = "usuarios"
    paginate_by = 15

    def get_queryset(self):
        qs = Usuario.objects.all().order_by("username")
        query = self.request.GET.get("q", "").strip()
        filtro_rol = self.request.GET.get("rol", "").strip()
        filtro_estado = self.request.GET.get("estado", "").strip()

        if query:
            qs = qs.filter(
                Q(username__icontains=query)
                | Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
            )

        if filtro_rol in (Usuario.Rol.ADMIN, Usuario.Rol.VENDEDOR):
            qs = qs.filter(rol=filtro_rol)

        if filtro_estado == "activo":
            qs = qs.filter(is_active=True)
        elif filtro_estado == "inactivo":
            qs = qs.filter(is_active=False)

        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        query = self.request.GET.get("q", "").strip()
        filtro_rol = self.request.GET.get("rol", "").strip()
        filtro_estado = self.request.GET.get("estado", "").strip()

        params = []
        if query:
            params.append(f"q={query}")
        if filtro_rol:
            params.append(f"rol={filtro_rol}")
        if filtro_estado:
            params.append(f"estado={filtro_estado}")

        # Datos de los modales de confirmación (toggle activo y eliminar),
        # precalculados con ``reverse`` para que el template no dependa del
        # filtro ``add`` (que no soporta concatenar cadenas con enteros).
        for u in ctx["usuarios"]:
            u.datos_modal_toggle = {
                "modal_id": f"modal-toggle-{u.pk}",
                "form_action": reverse("usuarios:gestion_toggle_activo", args=[u.pk]),
                "titulo": "¿Confirmar desactivación?" if u.is_active else "¿Confirmar activación?",
                "mensaje": (
                    "Esta persona no podrá iniciar sesión mientras su cuenta esté desactivada."
                    if u.is_active
                    else "Esta persona volverá a tener acceso al sistema."
                ),
                "btn_texto": "Sí, desactivar" if u.is_active else "Sí, activar",
                "btn_clase": "btn-peligro" if u.is_active else "btn-primario",
            }
            u.datos_modal_eliminar = {
                "modal_id": f"modal-eliminar-{u.pk}",
                "form_action": reverse("usuarios:gestion_eliminar", args=[u.pk]),
                "titulo": "¿Eliminar esta cuenta?",
                "mensaje": (
                    f"La eliminación de la cuenta «{u.username}» es PERMANENTE y no se puede "
                    "deshacer. Si la persona tiene ventas u otro historial asociado, el sistema "
                    "bloqueará la eliminación; en ese caso desactívala."
                ),
                "btn_texto": "Sí, eliminar",
                "btn_clase": "btn-peligro",
            }

        ctx["query"] = query
        ctx["filtro_rol"] = filtro_rol
        ctx["filtro_estado"] = filtro_estado
        ctx["query_extra"] = "&".join(params)
        return ctx


class UsuarioCrearVista(RolRequeridoMixin, CreateView):
    """Creación de un nuevo usuario en el sistema."""

    model = Usuario
    form_class = FormularioCrearUsuario
    template_name = "usuarios/gestion_crear.html"
    success_url = reverse_lazy("usuarios:gestion")

    def form_valid(self, form):
        response = super().form_valid(form)
        nuevo = self.object
        messages.success(
            self.request,
            f"Usuario '{nuevo.username}' ({nuevo.get_rol_display()}) creado exitosamente.",
        )
        registrar_evento(
            tipo="usuario_creado",
            usuario=self.request.user,
            detalle={
                "nuevo_usuario_id": nuevo.id,
                "username_creado": nuevo.username,
                "rol": nuevo.rol,
            },
            ip=_obtener_ip(self.request),
        )
        return response


class UsuarioEditarVista(RolRequeridoMixin, UpdateView):
    """Edición de nombre, apellido, rol y estado de un usuario."""

    model = Usuario
    form_class = FormularioEditarUsuario
    template_name = "usuarios/gestion_editar.html"
    success_url = reverse_lazy("usuarios:gestion")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["request_user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        usuario = self.object
        messages.success(
            self.request, f"Datos del usuario '{usuario.username}' actualizados."
        )
        registrar_evento(
            tipo="usuario_editado",
            usuario=self.request.user,
            detalle={
                "usuario_editado_id": usuario.id,
                "username": usuario.username,
                "rol": usuario.rol,
                "activo": usuario.is_active,
            },
            ip=_obtener_ip(self.request),
        )
        return response


class UsuarioToggleActivoVista(RolRequeridoMixin, View):
    """Activa o desactiva un usuario por POST garantizando reglas del último admin."""

    def post(self, request, pk):
        usuario = get_object_or_404(Usuario, pk=pk)

        # Regla 1: Un admin no puede desactivarse a sí mismo
        if usuario.pk == request.user.pk:
            messages.error(request, "No puedes desactivar tu propia cuenta.")
            return redirect("usuarios:gestion")

        # Regla 2: No se puede desactivar al último admin activo
        if usuario.es_admin and usuario.is_active:
            otros_admins = (
                Usuario.objects.filter(rol=Usuario.Rol.ADMIN, is_active=True)
                .exclude(pk=usuario.pk)
                .count()
            )
            if otros_admins == 0:
                messages.error(
                    request,
                    "No puedes desactivar al único administrador activo del sistema.",
                )
                return redirect("usuarios:gestion")

        usuario.is_active = not usuario.is_active
        usuario.save(update_fields=["is_active"])

        estado_txt = "activado" if usuario.is_active else "desactivado"
        messages.success(request, f"Usuario '{usuario.username}' {estado_txt}.")

        registrar_evento(
            tipo=f"usuario_{estado_txt}",
            usuario=request.user,
            detalle={"usuario_afectado": usuario.username, "activo": usuario.is_active},
            ip=_obtener_ip(request),
        )
        return redirect("usuarios:gestion")


class UsuarioEliminarVista(RolRequeridoMixin, View):
    """Elimina una cuenta por POST. Nunca permite eliminar la propia."""

    def post(self, request, pk):
        usuario = get_object_or_404(Usuario, pk=pk)

        # Un administrador no puede eliminar su propia cuenta.
        if usuario.pk == request.user.pk:
            messages.error(request, "No puedes eliminar tu propia cuenta.")
            return redirect("usuarios:gestion")

        try:
            nombre = usuario.username
            usuario.delete()
        except ProtectedError:
            messages.error(
                request,
                f"No se puede eliminar a '{usuario.username}' porque tiene ventas u otro "
                "historial asociado en el sistema. Desactívalo en su lugar.",
            )
            return redirect("usuarios:gestion")

        messages.success(request, f"Usuario '{nombre}' eliminado permanentemente.")
        registrar_evento(
            tipo="usuario_eliminado",
            usuario=request.user,
            detalle={"usuario_eliminado": nombre, "usuario_id": pk},
            ip=_obtener_ip(request),
        )
        return redirect("usuarios:gestion")


class UsuarioResetearPasswordVista(RolRequeridoMixin, FormView):
    """Permite al administrador asignar una nueva contraseña a otro usuario."""

    template_name = "usuarios/gestion_reset_password.html"
    form_class = FormularioResetearPassword
    success_url = reverse_lazy("usuarios:gestion")

    def dispatch(self, request, *args, **kwargs):
        self.target_user = get_object_or_404(Usuario, pk=kwargs["pk"])
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["target_user"] = self.target_user
        return kwargs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["target_user"] = self.target_user
        return ctx

    def form_valid(self, form):
        nueva_password = form.cleaned_data["nueva_password"]
        self.target_user.set_password(nueva_password)
        self.target_user.save(update_fields=["password"])

        messages.success(
            self.request,
            f"Contraseña de '{self.target_user.username}' restablecida exitosamente.",
        )
        registrar_evento(
            tipo="password_reseteada",
            usuario=self.request.user,
            detalle={"usuario_afectado": self.target_user.username},
            ip=_obtener_ip(self.request),
        )
        return super().form_valid(form)


# ==========================================================
# Mi Cuenta / Cambio de Contraseña Propia (Cualquier Rol)
# ==========================================================


class CambiarMiPasswordVista(LoginRequiredMixin, FormView):
    """Permite al administrador cambiar su contraseña personal.

    Para el rol Vendedor, el cambio de contraseña está bloqueado: solo el Administrador
    puede cambiar contraseñas desde la Gestión de Usuarios.
    """

    template_name = "usuarios/mi_cuenta_password.html"
    form_class = FormularioCambiarMiPassword
    success_url = reverse_lazy("usuarios:inicio")

    def dispatch(self, request, *args, **kwargs):
        if not getattr(request.user, "es_admin", False):
            messages.error(
                request,
                "No tienes permisos para cambiar tu contraseña. Contacta al Administrador.",
            )
            return redirect("usuarios:inicio")
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.save()
        # Mantiene la sesión activa para que el usuario no tenga que volver a iniciar sesión
        update_session_auth_hash(self.request, form.user)
        messages.success(self.request, "Tu contraseña ha sido cambiada con éxito.")

        registrar_evento(
            tipo="password_cambiada",
            usuario=self.request.user,
            detalle={"mensaje": "Cambio voluntario de contraseña propia"},
            ip=_obtener_ip(self.request),
        )
        return super().form_valid(form)
