#!/usr/bin/env python3
"""HelloWorld-esimerkki (qonduit/java/src/qonduit/demo/HelloWorld.java) oikeaa isäntää vasten: ikkuna ilmestyy, painike päivittää tekstin,
ikkunan sulkeminen päättää moduulin. Vaatii valmiiksi rakennetun jarin (ant -f qonduit/build.xml jar).

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_hello.py
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import QONDUIT_JAR, running_host, Client, Results

R = Results()
check = R.check
JAR = QONDUIT_JAR


def main():
    if not os.path.exists(JAR):
        print("Jar puuttuu (aja: ant -f qonduit/build.xml jar):", JAR)
        return 1
    with running_host() as (sock, cache, run):
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "qonduit.demo.HelloWorld"],
                               env=dict(os.environ, QONDUIT_SOCKET=sock), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            c = Client(sock)
            me = c.hello("testi")["client_id"]

            def windows():
                c.send({"action": "debug_state"})
                return [w for w in c.expect("debug_state")["windows"] if w["client_id"] != me]

            end = time.time() + 15
            w = []
            while time.time() < end and not w:
                w = windows()
                time.sleep(0.1)
            check(len(w) == 1 and w[0]["window_id"] == "main" and w[0]["title"] == "Hei maailma", "ikkuna ilmestyy otsikolla", w)
            M = w[0]["client_id"]

            def texts():
                c.send({"action": "debug_widgets", "client_id": M, "window_id": "main"})
                return c.expect("debug_widgets")["widgets"]

            check(texts() == {"greeting": "Hei maailma!", "hello": "Paina minua"}, "alkuteksti ja painike", texts())
            for n in (1, 2, 3):
                c.send({"action": "debug_click", "client_id": M, "window_id": "main", "target_id": "hello"})
                end = time.time() + 5
                while time.time() < end and texts()["greeting"] != f"Painettu {n} kertaa":
                    time.sleep(0.05)
                check(texts()["greeting"] == f"Painettu {n} kertaa", f"painallus {n} päivittää tekstin", texts())

            c.send({"action": "debug_close_window", "client_id": M, "window_id": "main"})
            try:
                code = mod.wait(8)
            except subprocess.TimeoutExpired:
                code = None
            check(code == 0, "ikkunan sulkeminen päättää moduulin siististi", code)
            check(not windows(), "ikkuna on poissa")
        finally:
            if mod.poll() is None:
                mod.kill()
            err = mod.stderr.read().decode().strip()
            if err:
                print("Moduulin stderr:\n  " + "\n  ".join(err.splitlines()[:8]))
    return R.summary()


sys.exit(main())
