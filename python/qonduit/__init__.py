"""Qonduit client for Python: writing a module for the Qonduit host (protocol.md).

Python standard library only (3.8+). Main parts:
    connect(app)            connection to the host -> Host
    Host.window(id, title)  a window -> Window (add, on_click..., show)
    Host.run()              the event loop
    ui                      components (label, button, text_input, table, qml...)
"""
from . import ui
from .client import (PROTOCOL_VERSION, Event, HandshakeError, Host, HostUnavailable, Window, connect,
                     connect_with_retry, default_socket)

__all__ = ["ui", "PROTOCOL_VERSION", "Event", "HandshakeError", "Host", "HostUnavailable", "Window", "connect",
           "connect_with_retry", "default_socket"]
