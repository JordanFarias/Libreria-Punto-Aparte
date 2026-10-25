from django.conf import settings
from pymongo import MongoClient

_client = None

def get_db():
    global _client
    if _client is None:
        _client = MongoClient(settings.MONGO_URI, serverSelectionTimeoutMS=2000)
    return _client[settings.MONGO_DB_NAME]