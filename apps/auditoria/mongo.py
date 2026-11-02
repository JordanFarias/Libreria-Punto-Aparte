"""
Conexión a MongoDB para auditoría y promociones de pantalla.
"""
import logging

from django.conf import settings
from pymongo import MongoClient
from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)

_client = None


def get_client():
    """Retorna la instancia del cliente MongoClient con timeouts cortos."""
    global _client
    if _client is None:
        _client = MongoClient(
            settings.MONGO_URI,
            serverSelectionTimeoutMS=1500,
            connectTimeoutMS=1500,
        )
    return _client


def get_db():
    """
    Retorna la base de datos de MongoDB o None si no hay conexión disponible.
    No lanza excepciones no controladas.
    """
    try:
        client = get_client()
        # Ping rápido para verificar conectividad
        client.admin.command("ping")
        return client[settings.MONGO_DB_NAME]
    except (PyMongoError, Exception) as exc:
        logger.warning("MongoDB no disponible: %s", exc)
        return None


def reiniciar_conexion():
    """Utilidad para reiniciar el cliente (usado en pruebas y reconexiones)."""
    global _client
    if _client:
        try:
            _client.close()
        except Exception:
            pass
    _client = None
