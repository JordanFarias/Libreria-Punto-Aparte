"""Vistas administrativas para las promociones de la pantalla."""
import logging
from pathlib import Path
from uuid import uuid4

from bson import ObjectId
from bson.errors import InvalidId
from django.conf import settings
from django.contrib import messages
from django.core.files.storage import default_storage
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.auditoria.mongo import get_db
from apps.usuarios.permisos import ADMIN, rol_requerido

from .forms import PromocionForm

logger = logging.getLogger(__name__)


def _normalizar(doc):
    try:
        duracion = int(doc.get("duracion_segundos") or 10)
    except (TypeError, ValueError):
        duracion = 10
    try:
        orden = int(doc.get("orden") or 0)
    except (TypeError, ValueError):
        orden = 0
    tipo = str(doc.get("tipo_archivo") or "imagen").lower()
    if tipo not in ("imagen", "video"):
        tipo = "imagen"
    return {
        "id": str(doc.get("_id")),
        "titulo": str(doc.get("titulo") or ""),
        "subtitulo": str(doc.get("subtitulo") or ""),
        "vigencia": str(doc.get("vigencia") or ""),
        "tipo_archivo": tipo,
        "ruta_archivo": str(doc.get("ruta_archivo") or ""),
        "duracion_segundos": max(1, duracion),
        "orden": orden,
        "activo": bool(doc.get("activo", True)),
    }


def _obtener(coleccion, pk):
    try:
        oid = ObjectId(pk)
    except (InvalidId, TypeError):
        raise Http404("Promocion no encontrada") from None
    doc = coleccion.find_one({"_id": oid})
    if doc is None:
        raise Http404("Promocion no encontrada")
    return doc


def _ruta_relativa(ruta):
    ruta = str(ruta or "")
    media_url = settings.MEDIA_URL
    if ruta.startswith(media_url):
        return ruta[len(media_url) :]
    if ruta.startswith("/" + media_url):
        return ruta[len(media_url) + 1 :]
    return ""


def _borrar_archivo(ruta):
    relativa = _ruta_relativa(ruta)
    if relativa.startswith("promociones/"):
        try:
            default_storage.delete(relativa)
        except Exception:  # noqa: BLE001 - no bloquear por un archivo huerfano
            logger.exception("No se pudo borrar el archivo %s", relativa)


def _guardar(coleccion, form, doc=None):
    datos = form.cleaned_data
    ruta = str((doc or {}).get("ruta_archivo") or "")
    archivo = datos.get("archivo")

    if archivo is not None:
        extension = Path(archivo.name).suffix.lower()
        nombre = f"promociones/{uuid4().hex}{extension}"
        ruta_guardada = default_storage.save(nombre, archivo)
        ruta = default_storage.url(ruta_guardada)
        if doc is not None:
            _borrar_archivo(doc.get("ruta_archivo"))

    documento = {
        "titulo": datos["titulo"],
        "subtitulo": datos.get("subtitulo", ""),
        "vigencia": datos.get("vigencia", ""),
        "tipo_archivo": datos["tipo_archivo"],
        "ruta_archivo": ruta,
        "duracion_segundos": datos["duracion_segundos"],
        "orden": datos["orden"],
        "activo": datos["activo"],
    }

    if doc is None:
        coleccion.insert_one(documento)
    else:
        coleccion.update_one({"_id": doc["_id"]}, {"$set": documento})


@rol_requerido(ADMIN)
@require_GET
def lista(request):
    promociones = []
    mongo_disponible = True
    db = get_db()
    if db is None:
        mongo_disponible = False
    else:
        try:
            promociones = [
                _normalizar(doc)
                for doc in db.promociones_pantalla.find({}).sort("orden", 1)
            ]
        except Exception:  # noqa: BLE001 - mostrar la pantalla aunque Mongo falle
            logger.exception("No se pudieron listar las promociones")
            mongo_disponible = False

    return render(
        request,
        "pantalla/admin_promociones.html",
        {
            "promociones": promociones,
            "mongo_disponible": mongo_disponible,
        },
    )


@rol_requerido(ADMIN)
def crear(request):
    form = PromocionForm(
        request.POST or None,
        request.FILES or None,
        requerido=True,
    )
    db = get_db()

    if request.method == "POST" and form.is_valid():
        if db is None:
            messages.error(
                request,
                "MongoDB no esta disponible. No se pudo guardar la promocion.",
            )
        else:
            try:
                _guardar(db.promociones_pantalla, form)
                messages.success(request, "Promocion creada correctamente.")
                return redirect("pantalla_admin:lista")
            except Exception:  # noqa: BLE001
                logger.exception("No se pudo crear la promocion")
                messages.error(
                    request, "Ocurrio un error al guardar la promocion."
                )

    return render(
        request,
        "pantalla/promocion_formulario.html",
        {
            "form": form,
            "titulo": "Nueva promocion",
            "subtitulo": "Sube una imagen o un video para el carrusel de la pantalla.",
            "requerido": True,
        },
    )


@rol_requerido(ADMIN)
def editar(request, pk):
    db = get_db()
    if db is None:
        messages.error(request, "MongoDB no esta disponible.")
        return redirect("pantalla_admin:lista")

    doc = _obtener(db.promociones_pantalla, pk)
    promocion = _normalizar(doc)
    form = PromocionForm(
        request.POST or None,
        request.FILES or None,
        requerido=False,
        initial={
            "titulo": promocion["titulo"],
            "tipo_archivo": promocion["tipo_archivo"],
            "duracion_segundos": promocion["duracion_segundos"],
            "orden": promocion["orden"],
            "activo": promocion["activo"],
        },
    )

    if request.method == "POST" and form.is_valid():
        try:
            _guardar(db.promociones_pantalla, form, doc)
            messages.success(request, "Promocion actualizada correctamente.")
            return redirect("pantalla_admin:lista")
        except Exception:  # noqa: BLE001
            logger.exception("No se pudo actualizar la promocion")
            messages.error(request, "Ocurrio un error al actualizar la promocion.")

    return render(
        request,
        "pantalla/promocion_formulario.html",
        {
            "form": form,
            "titulo": "Editar promocion",
            "subtitulo": "Actualiza los datos o reemplaza el archivo actual.",
            "promocion": promocion,
            "requerido": False,
        },
    )


@rol_requerido(ADMIN)
@require_POST
def toggle(request, pk):
    db = get_db()
    if db is None:
        messages.error(request, "MongoDB no esta disponible.")
        return redirect("pantalla_admin:lista")

    doc = _obtener(db.promociones_pantalla, pk)
    activo = not bool(doc.get("activo", True))
    db.promociones_pantalla.update_one(
        {"_id": doc["_id"]},
        {"$set": {"activo": activo}},
    )
    estado = "activada" if activo else "desactivada"
    messages.success(request, f"Promocion {estado} correctamente.")
    return redirect("pantalla_admin:lista")


@rol_requerido(ADMIN)
@require_POST
def eliminar(request, pk):
    db = get_db()
    if db is None:
        messages.error(request, "MongoDB no esta disponible.")
        return redirect("pantalla_admin:lista")

    doc = _obtener(db.promociones_pantalla, pk)
    db.promociones_pantalla.delete_one({"_id": doc["_id"]})
    _borrar_archivo(doc.get("ruta_archivo"))
    messages.success(request, "Promocion eliminada correctamente.")
    return redirect("pantalla_admin:lista")
