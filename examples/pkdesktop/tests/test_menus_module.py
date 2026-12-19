#!/usr/bin/env python3
"""PKDesktop-moduulin valikot Qonduitin päällä (spec/menus.xml ja types.xml): Käynnistä-valikko ennen ja jälkeen
kirjautumisen, moduulin käynnistys valikosta, ikonien valikot ja uloskirjautuminen. Vaatii ant jar.

Käyttö (examples/pkdesktop-kansiosta):  python3 tests/test_menus_module.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduitin testikirjasto (juuri)
from testlib import Client, Results, login_do, login_state, running_host
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def dbg_menu(c, action, **kw):
    c.send({"action": action, **kw})
    m = c.expect("debug_menu")
    return m["items"] if m else None


def sub(items):
    """Kohdat lyhyessä muodossa: (tyyppi, id/otsikko)."""
    return [(i["type"], i.get("id") or i.get("label", "")) for i in items]


def module_tests():
    if not os.path.exists(JAR):
        print("Jar puuttuu (ant jar): ohitetaan moduulin valikkotestit")
        return
    tmp = tempfile.mkdtemp(prefix="pkm")
    cfg = os.path.join(tmp, "config")
    os.makedirs(os.path.join(cfg, "qonduit", "modules"))
    marker = os.path.join(tmp, "launched.txt")
    open(os.path.join(cfg, "qonduit", "modules", "testi.json"), "w", encoding="utf-8").write(
        '{"name":"Testimoduuli","command":["sh","-c","echo $QONDUIT_SOCKET > ' + marker + '"]}')
    with running_host() as (sock, cache, run):
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.PKDesktopModule", "--users-dir", os.path.join(tmp, "users")],
                               env=dict(os.environ, QONDUIT_SOCKET=sock, XDG_CONFIG_HOME=cfg), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            c = Client(sock)
            c.hello("tarkkailija")
            end = time.time() + 20
            while time.time() < end:
                c.send({"action": "debug_state"})
                if login_state(c)["visible"]:
                    break
                time.sleep(0.2)
            before = dbg_menu(c, "debug_start_menu")
            names = [(i["type"], i.get("id") or i.get("label")) for i in before]
            check([i.get("id") for i in before if i["type"] == "item"] == ["launch:0", ""] and before[-1]["action"] == "shutdown"
                  and not any(i["type"] == "header" for i in before) and not any(i.get("id") == "logout" for i in before),
                  "ennen kirjautumista: moduulit ja Sammuta, ei otsikkoa eikä uloskirjautumista", names)
            # kirjaudu
            check(login_do(c, "create", "testi", "salasana1", "salasana1"), "kirjautumisruutu vastaa")
            end = time.time() + 15
            after = []
            while time.time() < end:
                after = dbg_menu(c, "debug_start_menu")
                if any(i["type"] == "header" for i in after):
                    break
                time.sleep(0.2)
            check(after and after[0]["type"] == "header" and after[0]["label"] == "testi" and any(i.get("id") == "logout" for i in after),
                  "kirjautuneelle: otsikko {user} ja Kirjaudu ulos", [(i["type"], i.get("label")) for i in after])
            check(sub(after)[:2] == [("header", "testi"), ("separator", "")] and after[-1]["action"] == "shutdown", "valikon järjestys menus.xml:n mukainen", sub(after))
            # moduulin käynnistys valikosta
            c.send({"action": "debug_start_click", "id": "launch:0"})
            end = time.time() + 5
            while time.time() < end and not os.path.exists(marker):
                time.sleep(0.1)
            check(os.path.exists(marker) and open(marker).read().strip() == sock, "käynnistysvalikko käynnistää moduulin ja antaa QONDUIT_SOCKETin")
            # ikonivalikot types.xml:stä
            c.send({"action": "debug_scene"})
            items = {i["name"]: i for i in c.expect("debug_scene")["items"]}
            M = items["Raportti"]["client_id"]
            rep = dbg_menu(c, "debug_item_menu", client_id=M, item_id=items["Raportti"]["item_id"])
            check([(i["id"], i["label"]) for i in rep] == [("open", "Suorita"), ("rename", "Nimeä uudelleen…"), ("delete", "Poista…")], "aliohjelman valikko types.xml:stä (Suorita)", rep)
            per = dbg_menu(c, "debug_item_menu", client_id=M, item_id=items["Petri"]["item_id"])
            check([(i["id"], i["label"]) for i in per] == [("open", "Avaa"), ("rename", "Nimeä uudelleen…"), ("delete", "Poista…")], "henkilön valikko types.xml:stä", per)
            # uloskirjautuminen valikosta
            c.send({"action": "debug_start_click", "id": "logout"})
            end = time.time() + 10
            st = None
            while time.time() < end:
                st = login_state(c)
                if st["visible"]:
                    break
                time.sleep(0.2)
            check(st and st["visible"], "Kirjaudu ulos -kohta päättää istunnon")
            end = time.time() + 5   # vanha kirjautumisruutu voi vielä näkyä tervetuloruudun alla: odota valikon palautumista
            while True:
                back = dbg_menu(c, "debug_start_menu")
                if not any(i["type"] == "header" for i in back) or time.time() > end:
                    break
                time.sleep(0.1)
            check(not any(i["type"] == "header" for i in back) and not any(i.get("id") == "logout" for i in back), "uloskirjautuneelle ei istuntokohtia")
        finally:
            mod.terminate()
            mod.wait(5)
            err = mod.stderr.read().decode().strip()
            if err:
                print("Moduulin stderr:\n  " + "\n  ".join(err.splitlines()[:8]))
    shutil.rmtree(tmp, ignore_errors=True)


def main():
    module_tests()
    return R.summary()


sys.exit(main())
