# Descuentos y reglas automáticas

- Administración: **Inventario → Descuentos**, solo para administradores.
- Crear reglas generales, por categoría o por marca con porcentajes entre 1 y 100.
- Las reglas automáticas se evalúan por producto. Si coincide más de una, gana el mayor porcentaje.
- En caja se puede elegir un General activo. Se aplica al saldo después del descuento automático.
- La × de una fila excluye ese producto de todos los descuentos del ticket. «Aplicar» restaura su participación.
- La × del descuento General quita solo el descuento del ticket; conserva las reglas automáticas.
- Los porcentajes libres y montos manuales siguen reservados al administrador.
- Los importes se calculan en el servidor, con Decimal y redondeo en pesos. El reparto del descuento general asigna los pesos restantes a las filas con mayor resto decimal (desempate por ID).
- Cada detalle conserva el monto, porcentaje efectivo y nombre del descuento. Eliminar o editar una regla no modifica ventas anteriores.
- Las ventas con 100% de descuento se registran con total $0 y sin pagos.
- Pausar conserva la selección y las exclusiones. Recuperar vuelve a validar las reglas; si una selección ya no está activa, se informa el error y el ticket permanece en espera.

## Actualizar y probar

Con PostgreSQL iniciado y `.env` configurado:

```powershell
python manage.py migrate
python manage.py check
python -m pytest apps/ventas apps/pantalla
node --test tests/pos_pausar.test.cjs tests/descuentos_ui.test.cjs
python manage.py runserver
```

La migración 0004 agrega las tablas y campos. La 0005 distribuye los descuentos globales históricos entre sus filas sin modificar el subtotal, IVA ni total de las ventas.
