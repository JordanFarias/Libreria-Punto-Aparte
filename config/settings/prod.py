import os
from urllib.parse import unquote, urlparse

from .base import *  # noqa: F401,F403

DEBUG = False

ALLOWED_HOSTS = [
    h.strip() for h in os.getenv("ALLOWED_HOSTS", ".onrender.com").split(",") if h.strip()
]

CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in os.getenv("CSRF_TRUSTED_ORIGINS", "https://*.onrender.com").split(",")
    if o.strip()
]

# Render entrega la conexión en DATABASE_URL
_db_url = os.getenv("DATABASE_URL", "").strip()
if _db_url:
    _u = urlparse(_db_url)
    DATABASES["default"] = {  # noqa: F405 - viene de base.py (import *)
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _u.path.lstrip("/"),
        "USER": unquote(_u.username or ""),
        "PASSWORD": unquote(_u.password or ""),
        "HOST": _u.hostname or "localhost",
        "PORT": str(_u.port or 5432),
    }

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Integración con el cotizador externo (se hereda de base.py, se deja explícito).
TOKEN_INTEGRACION = os.environ.get("TOKEN_INTEGRACION", "")
URL_COTIZADOR = os.environ.get(
    "URL_COTIZADOR", "https://libreria-analizador-api.yoposisi277.workers.dev"
)
