"""Carga masiva de productos desde un Excel.

Uso:
    python manage.py cargar_excel archivo.xlsx
    python manage.py cargar_excel archivo.xlsx --dry-run
    python manage.py cargar_excel archivo.xlsx --stock-inicial 10

Se puede ejecutar varias veces: los productos se identifican por SKU
(update_or_create), asi que no se duplican.
"""
import re
import unicodedata
from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.inventario.models import Categoria, Marca, Producto, Proveedor

# Nombre de columna normalizado (minusculas, sin tildes) -> campo interno.
# Acepta tanto el Excel de la libreria como un formato propio con nombres de campo.
ALIAS_COLUMNAS = {
    "sku": "sku",
    "ref.": "sku",
    "ref": "sku",
    "codigo": "sku",
    "nombre": "nombre",
    "titulo / nombre": "nombre",
    "precio_venta": "precio_venta",
    "precio venta": "precio_venta",
    "precio unitario total": "precio_venta",
    "precio_costo": "precio_costo",
    "precio costo": "precio_costo",
    "codigo_barras": "codigo_barras",
    "codigo de barras": "codigo_barras",
    "descripcion": "descripcion",
    "descripcion para woocommerce": "descripcion",
    "categoria": "categoria",
    "marca": "marca",
    "proveedor": "proveedor",
    "stock_actual": "stock_actual",
    "stock": "stock_actual",
    "stock_minimo": "stock_minimo",
    "activo": "activo",
}
OBLIGATORIAS = ("sku", "nombre", "precio_venta")

# Correccion de letras que quedaron mal en el Excel de origen (ver limpiar_texto).
CORRECCIONES = {"À": "Á", "Ò": "Ó"}


def _sin_tildes(texto):
    texto = unicodedata.normalize("NFD", str(texto))
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def normalizar_encabezado(valor):
    return _sin_tildes(valor).strip().lower()


def limpiar_texto(valor):
    """Texto limpio y con tildes/ñ reparadas.

    El Excel de la libreria trae letras corruptas (ESPA\x84OL en vez de
    ESPAÑOL): son bytes de MacRoman leidos como latin-1. Se repara con la
    conversion inversa y, si esa falla, se deja el texto como venia.
    """
    if valor is None:
        return ""
    texto = str(valor).strip()
    if any(ord(c) > 127 for c in texto):
        try:
            texto = texto.encode("latin-1").decode("mac_roman")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
        for malo, bueno in CORRECCIONES.items():
            texto = texto.replace(malo, bueno)
    return re.sub(r"\s+", " ", texto)


def limpiar_codigo(valor):
    """Codigo de barras como texto, o None si viene vacio."""
    if valor is None:
        return None
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    texto = str(valor).strip()
    return texto or None


def a_entero(valor, campo, minimo=0):
    if valor is None or str(valor).strip() == "":
        raise ValueError(f"{campo} esta vacio")
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"{campo} no es un numero: {valor!r}")
    if numero != numero.to_integral_value():
        raise ValueError(f"{campo} no puede tener decimales: {valor!r}")
    if numero < minimo:
        raise ValueError(f"{campo} no puede ser menor que {minimo}: {valor!r}")
    return int(numero)


def a_booleano(valor):
    if valor is None or str(valor).strip() == "":
        return True
    return str(valor).strip().lower() not in ("0", "no", "false", "falso", "n")


def leer_filas(ruta):
    """Devuelve (lista de (n_fila, dict con campos internos), columnas ignoradas)."""
    from openpyxl import load_workbook

    try:
        libro = load_workbook(ruta, read_only=True, data_only=True)
    except Exception as exc:
        raise CommandError(f"No se pudo abrir el archivo: {exc}")
    hoja = libro.worksheets[0]
    filas = hoja.iter_rows(values_only=True)
    try:
        encabezados = next(filas)
    except StopIteration:
        raise CommandError("El archivo esta vacio.")

    columnas = {}
    ignoradas = []
    for indice, titulo in enumerate(encabezados):
        if titulo is None:
            continue
        campo = ALIAS_COLUMNAS.get(normalizar_encabezado(titulo))
        if campo and campo not in columnas.values():
            columnas[indice] = campo
        else:
            ignoradas.append(str(titulo))
    faltantes = [c for c in OBLIGATORIAS if c not in columnas.values()]
    if faltantes:
        raise CommandError(
            "Faltan columnas obligatorias: "
            + ", ".join(faltantes)
            + ". Columnas encontradas: "
            + ", ".join(str(t) for t in encabezados if t is not None)
        )

    resultado = []
    for n_fila, fila in enumerate(filas, start=2):
        if fila is None or all(c is None or str(c).strip() == "" for c in fila):
            continue
        registro = {campo: (fila[i] if i < len(fila) else None) for i, campo in columnas.items()}
        resultado.append((n_fila, registro))
    return resultado, ignoradas


