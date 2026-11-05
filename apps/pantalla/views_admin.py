"""Administración de promociones almacenadas en MongoDB."""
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
from django.views.decorators.http import require_POST
from pymongo.errors import PyMongoError

from apps.auditoria.mongo import get_db
from apps.usuarios.permisos import ADMIN, rol_requerido

from .forms_promociones import EXTENSIONES_VIDEO, PromocionForm

logger = logging.getLogger(__name__)
COLECCION = "promociones_pantalla"


def _ruta_publica(ruta_storage):
    return "/" + default_storage.url(ruta_storage).lstrip("/")


def _ruta_storage_desde_url(ruta_publica):
    prefijo = "/" + settings.MEDIA_URL.strip("/") + "/"
    if ruta_publica and ruta_publica.startswith(prefijo):
        return ruta_publica[len(prefijo):]
    return None


def _tipo_archivo(nombre):
    return "video" if Path(nombre).suffix.lower() in EXTENSIONES_VIDEO else "imagen"


def _obtener_promocion(coleccion, pk):
    try:
        object_id = ObjectId(pk)
    except (InvalidId, TypeError):
        raise Http404("Promoción no encontrada") from None
    promocion = coleccion.find_one({"_id": object_id})
    if promocion is None:
        raise Http404("Promoción no encontrada")
    return promocion


def _guardar_archivo(archivo):
    extension = Path(archivo.name).suffix.lower()
    ruta = default_storage.save(f"promociones/{uuid4().hex}{extension}", archivo)
    return ruta, _ruta_publica(ruta)


def _limpiar_archivo(ruta):
    if ruta:
        try:
            default_storage.delete(ruta)
        except Exception:
            logger.warning("No se pudo eliminar el archivo de promoción %s", ruta, exc_info=True)


@rol_requerido(ADMIN)
def lista_promociones(request):
    db = get_db()
    promociones = []
    mongo_disponible = db is not None
    if mongo_disponible:
        try:
            promociones = list(db[COLECCION].find().sort([("orden", 1), ("titulo", 1)]))
            for promocion in promociones:
                promocion["id"] = str(promocion["_id"])
        except PyMongoError:
            logger.exception("No se pudieron consultar las promociones de pantalla")
            mongo_disponible = False
    if not mongo_disponible:
        messages.warning(request, "MongoDB no está disponible; no se pudieron cargar las promociones.")
    return render(
        request,
        "pantalla/promociones.html",
        {"promociones": promociones, "mongo_disponible": mongo_disponible},
    )


@rol_requerido(ADMIN)
def editar_promocion(request, pk=None):
    db = get_db()
    if db is None:
        messages.error(request, "MongoDB no está disponible. No se guardaron cambios.")
        return redirect("pantalla:pantalla_admin:promociones_lista")

    coleccion = db[COLECCION]
    promocion = _obtener_promocion(coleccion, pk) if pk else None
    inicial = {}
    if promocion:
        inicial = {
            "titulo": promocion.get("titulo", ""),
            "duracion_segundos": promocion.get("duracion_segundos", 10),
            "orden": promocion.get("orden", 0),
            "activo": promocion.get("activo", True),
        }

    form = PromocionForm(
        request.POST or None,
        request.FILES or None,
        initial=inicial,
        archivo_requerido=promocion is None,
    )
    if request.method == "POST" and form.is_valid():
        nuevo_archivo = form.cleaned_data["archivo"]
        nueva_ruta = None
        try:
            datos = {
                "titulo": form.cleaned_data["titulo"],
                "duracion_segundos": form.cleaned_data["duracion_segundos"],
                "orden": form.cleaned_data["orden"],
                "activo": form.cleaned_data["activo"],
            }
            if nuevo_archivo:
                nueva_ruta, url = _guardar_archivo(nuevo_archivo)
                datos.update({"tipo_archivo": _tipo_archivo(nuevo_archivo.name), "ruta_archivo": url})
            if promocion:
                resultado = coleccion.update_one({"_id": promocion["_id"]}, {"$set": datos})
                if resultado.matched_count != 1:
                    raise PyMongoError("La promoción ya no existe.")
                if nueva_ruta:
                    _limpiar_archivo(_ruta_storage_desde_url(promocion.get("ruta_archivo")))
                mensaje = "Promoción actualizada."
            else:
                datos["_id"] = ObjectId()
                coleccion.insert_one(datos)
                nueva_ruta = None
                mensaje = "Promoción creada."
        except PyMongoError:
            _limpiar_archivo(nueva_ruta)
            logger.exception("No se pudo guardar la promoción de pantalla")
            messages.error(request, "No se pudo guardar en MongoDB; revisa la conexión e inténtalo de nuevo.")
        else:
            messages.success(request, mensaje)
            return redirect("pantalla:pantalla_admin:promociones_lista")

    return render(request, "pantalla/promocion_form.html", {"form": form, "promocion": promocion})


@rol_requerido(ADMIN)
@require_POST
def alternar_promocion(request, pk):
    db = get_db()
    if db is None:
        messages.error(request, "MongoDB no está disponible. No se guardaron cambios.")
        return redirect("pantalla:pantalla_admin:promociones_lista")
    coleccion = db[COLECCION]
    promocion = _obtener_promocion(coleccion, pk)
    nuevo_estado = not promocion.get("activo", False)
    try:
        coleccion.update_one({"_id": promocion["_id"]}, {"$set": {"activo": nuevo_estado}})
    except PyMongoError:
        logger.exception("No se pudo cambiar el estado de la promoción")
        messages.error(request, "No se pudo actualizar la promoción en MongoDB.")
    else:
        messages.success(request, "Promoción activada." if nuevo_estado else "Promoción desactivada.")
    return redirect("pantalla:pantalla_admin:promociones_lista")


@rol_requerido(ADMIN)
@require_POST
def eliminar_promocion(request, pk):
    db = get_db()
    if db is None:
        messages.error(request, "MongoDB no está disponible. No se eliminó la promoción.")
        return redirect("pantalla:pantalla_admin:promociones_lista")
    coleccion = db[COLECCION]
    promocion = _obtener_promocion(coleccion, pk)
    try:
        coleccion.delete_one({"_id": promocion["_id"]})
    except PyMongoError:
        logger.exception("No se pudo eliminar la promoción")
        messages.error(request, "No se pudo eliminar la promoción de MongoDB.")
    else:
        _limpiar_archivo(_ruta_storage_desde_url(promocion.get("ruta_archivo")))
        messages.success(request, "Promoción eliminada.")
    return redirect("pantalla:pantalla_admin:promociones_lista")
