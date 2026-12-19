#!/usr/bin/env python3
"""Tehtäväpalkki ja Käynnistä-valikko QML:nä (protokolla 13.6, set_shell_qml): QML ja data tulevat moduulilta socketin yli, isäntä ei lue
niitä itse. Tarkistaa virheet, kellon, ikkunapainikkeet, Käynnistä-valikon avautumisen ja valinnan sekä paluun widgetteihin yhteyden katketessa.

Käyttö (projektin juuresta):  python3 qonduit/host/tests/test_taskbar.py
"""
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from testlib import ROOT, Client, Results, running_host

R = Results()
check = R.check


def src(name):
    with open(os.path.join(ROOT, "spec", "qml", name), encoding="utf-8") as f:
        return f.read()


def qget(c, win, obj, prop):
    c.send({"action": "debug_qml", "window_id": win, "object": obj, "property": prop})
    m = c.expect("debug_qml", 2)
    return m["value"] if m else None


def invoke(c, win, obj, method="click"):
    c.send({"action": "debug_qml_invoke", "window_id": win, "object": obj, "method": method})


def ui(c):
    c.send({"action": "debug_ui"})
    return c.expect("debug_ui")["taskbar"]


def wait(fn, timeout=4):
    end = time.time() + timeout
    v = fn()
    while not v and time.time() < end:
        time.sleep(0.1)
        v = fn()
    return v


def err_of(c, msg):
    c.send(msg)
    return c.expect("error", 1)


