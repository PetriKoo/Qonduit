#!/usr/bin/env python3
"""PKDesktop-moduulin kirjautuminen oikeaa isäntää vasten: käyttäjien luonti, väärä salasana, käyttäjäkohtaiset
työpöydät, uloskirjautuminen ja palautus. Vaatii valmiiksi rakennetun jarin (ant jar).

Käyttö (examples/pkdesktop-kansiosta):  python3 tests/test_module_login.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "host", "tests"))   # Qonduitin testikirjasto (juuri)
from testlib import Client, Results, dialog_answer, login_do, login_state, running_host
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # PKDesktopin juuri (examples/pkdesktop)

R = Results()
check = R.check
JAR = os.path.join(ROOT, "dist", "PKDesktop.jar")


def scene(c):
    c.send({"action": "debug_scene"})
    return c.expect("debug_scene")


def state(c):
    c.send({"action": "debug_state"})
    st = c.expect("debug_state")
    st["login"] = login_state(c)   # kirjautumisruutu on moduulin täysruudun näkymä
    return st


def wait(c, pred, what, timeout=10):
    end = time.time() + timeout
    sc = st = None
    while time.time() < end:
        sc, st = scene(c), state(c)
        if pred(sc, st):
            return sc, st
        time.sleep(0.15)
    check(False, "aikakatkaisu: " + what, str(st and st["login"]))
    return sc, st


def find(sc, name, parent=None):
    r = [i for i in sc["items"] if i["name"] == name and (parent is None or i["parent_id"] == parent)]
    return r[0] if r else None


def main():
    if not os.path.exists(JAR):
        print("Jar puuttuu (aja: ant jar):", JAR)
        return 1
    base = tempfile.mkdtemp(prefix="pku")
    with running_host() as (sock, cache, run):
        mod = subprocess.Popen(["java", "-Djava.awt.headless=true", "-cp", JAR, "pkdesktop.app.PKDesktopModule", "--users-dir", base],
                               env=dict(os.environ, QONDUIT_SOCKET=sock), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            c = Client(sock)
            c.hello("testaaja")

            def login(mode, user, pw, confirm=""):
                check(login_do( c, mode, user, pw, confirm ), "kirjautumisruutu vastaa: " + mode)

            def items_of_module(sc):
                return [i for i in sc["items"]]

            # --- ensimmäinen käynnistys: ei käyttäjiä, luontitila ---
            sc, st = wait(c, lambda s, t: t["login"]["visible"], "kirjautumisruutu näkyviin", 20)
            check(st["login"]["mode"] == "create", "ei käyttäjiä: luontitila", st["login"])
            check(not items_of_module(sc), "ennen kirjautumista työpöytä on tyhjä", len(sc["items"]))

            login("create", "testaaja", "salasana1", "eri-salasana")
            _, st = wait(c, lambda s, t: t["login"]["error"] != "", "virhe: salasanat eivät täsmää")
            check(st["login"]["error"] == "Salasanat eivät täsmää.", "salasanat eivät täsmää", st["login"]["error"])
            login("create", "testaaja", "abc", "abc")
            _, st = wait(c, lambda s, t: t["login"]["error"] not in ("", "Salasanat eivät täsmää."), "virhe: liian lyhyt")
            check("vähintään" in st["login"]["error"], "liian lyhyt salasana hylätään", st["login"]["error"])
            login("create", "../paha", "salasana1", "salasana1")
            _, st = wait(c, lambda s, t: "Tunnuksessa" in t["login"]["error"], "virhe: virheellinen tunnus")
            check("Tunnuksessa" in st["login"]["error"], "polkua yrittävä tunnus hylätään", st["login"]["error"])
            check(st["login"]["visible"] is True, "virheen jälkeen ruutu pysyy auki")

            # --- luonti onnistuu: kirjautuu heti, saa esimerkkityöpöydän ---
            login("create", "testaaja", "salasana1", "salasana1")
            sc, st = wait(c, lambda s, t: not t["login"]["visible"] and find(s, "Raportti"), "kirjautui ja työpöytä saapui")
            check(st["login"]["visible"] is False, "kirjautuminen sulkee ruudun", st["login"])
            check({"Petri", "users", "Tilaus 1", "Kahvi"} <= {i["name"] for i in sc["items"]}, "uusi käyttäjä saa esimerkkityöpöydän")
            M = find(sc, "Kahvi")["client_id"]
            users_xml = open(os.path.join(base, "users.xml"), encoding="utf-8").read()
            check("salasana1" not in users_xml and "<user " in users_xml, "salasanaa ei tallenneta selkotekstinä")

            # --- muutos tallentuu käyttäjän omaan tiedostoon ---
            users_id = find(sc, "users")["item_id"]
            petri = find(sc, "Petri")["item_id"]
            c.send({"action": "debug_drop", "client_id": M, "item_id": petri, "target_id": users_id, "x": 77, "y": 88, "copy": False})
            check(dialog_answer(c, M, "Johtaja"), "kysymys näkyy (QML-ikkuna)")
            wait(c, lambda s, t: (find(s, "Petri") or {}).get("parent_id") == users_id, "Petri siirtyi")
            time.sleep(0.4)
            f1 = os.path.join(base, "users", "testaaja", "desktop.xml")
            check(os.path.exists(f1), "työpöytä tallentuu käyttäjän omaan kansioon", f1)
            check('x="77"' in open(f1, encoding="utf-8").read(), "paikka tallentuu")

            # --- uloskirjautuminen tyhjentää työpöydän ---
            c.send({"action": "debug_start_click", "id": "logout"})
            sc, st = wait(c, lambda s, t: t["login"]["visible"] and not s["items"], "uloskirjautuminen tyhjentää ja näyttää ruudun")
            check(st["login"]["mode"] == "login", "uloskirjautuminen: kirjautumistila", st["login"])
            check(not sc["items"] and not sc["open_containers"], "oliot ja säiliöikkunat poistuvat", len(sc["items"]))

            # --- väärä salasana, väärä tunnus ---
            login("login", "testaaja", "väärä-salasana")
            _, st = wait(c, lambda s, t: t["login"]["error"] != "", "virhe: väärä salasana")
            check(st["login"]["error"] == "Väärä käyttäjätunnus tai salasana.", "väärä salasana", st["login"]["error"])
            time.sleep(1.2)
            login("login", "olematon", "salasana1")
            _, st = wait(c, lambda s, t: t["login"]["error"] != "", "virhe: tuntematon tunnus")
            check(st["login"]["error"] == "Väärä käyttäjätunnus tai salasana.", "tuntematon tunnus antaa saman viestin (ei paljasta tunnuksen olemassaoloa)")
            check(not scene(c)["items"], "epäonnistunut kirjautuminen ei tuo työpöytää")
            time.sleep(1.2)

            # --- oikea salasana: oma työpöytä palautuu ---
            login("login", "TESTAAJA", "salasana1")    # tunnus ei erottele kirjainkokoa
            sc, st = wait(c, lambda s, t: not t["login"]["visible"] and find(s, "Petri"), "uusi kirjautuminen toi työpöydän")
            p = find(sc, "Petri")
            check(p["parent_id"] == find(sc, "users")["item_id"] and p["x"] == 77 and p["y"] == 88, "oma työpöytä ja paikat palautuvat", p)

            # --- toinen käyttäjä saa oman erillisen työpöydän ---
            c.send({"action": "debug_start_click", "id": "logout"})
            wait(c, lambda s, t: t["login"]["visible"], "ruutu")
            login("create", "toinen", "salasana2", "salasana2")
            sc, st = wait(c, lambda s, t: not t["login"]["visible"] and find(s, "Petri"), "toinen käyttäjä kirjautui")
            check(find(sc, "Petri")["parent_id"] == "desktop", "toisen käyttäjän työpöytä on erillinen (Petri on työpöydällä)")
            check(len(os.listdir(os.path.join(base, "users"))) >= 1, "käyttäjäkansiot")
            check(open(os.path.join(base, "users.xml"), encoding="utf-8").read().count("<user ") == 2, "kaksi käyttäjää tallennettu")

            # --- sammutus tallentaa ---
            c.send({"action": "debug_start_click", "id": "logout"})
            wait(c, lambda s, t: t["login"]["visible"], "ruutu")
        finally:
            mod.terminate()
            try:
                mod.wait(5)
            except subprocess.TimeoutExpired:
                mod.kill()
            err = mod.stderr.read().decode()
            if err.strip():
                print("Moduulin stderr:\n  " + "\n  ".join(err.strip().splitlines()[:10]))
    shutil.rmtree(base, ignore_errors=True)
    return R.summary()


sys.exit(main())
