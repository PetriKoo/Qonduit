#!/usr/bin/env python3
"""The Python client (python/qonduit) and its examples against a real host: hello.py (the button updates the text, closing
ends the module) and inventory.py (an SQLite table in the cache directory, search, opening a row in its own window). Also the library's
direct use: handshake, message box, prompt, errors and shutdown.

Usage (from the project's root):  python3 host/tests/test_python_client.py
"""
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, running_host, Client, Results  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "python"))
import qonduit  # noqa: E402
from qonduit import ui  # noqa: E402

R = Results()
check = R.check
EXAMPLES = os.path.join(ROOT, "python", "examples")


def wait(cond, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        v = cond()
        if v:
            return v
        time.sleep(0.05)
    return cond()


class Observer:
    """The test's own connection: sees the other modules' windows with debug commands."""

    def __init__(self, sock):
        self.c = Client(sock)
        self.me = self.c.hello("test")["client_id"]

    def windows(self):
        self.c.send({"action": "debug_state"})
        return [w for w in self.c.expect("debug_state")["windows"] if w["client_id"] != self.me]

    def texts(self, cid, wid):
        self.c.send({"action": "debug_widgets", "client_id": cid, "window_id": wid})
        e = self.c.expect("debug_widgets")
        return e.get("widgets", {}) if e else {}

    def send(self, **m):
        self.c.send(m)


def start(sock, script, *args):
    return subprocess.Popen([sys.executable, os.path.join(EXAMPLES, script), *args], env=dict(os.environ, QONDUIT_SOCKET=sock),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def finish(mod, name):
    if mod.poll() is None:
        mod.kill()
        mod.wait()
    err = mod.stderr.read().decode().strip()
    check(not err, name + ": no errors in stderr", err[-300:])
    if err:
        print(name + " stderr:\n  " + "\n  ".join(err.splitlines()[-12:]))


def test_hello(sock):
    o = Observer(sock)
    mod = start(sock, "hello.py")
    try:
        w = wait(o.windows, 10)
        check(len(w) == 1 and w[0]["window_id"] == "main" and w[0]["title"] == "Hello Python", "hello: the window appears with its title", w)
        if not w:
            return
        M = w[0]["client_id"]
        check(o.texts(M, "main") == {"greeting": "Hello world!", "hello": "Press me"}, "hello: the initial text and the button", o.texts(M, "main"))
        for n in (1, 2):
            o.send(action="debug_click", client_id=M, window_id="main", target_id="hello")
            ok = wait(lambda: o.texts(M, "main").get("greeting") == "Pressed %d times" % n, 5)
            check(ok, "hello: press %d updates the text" % n, o.texts(M, "main"))
        o.send(action="debug_close_window", client_id=M, window_id="main")
        try:
            code = mod.wait(8)
        except subprocess.TimeoutExpired:
            code = None
        check(code == 0, "hello: closing the window ends the module cleanly", code)
        check(not o.windows(), "hello: the window is gone")
    finally:
        finish(mod, "hello.py")


def test_inventory(sock, cache):
    o = Observer(sock)
    mod = start(sock, "inventory.py", "5000")
    try:
        w = wait(lambda: [x for x in o.windows() if x["window_id"] == "main"], 10)
        check(w and w[0]["title"] == "Inventory (Python)", "inventory: the window appears", w)
        if not w:
            return
        M = w[0]["client_id"]
        check(wait(lambda: o.texts(M, "main").get("status") == "5000 products"), "inventory: all products show", o.texts(M, "main"))
        files = [f for f in os.listdir(cache) if f.startswith("inventory-")]
        check(len(files) == 1, "inventory: the table is an SQLite file in the cache directory", files)

        o.send(action="debug_type", client_id=M, window_id="main", target_id="query", text="hammer 1")
        o.send(action="debug_click", client_id=M, window_id="main", target_id="search")
        # "Hammer 1", "Hammer 10".."Hammer 19", "Hammer 100".."Hammer 199", "Hammer 1000".. (no hits from the code)
        expected = sum(1 for i in range(5000) if i % 10 == 1 and str(1 + i // 10).startswith("1"))
        check(wait(lambda: o.texts(M, "main").get("status") == "%d products" % expected), "inventory: search limits the results",
              (o.texts(M, "main"), expected))
        files = wait(lambda: [f for f in os.listdir(cache) if f.startswith("inventory-")] if len(
            [f for f in os.listdir(cache) if f.startswith("inventory-")]) == 1 else None, 3)
        check(files and files[0].endswith("-2.sqlite"), "inventory: search writes a new file and removes the old one", files)

        o.send(action="debug_activate_row", client_id=M, window_id="main", target_id="results", row=0)
        d = wait(lambda: [x for x in o.windows() if x["window_id"].startswith("product-")], 5)
        check(d and d[0]["title"] == "Hammer 1" and d[0]["window_id"] == "product-100001", "inventory: opening a row shows the product", d)
        if d:
            o.send(action="debug_click", client_id=M, window_id=d[0]["window_id"], target_id="close")
            check(wait(lambda: not [x for x in o.windows() if x["window_id"].startswith("product-")], 5), "inventory: the product window's Close")

        o.send(action="debug_close_window", client_id=M, window_id="main")
        try:
            code = mod.wait(8)
        except subprocess.TimeoutExpired:
            code = None
        check(code == 0, "inventory: closing the main window ends the module", code)
        check(not [f for f in os.listdir(cache) if f.startswith("inventory-")], "inventory: the cache file is cleaned up at the end")
    finally:
        finish(mod, "inventory.py")


def test_library(sock):
    """The library's direct use in the same process: run() in a background thread, the host is driven over a debug connection."""
    o = Observer(sock)
    try:
        qonduit.connect("x", socket_path=sock + ".missing")
        check(False, "library: a missing socket gives HostUnavailable")
    except qonduit.HostUnavailable:
        check(True, "library: a missing socket gives HostUnavailable")

    host = qonduit.connect("Library", socket_path=sock)
    check(host.client_id and host.cache_dir and host.host_protocol.startswith("2."), "library: the handshake gives client_id, cache_dir and the version",
          (host.client_id, host.cache_dir, host.host_protocol))
    got = {"errors": [], "box": None, "prompt": "none", "submit": None, "closed": None, "shutdown": False}
    host.on_error(lambda code, msg, raw: got["errors"].append(code))
    host.on("shutdown", lambda m: got.__setitem__("shutdown", True))
    win = host.window("w", "Library").size(400, 300).add(
        ui.text_input("name", text="start"),
        ui.combo_box("pick", ["a", "b"], selected="b"),
        ui.checkbox("ok", "Accept", checked=True),
        ui.table("t", ["A", "B"], [[1, None], ["x", 2.5]], stretch=1))

    @win.on_submit("name")
    def submitted(e):
        got["submit"] = (e.value, e.text("name"), e.text("pick"), e.bool("ok"))

    win.on_close(lambda reason: got.__setitem__("closed", reason))
    win.show()
    t = threading.Thread(target=host.run, daemon=True)
    t.start()
    try:
        cid = host.client_id
        check(wait(lambda: [x for x in o.windows() if x["client_id"] == cid]), "library: window created")
        win.set_text("name", "new")
        check(wait(lambda: o.texts(cid, "w").get("name") == "new"), "library: set_text", o.texts(cid, "w"))
        win.set("missing", "text", "x")
        check(wait(lambda: got["errors"]), "library: an error goes to the on_error handler", got["errors"])

        host.message_box("Title", "Question?", "question", ("yes", "no"), lambda b: got.__setitem__("box", b))
        time.sleep(0.3)
        o.send(action="debug_answer_box", client_id=cid, button="no")
        check(wait(lambda: got["box"] == "no", 5), "library: the message box's answer", got["box"])

        host.prompt("Name", "Enter a name:", "default", lambda v: got.__setitem__("prompt", v))
        time.sleep(0.3)
        o.send(action="debug_answer_prompt", client_id=cid, value="answer")
        check(wait(lambda: got["prompt"] == "answer", 5), "library: the prompt's answer", got["prompt"])

        o.send(action="debug_close_window", client_id=cid, window_id="w")
        check(wait(lambda: got["closed"] == "user", 5), "library: on_close gets the reason", got["closed"])
    finally:
        host.stop()
        t.join(3)
        check(not t.is_alive(), "library: stop() ends the run() loop")
        host.close()


def main():
    with running_host() as (sock, cache, run):
        test_hello(sock)
        test_inventory(sock, cache)
        test_library(sock)
    return R.summary()


sys.exit(main())