class Command(BaseCommand):
    help = "Carga o actualiza productos desde un archivo Excel (.xlsx), identificandolos por SKU."

    def add_arguments(self, parser):
        parser.add_argument("archivo", help="Ruta del archivo .xlsx")
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simula la carga y muestra el resumen, sin guardar nada.",
        )
        parser.add_argument(
            "--categoria-defecto",
            default="Sin categoria",
            help="Categoria para productos nuevos que no traigan una (por defecto: 'Sin categoria').",
        )
        parser.add_argument(
            "--stock-inicial",
            type=int,
            default=0,
            help="Stock con el que se crean los productos nuevos que no traigan stock (por defecto: 0).",
        )

    def handle(self, *args, **opciones):
        filas, ignoradas = leer_filas(opciones["archivo"])
        dry_run = opciones["dry_run"]
        if opciones["stock_inicial"] < 0:
            raise CommandError("--stock-inicial no puede ser negativo.")

        if dry_run:
            self.stdout.write(self.style.WARNING("MODO PRUEBA (--dry-run): no se guardara nada.\n"))
        if ignoradas:
            self.stdout.write("Columnas ignoradas: " + ", ".join(ignoradas) + "\n")

        creados = actualizados = 0
        errores = []
        advertencias = []

        # Todo dentro de una transaccion: en --dry-run se revierte al final.
        with transaction.atomic():
            categoria_defecto, _ = Categoria.objects.get_or_create(
                nombre=opciones["categoria_defecto"], categoria_padre=None
            )
            for n_fila, datos in filas:
                try:
                    # Cada fila en su propio savepoint: si falla, solo se revierte ella.
                    with transaction.atomic():
                        nuevo, avisos = self._procesar_fila(datos, categoria_defecto, opciones)
                    creados += nuevo
                    actualizados += 0 if nuevo else 1
                    for aviso in avisos:
                        advertencias.append((n_fila, aviso))
                except Exception as exc:
                    errores.append((n_fila, str(exc)))
            if dry_run:
                transaction.set_rollback(True)

        self._resumen(len(filas), creados, actualizados, errores, advertencias, dry_run)

    def _procesar_fila(self, datos, categoria_defecto, opciones):
        sku = limpiar_texto(datos.get("sku"))
        nombre = limpiar_texto(datos.get("nombre"))
        if not sku:
            raise ValueError("falta el SKU")
        if not nombre:
            raise ValueError("falta el nombre")
        avisos = []

        # Campos que siempre se actualizan (los trae el Excel).
        actualizar = {
            "nombre": nombre,
            "precio_venta": a_entero(datos.get("precio_venta"), "precio_venta"),
        }
        # Campos opcionales: solo se tocan si la columna existe en el archivo,
        # para no pisar datos ya cargados (por ejemplo el stock) al volver a correr.
        if "precio_costo" in datos and datos["precio_costo"] not in (None, ""):
            actualizar["precio_costo"] = a_entero(datos["precio_costo"], "precio_costo")
        if "stock_actual" in datos and datos["stock_actual"] not in (None, ""):
            actualizar["stock_actual"] = a_entero(datos["stock_actual"], "stock_actual")
        if "stock_minimo" in datos and datos["stock_minimo"] not in (None, ""):
            actualizar["stock_minimo"] = a_entero(datos["stock_minimo"], "stock_minimo")
        if "activo" in datos:
            actualizar["activo"] = a_booleano(datos["activo"])

        descripcion = limpiar_texto(datos.get("descripcion"))
        # La descripcion de WooCommerce suele ser igual al nombre: no sirve repetirla.
        if descripcion and descripcion.lower() != nombre.lower():
            actualizar["descripcion"] = descripcion

        codigo = limpiar_codigo(datos.get("codigo_barras"))
        if codigo:
            otro = Producto.objects.filter(codigo_barras=codigo).exclude(sku=sku).first()
            if otro:
                avisos.append(
                    f"{sku}: el codigo de barras {codigo} ya lo usa {otro.sku}; "
                    "se cargo el producto SIN codigo de barras"
                )
            else:
                actualizar["codigo_barras"] = codigo

        categoria = categoria_defecto
        nombre_cat = limpiar_texto(datos.get("categoria"))
        if nombre_cat:
            categoria, _ = Categoria.objects.get_or_create(nombre=nombre_cat, categoria_padre=None)
            actualizar["categoria"] = categoria
        nombre_marca = limpiar_texto(datos.get("marca"))
        if nombre_marca:
            actualizar["marca"], _ = Marca.objects.get_or_create(nombre=nombre_marca)
        nombre_prov = limpiar_texto(datos.get("proveedor"))
        if nombre_prov:
            actualizar["proveedor"], _ = Proveedor.objects.get_or_create(nombre=nombre_prov)

        # Solo al crear: lo que no trae el Excel toma un valor inicial.
        al_crear = {"categoria": categoria, "stock_actual": opciones["stock_inicial"]}
        al_crear.update(actualizar)

        _, creado = Producto.objects.update_or_create(
            sku=sku, defaults=actualizar, create_defaults=al_crear
        )
        return int(creado), avisos

    def _resumen(self, total, creados, actualizados, errores, advertencias, dry_run):
        self.stdout.write("")
        for n_fila, mensaje in advertencias:
            self.stdout.write(self.style.WARNING(f"  Fila {n_fila}: aviso - {mensaje}"))
        for n_fila, mensaje in errores:
            self.stdout.write(self.style.ERROR(f"  Fila {n_fila}: ERROR - {mensaje}"))
        self.stdout.write("")
        self.stdout.write(f"Filas leidas:      {total}")
        self.stdout.write(f"Productos nuevos:  {creados}")
        self.stdout.write(f"Actualizados:      {actualizados}")
        self.stdout.write(f"Avisos:            {len(advertencias)}")
        self.stdout.write(f"Filas con error:   {len(errores)}")
        if dry_run:
            self.stdout.write(self.style.WARNING("\nSimulacion terminada: no se guardo nada."))
        else:
            self.stdout.write(self.style.SUCCESS("\nCarga terminada."))
