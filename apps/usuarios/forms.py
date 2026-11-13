"""Formularios de la app usuarios."""
from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.core.exceptions import ValidationError

from .models import Usuario


class FormularioLogin(AuthenticationForm):
    """Formulario de inicio de sesión."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(
            {
                "autofocus": True,
                "autocomplete": "off",
                "autocorrect": "off",
                "spellcheck": "false",
                "placeholder": "Usuario",
            }
        )
        self.fields["password"].widget.attrs.update(
            {"autocomplete": "off", "placeholder": "Contraseña"}
        )


class FormularioCrearUsuario(forms.ModelForm):
    """Formulario para que un administrador cree nuevos usuarios."""

    password = forms.CharField(
        label="Contraseña *",
        widget=forms.PasswordInput(attrs={"placeholder": "Contraseña segura"}),
        help_text=password_validation.password_validators_help_text_html(),
    )
    confirmar_password = forms.CharField(
        label="Confirmar contraseña *",
        widget=forms.PasswordInput(attrs={"placeholder": "Repite la contraseña"}),
    )

    class Meta:
        model = Usuario
        fields = ["username", "first_name", "last_name", "rol"]
        labels = {
            "username": "Nombre de usuario *",
            "first_name": "Nombre *",
            "last_name": "Apellido *",
            "rol": "Rol del sistema *",
        }
        widgets = {
            "username": forms.TextInput(attrs={"placeholder": "Ej: juan.perez"}),
            "first_name": forms.TextInput(attrs={"placeholder": "Nombre"}),
            "last_name": forms.TextInput(attrs={"placeholder": "Apellido"}),
            "rol": forms.Select(),
        }

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if Usuario.objects.filter(username__iexact=username).exists():
            raise ValidationError("Ya existe un usuario con este nombre de usuario.")
        return username

    def clean(self):
        cleaned_data = super().clean()
        p1 = cleaned_data.get("password")
        p2 = cleaned_data.get("confirmar_password")

        if p1 and p2 and p1 != p2:
            self.add_error("confirmar_password", "Las contraseñas no coinciden.")

        if p1 and not self.has_error("password"):
            usuario_temp = Usuario(
                username=cleaned_data.get("username", ""),
                first_name=cleaned_data.get("first_name", ""),
                last_name=cleaned_data.get("last_name", ""),
            )
            try:
                password_validation.validate_password(p1, user=usuario_temp)
            except ValidationError as exc:
                self.add_error("password", list(exc.messages))

        return cleaned_data

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.set_password(self.cleaned_data["password"])
        if commit:
            usuario.save()
        return usuario


class FormularioEditarUsuario(forms.ModelForm):
    """Formulario para editar datos de un usuario existente con validación del último admin."""

    def __init__(self, *args, **kwargs):
        self.request_user = kwargs.pop("request_user", None)
        super().__init__(*args, **kwargs)

    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "rol", "is_active"]
        labels = {
            "first_name": "Nombre *",
            "last_name": "Apellido *",
            "rol": "Rol *",
            "is_active": "Usuario activo en el sistema",
        }
        widgets = {
            "first_name": forms.TextInput(attrs={"placeholder": "Nombre"}),
            "last_name": forms.TextInput(attrs={"placeholder": "Apellido"}),
            "rol": forms.Select(),
            "is_active": forms.CheckboxInput(),
        }

    def clean(self):
        cleaned_data = super().clean()
        rol = cleaned_data.get("rol")
        is_active = cleaned_data.get("is_active")

        # Regla 1: Un administrador no puede desactivarse a sí mismo
        if self.request_user and self.instance.pk == self.request_user.pk and not is_active:
            self.add_error("is_active", "No puedes desactivar tu propia cuenta de usuario.")

        # Regla 2: Un administrador no puede quitarse el rol de admin a sí mismo
        if (
            self.request_user
            and self.instance.pk == self.request_user.pk
            and rol != Usuario.Rol.ADMIN
        ):
            self.add_error("rol", "No puedes revocar tu propio rol de administrador.")

        # Regla 3: No se puede dejar el sistema sin administradores activos
        if self.instance.es_admin and (not is_active or rol != Usuario.Rol.ADMIN):
            otros_admins_activos = (
                Usuario.objects.filter(rol=Usuario.Rol.ADMIN, is_active=True)
                .exclude(pk=self.instance.pk)
                .count()
            )
            if otros_admins_activos == 0:
                msg = (
                    "No se puede desactivar ni degradar al único administrador "
                    "activo del sistema."
                )
                if not is_active:
                    self.add_error("is_active", msg)
                if rol != Usuario.Rol.ADMIN:
                    self.add_error("rol", msg)

        return cleaned_data


class FormularioResetearPassword(forms.Form):
    """Formulario para que un admin asigne una nueva contraseña a otro usuario."""

    def __init__(self, *args, **kwargs):
        self.target_user = kwargs.pop("target_user", None)
        super().__init__(*args, **kwargs)

    nueva_password = forms.CharField(
        label="Nueva contraseña *",
        widget=forms.PasswordInput(attrs={"placeholder": "Nueva contraseña"}),
        help_text=password_validation.password_validators_help_text_html(),
    )
    confirmar_password = forms.CharField(
        label="Confirmar nueva contraseña *",
        widget=forms.PasswordInput(attrs={"placeholder": "Repite la nueva contraseña"}),
    )

    def clean(self):
        cleaned_data = super().clean()
        p1 = cleaned_data.get("nueva_password")
        p2 = cleaned_data.get("confirmar_password")

        if p1 and p2 and p1 != p2:
            self.add_error("confirmar_password", "Las contraseñas no coinciden.")

        if p1 and not self.has_error("nueva_password"):
            try:
                password_validation.validate_password(p1, user=self.target_user)
            except ValidationError as exc:
                self.add_error("nueva_password", list(exc.messages))

        return cleaned_data


class FormularioCambiarMiPassword(PasswordChangeForm):
    """Formulario para que cualquier usuario cambie su propia contraseña."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].widget.attrs.update(
            {"placeholder": "Contraseña actual"}
        )
        self.fields["new_password1"].widget.attrs.update(
            {"placeholder": "Nueva contraseña"}
        )
        self.fields["new_password2"].widget.attrs.update(
            {"placeholder": "Repite la nueva contraseña"}
        )
