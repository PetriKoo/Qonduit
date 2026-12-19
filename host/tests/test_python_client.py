#!/usr/bin/env python3
"""Python-asiakas (python/qonduit) ja sen esimerkit oikeaa isäntää vasten: hello.py (painike päivittää tekstin, sulkeminen
päättää moduulin) ja inventory.py (SQLite-taulukko välimuistikansiossa, haku, rivin avaus omaan ikkunaan). Lisäksi kirjaston
suora käyttö: kättely, viestiruutu, kysymys, virheet ja shutdown.

Käyttö (projektin juuresta):  python3 host/tests/test_python_client.py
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
    """Testin oma yhteys: näkee muiden moduulien ikkunat debug-komennoilla."""

    def __init__(self, sock):
        self.c = Client(sock)
        self.me = self.c.hello("testi")["client_id"]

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
    check(not err, name + ": ei virheitä stderrissä", err[-300:])
    if err:
        print(name + " stderr:\n  " + "\n  ".join(err.splitlines()[-12:]))


def test_hello(sock):
    o = Observer(sock)
    mod = start(sock, "hello.py")
    try:
        w = wait(o.windows, 10)
        check(len(w) == 1 and w[0]["window_id"] == "main" and w[0]["title"] == "Hei Python", "hello: ikkuna ilmestyy otsikolla", w)
        if not w:
            return
        M = w[0]["client_id"]
        check(o.texts(M, "main") == {"greeting": "Hei maailma!", "hello": "Paina minua"}, "hello: alkuteksti ja painike", o.texts(M, "main"))
        for n in (1, 2):
            o.send(action="debug_click", client_id=M, window_id="main", target_id="hello")
            ok = wait(lambda: o.texts(M, "main").get("greeting") == "Painettu %d kertaa" % n, 5)
            check(ok, "hello: painallus %d päivittää tekstin" % n, o.texts(M, "main"))
        o.send(action="debug_close_window", client_id=M, window_id="main")
        try:
            code = mod.wait(8)
        except subprocess.TimeoutExpired:
            code = None
        check(code == 0, "hello: ikkunan sulkeminen päättää moduulin siististi", code)
        check(not o.windows(), "hello: ikkuna on poissa")
    finally:
        finish(mod, "hello.py")


def test_inventory(sock, cache):
    o = Observer(sock)
    mod = start(sock, "inventory.py", "5000")
    try:
        w = wait(lambda: [x for x in o.windows() if x["window_id"] == "main"], 10)
        check(w and w[0]["title"] == "Varasto (Python)", "varasto: ikkuna ilmestyy", w)
        if not w:
            return
        M = w[0]["client_id"]
        check(wait(lambda: o.texts(M, "main").get("status") == "5000 tuotetta"), "varasto: kaikki tuotteet näkyvät", o.texts(M, "main"))
        files = [f for f in os.listdir(cache) if f.startswith("varasto-")]
        check(len(files) == 1, "varasto: taulukko on SQLite-tiedosto välimuistikansiossa", files)

        o.send(action="debug_type", client_id=M, window_id="main", target_id="query", text="vasara 1")
        o.send(action="debug_click", client_id=M, window_id="main", target_id="search")
        # "Vasara 1", "Vasara 10".."Vasara 19", "Vasara 100".."Vasara 199", "Vasara 1000".. (koodista ei osumia)
        expected = sum(1 for i in range(5000) if i % 10 == 1 and str(1 + i // 10).startswith("1"))
        check(wait(lambda: o.texts(M, "main").get("status") == "%d tuotetta" % expected), "varasto: haku rajaa tulokset",
              (o.texts(M, "main"), expected))
        files = wait(lambda: [f for f in os.listdir(cache) if f.startswith("varasto-")] if len(
            [f for f in os.listdir(cache) if f.startswith("varasto-")]) == 1 else None, 3)
        check(files and files[0].endswith("-2.sqlite"), "varasto: haku kirjoittaa uuden tiedoston ja poistaa vanhan", files)

        o.send(action="debug_activate_row", client_id=M, window_id="main", target_id="results", row=0)
        d = wait(lambda: [x for x in o.windows() if x["window_id"].startswith("tuote-")], 5)
        check(d and d[0]["title"] == "Vasara 1" and d[0]["window_id"] == "tuote-100001", "varasto: rivin avaus näyttää tuotteen", d)
        if d:
            o.send(action="debug_click", client_id=M, window_id=d[0]["window_id"], target_id="close")
            check(wait(lambda: not [x for x in o.windows() if x["window_id"].startswith("tuote-")], 5), "varasto: tuoteikkunan Sulje")

        o.send(action="debug_close_window", client_id=M, window_id="main")
        try:
            code = mod.wait(8)
        except subprocess.TimeoutExpired:
            code = None
        check(code == 0, "varasto: pääikkunan sulkeminen päättää moduulin", code)
        check(not [f for f in os.listdir(cache) if f.startswith("varasto-")], "varasto: välimuistitiedosto siivotaan lopuksi")
    finally:
        finish(mod, "inventory.py")


def test_library(sock):
    """Kirjaston suora käyttö samassa prosessissa: run() taustasäikeessä, isäntää ohjataan debug-yhteydellä."""
    o = Observer(sock)
    try:
        qonduit.connect("x", socket_path=sock + ".puuttuu")
        check(False, "kirjasto: puuttuva socket antaa HostUnavailable")
    except qonduit.HostUnavailable:
        check(True, "kirjasto: puuttuva socket antaa HostUnavailable")

    host = qonduit.connect("Kirjasto", socket_path=sock)
    check(host.client_id and host.cache_dir and host.host_protocol.startswith("2."), "kirjasto: kättely antaa client_id:n, cache_dir:n ja version",
          (host.client_id, host.cache_dir, host.host_protocol))
    got = {"errors": [], "box": None, "prompt": "ei", "submit": None, "closed": None, "shutdown": False}
    host.on_error(lambda code, msg, raw: got["errors"].append(code))
    host.on("shutdown", lambda m: got.__setitem__("shutdown", True))
    win = host.window("w", "Kirjasto").size(400, 300).add(
        ui.text_input("name", text="alku"),
        ui.combo_box("pick", ["a", "b"], selected="b"),
        ui.checkbox("ok", "Hyväksy", checked=True),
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
        check(wait(lambda: [x for x in o.windows() if x["client_id"] == cid]), "kirjasto: ikkuna luotu")
        win.set_text("name", "uusi")
        check(wait(lambda: o.texts(cid, "w").get("name") == "uusi"), "kirjasto: set_text", o.texts(cid, "w"))
        win.set("eiole", "text", "x")
        check(wait(lambda: got["errors"]), "kirjasto: virhe tulee on_error-käsittelijälle", got["errors"])

        host.message_box("Otsikko", "Kysymys?", "question", ("yes", "no"), lambda b: got.__setitem__("box", b))
        time.sleep(0.3)
        o.send(action="debug_answer_box", client_id=cid, button="no")
        check(wait(lambda: got["box"] == "no", 5), "kirjasto: viestiruudun vastaus", got["box"])

        host.prompt("Nimi", "Anna nimi:", "oletus", lambda v: got.__setitem__("prompt", v))
        time.sleep(0.3)
        o.send(action="debug_answer_prompt", client_id=cid, value="vastaus")
        check(wait(lambda: got["prompt"] == "vastaus", 5), "kirjasto: kysymyksen vastaus", got["prompt"])

        o.send(action="debug_close_window", client_id=cid, window_id="w")
        check(wait(lambda: got["closed"] == "user", 5), "kirjasto: on_close saa syyn", got["closed"])
    finally:
        host.stop()
        t.join(3)
        check(not t.is_alive(), "kirjasto: stop() päättää run()-silmukan")
        host.close()


def main():
    with running_host() as (sock, cache, run):
        test_hello(sock)
        test_inventory(sock, cache)
        test_library(sock)
    return R.summary()


sys.exit(main())
