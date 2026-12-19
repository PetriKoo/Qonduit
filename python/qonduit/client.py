"""Yhteys Qonduit-isäntään (protocol.md): kättely, komennot, ikkunat ja tapahtumasilmukka.

    import qonduit
    from qonduit import ui

    with qonduit.connect("Hei") as host:
        win = host.window("main", "Hei maailma").size(320, 160)
        win.add(ui.label("Hei maailma!", id="greeting"), ui.button("hello", "Paina minua"))

        @win.on_click("hello")
        def clicked(event):
            win.set_text("greeting", "Painettu!")

        win.on_close(host.stop)
        win.show()
        host.run()
"""
import inspect
import itertools
import json
import os
import socket
import sys
import threading
import time

from . import ui

PROTOCOL_VERSION = "2.14"

__all__ = ["PROTOCOL_VERSION", "HostUnavailable", "HandshakeError", "default_socket", "connect", "connect_with_retry",
           "Host", "Window", "Event"]


class HostUnavailable(ConnectionError):
    """Isäntään ei saatu yhteyttä (isäntä ei ole käynnissä tai socket on väärä)."""


class HandshakeError(ConnectionError):
    """Isäntä hylkäsi kättelyn (esim. eri pääversio)."""


def default_socket():
    """Socketin oletuspolku: ympäristömuuttuja QONDUIT_SOCKET, muuten $XDG_RUNTIME_DIR/qonduit/qonduit.sock."""
    env = os.environ.get("QONDUIT_SOCKET")
    if env:
        return env
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid()
    return os.path.join(runtime, "qonduit", "qonduit.sock")


def connect(app, title=None, socket_path=None):
    """Yhdistää isäntään ja kättelee. Palauttaa Host-olion (käytä with-lauseessa tai kutsu close())."""
    path = socket_path or default_socket()
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.connect(path)
    except OSError as ex:
        s.close()
        raise HostUnavailable("Qonduitiin ei saatu yhteyttä (%s). Onko isäntä käynnissä? %s" % (path, ex)) from ex
    host = Host(s)
    host.send({"action": "hello", "protocol_version": PROTOCOL_VERSION, "app": app, "title": title or app})
    reply = host._read()
    if reply is None or reply.get("event") != "welcome":
        host.close()
        msg = reply.get("message") if reply else "isäntä katkaisi yhteyden"
        raise HandshakeError("Kättely epäonnistui: %s" % msg)
    host.client_id = reply.get("client_id")
    host.cache_dir = reply.get("cache_dir", "")
    host.host_info = reply.get("host", {})
    host.host_protocol = reply.get("protocol_version", "")
    return host


def connect_with_retry(app, timeout=10.0, title=None, socket_path=None):
    """Kuten connect, mutta yrittää uudelleen, kunnes isäntä vastaa tai aika loppuu (esim. isännän käynnistyessä)."""
    end = time.monotonic() + timeout
    while True:
        try:
            return connect(app, title, socket_path)
        except HostUnavailable:
            if time.monotonic() >= end:
                raise
            time.sleep(0.2)


class Event:
    """Käyttäjän toiminta ikkunassa (user_action, protocol.md luku 3.4)."""

    def __init__(self, raw):
        self.raw = raw
        self.window_id = raw.get("window_id")
        self.target_id = raw.get("target_id")
        self.action_type = raw.get("action_type")
        self.form_state = raw.get("form_state") or {}

    def text(self, id):
        """Syöttökentän teksti form_statesta ("" jos puuttuu)."""
        v = self.form_state.get(id)
        return "" if v is None else str(v)

    def bool(self, id):
        """Valintaruudun tila form_statesta."""
        return self.form_state.get(id) is True

    @property
    def value(self):
        """Tapahtuman arvo (text_submitted, checkbox_toggled, selection_changed, qml_event...)."""
        return self.raw.get("value")

    @property
    def row(self):
        """Taulukon rivi sanakirjana sarake -> arvo (table_row_activated, table_selection_changed)."""
        return {k: ("" if v is None else str(v)) for k, v in (self.raw.get("row") or {}).items()}

    @property
    def row_index(self):
        return int(self.raw.get("row_index", -1))

    def __repr__(self):
        return "Event(%s %s/%s)" % (self.action_type, self.window_id, self.target_id)


