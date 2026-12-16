"""Modelos de auditoría del sistema."""
from django.conf import settings
from django.db import models
from django.utils import timezone


class EventoAuditoria(models.Model):
    """Evento relevante registrado por la aplicación (accesos, ventas, caja…).

    ``usuario_nombre`` y ``usuario_rol`` guardan una copia del usuario en el
    momento del evento: si la cuenta se elimina, el histórico sigue siendo
    legible.
    """

    tipo = models.CharField(max_length=40, db_index=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="eventos_auditoria",
    )
    usuario_nombre = models.CharField(max_length=150, blank=True)
    usuario_rol = models.CharField(max_length=20, blank=True)
    detalle = models.JSONField(default=dict, blank=True)
    ip = models.CharField(max_length=45, blank=True)
    fecha = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "evento de auditoría"
        verbose_name_plural = "eventos de auditoría"
        indexes = [
            models.Index(fields=["tipo", "fecha"]),
            models.Index(fields=["usuario_nombre"]),
        ]

    def __str__(self):
        return f"{self.fecha:%d/%m/%Y %H:%M} · {self.tipo}"
