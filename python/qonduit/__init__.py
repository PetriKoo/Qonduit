"""Qonduit-asiakas Pythonille: moduulin kirjoittaminen Qonduit-isännälle (protocol.md).

Vain Pythonin standardikirjasto (3.8+). Pääosat:
    connect(app)            yhteys isäntään -> Host
    Host.window(id, title)  ikkuna -> Window (add, on_click..., show)
    Host.run()              tapahtumasilmukka
    ui                      komponentit (label, button, text_input, table, qml...)
"""
from . import ui
from .client import (PROTOCOL_VERSION, Event, HandshakeError, Host, HostUnavailable, Window, connect,
                     connect_with_retry, default_socket)

__all__ = ["ui", "PROTOCOL_VERSION", "Event", "HandshakeError", "Host", "HostUnavailable", "Window", "connect",
           "connect_with_retry", "default_socket"]
