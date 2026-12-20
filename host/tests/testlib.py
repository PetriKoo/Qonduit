"""Shared helpers of the Qonduit tests: results, a client and starting the host (offscreen)."""
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))   # Qonduit's root (host/tests -> ../..)
QONDUIT = ROOT
# The host's resource folder in the tests (--spec-dir): logo, default QMLs and icons. The test material is the example application
# PKDesktop's spec/ folder; QONDUIT_TEST_SPEC changes it.
SPEC = os.environ.get("QONDUIT_TEST_SPEC", os.path.join(ROOT, "examples", "pkdesktop", "spec"))
HOST = os.environ.get("QONDUIT_BIN", os.path.join(QONDUIT, "host", "build", "qonduit-host"))
QONDUIT_JAR = os.path.join(QONDUIT, "java", "dist", "qonduit.jar")   # the Java client and examples (ant -f build.xml jar)


class Results:
    def __init__(self):
        self.passed = 0
        self.failed = 0

    def check(self, ok, name, detail=""):
        if ok:
            self.passed += 1
        else:
            self.failed += 1
            print(f"FAIL {name} {detail}")

    def summary(self):
        print(f"{self.passed} passed, {self.failed} failed")
        return 1 if self.failed else 0


class Client:
    def __init__(self, path):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(path)
        self.sock.settimeout(3)
        self.buf = b""

    def send(self, obj):
        self.sock.sendall(json.dumps(obj).encode() + b"\n")

    def send_raw(self, data):
        self.sock.sendall(data)

    def recv(self, timeout=3):
        """The next message, or None on a timeout or if the connection closed."""
        self.sock.settimeout(timeout)
        while b"\n" not in self.buf:
            try:
                chunk = self.sock.recv(65536)
            except (socket.timeout, ConnectionResetError):
                return None
            if not chunk:
                return None
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return json.loads(line)

    def expect(self, event, timeout=3):
        end = time.time() + timeout
        while time.time() < end:
            m = self.recv(max(0.1, end - time.time()))
            if m is None:
                return None
            if m.get("event") == event:
                return m
        return None

    def hello(self, app="test"):
        self.send({"action": "hello", "protocol_version": "2.0", "app": app, "title": app})
        w = self.expect("welcome")
        # The icon pane's QML (as the PKDesktop module sends it): the tests use it by default; PKTEST_ICONPANE=0 runs the host with its fallback drawing
        if w and os.environ.get("PKTEST_ICONPANE", "1") == "1" and getattr(self, "iconpane", True):
            with open(os.path.join(SPEC, "qml", "iconpane.qml"), encoding="utf-8") as f:
                self.send({"action": "set_shell_qml", "target": "iconpane", "source": f.read()})
        return w

    def state(self):
        self.send({"action": "debug_state"})
        return self.expect("debug_state")["windows"]




def qml_get(c, cid, window, target, obj, prop):
    """A property of a QML component's item (objectName); None if the item is not found."""
    c.send({"action": "debug_qml", "client_id": cid, "window_id": window, "target_id": target, "object": obj, "property": prop})
    while True:
        m = c.recv(3)
        if m is None:
            return None
        if m["event"] == "debug_qml":
            return m["value"]
        if m["event"] == "error":
            return None


def login_state(c):
    """The state of the module's login screen (a QML full-screen view): visible, mode (login/create), error, client_id and the fields' texts (`widgets`)."""
    c.send({"action": "debug_state"})
    st = c.expect("debug_state")
    win = [w for w in st["windows"] if w["window_id"] == "login" and w.get("screen")]
    if not win:
        return {"visible": False, "mode": "", "error": "", "client_id": None, "widgets": {}}
    cid = win[0]["client_id"]
    g = lambda obj, prop: qml_get(c, cid, "login", "ui", obj, prop)
    widgets = {"submit": g("submit", "text"), "error": g("error", "text"), "username": g("username", "text"), "password": g("password", "text"),
               "shutdown": g("shutdown", "text")}
    confirm_visible = g("confirm", "visible")
    if confirm_visible:
        widgets["confirm"] = g("confirm", "text")
    if g("toggle", "visible"):
        widgets["toggle"] = g("toggle", "text")
    return {"visible": True, "mode": "create" if confirm_visible else "login", "error": widgets["error"] or "", "client_id": cid, "widgets": widgets}