class Host:
    """Yhteys isäntään. Luo connect()-funktiolla. Käsittelijät ajetaan run()-silmukan säikeessä; send() on säieturvallinen."""

    def __init__(self, sock):
        self._sock = sock
        self._in = sock.makefile("rb")
        self._lock = threading.Lock()
        self._windows = {}
        self._replies = {}            # message_id / prompt_id -> käsittelijä
        self._handlers = {}           # event -> [käsittelijä]
        self._ids = itertools.count(1)
        self._stopped = False
        self._on_error = lambda code, message, raw: print("Qonduit-virhe: %s: %s" % (code, message), file=sys.stderr)
        self.client_id = None
        self.cache_dir = ""
        self.host_info = {}
        self.host_protocol = ""

    # --- yhteys ---

    def send(self, message):
        """Lähettää komennon (yksi JSON-rivi)."""
        data = (json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        with self._lock:
            try:
                self._sock.sendall(data)
            except OSError as ex:
                raise ConnectionError("Yhteys isäntään katkesi") from ex

    def run(self):
        """Käsittelee tapahtumia, kunnes yhteys päättyy, isäntä sulkeutuu (shutdown) tai stop() kutsutaan."""
        while True:
            try:
                m = self._read()
            except (OSError, ValueError):
                if self._stopped:
                    return
                raise
            if m is None:
                return
            if self._dispatch(m) is False:
                return

    def stop(self):
        """Lopettaa moduulin siististi: run() palaa. Turvallinen kutsua käsittelijästä."""
        self._stopped = True
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def close(self):
        self._stopped = True
        try:
            self._in.close()
        finally:
            self._sock.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    # --- ikkunat ja kysymykset ---

    def window(self, id, title):
        """Uusi ikkuna; luodaan isäntään vasta Window.show()-kutsulla."""
        return Window(self, id, title)

    def message_box(self, title, text, kind="info", buttons=("ok",), on_result=None):
        """Viestiruutu (kind: info, question, warning, error); on_result saa painetun napin (ok, cancel, yes, no)."""
        mid = "m%d" % next(self._ids)
        if on_result:
            self._replies[mid] = on_result
        self.send({"action": "message_box", "message_id": mid, "title": title, "text": text, "kind": kind,
                   "buttons": list(buttons)})
        return mid

    def prompt(self, title, text, default="", on_result=None):
        """Tekstikysymys; on_result saa vastauksen tai None, jos käyttäjä perui."""
        pid = "p%d" % next(self._ids)
        if on_result:
            self._replies[pid] = on_result
        self.send({"action": "prompt", "prompt_id": pid, "title": title, "text": text, "default": default or ""})
        return pid

    def request_shutdown(self, confirm=True):
        """Pyytää sammuttamaan työpöydän (confirm: näytä varmistus)."""
        self.send({"action": "request_shutdown", "confirm": confirm})

    # --- muut tapahtumat ---

    def on(self, event, handler=None):
        """Käsittelijä mille tahansa isännän tapahtumalle (esim. item_open, wm_window, theme...); saa viestin sanakirjana.
        Voi käyttää myös dekoraattorina: @host.on("item_open")."""
        def register(h):
            self._handlers.setdefault(event, []).append(h)
            return h
        return register(handler) if handler else register

    def on_error(self, handler):
        """Isännän virheilmoitukset: handler(code, message, raw). Oletus tulostaa stderriin."""
        self._on_error = handler
        return handler

    # --- sisäinen ---

    def _read(self):
        line = self._in.readline()
        while line and not line.strip():
            line = self._in.readline()
        if not line:
            return None
        return json.loads(line.decode("utf-8"))

    def _dispatch(self, m):
        event = m.get("event")
        if event == "user_action":
            w = self._windows.get(m.get("window_id"))
            if w:
                w._dispatch(Event(m))
        elif event == "window_closed":
            w = self._windows.pop(m.get("window_id"), None)
            if w:
                w._closed_by_user(m.get("reason", "user"))
        elif event == "message_box_result":
            h = self._replies.pop(m.get("message_id"), None)
            if h:
                h(m.get("button"))
        elif event == "prompt_result":
            h = self._replies.pop(m.get("prompt_id"), None)
            if h:
                h(m.get("value"))
        elif event == "error":
            self._on_error(m.get("code"), m.get("message"), m)
        for h in self._handlers.get(event, []):
            h(m)
        return event != "shutdown"   # isäntä sulkeutuu: run() palaa

    def _register(self, w):
        self._windows[w.id] = w

    def _unregister(self, w):
        self._windows.pop(w.id, None)


class Window:
    """Moduulin ikkuna. Rakenna size/add-kutsuilla, liitä käsittelijät ja kutsu show()."""

    def __init__(self, host, id, title):
        self.host = host
        self.id = id
        self.title = title
        self.width, self.height = 640, 480
        self._layout = "vbox"
        self._center = False
        self._components = []
        self._handlers = {}
        self._on_close = []
        self.shown = False

    # --- rakentaminen ---

    def size(self, width, height):
        self.width, self.height = width, height
        return self

    def center(self, center=True):
        """Avautuu työpöytäalueen keskelle (esim. valintaikkunat)."""
        self._center = center
        return self

    def layout(self, layout):
        """vbox (oletus) tai hbox."""
        self._layout = layout
        return self

    def add(self, *components):
        self._components.extend(components)
        return self

    def show(self):
        """Luo ikkunan isäntään."""
        m = {"action": "create_window", "window_id": self.id, "title": self.title, "width": self.width,
             "height": self.height, "layout": self._layout, "components": self._components}
        if self._center:
            m["center"] = True
        self.host._register(self)
        self.host.send(m)
        self.shown = True
        return self

    # --- tapahtumat (kaikki käyvät myös dekoraattoreina: @win.on_click("ok")) ---

    def on(self, action_type, target_id, handler=None):
        """Käsittelijä tietyn tyyppiselle tapahtumalle tietystä komponentista; handler(event)."""
        def register(h):
            self._handlers[(action_type, target_id)] = h
            return h
        return register(handler) if handler else register

    def on_click(self, button_id, handler=None):
        return self.on("button_click", button_id, handler)

    def on_submit(self, input_id, handler=None):
        """Enter tekstikentässä."""
        return self.on("text_submitted", input_id, handler)

    def on_change(self, input_id, handler=None):
        """Tekstin muutos (komponentissa notify_changes=True)."""
        return self.on("text_changed", input_id, handler)

    def on_toggle(self, checkbox_id, handler=None):
        return self.on("checkbox_toggled", checkbox_id, handler)

    def on_select(self, combo_id, handler=None):
        return self.on("selection_changed", combo_id, handler)

    def on_row_activated(self, table_id, handler=None):
        """Taulukon rivi kaksoisklikattu tai Enter."""
        return self.on("table_row_activated", table_id, handler)

    def on_row_selected(self, table_id, handler=None):
        return self.on("table_selection_changed", table_id, handler)

    def on_qml_event(self, qml_id, handler=None):
        """QML:n host.send(nimi, arvo): handler(nimi, arvo)."""
        def register(h):
            self.on("qml_event", qml_id, lambda e: h(e.raw.get("name"), e.value))
            return h
        return register(handler) if handler else register

    def on_qml_error(self, qml_id, handler=None):
        """QML:n ajonaikainen virhe: handler(viesti)."""
        def register(h):
            self.on("qml_error", qml_id, lambda e: h(e.raw.get("message")))
            return h
        return register(handler) if handler else register

    def on_close(self, handler=None):
        """Ajetaan, kun käyttäjä sulkee ikkunan; handler() tai handler(reason)."""
        def register(h):
            self._on_close.append(h)
            return h
        return register(handler) if handler else register

    # --- komennot ---

    def set(self, target_id, property, value):
        """Asettaa komponentin ominaisuuden (text, checked, items, selected, enabled, visible, tooltip, focus, data...)."""
        self._command("set_property", target_id=target_id, property=property, value=value)

    def set_text(self, target_id, text):
        self.set(target_id, "text", text)

    def set_enabled(self, target_id, enabled):
        self.set(target_id, "enabled", enabled)

    def focus(self, target_id):
        self.set(target_id, "focus", True)

    def set_title(self, title):
        self.title = title
        if self.shown:
            self._command("set_title", title=title)

    def set_table(self, table_id, columns, rows):
        """Vaihtaa pienen taulukon sisällön."""
        self._command("set_table", target_id=table_id, data_source=ui.inline_source(columns, rows))

    def set_sqlite_table(self, table_id, file, query):
        """Vaihtaa taulukon SQLite-lähteeksi (tiedosto isännän välimuistikansiossa)."""
        self._command("set_table", target_id=table_id, data_source=ui.sqlite_source(file, query))

    def refresh_table(self, table_id):
        """Ajaa SQLite-taulukon kyselyn uudelleen."""
        self._command("refresh_table", target_id=table_id)

    def set_qml_data(self, qml_id, data=None, **values):
        """Päivittää QML:n host.data-arvoja: annetut avaimet muuttuvat, muut säilyvät, None poistaa avaimen."""
        merged = dict(data or {}, **values)
        self.set(qml_id, "data", merged)

    def set_qml(self, qml_id, source):
        """Korvaa QML-komponentin lähdekoodin."""
        self.set(qml_id, "source", source)

    def close(self):
        """Sulkee ikkunan."""
        if self.shown:
            self._command("close_window")
        self.shown = False
        self.host._unregister(self)

    # --- sisäinen ---

    def _command(self, action, **fields):
        m = {"action": action, "window_id": self.id}
        m.update(fields)
        self.host.send(m)

    def _dispatch(self, event):
        h = self._handlers.get((event.action_type, event.target_id))
        if h:
            h(event)

    def _closed_by_user(self, reason):
        self.shown = False
        for h in self._on_close:
            h(reason) if _accepts_argument(h) else h()


def _accepts_argument(fn):
    """Ottaako käsittelijä yhden argumentin (on_close: handler() tai handler(reason))."""
    try:
        params = inspect.signature(fn).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL) for p in params)
