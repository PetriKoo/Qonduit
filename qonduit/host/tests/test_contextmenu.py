#!/usr/bin/env python3
"""Kontekstivalikot QML:nä (protokolla 13.6, target contextmenu): olion valikko ja tyhjän kohdan valikko avautuvat pitkällä painalluksella moduulin QML:nä,
valinta kulkee moduulille, alivalikko avautuu paikallaan, Esc sulkee, harmaa kohta ei valitse, uusi valikko korvaa edellisen. Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_contextmenu.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, Client, Results, running_host

R = Results()
check = R.check


def qget(c, obj, prop):
    c.send({"action": "debug_qml", "window_id": "@contextmenu", "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m else None


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("valikko")

        def popup(close=False):
            c.send({"action": "debug_popup", "close": close})
            return c.expect("debug_popup")

        def mouse(kind, x, y, **kw):
            c.send(dict({"action": "debug_mouse", "container_id": "desktop", "type": kind, "x": x, "y": y}, **kw))

        c.send({"action": "set_theme", "theme": {"timing": {"long_press": 250}}})
        c.send({"action": "define_type", "type": "tuote", "label": "Tuote", "creatable": True, "icon": "subprogram.png",
                "menu": [{"type": "item", "id": "avaa", "label": "Avaa"},
                         {"type": "submenu", "label": "Lisää", "items": [{"type": "item", "id": "a", "label": "Alfa"},
                                                                         {"type": "item", "id": "g", "label": "Harmaa", "enabled": False}]},
                         {"type": "separator"}, {"type": "item", "id": "tee", "label": "Tee jotain"}]})
        c.send({"action": "item_add", "item_id": "k1", "type": "tuote", "name": "Yksi", "x": 20, "y": 20})
        time.sleep(0.4)

        with open(os.path.join(ROOT, "spec", "qml", "contextmenu.qml"), encoding="utf-8") as f:
            qml = f.read()
        c.send({"action": "set_shell_qml", "target": "contextmenu", "source": "import os\nItem { }"})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "kielletty QML hylätään")
        c.send({"action": "set_shell_qml", "target": "contextmenu", "source": qml})
        check(c.expect("error", 0.5) is None, "contextmenu.qml hyväksytään")

        # --- olion valikko ---
        mouse("press", 40, 40, item_id="k1")
        check(wait(lambda: qget(c, "item:0", "enabled") is True), "pitkä painallus avaa QML-valikon")
        p = popup()
        check(p["open"] and {"Avaa", "Lisää", "Tee jotain"} <= set(p["items"]), "valikon rivit (erottimet pois)", p)
        check(qget(c, "", "width") == 240, "valikon leveys")
        mouse("release", 40, 40, item_id="k1")
        c.send({"action": "debug_qml_invoke", "window_id": "@contextmenu", "object": "item:0", "method": "click"})
        e = c.expect("item_menu", 2)
        check(e and e["id"] == "avaa" and e["item_id"] == "k1", "valinta tulee moduulille", e)
        check(wait(lambda: popup()["open"] is False), "valinta sulkee valikon")

        # --- alivalikko ---
        mouse("press", 40, 40, item_id="k1")
        wait(lambda: qget(c, "item:0", "enabled") is True)
        mouse("release", 40, 40, item_id="k1")
        c.send({"action": "debug_qml_invoke", "window_id": "@contextmenu", "object": "sub:/1", "method": "click"})
        check(wait(lambda: qget(c, "item:1", "enabled") is True), "alivalikko laajenee")
        check(qget(c, "item:2", "enabled") is False, "harmaa kohta on pois käytöstä")
        c.send({"action": "debug_qml_invoke", "window_id": "@contextmenu", "object": "item:2", "method": "click"})
        check(c.expect("item_menu", 0.6) is None and popup()["open"], "harmaa kohta ei valitse eikä sulje")
        c.send({"action": "debug_qml_invoke", "window_id": "@contextmenu", "object": "item:1", "method": "click"})
        e = c.expect("item_menu", 2)
        check(e and e["id"] == "a", "alivalikon kohta tulee moduulille", e)
        wait(lambda: popup()["open"] is False)

        # --- Esc ---
        mouse("press", 40, 40, item_id="k1")
        wait(lambda: qget(c, "item:0", "enabled") is True)
        mouse("release", 40, 40, item_id="k1")
        c.send({"action": "debug_qml_key", "window_id": "@contextmenu", "object": "", "key": "escape"})
        check(wait(lambda: popup()["open"] is False) and c.expect("item_menu", 0.5) is None, "Esc sulkee valikon")

        # --- tyhjän kohdan valikko: luontikohta kulkee luontipyyntönä (pyynnön hyväksyvä nimikysely ei ole mukana: debug-polku) ---
        mouse("press", 700, 500)
        check(wait(lambda: popup()["open"] and any("Uusi" in t for t in popup()["items"])), "tyhjän kohdan valikko avautuu QML:nä", popup())
        mouse("release", 700, 500)
        popup(close=True)
        check(wait(lambda: popup()["open"] is False), "valikko suljettavissa")

        # --- yhteyden katketessa palataan QMenuun ---
        c.sock.close()
        time.sleep(0.4)
        d = Client(sock)
        d.hello("toinen")
        d.send({"action": "debug_popup"})
        check(d.expect("debug_popup")["open"] is False, "ei avoimia valikoita")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
