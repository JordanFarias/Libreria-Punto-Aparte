from decimal import ROUND_FLOOR, Decimal

from django.db import migrations


def repartir_descuentos_historicos(apps, schema_editor):
    Venta = apps.get_model("ventas", "Venta")
    Detalle = apps.get_model("ventas", "DetalleVenta")
    alias = schema_editor.connection.alias
    for venta in Venta.objects.using(alias).filter(descuento__gt=0).iterator():
        lineas = list(Detalle.objects.using(alias).filter(venta_id=venta.pk).order_by("pk"))
        base = sum((linea.subtotal for linea in lineas), Decimal(0))
        if not base:
            continue
        cuotas = [venta.descuento * linea.subtotal / base for linea in lineas]
        montos = [cuota.to_integral_value(rounding=ROUND_FLOOR) for cuota in cuotas]
        faltan = int(venta.descuento - sum(montos))
        orden = sorted(range(len(lineas)), key=lambda i: (-(cuotas[i] - montos[i]), lineas[i].pk))
        for i in orden[:faltan]:
            montos[i] += 1
        for linea, monto in zip(lineas, montos):
            linea.descuento = monto
            linea.descuento_porcentaje = (
                (monto * 100 / linea.subtotal).quantize(Decimal("0.01"))
                if linea.subtotal else Decimal(0)
            )
            linea.descuento_nombre = "Descuento histórico" if monto else ""
        Detalle.objects.using(alias).bulk_update(
            lineas, ["descuento", "descuento_porcentaje", "descuento_nombre"],
        )


class Migration(migrations.Migration):
    dependencies = [("ventas", "0004_descuento_detalleventa_descuento_and_more")]
    operations = [migrations.RunPython(repartir_descuentos_historicos, migrations.RunPython.noop)]
