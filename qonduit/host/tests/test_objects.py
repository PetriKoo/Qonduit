#!/usr/bin/env python3
"""Qonduitin oliotyöpöydän testit (qonduit/protocol.md luku 7). Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_objects.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def scene(c):
    """Pyytää tilan; palauttaa (debug_scene, muut väliin tulleet tapahtumat)."""
    c.send({"action": "debug_scene"})
    others = []
    while True:
        m = c.recv()
        if m is None:
            return None, others
        if m.get("event") == "debug_scene":
            return m, others
        others.append(m)


def items(c):
    sc, _ = scene(c)
    return {i["item_id"]: i for i in sc["items"]}


def define_types(c):
    c.send({"action": "define_type", "type": "henkilö", "icon": "user.png", "creatable": True})
    c.send({"action": "define_type", "type": "ryhmä", "icon": "group.png", "container": True, "accepts": ["henkilö"], "creatable": True})
    c.send({"action": "define_type", "type": "tuote", "icon": "subprogram.png", "creatable": True})
    c.send({"action": "define_type", "type": "tilaus", "icon": "group.png", "container": True, "accepts": ["tuote"], "creatable": True})
    c.send({"action": "define_type", "type": "kansio", "container": True})   # hyväksyy kaiken, ei kuvaketta (paikkamerkki)


def err(c, **msg):
    c.send(msg)
    return c.expect("error")


def main():
    with running_host() as (sock_path, cache, run):
        c = Client(sock_path)
        w = c.hello("objektit")
        check(w and w["protocol_version"] == "2.14", "kättely")
        define_types(c)

        # --- oliot ja virheet ---
        c.send({"action": "item_add", "item_id": "g1", "type": "ryhmä", "name": "users"})
        c.send({"action": "item_add", "item_id": "p1", "type": "henkilö", "name": "Petri", "parent_id": "desktop", "x": 20, "y": 30})
        c.send({"action": "item_add", "item_id": "p2", "type": "henkilö", "name": "Matti", "parent_id": "g1"})
        c.send({"action": "item_add", "item_id": "t1", "type": "tilaus", "name": "Tilaus 1"})
        c.send({"action": "item_add", "item_id": "k1", "type": "tuote", "name": "Kahvi"})
        c.send({"action": "item_add", "item_id": "dir", "type": "kansio", "name": "Kansio"})
        c.send({"action": "item_add", "item_id": "dir2", "type": "kansio", "name": "Alikansio", "parent_id": "dir"})
        it = items(c)
        check(set(it) == {"g1", "p1", "p2", "t1", "k1", "dir", "dir2"}, "oliot lisätty", set(it))
        check(it["p1"]["parent_id"] == "desktop" and it["p1"]["x"] == 20 and it["p1"]["y"] == 30, "paikka tallentuu", it["p1"])
        check(it["p2"]["parent_id"] == "g1" and "x" not in it["p2"], "oliolla ilman paikkaa ei ole x,y", it["p2"])
        check(it["dir2"]["parent_id"] == "dir", "säiliö säiliössä")

        e = err(c, action="item_add", item_id="p1", type="henkilö", name="Kopio")
        check(e and e["code"] == "duplicate_item" and e["item_id"] == "p1", "kaksoisolio", e)
        e = err(c, action="item_add", item_id="x1", type="taikatyyppi", name="x")
        check(e and e["code"] == "bad_type", "tuntematon tyyppi", e)
        e = err(c, action="item_add", item_id="x2", type="henkilö", name="x", parent_id="ei-ole")
        check(e and e["code"] == "not_found", "vanhempaa ei löydy", e)
        e = err(c, action="item_add", item_id="x3", type="henkilö", name="x", parent_id="p1")
        check(e and e["code"] == "not_container", "vanhempi ei ole säiliö", e)
        e = err(c, action="item_add", item_id="", type="henkilö", name="x")
        check(e and e["code"] == "bad_item", "tyhjä tunniste", e)
        e = err(c, action="item_remove", item_id="ei-ole")
        check(e and e["code"] == "not_found", "poisto: olioa ei löydy", e)
        e = err(c, action="item_move", item_id="dir", parent_id="dir2")
        check(e and e["code"] == "forbidden", "säiliötä ei voi siirtää omaan alipuuhunsa", e)
        check(len(items(c)) == 7, "virheet eivät muuttaneet tilaa")

        # --- avaaminen ---
        c.send({"action": "debug_open", "item_id": "p1"})
        e = c.expect("item_open")
        check(e and e["item_id"] == "p1", "ei-säiliön avaus lähtee moduulille", e)
        c.send({"action": "debug_open", "item_id": "g1"})
        c.send({"action": "debug_open", "item_id": "g1"})
        sc, others = scene(c)
        check(sc["open_containers"] == ["g1"], "säiliö avautuu yhdeksi ikkunaksi (ei kahta)", sc["open_containers"])
        check(not [o for o in others if o.get("event") == "item_open"], "säiliön avaus ei lähde moduulille")

        # --- pudotus: hyväksytty siirto ---
        c.send({"action": "debug_drop", "item_id": "p1", "target_id": "g1", "x": 40, "y": 50, "copy": False})
        e = c.expect("item_drop")
        check(e and e["item_id"] == "p1" and e["target_id"] == "g1" and e["x"] == 40 and e["y"] == 50 and e["copy"] is False
              and isinstance(e["drop_id"], int), "item_drop-tapahtuma", e)
        c.send({"action": "item_move", "item_id": "p1", "parent_id": "g1", "x": e["x"], "y": e["y"]})
        c.send({"action": "drop_result", "drop_id": e["drop_id"], "accepted": True})
        it = items(c)
        check(it["p1"]["parent_id"] == "g1" and it["p1"]["x"] == 40, "siirto onnistui", it["p1"])

        # --- pudotus: hylätty jättää ennalleen ---
        c.send({"action": "debug_drop", "item_id": "p2", "target_id": "desktop", "x": 5, "y": 6, "copy": False})
        e = c.expect("item_drop")
        c.send({"action": "drop_result", "drop_id": e["drop_id"], "accepted": False})
        check(items(c)["p2"]["parent_id"] == "g1", "hylätty pudotus ei muuta mitään")

        # --- pudotus: sama paneeli (vain paikka) ---
        c.send({"action": "debug_drop", "item_id": "p2", "target_id": "g1", "x": 100, "y": 110, "copy": False})
        e = c.expect("item_drop")
        check(e and e["target_id"] == "g1", "siirto samassa paneelissa on myös item_drop", e)
        c.send({"action": "item_move", "item_id": "p2", "x": 100, "y": 110})
        c.send({"action": "drop_result", "drop_id": e["drop_id"], "accepted": True})
        check(items(c)["p2"]["x"] == 100, "paikka muuttui")

        # --- pudotus: Ctrl-kopio ---
        c.send({"action": "debug_drop", "item_id": "p2", "target_id": "desktop", "x": 200, "y": 210, "copy": True})
        e = c.expect("item_drop")
        check(e and e["copy"] is True and e["target_id"] == "desktop", "copy-lippu välittyy", e)
        c.send({"action": "item_add", "item_id": "p2-kopio", "type": "henkilö", "name": "Matti", "parent_id": "desktop", "x": e["x"], "y": e["y"]})
        c.send({"action": "drop_result", "drop_id": e["drop_id"], "accepted": True})
        it = items(c)
        check("p2-kopio" in it and "p2" in it and it["p2"]["parent_id"] == "g1", "kopio syntyi, alkuperäinen pysyi", list(it))

        # --- paikalliset säännöt: moduuli ei saa tapahtumaa ---
        for name, drop in [
            ("tyyppi ei kelpaa (tuote → ryhmä)", dict(item_id="k1", target_id="g1")),
            ("henkilö → tilaus", dict(item_id="p1", target_id="t1")),
            ("säiliö itseensä", dict(item_id="dir", target_id="dir")),
            ("säiliö omaan alisäiliöönsä", dict(item_id="dir", target_id="dir2")),
            ("ei-säiliöön (henkilö → henkilö)", dict(item_id="p2-kopio", target_id="p1")),
            ("tuntematon kohde", dict(item_id="k1", target_id="ei-ole")),
        ]:
            c.send(dict(action="debug_drop", x=1, y=1, copy=False, **drop))
            sc, others = scene(c)
            check(not [o for o in others if o.get("event") == "item_drop"], "paikallinen sääntö: " + name, others)

        # --- vastaamaton ja virheellinen drop_result ei kaada ---
        c.send({"action": "debug_drop", "item_id": "k1", "target_id": "t1", "x": 1, "y": 1, "copy": False})
        c.expect("item_drop")
        c.send({"action": "drop_result", "drop_id": 99999, "accepted": True})   # tuntematon tunniste
        check(scene(c)[0] is not None, "tuntematon drop_id ei kaada isäntää")

        # --- päivitys ---
        c.send({"action": "item_update", "item_id": "t1", "name": "Tilaus 1 (uusi)", "status": "Tuotteita: 0   Yhteensä: 0,00 €"})
        it = items(c)
        check(it["t1"]["name"] == "Tilaus 1 (uusi)" and it["t1"]["status"].startswith("Tuotteita"), "nimi ja tilarivi päivittyvät", it["t1"])
        e = err(c, action="item_update", item_id="ei-ole", name="x")
        check(e and e["code"] == "not_found", "päivitys: olioa ei löydy", e)

        # --- valikkopyynnöt ---
        c.send({"action": "debug_request_delete", "item_id": "k1"})
        e = c.expect("item_delete_request")
        check(e and e["item_id"] == "k1", "poistopyyntö", e)
        c.send({"action": "debug_request_create", "parent_id": "desktop", "type": "henkilö", "name": "Uusi", "x": 7, "y": 8})
        e = c.expect("item_create_request")
        check(e and e["parent_id"] == "desktop" and e["type"] == "henkilö" and e["name"] == "Uusi" and e["x"] == 7, "luontipyyntö", e)

        # --- poisto: alipuu ja ikkunat ---
        c.send({"action": "item_remove", "item_id": "g1"})
        sc, _ = scene(c)
        ids = {i["item_id"] for i in sc["items"]}
        check("g1" not in ids and "p1" not in ids and "p2" not in ids, "säiliön poisto vie sisällön", ids)
        check(sc["open_containers"] == [], "poistetun säiliön ikkuna sulkeutuu", sc["open_containers"])

        # --- moduulin päättyminen poistaa sen oliot ---
        c2 = Client(sock_path)
        c2.hello("toinen")
        define_types(c2)
        c2.send({"action": "item_add", "item_id": "a", "type": "kansio", "name": "Toisen"})
        c2.send({"action": "debug_open", "item_id": "a"})
        sc, _ = scene(c2)
        check(sc["open_containers"] == ["a"], "toisen moduulin säiliö auki")
        c2.sock.close()
        time.sleep(0.4)
        sc, _ = scene(c)
        check(all(i["client_id"] == w["client_id"] for i in sc["items"]), "päättyneen moduulin oliot poistuvat")
        check(sc["open_containers"] == [], "päättyneen moduulin ikkunat sulkeutuvat", sc["open_containers"])

        # --- kuorma: 5 000 oliota ---
        t0 = time.time()
        for i in range(5000):
            c.send({"action": "item_add", "item_id": f"m{i}", "type": "henkilö", "name": f"Henkilö {i}", "parent_id": "dir"})
        sc, _ = scene(c)
        dt = (time.time() - t0) * 1000
        n = sum(1 for i in sc["items"] if i["item_id"].startswith("m"))
        check(n == 5000, "5 000 oliota lisätty", n)
        check(dt < 5000, "5 000 oliota lisätään kohtuullisessa ajassa", f"{dt:.0f} ms")
        print(f"  5 000 oliota ({len(sc['items'])} yhteensä) {dt:.0f} ms:ssa")
        c.send({"action": "debug_open", "item_id": "dir"})
        t0 = time.time()
        sc, _ = scene(c)
        print(f"  säiliön avaus 5 000 ikonilla: {(time.time() - t0) * 1000:.0f} ms")

    return R.summary()


sys.exit(main())
