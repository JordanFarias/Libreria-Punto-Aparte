from django.db import migrations, models


def marcar_avisos_confirmados(apps, schema_editor):
    """Las ventas ya confirmadas antes de este campo quedan marcadas como avisadas."""
    Venta = apps.get_model("ventas", "Venta")
    Venta.objects.filter(ticket_notificacion="confirmada").update(
        aviso_cotizador=True
    )


class Migration(migrations.Migration):

    dependencies = [
        ('ventas', '0006_venta_ticket_analizador_venta_ticket_notificacion_and_more'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='venta',
            name='venta_ticket_analizador_unico',
        ),
        migrations.RemoveConstraint(
            model_name='venta',
            name='venta_ticket_notificacion_con_codigo',
        ),
        # RenameField conserva el código de los tickets ya asociados a ventas.
        migrations.RenameField(
            model_name='venta',
            old_name='ticket_analizador',
            new_name='codigo_ticket',
        ),
        migrations.AlterField(
            model_name='venta',
            name='codigo_ticket',
            field=models.CharField(blank=True, db_index=True, max_length=40),
        ),
        migrations.AddField(
            model_name='venta',
            name='aviso_cotizador',
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(
            marcar_avisos_confirmados,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.AddConstraint(
            model_name='venta',
            constraint=models.UniqueConstraint(
                condition=models.Q(('codigo_ticket', ''), _negated=True),
                fields=('codigo_ticket',),
                name='venta_codigo_ticket_unico',
            ),
        ),
        migrations.AddConstraint(
            model_name='venta',
            constraint=models.CheckConstraint(
                condition=models.Q(('ticket_notificacion', 'no_aplica'))
                | models.Q(('codigo_ticket', ''), _negated=True),
                name='venta_ticket_notificacion_con_codigo',
            ),
        ),
    ]