def login_do(c, mode, username, password, confirm="", timeout=8):
    """As if the user filled in the login screen (QML) and pressed the button."""
    def invoke(cid, obj):
        c.send({"action": "debug_qml_invoke", "client_id": cid, "window_id": "login", "target_id": "ui", "object": obj, "method": "click"})

    def setter(cid, obj, text):
        c.send({"action": "debug_qml_set", "client_id": cid, "window_id": "login", "target_id": "ui", "object": obj, "property": "text", "value": text})

    end = time.time() + timeout
    while time.time() < end:
        ls = login_state(c)
        if ls["visible"] and "toggle" in ls["widgets"] and ls["mode"] != mode:
            invoke(ls["client_id"], "toggle")
            time.sleep(0.5)
            continue
        if ls["visible"] and ls["mode"] == mode:
            if ls["error"]:
                time.sleep(1.2)   # the button is disabled for a moment after a wrong attempt (login.retry_delay)
            break
        time.sleep(0.1)
    else:
        return False
    cid = ls["client_id"]
    for obj, text in [("username", username), ("password", password)] + ([("confirm", confirm)] if mode == "create" else []):
        setter(cid, obj, text)
    invoke(cid, "submit")
    return True


def dialogs(c, cid):
    """The module's open QML windows (dialogs and questions): a list of {id, text, input} (input = whether it has a text field)."""
    c.send({"action": "debug_state"})
    ids = [w["window_id"] for w in c.expect("debug_state")["windows"] if w["client_id"] == cid and w["window_id"].startswith("dialog-")]
    out = []
    for wid in ids:
        out.append({"id": wid, "text": qml_get(c, cid, wid, "ui", "message", "text") or "", "input": bool(qml_get(c, cid, wid, "ui", "input", "visible"))})
    return out


ANSWERED = set()   # windows already answered (closing takes a moment, and they must not be answered twice)


def dialog_wait(c, cid, want_input, timeout=8):
    """Waits for a question (want_input) or message window; returns its data or None."""
    end = time.time() + timeout
    while time.time() < end:
        for d in dialogs(c, cid):
            if d["input"] == want_input and (cid, d["id"]) not in ANSWERED:
                return d
        time.sleep(0.1)
    return None


def dialog_click(c, cid, wid, button):
    ANSWERED.add((cid, wid))
    c.send({"action": "debug_qml_invoke", "client_id": cid, "window_id": wid, "target_id": "ui", "object": "btn:" + button, "method": "click"})


def dialog_answer(c, cid, value):
    """Answers a question like the user: text + OK, or None = Cancel. Returns False if no question appeared."""
    d = dialog_wait(c, cid, True)
    if d is None:
        return False
    if value is None:
        dialog_click(c, cid, d["id"], "cancel")
    else:
        c.send({"action": "debug_qml_type", "client_id": cid, "window_id": d["id"], "target_id": "ui", "object": "input", "text": value})
        dialog_click(c, cid, d["id"], "ok")
    return True


def dialog_press(c, cid, button):
    """Presses a message/question window's button (ok, yes, no, cancel). Returns False if no window appeared."""
    d = dialog_wait(c, cid, False)
    if d is None:
        return False
    dialog_click(c, cid, d["id"], button)
    return True


@contextmanager
def running_host(bus=None, extra_env=None):
    """Starts the host without a display; gives (socket path, cache directory, run directory)."""
    run = tempfile.mkdtemp(prefix="pkt")      # a short path: a Unix socket's path has a limit of 108 characters
    os.chmod(run, 0o700)
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_RUNTIME_DIR=run, QONDUIT_TRAY="1" if bus else "0")
    if bus:
        env["DBUS_SESSION_BUS_ADDRESS"] = bus   # a bus of its own: the test does not touch the user's session
    env.update(extra_env or {})
    proc = subprocess.Popen([HOST, "--windowed", "--no-splash", "--allow-debug", "--spec-dir", os.path.join(SPEC)],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    sock_path = os.path.join(run, "qonduit", "qonduit.sock")
    try:
        for _ in range(50):
            if os.path.exists(sock_path):
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("The host did not start: " + proc.stderr.read().decode())
        yield sock_path, os.path.join(run, "qonduit", "cache"), run
    finally:
        proc.terminate()
        try:
            proc.wait(3)
        except subprocess.TimeoutExpired:
            proc.kill()
        err = proc.stderr.read().decode()
        warnings = [l for l in err.splitlines() if "Warning" in l or "QObject" in l or "QSql" in l or "Qt:" in l and "Session" not in l]
        if warnings:
            print("The host's warnings:\n  " + "\n  ".join(warnings[:10]))
        shutil.rmtree(run, ignore_errors=True)