def main():
    with running_host() as (sock, cache, run):
        c = Client(sock)
        c.hello("palkki")
        check(ui(c)["qml"] is False, "ilman moduulin QML:ää käytetään widgettejä")
        c.send({"action": "debug_qml", "window_id": "@taskbar", "object": "", "property": "width"})
        check(c.expect("error", 1)["code"] == "not_found", "QML-palkkia ei ole ennen lähetystä")

        # --- virheet ---
        check(err_of(c, {"action": "set_shell_qml", "target": "nappi", "source": "x"})["code"] == "bad_qml", "tuntematon kohde hylätään")
        check(err_of(c, {"action": "set_shell_qml", "target": "taskbar", "data": {"a": 1}})["code"] == "bad_qml", "data ilman QML:ää hylätään")
        check(err_of(c, {"action": "set_shell_qml", "target": "taskbar", "source": "import Qt.labs.platform\nItem { }"})["code"] == "bad_qml",
              "kielletty import hylätään")
        check(ui(c)["qml"] is False, "hylätty QML ei muuta mitään")

        # --- tehtäväpalkki ---
        data = {"locale": "fi", "timeFormat": "HH:mm", "dateFormat": "d.M.yyyy"}
        check(err_of(c, {"action": "set_shell_qml", "target": "taskbar", "source": src("taskbar.qml"), "data": data}) is None, "taskbar.qml hyväksytään")
        check(wait(lambda: ui(c)["qml"]), "palkki on QML")
        t = ui(c)
        check(t["start"] == "Käynnistä" and t["height"] == 48, "Käynnistä-teksti ja korkeus", t)
        check(wait(lambda: re.fullmatch(r"\d\d:\d\d \d+\.\d+\.\d{4}", ui(c)["clock"])), "kello tulee moduulin muodoista", ui(c)["clock"])

        c.send({"action": "create_window", "window_id": "w1", "title": "Testi", "width": 300, "height": 200, "layout": "vbox",
                "components": [{"type": "label", "id": "l", "text": "x"}]})
        check(wait(lambda: qget(c, "@taskbar", "task:0", "text") == "Testi"), "ikkuna näkyy tehtäväpalkissa")
        check(qget(c, "@taskbar", "task:0", "active") is True, "uusi ikkuna on aktiivinen")
        invoke(c, "@taskbar", "task:0")
        check(wait(lambda: qget(c, "@taskbar", "task:0", "active") is False), "painike pienentää aktiivisen ikkunan")
        invoke(c, "@taskbar", "task:0")
        check(wait(lambda: qget(c, "@taskbar", "task:0", "active") is True), "painike palauttaa ikkunan")
        c.send({"action": "set_title", "window_id": "w1", "title": "Uusi"})
        check(wait(lambda: qget(c, "@taskbar", "task:0", "text") == "Uusi"), "otsikon muutos päivittyy")
        c.send({"action": "close_window", "window_id": "w1"})
        check(wait(lambda: qget(c, "@taskbar", "task:0", "text") is None), "suljettu ikkuna poistuu")

        # --- Käynnistä-valikko ---
        check(err_of(c, {"action": "set_shell_qml", "target": "startmenu", "source": src("startmenu.qml")}) is None, "startmenu.qml hyväksytään")
        check(err_of(c, {"action": "set_start_menu", "items": [
            {"type": "header", "label": "Hei"}, {"type": "item", "id": "a", "label": "Alfa"}, {"type": "separator"},
            {"type": "submenu", "label": "Alla", "items": [{"type": "item", "id": "b", "label": "Beeta"}, {"type": "item", "id": "g", "label": "Harmaa", "enabled": False}]},
            {"type": "item", "action": "shutdown", "label": "Sammuta"}]}) is None, "valikko asetettu")
        invoke(c, "@taskbar", "start")
        check(wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True), "valikko avautuu QML:nä")
        check(qget(c, "@startmenu", "", "width") == 320, "valikon leveys")
        invoke(c, "@taskbar", "start")
        check(wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is None), "Käynnistä-painike sulkee avoimen valikon")
        invoke(c, "@taskbar", "start")
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        invoke(c, "@startmenu", "item:0")
        e = c.expect("menu_action", 2)
        check(e and e["id"] == "a", "valinta tulee moduulille", e)
        check(wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is None), "valinta sulkee valikon")
        # alivalikko avautuu paikallaan
        invoke(c, "@taskbar", "start")
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        invoke(c, "@startmenu", "sub:/3")
        check(wait(lambda: qget(c, "@startmenu", "item:1", "enabled") is True), "alivalikko laajenee")
        check(qget(c, "@startmenu", "item:2", "enabled") is False, "harmaa kohta on pois käytöstä")
        invoke(c, "@startmenu", "item:1")
        e = c.expect("menu_action", 2)
        check(e and e["id"] == "b", "alivalikon kohta tulee moduulille", e)
        # haku: kirjoittaminen suodattaa kaikista kohdista (myös alivalikoista), Enter valitsee, Esc tyhjentää haun
        invoke(c, "@taskbar", "start")
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        c.send({"action": "debug_qml_type", "window_id": "@startmenu", "object": "", "text": "bee", "replace": False})
        check(wait(lambda: qget(c, "@startmenu", "item:1", "enabled") is True and qget(c, "@startmenu", "item:0", "enabled") is None), "haku näyttää vain osuvat kohdat (Beeta alivalikosta)")
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "backspace"})
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "backspace"})
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "backspace"})
        check(wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True), "Backspace palauttaa koko valikon")
        c.send({"action": "debug_qml_type", "window_id": "@startmenu", "object": "", "text": "alfa", "replace": False})
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "return"})
        e = c.expect("menu_action", 2)
        check(e and e["id"] == "a", "Enter valitsee haun ensimmäisen tuloksen", e)
        invoke(c, "@taskbar", "start")
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        c.send({"action": "debug_qml_type", "window_id": "@startmenu", "object": "", "text": "xyz", "replace": False})
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is None)
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "escape"})
        check(wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True), "Esc tyhjentää haun eikä sulje valikkoa")
        # Esc sulkee
        invoke(c, "@taskbar", "start")
        wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is True)
        c.send({"action": "debug_qml_key", "window_id": "@startmenu", "object": "", "key": "escape"})
        check(wait(lambda: qget(c, "@startmenu", "item:0", "enabled") is None), "Esc sulkee valikon")

        # --- yhteyden katketessa palataan widgetteihin ---
        c.sock.close()
        d = Client(sock)
        d.hello("toinen")
        check(wait(lambda: ui(d)["qml"] is False), "moduulin päättyessä palkki palaa widgetteihin")
        t = ui(d)
        check(t["start"] == "Käynnistä" and t["start_visible"] and t["windows_visible"], "widget-palkki toimii", t)

    return R.summary()


if __name__ == "__main__":
    sys.exit(main())
