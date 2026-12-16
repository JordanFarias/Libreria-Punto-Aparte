from .base import *  # noqa: F401,F403

DEBUG = os.getenv("DEBUG", "True").lower() in ("true", "1", "yes")  # noqa: F405