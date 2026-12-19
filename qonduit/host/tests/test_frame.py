#!/usr/bin/env python3
"""Ikkunan kehys QML:nä (protokolla 13.6, target windowframe): uudet ikkunat saavat moduulin otsikkopalkin, otsikko ja aktiivisuus päivittyvät,
painikkeet (suurenna, pienennä, sulje) ja kaksoisklikkaus toimivat, siirto-tapahtuma siirtää ikkunaa. Ilman moduulin QML:ää ikkunat saavat spec-kansion oletuskehyksen.
Ajaa isännän ilman näyttöä.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_frame.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, Client, Results, running_host

R = Results()
check = R.check


def qget(c, win, obj, prop):
    c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
    m = c.expect("debug_qml", 1.5)
    return m["value"] if m else None


def invoke(c, win, obj, method="click"):
    c.send({"action": "debug_qml_invoke", "window_id": win, "object": obj, "method": method})


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def geom(c, wid):
    return next((w for w in c.state() if w["window_id"] == wid), None)


def new_window(c, wid, title):
    c.send({"action": "create_window", "window_id": wid, "title": title, "width": 320, "height": 220, "layout": "vbox",
            "components": [{"type": "label", "id": "l", "text": "sisältö"}]})
    time.sleep(0.3)


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("kehys")
        new_window(c, "w0", "Ilman")
        check(qget(c, "@frame:Ilman", "title", "text") is not None, "ilman moduulin QML:ää ikkuna saa spec-kansion oletuskehyksen (windowframe.qml)")

        c.send({"action": "set_shell_qml", "target": "windowframe", "source": "import os\nItem { }"})
        e = c.expect("error", 1)
        check(e and e["code"] == "bad_qml", "kielletty QML hylätään")
        with open(os.path.join(ROOT, "spec", "qml", "windowframe.qml"), encoding="utf-8") as f:
            c.send({"action": "set_shell_qml", "target": "windowframe", "source": f.read()})
        check(c.expect("error", 0.5) is None, "windowframe.qml hyväksytään")

        new_window(c, "w1", "Eka")
        check(wait(lambda: qget(c, "@frame:Eka", "title", "text") == "Eka"), "uusi ikkuna saa QML-otsikkopalkin ja otsikon")
        check(qget(c, "@frame:Eka", "", "d") is not None and qget(c, "@frame", "title", "text") == "Eka", "@frame on aktiivinen ikkuna")
        g = geom(c, "w1")
        check(g and g["width"] == 320 and g["height"] == 220, "ikkunan koko säilyy (ulkomitta)", g)

        tx = qget(c, "@frame:Eka", "", "d")["texts"]
        check(tx == {"minimize": "Pienennä", "maximize": "Suurenna", "restore": "Palauta", "close": "Sulje"}, "painikkeiden vihjeet kielipaketista", tx)
        c.send({"action": "set_strings", "strings": {"window.close": "Close"}})
        check(wait(lambda: qget(c, "@frame:Eka", "", "d")["texts"]["close"] == "Close"), "kielen vaihto päivittää vihjeet avoimessa ikkunassa")
        c.send({"action": "set_title", "window_id": "w1", "title": "Toka"})
        check(wait(lambda: qget(c, "@frame:Toka", "title", "text") == "Toka"), "otsikon muutos päivittää palkin")

        new_window(c, "w2", "Kolmas")
        d1 = qget(c, "@frame:Toka", "", "d")
        check(d1 and d1["active"] is False, "ei-aktiivinen ikkuna näkyy passiivisena", d1)
        d2 = qget(c, "@frame:Kolmas", "", "d")
        check(d2 and d2["active"] is True, "uusin ikkuna on aktiivinen", d2)

        # suurenna / palauta
        invoke(c, "@frame:Kolmas", "btn:maximize")
        g = wait(lambda: (lambda x: x if x and x["width"] > 600 else None)(geom(c, "w2")))
        check(g, "suurennuspainike suurentaa ikkunan", g)
        check(qget(c, "@frame:Kolmas", "", "d")["maximized"] is True, "palkki tietää suurennuksen")
        invoke(c, "@frame:Kolmas", "titlebar", "doubleClick")
        g = wait(lambda: (lambda x: x if x and x["width"] == 320 else None)(geom(c, "w2")))
        check(g, "otsikon kaksoisklikkaus palauttaa ikkunan", g)

        # siirto
        before = geom(c, "w2")
        c.send({"action": "debug_qml_click", "window_id": "@frame:Kolmas", "x": 100, "y": 10})
        time.sleep(0.2)
        after = geom(c, "w2")
        check(after and before and after["width"] == before["width"], "painallus otsikkoon ei muuta kokoa", after)

        # kiinnitys reunaan: raahauksen päättyminen reunalle
        new_window(c, "w3", "Reuna")
        g = geom(c, "w3")
        def release(x, y):
            c.send({"action": "debug_qml_invoke", "window_id": "@frame:Reuna", "object": "titlebar", "method": "release", "args": [x, y]})
        release(-g["x"], 40)   # kursori työpöytäalueen vasemmassa reunassa
        gl = wait(lambda: (lambda x: x if x and x["x"] == 0 and x["width"] > 400 else None)(geom(c, "w3")))
        check(gl and gl["height"] > 400, "vasempaan reunaan raahaus kiinnittää ikkunan vasempaan puolikkaaseen", gl)
        left_w = gl["width"]
        release(2000, 40)   # oikea reuna
        gr = wait(lambda: (lambda x: x if x and x["x"] > 400 and abs(x["width"] - left_w) < 3 else None)(geom(c, "w3")))
        check(gr, "oikeaan reunaan raahaus kiinnittää oikeaan puolikkaaseen", gr)
        release(100, -gr["y"])   # yläreuna
        check(wait(lambda: (geom(c, "w3") or {}).get("width", 0) > 1000), "yläreunaan raahaus suurentaa ikkunan")
        invoke(c, "@frame:Reuna", "btn:maximize")
        release(100, 40)   # keskellä: ei muutosta
        time.sleep(0.2)
        c.send({"action": "close_window", "window_id": "w3"})

        # pienennä
        invoke(c, "@frame:Kolmas", "btn:minimize")
        check(wait(lambda: qget(c, "@frame:Kolmas", "", "d")["active"] is False), "pienennys poistaa aktiivisuuden")

        # sulje
        invoke(c, "@frame:Toka", "btn:close")
        e = c.expect("window_closed", 2)
        check(e and e["window_id"] == "w1" and e["reason"] == "user", "sulkupainike sulkee ikkunan (reason user)", e)
        check(geom(c, "w1") is None, "ikkuna poistui")
    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
