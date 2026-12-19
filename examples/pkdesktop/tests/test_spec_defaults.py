#!/usr/bin/env python3
"""PKDesktopin spec/theme.xml ja spec/strings.xml vastaavat Qonduitin sisäänrakennettuja oletuksia (paitsi isännän
nimi, jonka PKDesktop antaa itse). Vaatii ant jar.

Käyttö (examples/pkdesktop-kansiosta):  python3 tests/test_spec_defaults.py
"""
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduitin testikirjasto (juuri)
from testlib import Client, Results, running_host
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


class Probe:
    def __init__(self, client):
        self.c = client

    def theme(self):
        self.c.send({"action": "debug_theme"})
        return self.c.expect("debug_theme")

    def ui(self):
        self.c.send({"action": "debug_ui"})
        return self.c.expect("debug_ui")

    def send_and_error(self, msg):
        """Lähettää komennon ja palauttaa mahdollisen error-tapahtuman (tai None)."""
        self.c.send(msg)
        self.c.send({"action": "debug_ui"})
        while True:
            m = self.c.recv()
            if m is None:
                return None
            if m.get("event") == "debug_ui":
                return None
            if m.get("event") == "error":
                self.c.expect("debug_ui")
                return m


def main():
    if not os.path.exists(JAR):
        print("OHITETAAN (ant jar puuttuu)")
        return 0
    tmp = tempfile.mkdtemp(prefix="pkx")
    with running_host() as (sock, cache, run):
        probe = Client(sock)
        probe.hello("vertailu")
        pp = Probe(probe)
        builtin = pp.theme()
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.PKDesktopModule", "--file", os.path.join(tmp, "d.xml")],
                               env=dict(os.environ, QONDUIT_SOCKET=sock, XDG_CONFIG_HOME=os.path.join(tmp, "cfg")),   # ei käyttäjän omia spec-tiedostoja
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            end = time.time() + 20
            while time.time() < end:
                probe.send({"action": "debug_scene"})
                if probe.expect("debug_scene")["items"]:
                    break
                time.sleep(0.2)
            after = pp.theme()
            check(after["theme"] == builtin["theme"], "spec/theme.xml vastaa sisäänrakennettua teemaa",
                  [k for k in builtin["theme"] if builtin["theme"][k] != after["theme"][k]])
            named = {"menu.host_name", "shutdown.question"}   # PKDesktop käyttää omaa nimeään, isännän oletus on Qonduit
            check({k: v for k, v in after["strings"].items() if k not in named} == {k: v for k, v in builtin["strings"].items() if k not in named},
                  "spec/strings.xml vastaa sisäänrakennettuja tekstejä (paitsi nimi)",
                  [k for k in builtin["strings"] if k not in named and builtin["strings"][k] != after["strings"].get(k)])
            check(after["strings"]["menu.host_name"] == "PKDesktop" and after["strings"]["shutdown.question"] == "Sammutetaanko PKDesktop?",
                  "PKDesktop antaa isännälle oman nimensä", [after["strings"].get(k) for k in sorted(named)])
            err = mod.poll()
            check(err is None, "moduuli on käynnissä ilman virheitä")
        finally:
            mod.terminate()
            mod.wait(5)
            msg = mod.stderr.read().decode().strip()
            if msg:
                print("Moduulin stderr:\n  " + "\n  ".join(msg.splitlines()[:8]))
    return R.summary()


sys.exit(main())
