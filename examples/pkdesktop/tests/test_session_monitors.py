#!/usr/bin/env python3
"""Tavallinen työpöytäympäristö usealla näytöllä: jokaisella muulla kuin päänäytöllä on oma työpöytänsä (kansio .PKDesktop/monitor-<nimi> työpöytäkansiossa),
päänäytön voi valita tyhjän kohdan valikosta, valinta muistetaan ja työpöydät vaihtavat paikkaa. Xephyr-näytöllä, väliaikainen kotikansio. Vaatii ant jar.

Käyttö (examples/pkdesktop-kansiosta):  python3 tests/test_session_monitors.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduitin testikirjasto (juuri)
from testlib import HOST, Client, Results
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)
from test_wm import Session, wait_for

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def write(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    if not shutil.which("Xephyr") or not os.path.exists(HOST) or not os.path.exists(JAR):
        print("OHITETAAN (puuttuu Xephyr, isäntä tai jar)")
        return 0
    tmp = tempfile.mkdtemp(prefix="pkm")
    home = os.path.join(tmp, "koti")
    desk = os.path.join(home, "Työpöytä")
    write(os.path.join(home, ".config", "user-dirs.dirs"), 'XDG_DESKTOP_DIR="$HOME/Työpöytä"\n')
    write(os.path.join(desk, "paa.txt"))
    write(os.path.join(desk, ".PKDesktop", "monitor-M2", "toisella.txt"))
    env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=os.path.join(home, ".config"), XDG_DATA_HOME=os.path.join(home, ".local", "share"),
               XDG_DATA_DIRS=os.path.join(tmp, "share"), XDG_CONFIG_DIRS=os.path.join(tmp, "etc"), PKSESSION_AUTOSTART="0",
               PKSESSION_MOUNTINFO=os.path.join(tmp, "mi"), LANG="fi_FI.UTF-8")
    write(env["PKSESSION_MOUNTINFO"])
    s = Session(extra_host_args=["--monitors", "0,0,640x800;640,0,640x800"])
    mod = None
    try:
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.SessionModule"], env=dict(env, QONDUIT_SOCKET=s.sock),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        c = Client(s.sock)
        c.hello("testaaja")

        def scene():
            c.send({"action": "debug_scene"})
            return c.expect("debug_scene", 2)

        def find(name):
            return next((i for i in scene()["items"] if i["name"] == name and i["client_id"] != 1), None)

        check(wait_for(lambda: find("paa.txt"), 15) is not None, "päätyöpöytä näyttää työpöytäkansion")
        d2 = wait_for(lambda: find("M2"), 8)
        check(d2 is not None and d2["type"] == "naytto", "toiselle näytölle luodaan oma (piilotettu) työpöytäsäiliö", d2)
        M = d2["client_id"] if d2 else None
        check(find("M1") is None, "päänäytölle ei luoda erillistä säiliötä")

        def pane_total(cid):
            c.send({"action": "debug_pane_info", "container_id": cid, "client_id": M})
            m = c.expect("debug_pane_info", 2)
            return m["total"] if m else None

        # säiliön sisältö tulee toisen näytön kansiosta, eikä näy päätyöpöydällä
        check(wait_for(lambda: find("toisella.txt")) is not None, "toisen näytön kansion tiedosto ilmestyy")
        check(find("toisella.txt")["parent_id"] == d2["item_id"], "ja se kuuluu toisen näytön säiliöön")
        check(wait_for(lambda: pane_total(d2["item_id"]) == 1), "toisen näytön paneelissa on se yksi tiedosto", pane_total(d2["item_id"]))
        c.send({"action": "debug_pane_info", "client_id": M})
        check(c.expect("debug_pane_info", 2)["total"] == 2, "päätyöpöydällä: tiedosto, roskakori (piilotettu säiliö ei näy)")

        # valikon päänäytön valinta
        c.send({"action": "debug_background_menu", "client_id": M, "container_id": "desktop"})
        m = c.expect("debug_menu", 2)
        ids = [i.get("id") for i in (m["items"] if m else [])]
        check("primary:M2" in ids and "primary:M1" not in ids, "työpöydän valikossa on vain ei-päänäyttöjen valinta", ids)
        c.send({"action": "debug_background_menu_click", "client_id": M, "container_id": "desktop", "id": "primary:M2"})
        check(wait_for(lambda: find("M1") is not None and find("M2") is None, 8), "päänäytön vaihto: M1 saa oman työpöydän, M2:n säiliö poistuu")
        check(wait_for(lambda: os.path.isdir(os.path.join(desk, ".PKDesktop", "monitor-M1"))), "M1:n kansio luodaan")
        check(os.path.exists(os.path.join(desk, ".PKDesktop", "monitor-M2", "toisella.txt")), "M2:n tiedostot säilyvät levyllä")
        check(find("toisella.txt") is None, "M2:n tiedosto poistuu näkyvistä päänäytön vaihdossa")
        settings = os.path.join(home, ".config", "pkdesktop", "settings.properties")
        check(wait_for(lambda: os.path.exists(settings) and "primary.monitor=M2" in open(settings, encoding="utf-8").read()), "päänäyttö muistetaan asetuksissa")
        # tiedoston luonti toisen näytön työpöydälle
        d1 = find("M1")
        c.send({"action": "debug_request_create", "client_id": M, "parent_id": d1["item_id"], "type": "tiedosto", "name": "uusi.txt", "x": 40, "y": 40})
        check(wait_for(lambda: os.path.exists(os.path.join(desk, ".PKDesktop", "monitor-M1", "uusi.txt"))), "Uusi tiedosto luo tiedoston näytön omaan kansioon")
    finally:
        if mod:
            mod.terminate()
            try:
                mod.wait(5)
            except subprocess.TimeoutExpired:
                mod.kill()
            err = mod.stderr.read().decode()
            if err.strip():
                print("Moduulin virhetuloste:\n" + err[:1500])
        s.close()
        shutil.rmtree(tmp, ignore_errors=True)
    return R.summary()


sys.exit(main())
