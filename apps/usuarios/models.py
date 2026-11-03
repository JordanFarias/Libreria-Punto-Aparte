from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class UsuarioManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("rol", Usuario.Rol.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class Usuario(AbstractUser):
    class Rol(models.TextChoices):
        ADMIN = "admin", "Administrador"
        VENDEDOR = "vendedor", "Vendedor"

    rol = models.CharField(max_length=20, choices=Rol.choices, default=Rol.VENDEDOR)

    objects = UsuarioManager()

    @property
    def es_admin(self):
        return self.rol == self.Rol.ADMIN