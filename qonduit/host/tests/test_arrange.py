#!/usr/bin/env python3
"""Ikonien järjestäminen (item_arrange) ja ikonikoon muutospyyntö (icon_zoom, Ctrl+pyörä): annettu järjestys, automaattinen asettelu (kiinteät paikat pois), virheet,
vain oman moduulin oliot, zoom-tapahtuma moduuleille. Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_arrange.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import Client, Results, running_host

R = Results()
check = R.check


def scene(c):
    c.send({"action": "debug_scene"})
    return c.expect("debug_scene", 2)


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("järjestys")
        c.send({"action": "define_type", "type": "t", "icon": "subprogram.png"})
        c.send({"action": "define_type", "type": "k", "container": True, "icon": "group.png"})
        for i, name in enumerate(["Cc", "Aa", "Bb", "Dd"]):
            c.send({"action": "item_add", "item_id": name, "type": "t", "name": name, "x": 20 + 100 * i, "y": 300})
        c.send({"action": "item_add", "item_id": "K", "type": "k", "name": "K", "x": 20, "y": 20})
        for n in ["z", "y", "x"]:
            c.send({"action": "item_add", "item_id": n, "type": "t", "name": n, "parent_id": "K"})
        time.sleep(0.4)
        check(scene(c)["order"]["desktop"] == ["Cc", "Aa", "Bb", "Dd", "K"], "alkujärjestys on lisäysjärjestys", scene(c)["order"])

        c.send({"action": "item_arrange", "ids": ["Aa", "Bb", "Cc"]})
        time.sleep(0.2)
        o = scene(c)["order"]["desktop"]
        check(o == ["Dd", "K", "Aa", "Bb", "Cc"], "annetut siirtyvät loppuun annetussa järjestyksessä, loput säilyvät edellä", o)
        it = {i["item_id"]: i for i in scene(c)["items"]}
        check("x" in it["Aa"] and it["Aa"]["x"] == 120, "ilman auto-valintaa kiinteät paikat säilyvät", it["Aa"])

        c.send({"action": "item_arrange", "ids": ["Cc", "Bb", "Aa", "Dd", "K"], "auto": True})
        time.sleep(0.2)
        s = scene(c)
        check(s["order"]["desktop"] == ["Cc", "Bb", "Aa", "Dd", "K"], "kaikki järjestyksessä", s["order"]["desktop"])
        it = {i["item_id"]: i for i in s["items"]}
        check(all("x" not in it[n] for n in ["Cc", "Bb", "Aa", "Dd", "K"]), "auto: kiinteät paikat poistuvat (automaattinen asettelu)", it["Aa"])

        # säiliön sisällä
        c.send({"action": "item_arrange", "parent_id": "K", "ids": ["x", "y", "z"], "auto": True})
        time.sleep(0.2)
        check(scene(c)["order"]["K"] == ["x", "y", "z"], "säiliön lapset järjestyvät", scene(c)["order"].get("K"))

        # virheet
        def err(**m):
            c.send(dict({"action": "item_arrange"}, **m))
            return c.expect("error", 1)
        e = err(ids=["ei-ole"])
        check(e and e["code"] == "not_found", "tuntematon olio hylätään", e)
        e = err(ids=["x"])
        check(e and e["code"] == "bad_request", "olio toisessa säiliössä hylätään", e)
        e = err(ids="Aa")
        check(e and e["code"] == "bad_request", "ids pitää olla lista", e)
        e = err(ids=["Aa"], parent_id="ei-ole")
        check(e and e["code"] in ("not_found", "bad_parent"), "tuntematon säiliö hylätään", e)

        # toisen moduulin oliot eivät kuulu tälle
        d = Client(sock)
        d.hello("toinen")
        d.send({"action": "define_type", "type": "u"})
        d.send({"action": "item_add", "item_id": "Ö", "type": "u", "name": "Ö"})
        time.sleep(0.2)
        c.send({"action": "item_arrange", "ids": ["Ö"]})
        check(c.expect("error", 1)["code"] == "not_found", "toisen moduulin oliota ei voi järjestää")

        # Ctrl+pyörä: icon_zoom kaikille moduuleille, joilla on tyyppejä; tavallinen pyörä ei
        c.send({"action": "debug_wheel", "delta": 120, "ctrl": True})
        z = c.expect("icon_zoom", 2)
        check(z and z["direction"] == 1, "Ctrl+pyörä ylös: icon_zoom +1", z)
        check(d.expect("icon_zoom", 2) is not None, "myös toinen moduuli saa sen")
        c.send({"action": "debug_wheel", "delta": -120, "ctrl": True})
        check(c.expect("icon_zoom", 2)["direction"] == -1, "Ctrl+pyörä alas: icon_zoom −1")
        c.send({"action": "debug_wheel", "delta": 120})
        check(c.expect("icon_zoom", 0.6) is None, "tavallinen pyörä ei lähetä zoomia")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
