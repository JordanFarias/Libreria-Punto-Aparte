"""Rutas WebSocket de la pantalla dual."""
from django.urls import path

from .consumers import CajeroConsumer, ClienteConsumer

websocket_urlpatterns = [
    path("ws/pantalla/cajero/", CajeroConsumer.as_asgi()),
    path("ws/pantalla/cliente/", ClienteConsumer.as_asgi()),
]
