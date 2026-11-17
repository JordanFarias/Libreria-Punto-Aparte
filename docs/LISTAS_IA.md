# Listas IA
Adaptación del motor de libreria_pos_v9: sin catálogo ni usuarios paralelos.
Gemini usa urllib; no requiere google-genai. Excel usa openpyxl existente;
Word (.docx) usa zipfile/XML. Imagen y PDF se envían al lector Gemini.
Configurar GEMINI_API_KEY en .env; no se incluye ninguna clave.
PostgreSQL conserva su configuración. Cotizar y enviar al POS no reservan stock.
El cobro reutiliza crear_venta, su transacción y validación de existencias.
Las cotizaciones son instantáneas; los precios del carrito se recalculan con el catálogo vigente.

## Desarrollo local
Se creó una instancia independiente PostgreSQL 15 en `.local-postgres/data`, puerto 55432.
Las credenciales aleatorias se guardan exclusivamente en `.env` (ignorado por Git).
Esta base comienza vacía: no importa inventario ni usuarios del servidor anterior.
Iniciar desde PowerShell en la raíz del proyecto:
`& "C:\Program Files\PostgreSQL\15\bin\pg_ctl.exe" -D .local-postgres/data -l .local-postgres/server.log -o "-p 55432 -h 127.0.0.1" start`
Detener: `& "C:\Program Files\PostgreSQL\15\bin\pg_ctl.exe" -D .local-postgres/data stop`
Ejecutar: `venv/Scripts/python.exe manage.py runserver --noreload`
Para usar la base existente, ajustar POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD,
POSTGRES_HOST y POSTGRES_PORT en `.env`, luego ejecutar `manage.py migrate`.
GEMINI_MODEL es configurable; la API rechazó gemini-2.5-flash y recomendó gemini-3.8-flash.
Pruebas: `manage.py test apps.listas` (PostgreSQL) o
`manage.py test apps.listas --settings=config.settings.test_listas` (aisladas).

## Verificación realizada
- Nueve pruebas del módulo pasaron en PostgreSQL (cotización, permisos, stock,
  flujo HTTP POS, doble cobro e identificadores inválidos).
- manage.py check: sin errores; makemigrations --check: sin cambios pendientes.
- node --check: pos.js y listas.js sin errores de sintaxis.
- Prueba real Gemini con lista_prueba_1_limpia.png: ocho líneas reconocidas.
- No se realizó una revisión visual en navegador ni una prueba con hardware de caja.
